"""Data models for the Nebula update system."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from nebula.update.versioning import SemanticVersion


class UpdateStatus(StrEnum):
    """Outcome of checking for a stable Nebula update."""

    UP_TO_DATE = "up_to_date"
    UPDATE_AVAILABLE = "update_available"
    INSTALLED_NEWER = "installed_newer"
    UNABLE_TO_CHECK = "unable_to_check"
    NO_STABLE_RELEASE = "no_stable_release"


class InstallationKind(StrEnum):
    """Detected Nebula installation method."""

    PIP_MANAGED_VENV = "pip_managed_venv"
    MACOS_PIP_VENV = "macos_pip_venv"
    WINDOWS_STANDALONE = "windows_standalone"
    LINUX_STANDALONE = "linux_standalone"
    MACOS_STANDALONE = "macos_standalone"
    EDITABLE_SOURCE = "editable_source"
    LOCAL_SOURCE = "local_source"
    SYSTEM_PYTHON = "system_python"
    EXTERNALLY_MANAGED = "externally_managed"
    CONDA = "conda"
    UNKNOWN_INSTALL = "unknown_install"


@dataclass(frozen=True)
class ReleaseAsset:
    """A downloadable release artifact and its checksum metadata."""

    name: str
    download_url: str
    sha256: str | None = None
    size: int | None = None


@dataclass(frozen=True)
class ReleaseInfo:
    """A validated stable GitHub release."""

    tag: str
    version: SemanticVersion
    html_url: str
    name: str = ""
    published_at: str | None = None
    notes: str = ""
    assets: tuple[ReleaseAsset, ...] = ()


@dataclass(frozen=True)
class InstallationInfo:
    """Information about the current Nebula installation."""

    kind: InstallationKind
    version: SemanticVersion
    executable: Path | None = None
    install_path: Path | None = None
    auto_update_supported: bool = False
    reason: str = ""


@dataclass(frozen=True)
class UpdatePlan:
    """A validated plan for applying a specific update."""

    current_version: SemanticVersion
    target_version: SemanticVersion
    release: ReleaseInfo
    asset: ReleaseAsset
    installation: InstallationInfo


@dataclass(frozen=True)
class UpdateCheckResult:
    """Result of checking for the latest stable Nebula update."""

    status: UpdateStatus
    current_version: SemanticVersion
    latest_version: SemanticVersion | None = None
    release: ReleaseInfo | None = None
    installation: InstallationInfo | None = None
    message: str = ""


@dataclass(frozen=True)
class UpdateResult:
    """Result of attempting to apply an update."""

    success: bool
    current_version: SemanticVersion
    installed_version: SemanticVersion | None = None
    message: str = ""
    exit_code: int = 0


__all__ = [
    "InstallationInfo",
    "InstallationKind",
    "ReleaseAsset",
    "ReleaseInfo",
    "UpdateCheckResult",
    "UpdatePlan",
    "UpdateResult",
    "UpdateStatus",
]
