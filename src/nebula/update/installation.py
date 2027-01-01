"""Detection and classification of the current Nebula installation."""

from __future__ import annotations

import importlib.metadata as importlib_metadata
import importlib.util
import json
import os
import sys
import sysconfig
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from nebula import __version__
from nebula.update.models import InstallationInfo, InstallationKind
from nebula.update.versioning import parse_version
from nebula.utils.platform import OperatingSystem, detect_operating_system

# Automatic updates are only eligible for pip-managed virtual environments on
# these platforms. A platform is added to AUTO_UPDATE_TESTED_PLATFORMS only
# after real integration tests pass; the release gate must not claim automatic
# update support for an untested platform or installation method.
AUTO_UPDATE_ELIGIBLE_PLATFORMS = frozenset({OperatingSystem.WINDOWS, OperatingSystem.LINUX})
# Verified by temporary-venv integration tests on Windows and Linux WSL.
# macOS remains manual-only until real-hardware testing is completed.
AUTO_UPDATE_TESTED_PLATFORMS: frozenset[OperatingSystem] = AUTO_UPDATE_ELIGIBLE_PLATFORMS


@dataclass(frozen=True)
class InstallationFacts:
    """Injectable facts describing the current Nebula installation."""

    platform: OperatingSystem
    installed_version: str
    frozen: bool
    executable: Path | None
    prefix: Path
    base_prefix: Path
    pyvenv_cfg_present: bool
    conda: bool = False
    externally_managed: bool = False
    installer: str | None = None
    editable: bool = False
    local_source: bool = False
    metadata_valid: bool = True
    pipx: bool = False
    distribution_path: Path | None = None
    site_packages: Path | None = None
    scripts_path: Path | None = None
    pip_available: bool = False
    site_packages_writable: bool = False
    scripts_writable: bool = False


def classify_installation(
    facts: InstallationFacts,
    *,
    tested_platforms: Iterable[OperatingSystem] | None = None,
) -> InstallationInfo:
    """Classify an installation and determine automatic update eligibility."""
    version = parse_version(facts.installed_version)
    tested = (
        frozenset(tested_platforms)
        if tested_platforms is not None
        else AUTO_UPDATE_TESTED_PLATFORMS
    )

    def info(
        kind: InstallationKind,
        *,
        auto_update_supported: bool = False,
        reason: str = "",
    ) -> InstallationInfo:
        if facts.frozen:
            install_path = facts.executable.parent if facts.executable else None
        else:
            install_path = facts.prefix
        return InstallationInfo(
            kind=kind,
            version=version,
            executable=facts.executable,
            install_path=install_path,
            auto_update_supported=auto_update_supported,
            reason=reason,
        )

    if facts.frozen:
        kind = {
            OperatingSystem.WINDOWS: InstallationKind.WINDOWS_STANDALONE,
            OperatingSystem.LINUX: InstallationKind.LINUX_STANDALONE,
            OperatingSystem.MACOS: InstallationKind.MACOS_STANDALONE,
        }[facts.platform]
        return info(
            kind,
            reason="Standalone executable updates are manual-only in this release.",
        )

    if facts.editable:
        return info(
            InstallationKind.EDITABLE_SOURCE,
            reason="Editable source installations must be updated manually.",
        )

    if facts.local_source:
        return info(
            InstallationKind.LOCAL_SOURCE,
            reason="Local source installations must be updated manually.",
        )

    if not facts.metadata_valid:
        return info(
            InstallationKind.UNKNOWN_INSTALL,
            reason="Installation metadata is invalid; automatic update is disabled.",
        )

    if facts.conda:
        return info(
            InstallationKind.CONDA,
            reason="Conda-managed environments are not supported for automatic updates.",
        )

    if facts.externally_managed:
        return info(
            InstallationKind.EXTERNALLY_MANAGED,
            reason="Externally managed Python environments cannot be updated automatically.",
        )

    if _same_path(facts.prefix, facts.base_prefix) or not facts.pyvenv_cfg_present:
        return info(
            InstallationKind.SYSTEM_PYTHON,
            reason="System Python installations must be updated manually without elevation.",
        )

    if facts.pipx:
        return info(
            InstallationKind.UNKNOWN_INSTALL,
            reason="pipx-managed environments are manual-only in this release.",
        )

    if facts.installer is None or facts.installer.strip().lower() != "pip":
        return info(
            InstallationKind.UNKNOWN_INSTALL,
            reason="Installation is not managed by pip.",
        )

    if facts.distribution_path is None or facts.site_packages is None:
        return info(
            InstallationKind.UNKNOWN_INSTALL,
            reason="Nebula distribution or environment site-packages path is unavailable.",
        )

    if not _is_within(facts.distribution_path, facts.prefix) or not _is_within(
        facts.site_packages, facts.prefix
    ):
        return info(
            InstallationKind.UNKNOWN_INSTALL,
            reason="Nebula distribution is outside the active virtual environment.",
        )

    if not facts.pip_available:
        return info(
            InstallationKind.UNKNOWN_INSTALL,
            reason="pip is not available in the current interpreter.",
        )

    if facts.platform is OperatingSystem.MACOS:
        return info(
            InstallationKind.MACOS_PIP_VENV,
            reason=(
                "Automatic updates are not enabled for macOS in this release "
                "(real-hardware testing required)."
            ),
        )

    if not (facts.site_packages_writable and facts.scripts_writable):
        return info(
            InstallationKind.PIP_MANAGED_VENV,
            reason=(
                "Installation directory is not writable; "
                "automatic update requires write permission."
            ),
        )

    if facts.platform not in tested:
        return info(
            InstallationKind.PIP_MANAGED_VENV,
            reason=(
                "Automatic update is not enabled for this platform until "
                "integration testing is verified."
            ),
        )

    return info(
        InstallationKind.PIP_MANAGED_VENV,
        auto_update_supported=True,
        reason="pip-managed virtual environment",
    )


