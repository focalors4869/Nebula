"""Operating system adapter selection for Nebula."""

from __future__ import annotations

from nebula.adapters.base import OSAdapter
from nebula.adapters.linux import LinuxAdapter
from nebula.adapters.macos import MacOSAdapter
from nebula.adapters.windows import WindowsAdapter
from nebula.utils.platform import (
    OperatingSystem,
    UnsupportedPlatformError,
    detect_operating_system,
)


def create_adapter(
    operating_system: OperatingSystem | None = None,
    *,
    timeout: float = 30.0,
) -> OSAdapter:
    """Create the OS adapter for the current or specified operating system."""
    os_value = operating_system if operating_system is not None else detect_operating_system()
    adapter_classes = {
        OperatingSystem.WINDOWS: WindowsAdapter,
        OperatingSystem.LINUX: LinuxAdapter,
        OperatingSystem.MACOS: MacOSAdapter,
    }
    adapter_class = adapter_classes.get(os_value)
    if adapter_class is None:
        raise UnsupportedPlatformError(f"Unsupported operating system: {os_value}")
    return adapter_class(timeout=timeout)


__all__ = [
    "LinuxAdapter",
    "MacOSAdapter",
    "OSAdapter",
    "OperatingSystem",
    "UnsupportedPlatformError",
    "WindowsAdapter",
    "create_adapter",
]
