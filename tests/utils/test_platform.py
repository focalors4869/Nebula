import sys

import pytest

from nebula.utils.platform import (
    OperatingSystem,
    UnsupportedPlatformError,
    detect_operating_system,
)


@pytest.mark.parametrize(
    ("platform_name", "expected"),
    [
        ("win32", OperatingSystem.WINDOWS),
        ("linux", OperatingSystem.LINUX),
        ("darwin", OperatingSystem.MACOS),
    ],
)
def test_detect_operating_system(platform_name, expected):
    assert detect_operating_system(platform_name) is expected


def test_detect_operating_system_is_case_insensitive():
    assert detect_operating_system("WIN32") is OperatingSystem.WINDOWS


def test_detect_operating_system_uses_sys_platform_by_default(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")

    assert detect_operating_system() is OperatingSystem.LINUX


def test_unsupported_platform_raises():
    with pytest.raises(UnsupportedPlatformError, match="freebsd"):
        detect_operating_system("freebsd")
