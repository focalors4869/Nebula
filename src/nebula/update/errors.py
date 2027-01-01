"""Typed errors for the Nebula update system."""

from __future__ import annotations


class UpdateError(Exception):
    """Base class for update-related failures."""


class NetworkError(UpdateError):
    """Raised when the release service cannot be reached."""


class ReleaseAPIError(UpdateError):
    """Raised when the release service returns a failed or invalid response."""


class ReleaseMetadataError(UpdateError):
    """Raised when release metadata fails validation."""


class DownloadError(UpdateError):
    """Raised when an update artifact cannot be downloaded."""


class VerificationError(UpdateError):
    """Raised when downloaded artifact integrity cannot be verified."""


class MissingChecksumError(VerificationError):
    """Raised when a required SHA-256 checksum is not provided."""


class InvalidChecksumError(VerificationError):
    """Raised when a checksum value is malformed or uses an unsupported algorithm."""


class ChecksumMismatchError(VerificationError):
    """Raised when a downloaded artifact's SHA-256 does not match."""


class VersionError(UpdateError):
    """Base class for version parsing, validation, and comparison errors."""


class InvalidVersionError(VersionError):
    """Raised when a version or release tag format is invalid."""


class PrereleaseNotAllowedError(VersionError):
    """Raised when a pre-release version or tag is supplied."""


class DowngradeBlockedError(VersionError):
    """Raised when a target version would downgrade Nebula."""


class InstallationError(UpdateError):
    """Raised when the current installation is not eligible for update."""


class PermissionCheckError(InstallationError):
    """Raised when Nebula lacks permission to update the installation."""


class DiskSpaceError(InstallationError):
    """Raised when there is not enough disk space for an update."""


class UpdateLockError(UpdateError):
    """Raised when another update is already in progress."""


class UpdateValidationError(UpdateError):
    """Raised when an update artifact or plan fails validation."""


class UpdateApplyError(UpdateError):
    """Raised when applying an update fails."""


class UpdateRollbackError(UpdateApplyError):
    """Raised when restoring the previous installation fails."""
