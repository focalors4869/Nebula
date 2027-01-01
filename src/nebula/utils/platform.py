"""Operating system detection utilities."""

from __future__ import annotations

import sys
from enum import StrEnum


class OperatingSystem(StrEnum):
    """Operating systems supported by Nebula."""

    WINDOWS = "windows"
    LINUX = "linux"
    MACOS = "macos"


class UnsupportedPlatformError(RuntimeError):
    """Raised when the host operating system is not supported."""


def detect_operating_system(platform_name: str | None = None) -> OperatingSystem:
    """Return the normalized operating system for a platform identifier.

    When ``platform_name`` is omitted, ``sys.platform`` is used.
    """
    value = (sys.platform if platform_name is None else platform_name).lower()

    if value.startswith("win"):
        return OperatingSystem.WINDOWS
    if value.startswith("linux"):
        return OperatingSystem.LINUX
    if value == "darwin":
        return OperatingSystem.MACOS

    raise UnsupportedPlatformError(f"Unsupported operating system: {value}")
