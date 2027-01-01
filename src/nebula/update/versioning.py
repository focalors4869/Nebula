"""Version parsing, validation, and comparison for Nebula updates."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from nebula.update.errors import (
    DowngradeBlockedError,
    InvalidVersionError,
    PrereleaseNotAllowedError,
)

_VERSION_CORE = r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
_VERSION_PATTERN = re.compile(rf"^{_VERSION_CORE}$")
_RELEASE_TAG_PATTERN = re.compile(rf"^v{_VERSION_CORE}$")
_PRERELEASE_PATTERN = re.compile(
    rf"^{_VERSION_CORE}-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*(?:\+[0-9A-Za-z.-]+)?$"
)


@dataclass(frozen=True, order=True)
class SemanticVersion:
    """Stable semantic version without pre-release or build metadata."""

    major: int
    minor: int
    patch: int

    def __post_init__(self) -> None:
        for field_name, value in (
            ("major", self.major),
            ("minor", self.minor),
            ("patch", self.patch),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise InvalidVersionError(f"Version {field_name} must be a non-negative integer.")

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


class VersionRelation(StrEnum):
    """Relationship between an installed version and a candidate version."""

    UP_TO_DATE = "up_to_date"
    UPDATE_AVAILABLE = "update_available"
    DOWNGRADE_BLOCKED = "downgrade_blocked"


VersionInput = str | SemanticVersion


def parse_version(value: str) -> SemanticVersion:
    """Parse a strict stable version in ``MAJOR.MINOR.PATCH`` form."""
    if not isinstance(value, str):
        raise InvalidVersionError("Version must be a string.")
    match = _VERSION_PATTERN.fullmatch(value)
    if match is None:
        if _PRERELEASE_PATTERN.fullmatch(value):
            raise PrereleaseNotAllowedError(f"Pre-release versions are not allowed: {value!r}")
        raise InvalidVersionError(f"Invalid semantic version: {value!r}")
    return SemanticVersion(*(int(part) for part in match.groups()))


def parse_release_tag(tag: str) -> SemanticVersion:
    """Parse a strict stable release tag in ``vMAJOR.MINOR.PATCH`` form."""
    if not isinstance(tag, str):
        raise InvalidVersionError("Release tag must be a string.")
    match = _RELEASE_TAG_PATTERN.fullmatch(tag)
    if match is not None:
        return SemanticVersion(*(int(part) for part in match.groups()))
    if tag.startswith("v") and _PRERELEASE_PATTERN.fullmatch(tag[1:]):
        raise PrereleaseNotAllowedError(f"Pre-release release tags are not allowed: {tag!r}")
    raise InvalidVersionError(f"Invalid release tag: {tag!r}")


def _coerce_version(value: VersionInput, *, name: str) -> SemanticVersion:
    if isinstance(value, SemanticVersion):
        return value
    try:
        return parse_version(value)
    except InvalidVersionError as exc:
        raise InvalidVersionError(f"Invalid {name}: {exc}") from exc


def compare_versions(current: VersionInput, candidate: VersionInput) -> VersionRelation:
    """Compare installed and candidate versions without allowing downgrades."""
    installed = _coerce_version(current, name="current version")
    target = _coerce_version(candidate, name="candidate version")
    if target > installed:
        return VersionRelation.UPDATE_AVAILABLE
    if target < installed:
        return VersionRelation.DOWNGRADE_BLOCKED
    return VersionRelation.UP_TO_DATE


def is_update_available(current: VersionInput, candidate: VersionInput) -> bool:
    """Return whether ``candidate`` is a newer version than ``current``."""
    return compare_versions(current, candidate) is VersionRelation.UPDATE_AVAILABLE


def ensure_not_downgrade(current: VersionInput, candidate: VersionInput) -> None:
    """Raise when ``candidate`` is older than ``current``."""
    installed = _coerce_version(current, name="current version")
    target = _coerce_version(candidate, name="candidate version")
    if target < installed:
        raise DowngradeBlockedError(f"Cannot downgrade Nebula from {installed} to {target}.")


__all__ = [
    "SemanticVersion",
    "VersionInput",
    "VersionRelation",
    "compare_versions",
    "ensure_not_downgrade",
    "is_update_available",
    "parse_release_tag",
    "parse_version",
]
