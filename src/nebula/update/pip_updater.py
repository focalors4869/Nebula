"""Pip-managed virtual environment update application and rollback."""

from __future__ import annotations

import configparser
import importlib.metadata as importlib_metadata
import json
import math
import os
import re
import shutil
import stat
import sys
import sysconfig
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import NoReturn
from urllib.parse import urlsplit

from nebula.execution.process import (
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessResult,
    run_process,
)
from nebula.update.download import validate_archive_member_name
from nebula.update.errors import (
    PermissionCheckError,
    UpdateApplyError,
    UpdateError,
    UpdateRollbackError,
    UpdateValidationError,
    VersionError,
)
from nebula.update.models import UpdateResult
from nebula.update.state import JournalStage, UpdateJournal
from nebula.update.versioning import (
    SemanticVersion,
    VersionRelation,
    compare_versions,
    parse_version,
)

DEFAULT_PIP_TIMEOUT = 300.0
DEFAULT_VERSION_VERIFY_TIMEOUT = 30.0
MAX_WHEEL_ENTRIES = 10_000
MAX_WHEEL_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
BACKUP_MANIFEST_FILENAME = "backup-manifest.json"
BACKUP_MANIFEST_VERSION = 1
PIP_SCRIPT_NAMES = ("nebula", "nebula.exe", "nebula-script.py", "nebula-script.pyw")
_PYTHON_SPECIFIER_PATTERN = re.compile(r"^(>=|<=|==|!=|>|<)\s*(\d+(?:\.\d+)*)(\.\*)?$")
_PYTHON_COMPATIBLE_PATTERN = re.compile(r"^~=(\d+(?:\.\d+)*)$")
_SANITIZED_ENV_REMOVE = frozenset(
    {
        "PYTHONPATH",
        "PYTHONHOME",
        "PYTHONSTARTUP",
        "PYTHONUSERBASE",
    }
)


@dataclass(frozen=True)
class InstalledPackageInfo:
    """Metadata and installed files for the current Nebula distribution."""

    version: str
    files: tuple[Path, ...]
    scripts: tuple[Path, ...] = ()
    requires: tuple[str, ...] = ()
    entry_points: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    installer: str | None = "pip"
    editable: bool = False
    local_source: bool = False

    def __post_init__(self) -> None:
        try:
            parse_version(self.version)
        except VersionError as exc:
            raise UpdateValidationError(f"Installed package version is invalid: {exc}") from exc


@dataclass(frozen=True)
class PipBackup:
    """Backup of package files, metadata, and scripts before pip update."""

    prefix: Path
    site_packages: Path
    scripts_path: Path
    backup_dir: Path
    manifest_path: Path
    previous_version: str
    relative_files: tuple[str, ...]

    @classmethod
    def load(cls, backup_dir: Path | str) -> PipBackup:
        backup_path = Path(backup_dir)
        manifest_path = backup_path / BACKUP_MANIFEST_FILENAME
        try:
            raw = manifest_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UpdateRollbackError(f"Unable to read pip backup manifest: {exc}") from exc
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise UpdateRollbackError(f"Pip backup manifest contains invalid JSON: {exc}") from exc
        if not isinstance(payload, dict):
            raise UpdateRollbackError("Pip backup manifest must be a JSON object.")
        if payload.get("manifest_version") != BACKUP_MANIFEST_VERSION:
            raise UpdateRollbackError("Unsupported pip backup manifest version.")
        previous_version = payload.get("previous_version")
        if not isinstance(previous_version, str):
            raise UpdateRollbackError("Pip backup manifest previous_version is invalid.")
        prefix = _parse_absolute_path(payload.get("prefix"), "prefix")
        site_packages = _parse_absolute_path(payload.get("site_packages"), "site_packages")
        scripts_path = _parse_absolute_path(payload.get("scripts_path"), "scripts_path")
        raw_files = payload.get("files")
        if not isinstance(raw_files, list):
            raise UpdateRollbackError("Pip backup manifest files must be a list.")
        relative_files: list[str] = []
        seen: set[str] = set()
        for entry in raw_files:
            if not isinstance(entry, str):
                raise UpdateRollbackError("Pip backup manifest file entry is invalid.")
            try:
                normalized = validate_archive_member_name(entry).as_posix()
            except UpdateValidationError as exc:
                raise UpdateRollbackError(
                    f"Pip backup manifest contains an unsafe path: {entry!r}"
                ) from exc
            if normalized in seen:
                raise UpdateRollbackError(f"Pip backup manifest contains duplicate path: {entry!r}")
            seen.add(normalized)
            relative_files.append(normalized)
        if not _is_within(site_packages, prefix) or not _is_within(scripts_path, prefix):
            raise UpdateRollbackError("Pip backup paths are outside the installation prefix.")
        if not _is_within(backup_path, prefix):
            raise UpdateRollbackError("Pip backup directory is outside the installation prefix.")
        return cls(
            prefix=prefix,
            site_packages=site_packages,
            scripts_path=scripts_path,
            backup_dir=backup_path,
            manifest_path=manifest_path,
            previous_version=previous_version,
            relative_files=tuple(relative_files),
        )


