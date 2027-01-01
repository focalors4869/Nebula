from pathlib import Path

from nebula.update.errors import (
    ChecksumMismatchError,
    DowngradeBlockedError,
    InvalidVersionError,
    MissingChecksumError,
    UpdateApplyError,
    UpdateError,
    UpdateRollbackError,
    VerificationError,
)
from nebula.update.models import (
    InstallationInfo,
    InstallationKind,
    ReleaseAsset,
    ReleaseInfo,
    UpdateCheckResult,
    UpdatePlan,
    UpdateResult,
    UpdateStatus,
)
from nebula.update.versioning import SemanticVersion


def test_release_models_preserve_values():
    asset = ReleaseAsset(
        name="nebula-0.2.0-py3-none-any.whl",
        download_url="https://example.invalid/nebula-0.2.0-py3-none-any.whl",
        sha256="a" * 64,
        size=1234,
    )
    release = ReleaseInfo(
        tag="v0.2.0",
        version=SemanticVersion(0, 2, 0),
        html_url="https://example.invalid/releases/v0.2.0",
        name="Nebula 0.2.0",
        notes="Release notes",
        assets=(asset,),
    )

    assert release.tag == "v0.2.0"
    assert release.version == SemanticVersion(0, 2, 0)
    assert release.assets == (asset,)
    assert asset.sha256 == "a" * 64


def test_installation_and_update_models_preserve_values(tmp_path):
    asset = ReleaseAsset(
        name="nebula-0.2.0-py3-none-any.whl",
        download_url="https://example.invalid/nebula-0.2.0-py3-none-any.whl",
        sha256="b" * 64,
    )
    version = SemanticVersion(0, 2, 0)
    release = ReleaseInfo(
        tag="v0.2.0",
        version=version,
        html_url="https://example.invalid/releases/v0.2.0",
        assets=(asset,),
    )
    installation = InstallationInfo(
        kind=InstallationKind.PIP_MANAGED_VENV,
        version=SemanticVersion(0, 1, 0),
        executable=Path(tmp_path / "bin" / "nebula"),
        install_path=tmp_path,
        auto_update_supported=True,
        reason="pip-managed virtual environment",
    )
    plan = UpdatePlan(
        current_version=SemanticVersion(0, 1, 0),
        target_version=version,
        release=release,
        asset=asset,
        installation=installation,
    )
    check_result = UpdateCheckResult(
        status=UpdateStatus.UPDATE_AVAILABLE,
        current_version=SemanticVersion(0, 1, 0),
        latest_version=version,
        release=release,
        installation=installation,
    )
    result = UpdateResult(
        success=True,
        current_version=SemanticVersion(0, 1, 0),
        installed_version=version,
        message="updated",
    )

    assert plan.target_version == version
    assert check_result.status is UpdateStatus.UPDATE_AVAILABLE
    assert result.success is True
    assert result.exit_code == 0


def test_enum_values_are_lowercase_identifiers():
    for status in UpdateStatus:
        assert status.value == status.value.lower()
    for kind in InstallationKind:
        assert kind.value == kind.value.lower()


def test_update_error_hierarchy():
    assert issubclass(VerificationError, UpdateError)
    assert issubclass(MissingChecksumError, VerificationError)
    assert issubclass(ChecksumMismatchError, VerificationError)
    assert issubclass(InvalidVersionError, UpdateError)
    assert issubclass(DowngradeBlockedError, UpdateError)
    assert issubclass(UpdateRollbackError, UpdateApplyError)
    assert issubclass(UpdateApplyError, UpdateError)