def detect_installation(
    *,
    tested_platforms: Iterable[OperatingSystem] | None = None,
) -> InstallationInfo:
    """Probe the current runtime and classify its installation."""
    facts = collect_installation_facts()
    return classify_installation(facts, tested_platforms=tested_platforms)


def collect_installation_facts() -> InstallationFacts:
    """Collect installation facts from the current Python process."""
    platform = detect_operating_system()
    prefix = Path(sys.prefix)
    base_prefix = Path(sys.base_prefix)
    executable = Path(sys.executable)
    frozen = bool(getattr(sys, "frozen", False))

    distribution = _find_distribution()
    installed_version = _installed_version(distribution)
    installer = None
    editable = False
    local_source = False
    metadata_valid = True
    distribution_path: Path | None = None

    if distribution is not None:
        installer = _distribution_text(distribution, "INSTALLER")
        if installer is not None:
            installer = installer.strip() or None
        distribution_path = Path(str(distribution.locate_file("")))
        editable, local_source, metadata_valid = _parse_direct_url(distribution)

    site_packages = _sysconfig_path("purelib")
    scripts_path = _sysconfig_path("scripts")
    stdlib_path = _sysconfig_path("stdlib")

    return InstallationFacts(
        platform=platform,
        installed_version=installed_version,
        frozen=frozen,
        executable=executable,
        prefix=prefix,
        base_prefix=base_prefix,
        pyvenv_cfg_present=(prefix / "pyvenv.cfg").is_file(),
        conda=bool(os.environ.get("CONDA_PREFIX")) or (prefix / "conda-meta").is_dir(),
        externally_managed=(
            stdlib_path is not None and (stdlib_path / "EXTERNALLY-MANAGED").is_file()
        ),
        installer=installer,
        editable=editable,
        local_source=local_source,
        metadata_valid=metadata_valid,
        pipx=_is_pipx_environment(prefix),
        distribution_path=distribution_path,
        site_packages=site_packages,
        scripts_path=scripts_path,
        pip_available=importlib.util.find_spec("pip") is not None,
        site_packages_writable=_is_writable_directory(site_packages),
        scripts_writable=_is_writable_directory(scripts_path),
    )


def _find_distribution():
    try:
        return importlib_metadata.distribution("nebula")
    except importlib_metadata.PackageNotFoundError:
        return None


def _installed_version(distribution) -> str:
    if distribution is not None:
        try:
            version = distribution.version
        except Exception:
            version = None
        if isinstance(version, str) and version.strip():
            return version.strip()
    return __version__


def _distribution_text(distribution, name: str) -> str | None:
    try:
        value = distribution.read_text(name)
    except (OSError, UnicodeDecodeError):
        return None
    return value if isinstance(value, str) else None


def _parse_direct_url(distribution) -> tuple[bool, bool, bool]:
    raw = _distribution_text(distribution, "direct_url.json")
    if raw is None:
        return False, False, True
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return False, False, False
    if not isinstance(data, dict):
        return False, False, False
    url = data.get("url")
    if not isinstance(url, str) or not url.strip():
        return False, False, False
    dir_info = data.get("dir_info")
    if dir_info is not None and not isinstance(dir_info, dict):
        return False, False, False
    editable = bool(isinstance(dir_info, dict) and dir_info.get("editable") is True)
    scheme = urlsplit(url).scheme.lower()
    local_source = scheme == "file" and not editable
    return editable, local_source, True


def _sysconfig_path(name: str) -> Path | None:
    try:
        value = sysconfig.get_path(name)
    except (KeyError, TypeError):
        return None
    return Path(value) if value else None


def _is_writable_directory(path: Path | None) -> bool:
    if path is None:
        return False
    try:
        return path.is_dir() and os.access(path, os.W_OK)
    except OSError:
        return False


def _is_pipx_environment(prefix: Path) -> bool:
    if os.environ.get("PIPX_HOME"):
        return True
    parts = [part.lower() for part in prefix.parts]
    return "pipx" in parts and "venvs" in parts


def _normalized_path(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _same_path(first: Path, second: Path) -> bool:
    return _normalized_path(first) == _normalized_path(second)


def _is_within(path: Path, base: Path) -> bool:
    try:
        Path(_normalized_path(path)).relative_to(Path(_normalized_path(base)))
    except ValueError:
        return False
    return True


__all__ = [
    "AUTO_UPDATE_ELIGIBLE_PLATFORMS",
    "AUTO_UPDATE_TESTED_PLATFORMS",
    "InstallationFacts",
    "classify_installation",
    "collect_installation_facts",
    "detect_installation",
]
