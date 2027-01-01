from pathlib import Path

import pytest

from nebula.update.download import DownloadResult
from nebula.update.errors import (
    NetworkError,
    ReleaseAPIError,
    ReleaseMetadataError,
    UpdateApplyError,
    UpdateRollbackError,
)
from nebula.update.models import (
    InstallationInfo,
    InstallationKind,
    ReleaseAsset,
    ReleaseInfo,
    UpdateResult,
    UpdateStatus,
)
from nebula.update.service import UpdateService
from nebula.update.state import JournalStage, find_pending_journals
from nebula.update.versioning import SemanticVersion


class FakeReleaseClient:
    def __init__(self, *, release=None, error=None, resolve_error=None, resolved_release=None):
        self.release = release
        self.error = error
        self.resolve_error = resolve_error
        self.resolved_release = resolved_release
        self.calls = 0
        self.resolve_calls = 0

    def fetch_latest_release(self):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.release

    def resolve_release_checksums(self, release):
        self.resolve_calls += 1
        if self.resolve_error is not None:
            raise self.resolve_error
        return self.resolved_release if self.resolved_release is not None else release


class FakeDownloader:
    def __init__(self, *, error=None):
        self.error = error
        self.calls = []

    def download_asset(self, asset, destination_dir):
        self.calls.append((asset, Path(destination_dir)))
        if self.error is not None:
            raise self.error
        staging = Path(destination_dir) / ".nebula-update-test"
        staging.mkdir(parents=True, exist_ok=True)
        artifact_path = staging / asset.name
        artifact_path.write_bytes(b"wheel")
        return DownloadResult(
            artifact_path=artifact_path,
            staging_directory=staging,
            sha256=asset.sha256 or "",
            size=5,
        )


class FakeUpdater:
    def __init__(self, *, error=None):
        self.error = error
        self.calls = []

    def apply(self, wheel_path, *, target_version, backup_dir, journal):
        backup_path = Path(backup_dir)
        self.calls.append(
            {
                "wheel_path": Path(wheel_path),
                "target_version": target_version,
                "backup_dir": backup_path,
                "journal": journal,
            }
        )
        backup_path.mkdir(parents=True, exist_ok=True)
        (backup_path / "dummy").write_text("backup", encoding="utf-8")
        if journal is not None:
            journal.advance(JournalStage.BACKUP_CREATED, backup_path=backup_path)
            journal.advance(JournalStage.PIP_STARTED)
        if self.error is not None:
            raise self.error
        if journal is not None:
            journal.advance(JournalStage.PIP_COMPLETED)
            journal.advance(JournalStage.VERIFIED)
            journal.mark_committed()
        return UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=target_version,
            message="Update completed successfully.",
        )


def make_installation(
    version="0.1.0",
    *,
    auto=False,
    kind=InstallationKind.PIP_MANAGED_VENV,
    install_path=None,
):
    return InstallationInfo(
        kind=kind,
        version=SemanticVersion(*map(int, version.split("."))),
        install_path=Path(install_path) if install_path is not None else None,
        auto_update_supported=auto,
    )


def make_release(version="0.2.0", *, wheel_sha256="a" * 64, include_wheel=True):
    assets = [
        ReleaseAsset(
            name="SHA256SUMS",
            download_url=(
                f"https://github.com/focalors4869/Nebula/releases/download/v{version}/SHA256SUMS"
            ),
        )
    ]
    if include_wheel:
        assets.insert(
            0,
            ReleaseAsset(
                name=f"nebula-{version}-py3-none-any.whl",
                download_url=(
                    "https://github.com/focalors4869/Nebula/releases/download/"
                    f"v{version}/nebula-{version}-py3-none-any.whl"
                ),
                sha256=wheel_sha256,
            ),
        )
    return ReleaseInfo(
        tag=f"v{version}",
        version=SemanticVersion(*map(int, version.split("."))),
        html_url=f"https://github.com/focalors4869/Nebula/releases/tag/v{version}",
        assets=tuple(assets),
    )


def make_service(release_client, installation, **kwargs):
    return UpdateService(
        release_client=release_client,
        installation_provider=lambda: installation,
        **kwargs,
    )


def test_check_reports_update_available():
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)

    result = make_service(client, make_installation("0.1.0")).check()

    assert result.status is UpdateStatus.UPDATE_AVAILABLE
    assert result.current_version == SemanticVersion(0, 1, 0)
    assert result.latest_version == SemanticVersion(0, 2, 0)
    assert result.release is release
    assert result.message == "A new version is available."
    assert client.calls == 1


