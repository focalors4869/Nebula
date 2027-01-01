"""Update check and pip-managed application orchestration for Nebula."""

from __future__ import annotations

import os
import re
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path

from nebula.update.download import (
    ArtifactDownloader,
    cleanup_staging_directory,
    ensure_directory_writable,
)
from nebula.update.errors import (
    PermissionCheckError,
    UpdateApplyError,
    UpdateError,
    UpdateRollbackError,
    UpdateValidationError,
)
from nebula.update.installation import detect_installation
from nebula.update.models import (
    InstallationInfo,
    InstallationKind,
    UpdateCheckResult,
    UpdateResult,
    UpdateStatus,
)
from nebula.update.pip_updater import PipVenvUpdater
from nebula.update.release_client import ReleaseClient
from nebula.update.state import JournalStage, UpdateJournal, UpdateLock
from nebula.update.versioning import VersionRelation, compare_versions

InstallationProvider = Callable[[], InstallationInfo]
_OPERATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class UpdateService:
    """Check for stable updates and apply updates to pip-managed venvs."""

    def __init__(
        self,
        *,
        release_client: ReleaseClient | None = None,
        installation_provider: InstallationProvider | None = None,
        downloader: ArtifactDownloader | None = None,
        updater: PipVenvUpdater | None = None,
        operation_id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._release_client = release_client if release_client is not None else ReleaseClient()
        self._installation_provider = (
            installation_provider if installation_provider is not None else detect_installation
        )
        self._downloader = downloader
        self._updater = updater
        self._operation_id_factory = (
            operation_id_factory if operation_id_factory is not None else lambda: uuid.uuid4().hex
        )

    def check(self) -> UpdateCheckResult:
        """Check for an available stable update without modifying the installation."""
        installation = self._installation_provider()
        current = installation.version
        try:
            release = self._release_client.fetch_latest_release()
        except UpdateError as exc:
            return UpdateCheckResult(
                status=UpdateStatus.UNABLE_TO_CHECK,
                current_version=current,
                installation=installation,
                message=str(exc),
            )

        if release is None:
            return UpdateCheckResult(
                status=UpdateStatus.NO_STABLE_RELEASE,
                current_version=current,
                installation=installation,
                message="No stable release is currently available.",
            )

        relation = compare_versions(current, release.version)
        if relation is VersionRelation.UP_TO_DATE:
            return UpdateCheckResult(
                status=UpdateStatus.UP_TO_DATE,
                current_version=current,
                latest_version=release.version,
                release=release,
                installation=installation,
                message="Nebula is already up to date.",
            )
        if relation is VersionRelation.DOWNGRADE_BLOCKED:
            return UpdateCheckResult(
                status=UpdateStatus.INSTALLED_NEWER,
                current_version=current,
                latest_version=release.version,
                release=release,
                installation=installation,
                message=(
                    f"Installed version {current} is newer than latest stable release "
                    f"{release.version}. No downgrade will be performed."
                ),
            )
        return UpdateCheckResult(
            status=UpdateStatus.UPDATE_AVAILABLE,
            current_version=current,
            latest_version=release.version,
            release=release,
            installation=installation,
            message="A new version is available.",
        )

    def apply(self, check_result: UpdateCheckResult) -> UpdateResult:
        """Download, verify, and apply an available pip-managed venv update."""
        if (
            check_result.status is not UpdateStatus.UPDATE_AVAILABLE
            or check_result.release is None
            or check_result.latest_version is None
            or check_result.installation is None
        ):
            raise UpdateApplyError("No available update to apply.")
        installation = check_result.installation
        if (
            not installation.auto_update_supported
            or installation.kind is not InstallationKind.PIP_MANAGED_VENV
        ):
            raise UpdateApplyError("Automatic update is not supported for this installation.")
        install_path = installation.install_path
        if install_path is None or not install_path.is_absolute():
            raise UpdateApplyError("Installation path is unavailable for update.")
        if not install_path.is_dir():
            raise UpdateApplyError(f"Installation prefix is not a directory: {install_path}")

        try:
            release = self._release_client.resolve_release_checksums(check_result.release)
        except UpdateError as exc:
            raise UpdateApplyError(f"Unable to resolve release checksums: {exc}") from exc

        wheel_name = f"nebula-{check_result.latest_version}-py3-none-any.whl"
        wheel_asset = next(
            (asset for asset in release.assets if asset.name == wheel_name),
            None,
        )
        if wheel_asset is None or not wheel_asset.sha256:
            raise UpdateApplyError("Release wheel asset is missing a verified SHA-256 checksum.")

        state_dir = install_path / ".nebula-update"
        try:
            state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        except PermissionError as exc:
            raise PermissionCheckError(f"Unable to create update state directory: {exc}") from exc
        except OSError as exc:
            raise UpdateApplyError(f"Unable to create update state directory: {exc}") from exc
        if state_dir.is_symlink() or not state_dir.is_dir():
            raise UpdateApplyError("Update state directory is invalid.")
        ensure_directory_writable(state_dir)
        if os.name != "nt":
            try:
                os.chmod(state_dir, 0o700)
            except OSError:
                pass

        try:
            with UpdateLock(state_dir / "update.lock"):
                operation_id = self._operation_id_factory()
                if not isinstance(operation_id, str) or not _OPERATION_ID_PATTERN.fullmatch(
                    operation_id
                ):
                    raise UpdateValidationError("Update operation id is invalid.")
                journal_path = state_dir / f"journal-{operation_id}.json"
                backup_dir = state_dir / f"backup-{operation_id}"
                journal = UpdateJournal.create(
                    journal_path,
                    current_version=str(check_result.current_version),
                    target_version=str(check_result.latest_version),
                    installation_path=install_path,
                    operation_id=operation_id,
                )
                staging_dir: Path | None = None
                try:
                    downloader = (
                        self._downloader if self._downloader is not None else ArtifactDownloader()
                    )
                    download_result = downloader.download_asset(wheel_asset, state_dir)
                    staging_dir = download_result.staging_directory
                    journal.advance(
                        JournalStage.PREPARED,
                        artifact_path=download_result.artifact_path,
                    )
                    updater = self._updater if self._updater is not None else PipVenvUpdater()
                    result = updater.apply(
                        download_result.artifact_path,
                        target_version=check_result.latest_version,
                        backup_dir=backup_dir,
                        journal=journal,
                    )
                except UpdateRollbackError:
                    raise
                except UpdateError:
                    _cleanup_staging_best_effort(staging_dir, state_dir)
                    _cleanup_backup_best_effort(backup_dir, state_dir)
                    _discard_journal_best_effort(journal)
                    raise
                except KeyboardInterrupt:
                    _cleanup_staging_best_effort(staging_dir, state_dir)
                    _cleanup_backup_best_effort(backup_dir, state_dir)
                    _discard_journal_best_effort(journal)
                    raise UpdateApplyError("Update interrupted.") from None
                except BaseException:
                    _cleanup_staging_best_effort(staging_dir, state_dir)
                    _cleanup_backup_best_effort(backup_dir, state_dir)
                    _discard_journal_best_effort(journal)
                    raise
                else:
                    if not journal.is_committed:
                        journal.mark_committed()
                    _cleanup_staging_best_effort(staging_dir, state_dir)
                    _cleanup_backup_best_effort(backup_dir, state_dir)
                    try:
                        journal.remove()
                    except UpdateError:
                        pass
                    return result
        finally:
            try:
                state_dir.rmdir()
            except OSError:
                pass


def _cleanup_staging_best_effort(staging_dir: Path | None, state_dir: Path) -> None:
    if staging_dir is None:
        return
    try:
        cleanup_staging_directory(staging_dir, base_dir=state_dir)
    except (OSError, UpdateError):
        pass


def _cleanup_backup_best_effort(backup_dir: Path, state_dir: Path) -> None:
    backup_path = Path(backup_dir)
    try:
        if backup_path.is_symlink():
            return
        if not backup_path.is_dir():
            return
        if not backup_path.resolve(strict=False).is_relative_to(state_dir.resolve(strict=False)):
            return
        if not backup_path.name.startswith("backup-"):
            return
        shutil.rmtree(backup_path)
    except (OSError, UpdateError):
        pass


def _discard_journal_best_effort(journal: UpdateJournal) -> None:
    try:
        journal.discard()
    except UpdateError:
        pass


__all__ = ["InstallationProvider", "UpdateService"]