PipRunner = Callable[..., ProcessResult]
VersionVerifier = Callable[[str], bool]


def build_sanitized_pip_environment(
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return a copy of the environment safe for isolated pip execution."""
    source = os.environ if base_env is None else base_env
    sanitized: dict[str, str] = {}
    for key, value in source.items():
        upper = key.upper()
        if upper.startswith("PIP_") or upper in _SANITIZED_ENV_REMOVE:
            continue
        sanitized[key] = value
    sanitized["PYTHONNOUSERSITE"] = "1"
    return sanitized


def build_pip_install_args(
    python_executable: Path | str,
    wheel_path: Path | str,
) -> list[str]:
    """Build the isolated local-wheel pip install argument list."""
    return [
        str(python_executable),
        "-m",
        "pip",
        "--isolated",
        "install",
        "--no-input",
        "--no-index",
        "--disable-pip-version-check",
        "--no-cache-dir",
        "--no-deps",
        "--upgrade",
        str(wheel_path),
    ]


def validate_wheel_artifact(
    wheel_path: Path | str,
    *,
    target_version: SemanticVersion | str,
    installed_requires: Sequence[str] = (),
    installed_entry_points: Mapping[str, Mapping[str, str]] | None = None,
    python_version: tuple[int, int, int] | None = None,
    max_entries: int = MAX_WHEEL_ENTRIES,
    max_uncompressed_bytes: int = MAX_WHEEL_UNCOMPRESSED_BYTES,
) -> None:
    """Validate wheel layout, metadata, dependencies, and entry points."""
    target = (
        target_version
        if isinstance(target_version, SemanticVersion)
        else parse_version(target_version)
    )
    wheel = Path(wheel_path)
    expected_name = f"nebula-{target}-py3-none-any.whl"
    if wheel.name != expected_name:
        raise UpdateValidationError(f"Wheel filename must be {expected_name!r}.")
    if isinstance(max_entries, bool) or not isinstance(max_entries, int) or max_entries <= 0:
        raise ValueError("max_entries must be a positive integer")
    if (
        isinstance(max_uncompressed_bytes, bool)
        or not isinstance(max_uncompressed_bytes, int)
        or max_uncompressed_bytes <= 0
    ):
        raise ValueError("max_uncompressed_bytes must be a positive integer")
    current_python = tuple(python_version or sys.version_info[:3])
    dist_info = f"nebula-{target}.dist-info"
    try:
        with zipfile.ZipFile(wheel) as archive:
            infos = archive.infolist()
            if len(infos) > max_entries:
                raise UpdateValidationError("Wheel contains too many entries.")
            names: set[str] = set()
            total_size = 0
            for info in infos:
                member_path = validate_archive_member_name(info.filename)
                normalized = member_path.as_posix()
                if normalized in names:
                    raise UpdateValidationError(
                        f"Wheel contains duplicate entry: {info.filename!r}"
                    )
                names.add(normalized)
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise UpdateValidationError(
                        f"Wheel contains a symlink entry: {info.filename!r}"
                    )
                if mode and stat.S_IFMT(mode) not in (
                    0,
                    stat.S_IFREG,
                    stat.S_IFDIR,
                ):
                    raise UpdateValidationError(
                        f"Wheel contains an unsupported entry type: {info.filename!r}"
                    )
                if info.file_size < 0:
                    raise UpdateValidationError("Wheel contains an invalid entry size.")
                total_size += info.file_size
                if total_size > max_uncompressed_bytes:
                    raise UpdateValidationError(
                        "Wheel uncompressed size exceeds the allowed limit."
                    )
                if member_path.parts[0] not in ("nebula", dist_info):
                    raise UpdateValidationError(
                        f"Wheel contains unexpected top-level path: {info.filename!r}"
                    )
            metadata_name = f"{dist_info}/METADATA"
            if metadata_name not in names:
                raise UpdateValidationError("Wheel is missing METADATA.")
            metadata_bytes = archive.read(metadata_name)
            entry_points_name = f"{dist_info}/entry_points.txt"
            entry_points_text = (
                archive.read(entry_points_name).decode("utf-8")
                if entry_points_name in names
                else ""
            )
    except UpdateValidationError:
        raise
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError) as exc:
        raise UpdateValidationError(f"Invalid wheel archive: {exc}") from exc

    try:
        metadata = BytesParser(policy=policy.default).parsebytes(metadata_bytes)
    except Exception as exc:
        raise UpdateValidationError(f"Wheel METADATA could not be parsed: {exc}") from exc
    name = metadata.get("Name")
    version = metadata.get("Version")
    if not isinstance(name, str) or _normalize_distribution_name(name) != "nebula":
        raise UpdateValidationError("Wheel Name does not match nebula.")
    if not isinstance(version, str) or version.strip() != str(target):
        raise UpdateValidationError("Wheel Version does not match the target release version.")
    _validate_requires_python(metadata.get("Requires-Python"), current_python)
    wheel_requires = tuple(
        str(requirement) for requirement in (metadata.get_all("Requires-Dist") or [])
    )
    if _normalized_requires(wheel_requires) != _normalized_requires(installed_requires):
        raise UpdateValidationError(
            "Wheel dependency metadata does not match installed dependencies."
        )
    expected_entry_points = _normalize_entry_points(installed_entry_points or {})
    wheel_entry_points = _parse_entry_points(entry_points_text)
    if wheel_entry_points != expected_entry_points:
        raise UpdateValidationError("Wheel entry points do not match installed entry points.")
    if wheel_entry_points.get("console_scripts", {}).get("nebula") != ("nebula.main:main"):
        raise UpdateValidationError(
            "Wheel does not define the expected nebula console entry point."
        )


class PipVenvUpdater:
    """Validate, install, verify, backup, and roll back pip venv updates."""

    def __init__(
        self,
        *,
        python_executable: Path | str | None = None,
        prefix: Path | str | None = None,
        site_packages: Path | str | None = None,
        scripts_path: Path | str | None = None,
        package_info: InstalledPackageInfo | None = None,
        package_info_provider: Callable[[], InstalledPackageInfo] | None = None,
        pip_runner: PipRunner | None = None,
        version_verifier: VersionVerifier | None = None,
        env: Mapping[str, str] | None = None,
        timeout: float = DEFAULT_PIP_TIMEOUT,
        verify_timeout: float = DEFAULT_VERSION_VERIFY_TIMEOUT,
    ) -> None:
        _validate_timeout(timeout, "timeout")
        _validate_timeout(verify_timeout, "verify_timeout")
        self._python = (
            Path(python_executable) if python_executable is not None else Path(sys.executable)
        )
        self._prefix = Path(prefix) if prefix is not None else Path(sys.prefix)
        self._site_packages = (
            Path(site_packages) if site_packages is not None else _default_sysconfig_path("purelib")
        )
        self._scripts_path = (
            Path(scripts_path) if scripts_path is not None else _default_sysconfig_path("scripts")
        )
        self._package_info = package_info
        self._package_info_provider = package_info_provider
        self._pip_runner = pip_runner if pip_runner is not None else run_process
        self._version_verifier = version_verifier
        self._env = dict(env) if env is not None else None
        self._timeout = float(timeout)
        self._verify_timeout = float(verify_timeout)

    @property
    def python_executable(self) -> Path:
        return self._python

    @property
    def prefix(self) -> Path:
        return self._prefix

    @property
    def site_packages(self) -> Path:
        return self._site_packages

    @property
    def scripts_path(self) -> Path:
        return self._scripts_path

    def apply(
        self,
        wheel_path: Path | str,
        *,
        target_version: SemanticVersion | str,
        backup_dir: Path | str,
        journal: UpdateJournal | None = None,
    ) -> UpdateResult:
        """Validate and apply a wheel update with backup and rollback on failure."""
        target = (
            target_version
            if isinstance(target_version, SemanticVersion)
            else parse_version(target_version)
        )
        package = self._get_package_info()
        self._validate_environment(package)
        current = parse_version(package.version)
        if compare_versions(current, target) is not VersionRelation.UPDATE_AVAILABLE:
            raise UpdateValidationError("Update target must be newer than the installed version.")
        validate_wheel_artifact(
            wheel_path,
            target_version=target,
            installed_requires=package.requires,
            installed_entry_points=package.entry_points,
        )

        backup = self.create_backup(backup_dir, package_info=package)
        if journal is not None:
            journal.advance(JournalStage.BACKUP_CREATED, backup_path=backup.backup_dir)
        if journal is not None:
            journal.advance(JournalStage.PIP_STARTED)
        try:
            self._run_pip_install(Path(wheel_path))
            if journal is not None:
                journal.advance(JournalStage.PIP_COMPLETED)
            if not self._verify_version(str(target)):
                raise UpdateApplyError(f"Installed version verification failed for {target}.")
        except UpdateApplyError as exc:
            self._handle_apply_failure(backup, package.version, exc)
        except KeyboardInterrupt:
            self._handle_apply_failure(
                backup,
                package.version,
                UpdateApplyError("pip update was interrupted."),
            )
        except Exception as exc:
            self._handle_apply_failure(
                backup,
                package.version,
                UpdateApplyError(f"Update failed after pip execution: {exc}"),
            )
        if journal is not None:
            journal.advance(JournalStage.VERIFIED)
            journal.mark_committed()
        return UpdateResult(
            success=True,
            current_version=current,
            installed_version=target,
            message="Update completed successfully.",
        )

    def create_backup(
        self,
        backup_dir: Path | str,
        *,
        package_info: InstalledPackageInfo | None = None,
    ) -> PipBackup:
        """Back up installed package files and scripts before pip runs."""
        package = package_info if package_info is not None else self._get_package_info()
        backup_path = Path(backup_dir)
        if not backup_path.is_absolute():
            raise UpdateValidationError("Backup directory must be absolute.")
        if not _is_within(backup_path, self._prefix):
            raise UpdateApplyError("Backup directory must be inside the installation prefix.")
        source_files = self._validate_backup_sources(package)
        try:
            backup_path.mkdir(parents=True, exist_ok=False)
        except PermissionError as exc:
            raise PermissionCheckError(f"Unable to create backup directory: {exc}") from exc
        except OSError as exc:
            raise UpdateApplyError(f"Unable to create backup directory: {exc}") from exc
        relative_files: list[str] = []
        try:
            for source in source_files:
                relative = _relative_to_prefix(source, self._prefix)
                destination = backup_path.joinpath(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
                relative_files.append(relative.as_posix())
            manifest = {
                "manifest_version": BACKUP_MANIFEST_VERSION,
                "previous_version": package.version,
                "prefix": str(self._prefix),
                "site_packages": str(self._site_packages),
                "scripts_path": str(self._scripts_path),
                "files": relative_files,
            }
            manifest_path = backup_path / BACKUP_MANIFEST_FILENAME
            _atomic_write_json(manifest_path, manifest)
        except (OSError, UpdateError) as exc:
            try:
                shutil.rmtree(backup_path)
            except OSError:
                pass
            if isinstance(exc, UpdateError):
                raise
            raise UpdateApplyError(f"Unable to create pip backup: {exc}") from exc
        return PipBackup(
            prefix=self._prefix,
            site_packages=self._site_packages,
            scripts_path=self._scripts_path,
            backup_dir=backup_path,
            manifest_path=backup_path / BACKUP_MANIFEST_FILENAME,
            previous_version=package.version,
            relative_files=tuple(relative_files),
        )

    def restore_backup(self, backup: PipBackup) -> None:
        """Restore package files and scripts from a pip backup."""
        if not isinstance(backup, PipBackup):
            raise UpdateRollbackError("Invalid pip backup object.")
        if not _is_within(backup.backup_dir, backup.prefix):
            raise UpdateRollbackError("Pip backup directory is outside the installation prefix.")
        if not _is_within(backup.site_packages, backup.prefix) or not _is_within(
            backup.scripts_path, backup.prefix
        ):
            raise UpdateRollbackError("Pip installation paths are outside the installation prefix.")
        self._remove_current_installation(backup)
        try:
            for relative in backup.relative_files:
                relative_path = validate_archive_member_name(relative)
                source = backup.backup_dir.joinpath(*relative_path.parts)
                target = backup.prefix.joinpath(*relative_path.parts)
                if not _is_within(source, backup.backup_dir) or not _is_within(
                    target, backup.prefix
                ):
                    raise UpdateRollbackError("Pip backup entry escapes its allowed directory.")
                if source.is_symlink() or not source.is_file():
                    raise UpdateRollbackError(f"Pip backup file is missing or unsafe: {relative}")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        except UpdateRollbackError:
            raise
        except (OSError, UpdateError) as exc:
            raise UpdateRollbackError(f"Unable to restore pip backup: {exc}") from exc

    def remove_backup(self, backup: PipBackup) -> None:
        """Remove a backup after a successful update or successful rollback."""
        backup_path = backup.backup_dir
        if not _is_within(backup_path, backup.prefix):
            raise UpdateRollbackError("Pip backup directory is outside the installation prefix.")
        if backup_path.is_symlink():
            raise UpdateRollbackError("Pip backup directory must not be a symlink.")
        try:
            shutil.rmtree(backup_path)
        except FileNotFoundError:
            return
        except OSError as exc:
            raise UpdateRollbackError(f"Unable to remove pip backup directory: {exc}") from exc

    def _get_package_info(self) -> InstalledPackageInfo:
        if self._package_info is not None:
            return self._package_info
        if self._package_info_provider is not None:
            return self._package_info_provider()
        return discover_installed_package(
            prefix=self._prefix,
            site_packages=self._site_packages,
            scripts_path=self._scripts_path,
        )

    def _validate_environment(self, package: InstalledPackageInfo) -> None:
        if not self._prefix.is_dir():
            raise UpdateApplyError(f"Installation prefix is not a directory: {self._prefix}")
        if not self._python.is_file() or not _is_within(self._python, self._prefix):
            raise UpdateApplyError("Python interpreter is not part of the target installation.")
        for label, directory in (
            ("site-packages", self._site_packages),
            ("scripts directory", self._scripts_path),
        ):
            if not directory.is_dir():
                raise UpdateApplyError(f"Installation {label} is missing: {directory}")
            if not _is_within(directory, self._prefix):
                raise UpdateApplyError(f"Installation {label} is outside the installation prefix.")
            if not os.access(directory, os.W_OK):
                raise PermissionCheckError(f"Installation {label} is not writable: {directory}")
        if package.installer is None or package.installer.strip().lower() != "pip":
            raise UpdateApplyError("Installation is not managed by pip.")
        if package.editable:
            raise UpdateApplyError("Editable installations cannot be updated automatically.")
        if package.local_source:
            raise UpdateApplyError("Local source installations cannot be updated automatically.")
        for file_path in (*package.files, *package.scripts):
            if not _is_within(file_path, self._prefix):
                raise UpdateApplyError(
                    f"Installed file is outside the installation prefix: {file_path}"
                )

    def _validate_backup_sources(
        self,
        package: InstalledPackageInfo,
    ) -> tuple[Path, ...]:
        sources: list[Path] = []
        seen: set[str] = set()
        for source in (*package.files, *package.scripts):
            if not source.is_absolute():
                raise UpdateValidationError(f"Installed file path must be absolute: {source}")
            if not _is_within(source, self._prefix):
                raise UpdateValidationError(
                    f"Installed file is outside the installation prefix: {source}"
                )
            if source.is_symlink():
                raise UpdateValidationError(f"Installed file must not be a symlink: {source}")
            if not source.is_file():
                raise UpdateValidationError(f"Installed file is missing: {source}")
            key = _normalized_path(source)
            if key in seen:
                continue
            seen.add(key)
            sources.append(source)
        if not sources:
            raise UpdateValidationError("No installed files were found to back up.")
        return tuple(sources)

    def _run_pip_install(self, wheel_path: Path) -> None:
        args = build_pip_install_args(self._python, wheel_path)
        env = build_sanitized_pip_environment(self._env)
        try:
            result = self._pip_runner(
                args,
                timeout=self._timeout,
                env=env,
            )
        except ProcessCancelledError as exc:
            raise UpdateApplyError("pip update was interrupted.") from exc
        except (ProcessExecutionError, OSError) as exc:
            raise UpdateApplyError(f"Unable to run pip update: {exc}") from exc
        except KeyboardInterrupt:
            raise UpdateApplyError("pip update was interrupted.") from None
        if result.timed_out:
            raise UpdateApplyError(f"pip update timed out after {self._timeout:g} seconds.")
        if result.returncode != 0:
            detail = _bounded_error_detail(result.stderr or result.stdout)
            if detail:
                raise UpdateApplyError(
                    f"pip update failed with exit code {result.returncode}: {detail}"
                )
            raise UpdateApplyError(f"pip update failed with exit code {result.returncode}.")

    def _verify_version(self, expected_version: str) -> bool:
        if self._version_verifier is not None:
            try:
                return bool(self._version_verifier(expected_version))
            except Exception:
                return False
        env = build_sanitized_pip_environment(self._env)
        try:
            result = run_process(
                [str(self._python), "-m", "nebula", "--version"],
                timeout=self._verify_timeout,
                env=env,
            )
        except (ProcessExecutionError, OSError):
            return False
        return (
            not result.timed_out
            and result.returncode == 0
            and result.stdout.strip() == f"Nebula {expected_version}"
        )

    def _handle_apply_failure(
        self,
        backup: PipBackup,
        previous_version: str,
        error: UpdateApplyError,
    ) -> NoReturn:
        try:
            self.restore_backup(backup)
            if not self._verify_version(previous_version):
                raise UpdateRollbackError(
                    f"Rollback completed but version verification failed for {previous_version}."
                )
        except UpdateRollbackError:
            raise
        except (UpdateError, OSError) as rollback_error:
            raise UpdateRollbackError(
                f"Update failed and rollback failed: {rollback_error}"
            ) from rollback_error
        raise UpdateApplyError(
            f"{error} Previous version {previous_version} was restored."
        ) from error

    def _remove_current_installation(self, backup: PipBackup) -> None:
        site_packages = backup.site_packages
        scripts_path = backup.scripts_path
        package_dir = site_packages / "nebula"
        self._remove_path(package_dir, site_packages)
        try:
            dist_info_entries = tuple(site_packages.glob("nebula-*.dist-info"))
        except OSError as exc:
            raise UpdateRollbackError(
                f"Unable to inspect current installation metadata: {exc}"
            ) from exc
        for entry in dist_info_entries:
            self._remove_path(entry, site_packages)
        for script_name in PIP_SCRIPT_NAMES:
            self._remove_path(scripts_path / script_name, scripts_path)

    @staticmethod
    def _remove_path(path: Path, base: Path) -> None:
        if not _is_within(path, base):
            raise UpdateRollbackError(
                f"Refusing to remove path outside installation directory: {path}"
            )
        if not path.exists() and not path.is_symlink():
            return
        try:
            if path.is_symlink() or path.is_file():
                path.unlink()
            elif path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            raise UpdateRollbackError(
                f"Unable to remove current installation path {path}: {exc}"
            ) from exc


def discover_installed_package(
    *,
    prefix: Path | str,
    site_packages: Path | str,
    scripts_path: Path | str,
) -> InstalledPackageInfo:
    """Discover current Nebula package files and metadata with importlib."""
    _ = (Path(prefix), Path(site_packages), Path(scripts_path))
    try:
        distribution = importlib_metadata.distribution("nebula")
    except importlib_metadata.PackageNotFoundError as exc:
        raise UpdateApplyError(
            "Nebula package metadata was not found in this environment."
        ) from exc
    try:
        version = distribution.version
    except Exception as exc:
        raise UpdateApplyError(f"Unable to read installed Nebula version: {exc}") from exc
    installer = _distribution_text(distribution, "INSTALLER")
    if installer is not None:
        installer = installer.strip() or None
    editable, local_source = _distribution_source_flags(distribution)
    files: list[Path] = []
    for file_entry in distribution.files or ():
        files.append(Path(str(distribution.locate_file(file_entry))))
    scripts = tuple(
        Path(scripts_path) / name
        for name in PIP_SCRIPT_NAMES
        if (Path(scripts_path) / name).is_file() or (Path(scripts_path) / name).is_symlink()
    )
    entry_points: dict[str, dict[str, str]] = {}
    for entry_point in distribution.entry_points:
        entry_points.setdefault(entry_point.group, {})[entry_point.name] = entry_point.value
    return InstalledPackageInfo(
        version=str(version),
        files=tuple(files),
        scripts=scripts,
        requires=tuple(distribution.requires or ()),
        entry_points=entry_points,
        installer=installer,
        editable=editable,
        local_source=local_source,
    )


def _distribution_text(distribution, name: str) -> str | None:
    try:
        value = distribution.read_text(name)
    except (OSError, UnicodeDecodeError):
        return None
    return value if isinstance(value, str) else None


def _distribution_source_flags(distribution) -> tuple[bool, bool]:
    raw = _distribution_text(distribution, "direct_url.json")
    if raw is None:
        return False, False
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UpdateApplyError("Installed direct_url.json is invalid.") from exc
    if not isinstance(payload, dict):
        raise UpdateApplyError("Installed direct_url.json is invalid.")
    url = payload.get("url")
    if not isinstance(url, str) or not url.strip():
        raise UpdateApplyError("Installed direct_url.json is invalid.")
    dir_info = payload.get("dir_info")
    if dir_info is not None and not isinstance(dir_info, dict):
        raise UpdateApplyError("Installed direct_url.json dir_info is invalid.")
    editable = bool(isinstance(dir_info, dict) and dir_info.get("editable") is True)
    scheme = urlsplit(url).scheme.lower()
    local_source = scheme == "file" and not editable
    return editable, local_source


def _default_sysconfig_path(name: str) -> Path:
    value = sysconfig.get_path(name)
    if not value:
        raise UpdateApplyError(f"Unable to resolve Python {name} path.")
    return Path(value)


def _normalize_distribution_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _normalized_requires(requirements: Sequence[str]) -> tuple[str, ...]:
    normalized = [re.sub(r"\s+", "", requirement).lower() for requirement in requirements]
    return tuple(sorted(normalized))


def _normalize_entry_points(
    entry_points: Mapping[str, Mapping[str, str]],
) -> dict[str, dict[str, str]]:
    normalized: dict[str, dict[str, str]] = {}
    for group, values in entry_points.items():
        if not isinstance(group, str) or not isinstance(values, Mapping):
            raise UpdateValidationError("Installed entry point metadata is invalid.")
        normalized_group: dict[str, str] = {}
        for name, value in values.items():
            if not isinstance(name, str) or not isinstance(value, str):
                raise UpdateValidationError("Installed entry point metadata is invalid.")
            normalized_group[name.strip()] = re.sub(r"\s+", "", value)
        normalized[group.strip()] = normalized_group
    return normalized


def _parse_entry_points(text: str) -> dict[str, dict[str, str]]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    try:
        parser.read_string(text)
    except configparser.Error as exc:
        raise UpdateValidationError(f"Wheel entry_points.txt is invalid: {exc}") from exc
    result: dict[str, dict[str, str]] = {}
    for section in parser.sections():
        result[section.strip()] = {
            key.strip(): re.sub(r"\s+", "", value) for key, value in parser.items(section)
        }
    return result


def _validate_requires_python(
    specifier: str | None,
    python_version: tuple[int, int, int],
) -> None:
    if not isinstance(specifier, str) or not specifier.strip():
        raise UpdateValidationError("Wheel METADATA is missing Requires-Python.")
    current = _pad_version(tuple(python_version))
    for raw_clause in specifier.split(","):
        clause = raw_clause.strip()
        if not clause:
            raise UpdateValidationError("Wheel Requires-Python contains an empty specifier.")
        compatible = _PYTHON_COMPATIBLE_PATTERN.fullmatch(clause)
        if compatible is not None:
            parts = tuple(int(part) for part in compatible.group(1).split("."))
            if len(parts) < 2:
                raise UpdateValidationError(f"Unsupported Requires-Python specifier: {clause!r}")
            lower = _pad_version(parts)
            if len(parts) == 2:
                upper = (parts[0] + 1, 0, 0)
            else:
                upper = (parts[0], parts[1] + 1, 0)
            if not (lower <= current < upper):
                raise UpdateValidationError(
                    f"Wheel is not compatible with Python {'.'.join(map(str, current))}."
                )
            continue
        match = _PYTHON_SPECIFIER_PATTERN.fullmatch(clause)
        if match is None:
            raise UpdateValidationError(f"Unsupported Requires-Python specifier: {clause!r}")
        operator, version_text, wildcard = match.groups()
        parts = tuple(int(part) for part in version_text.split("."))
        if len(parts) > 3:
            raise UpdateValidationError(f"Unsupported Requires-Python version: {version_text!r}")
        if wildcard is not None:
            if operator not in ("==", "!="):
                raise UpdateValidationError(f"Unsupported Requires-Python specifier: {clause!r}")
            matches = current[: len(parts)] == parts
            valid = matches if operator == "==" else not matches
        else:
            target = _pad_version(parts)
            if operator == ">=":
                valid = current >= target
            elif operator == "<=":
                valid = current <= target
            elif operator == "==":
                valid = current == target
            elif operator == "!=":
                valid = current != target
            elif operator == ">":
                valid = current > target
            else:
                valid = current < target
        if not valid:
            raise UpdateValidationError(
                f"Wheel is not compatible with Python {'.'.join(map(str, current))}."
            )


def _pad_version(parts: tuple[int, ...]) -> tuple[int, int, int]:
    if not parts:
        return (0, 0, 0)
    values = list(parts[:3])
    while len(values) < 3:
        values.append(0)
    return (values[0], values[1], values[2])


def _parse_absolute_path(value: object, field_name: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise UpdateRollbackError(f"Pip backup manifest {field_name} is invalid.")
    path = Path(value)
    if not path.is_absolute():
        raise UpdateRollbackError(f"Pip backup manifest {field_name} must be absolute.")
    return path


def _validate_timeout(value: object, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"{name} must be a finite positive number")


def _normalized_path(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _is_within(path: Path, base: Path) -> bool:
    try:
        Path(_normalized_path(path)).relative_to(Path(_normalized_path(base)))
    except ValueError:
        return False
    return True


def _relative_to_prefix(path: Path, prefix: Path) -> Path:
    if not _is_within(path, prefix):
        raise UpdateValidationError(f"Installed file is outside the installation prefix: {path}")
    relative = os.path.relpath(str(path), str(prefix))
    relative_path = Path(relative)
    validate_archive_member_name(relative_path.as_posix())
    return relative_path


def _atomic_write_json(path: Path, payload: dict[str, object]) -> None:
    import tempfile

    fd, temp_name = tempfile.mkstemp(
        prefix=".backup-",
        suffix=".tmp",
        dir=str(path.parent),
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except OSError as exc:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise UpdateApplyError(f"Unable to write pip backup manifest: {exc}") from exc


def _bounded_error_detail(text: str, limit: int = 500) -> str:
    if not text:
        return ""
    normalized = " ".join(text.split())
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 3] + "..."


__all__ = [
    "BACKUP_MANIFEST_FILENAME",
    "BACKUP_MANIFEST_VERSION",
    "DEFAULT_PIP_TIMEOUT",
    "DEFAULT_VERSION_VERIFY_TIMEOUT",
    "InstalledPackageInfo",
    "MAX_WHEEL_ENTRIES",
    "MAX_WHEEL_UNCOMPRESSED_BYTES",
    "PipBackup",
    "PipRunner",
    "PipVenvUpdater",
    "VersionVerifier",
    "build_pip_install_args",
    "build_sanitized_pip_environment",
    "discover_installed_package",
    "validate_wheel_artifact",
]