def test_check_reports_up_to_date():
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)

    result = make_service(client, make_installation("0.2.0")).check()

    assert result.status is UpdateStatus.UP_TO_DATE
    assert result.latest_version == SemanticVersion(0, 2, 0)
    assert result.message == "Nebula is already up to date."


def test_check_never_proposes_downgrade():
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)

    result = make_service(client, make_installation("0.3.0")).check()

    assert result.status is UpdateStatus.INSTALLED_NEWER
    assert result.latest_version == SemanticVersion(0, 2, 0)
    assert "No downgrade" in result.message


def test_check_reports_no_stable_release():
    client = FakeReleaseClient(release=None)

    result = make_service(client, make_installation()).check()

    assert result.status is UpdateStatus.NO_STABLE_RELEASE
    assert result.latest_version is None
    assert "No stable release" in result.message


@pytest.mark.parametrize(
    "error",
    [
        NetworkError("offline"),
        ReleaseAPIError("GitHub API HTTP 500"),
        ReleaseMetadataError("invalid metadata"),
    ],
)
def test_check_reports_client_errors_without_claiming_up_to_date(error):
    client = FakeReleaseClient(error=error)

    result = make_service(client, make_installation()).check()

    assert result.status is UpdateStatus.UNABLE_TO_CHECK
    assert result.latest_version is None
    assert result.message == str(error)


def test_apply_rejects_non_update_result():
    service = make_service(FakeReleaseClient(release=None), make_installation())
    check_result = service.check()

    with pytest.raises(UpdateApplyError, match="No available update"):
        service.apply(check_result)


def test_apply_success_orchestrates_download_pip_update_and_cleanup(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)
    downloader = FakeDownloader()
    updater = FakeUpdater()
    service = make_service(
        client,
        make_installation("0.1.0", auto=True, install_path=install_path),
        downloader=downloader,
        updater=updater,
        operation_id_factory=lambda: "op1",
    )
    check_result = service.check()
    state_dir = install_path / ".nebula-update"

    result = service.apply(check_result)

    assert result.success is True
    assert result.installed_version == SemanticVersion(0, 2, 0)
    assert client.resolve_calls == 1
    assert len(downloader.calls) == 1
    asset, destination = downloader.calls[0]
    assert asset.name == "nebula-0.2.0-py3-none-any.whl"
    assert asset.sha256 == "a" * 64
    assert destination == state_dir
    assert len(updater.calls) == 1
    call = updater.calls[0]
    assert call["target_version"] == SemanticVersion(0, 2, 0)
    assert call["wheel_path"].name == "nebula-0.2.0-py3-none-any.whl"
    assert call["backup_dir"] == state_dir / "backup-op1"
    assert call["journal"].stage is JournalStage.COMMITTED
    assert not call["journal"].path.exists()
    assert not (state_dir / "backup-op1").exists()
    assert not (state_dir / ".nebula-update-test").exists()
    assert not (state_dir / "update.lock").exists()
    assert not state_dir.exists()


def test_apply_cleans_up_after_rollback_success(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)
    downloader = FakeDownloader()
    updater = FakeUpdater(
        error=UpdateApplyError("pip update failed. Previous version 0.1.0 was restored.")
    )
    service = make_service(
        client,
        make_installation("0.1.0", auto=True, install_path=install_path),
        downloader=downloader,
        updater=updater,
        operation_id_factory=lambda: "op1",
    )
    check_result = service.check()
    state_dir = install_path / ".nebula-update"

    with pytest.raises(UpdateApplyError, match="Previous version 0.1.0 was restored"):
        service.apply(check_result)

    assert not (state_dir / "backup-op1").exists()
    assert not (state_dir / "journal-op1.json").exists()
    assert not (state_dir / ".nebula-update-test").exists()
    assert not (state_dir / "update.lock").exists()
    assert not state_dir.exists()


def test_apply_preserves_recovery_state_after_rollback_failure(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)
    downloader = FakeDownloader()
    updater = FakeUpdater(error=UpdateRollbackError("rollback failed"))
    service = make_service(
        client,
        make_installation("0.1.0", auto=True, install_path=install_path),
        downloader=downloader,
        updater=updater,
        operation_id_factory=lambda: "op1",
    )
    check_result = service.check()
    state_dir = install_path / ".nebula-update"

    with pytest.raises(UpdateRollbackError, match="rollback failed"):
        service.apply(check_result)

    assert (state_dir / "backup-op1").is_dir()
    journal_path = state_dir / "journal-op1.json"
    assert journal_path.is_file()
    pending = find_pending_journals(state_dir)
    assert len(pending) == 1
    assert pending[0].stage is JournalStage.PIP_STARTED
    assert not (state_dir / "update.lock").exists()


def test_apply_rejects_unsupported_installation(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    release = make_release("0.2.0")
    client = FakeReleaseClient(release=release)
    downloader = FakeDownloader()
    updater = FakeUpdater()
    service = make_service(
        client,
        make_installation("0.1.0", auto=False, install_path=install_path),
        downloader=downloader,
        updater=updater,
    )
    check_result = service.check()

    with pytest.raises(UpdateApplyError, match="not supported"):
        service.apply(check_result)

    assert client.resolve_calls == 0
    assert downloader.calls == []
    assert updater.calls == []


def test_apply_rejects_wrong_installation_kind(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    service = make_service(
        FakeReleaseClient(release=make_release("0.2.0")),
        make_installation(
            "0.1.0",
            auto=True,
            kind=InstallationKind.MACOS_PIP_VENV,
            install_path=install_path,
        ),
    )
    check_result = service.check()

    with pytest.raises(UpdateApplyError, match="not supported"):
        service.apply(check_result)


def test_apply_rejects_missing_wheel_or_checksum(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    for release in (
        make_release("0.2.0", include_wheel=False),
        make_release("0.2.0", wheel_sha256=None),
    ):
        client = FakeReleaseClient(release=release)
        downloader = FakeDownloader()
        updater = FakeUpdater()
        service = make_service(
            client,
            make_installation("0.1.0", auto=True, install_path=install_path),
            downloader=downloader,
            updater=updater,
        )
        check_result = service.check()

        with pytest.raises(
            UpdateApplyError,
            match="missing a verified SHA-256 checksum",
        ):
            service.apply(check_result)

        assert downloader.calls == []
        assert updater.calls == []


def test_apply_rejects_checksum_resolution_error(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    client = FakeReleaseClient(
        release=make_release("0.2.0"),
        resolve_error=ReleaseMetadataError("bad checksum manifest"),
    )
    downloader = FakeDownloader()
    updater = FakeUpdater()
    service = make_service(
        client,
        make_installation("0.1.0", auto=True, install_path=install_path),
        downloader=downloader,
        updater=updater,
    )
    check_result = service.check()

    with pytest.raises(UpdateApplyError, match="Unable to resolve release checksums"):
        service.apply(check_result)

    assert downloader.calls == []
    assert updater.calls == []


def test_apply_cleans_up_when_download_fails(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    client = FakeReleaseClient(release=make_release("0.2.0"))
    downloader = FakeDownloader(error=UpdateApplyError("download failed"))
    updater = FakeUpdater()
    service = make_service(
        client,
        make_installation("0.1.0", auto=True, install_path=install_path),
        downloader=downloader,
        updater=updater,
        operation_id_factory=lambda: "op1",
    )
    check_result = service.check()
    state_dir = install_path / ".nebula-update"

    with pytest.raises(UpdateApplyError, match="download failed"):
        service.apply(check_result)

    assert updater.calls == []
    assert not (state_dir / "journal-op1.json").exists()
    assert not state_dir.exists()


def test_apply_converts_download_interruption_to_apply_failure_and_cleans(tmp_path):
    install_path = tmp_path / "venv"
    install_path.mkdir()
    client = FakeReleaseClient(release=make_release("0.2.0"))
    downloader = FakeDownloader(error=KeyboardInterrupt())
    updater = FakeUpdater()
    service = make_service(
        client,
        make_installation("0.1.0", auto=True, install_path=install_path),
        downloader=downloader,
        updater=updater,
        operation_id_factory=lambda: "op1",
    )
    check_result = service.check()
    state_dir = install_path / ".nebula-update"

    with pytest.raises(UpdateApplyError, match="Update interrupted"):
        service.apply(check_result)

    assert updater.calls == []
    assert not (state_dir / "journal-op1.json").exists()
    assert not state_dir.exists()
