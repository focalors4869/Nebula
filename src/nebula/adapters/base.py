"""Base OS adapter interface and shared helpers for Nebula."""

from __future__ import annotations

import getpass
import os
import platform
import shutil
import socket
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path

from nebula.execution.process import ProcessExecutionError, run_process
from nebula.utils.platform import OperatingSystem


def format_bytes(value: int) -> str:
    """Format a byte count into a human-readable string."""
    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0 or unit == "TiB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PiB"


def format_duration(seconds: float) -> str:
    """Format seconds as a compact duration string."""
    total = int(max(0.0, seconds))
    days, remainder = divmod(total, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    if minutes or hours or days:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


class OSAdapter(ABC):
    """Common interface for platform-specific behavior."""

    os: OperatingSystem

    def __init__(self, timeout: float = 30.0) -> None:
        self._timeout = timeout

    @property
    def timeout(self) -> float:
        return self._timeout

    @property
    @abstractmethod
    def native_commands(self) -> dict[str, tuple[str, ...]]:
        """Map unified native operations to platform command sequences."""

    def resolve_native_command(self, operation: str) -> tuple[str, ...] | None:
        """Return an available native command for an operation, if any."""
        command = self.native_commands.get(operation)
        if command is None:
            return None
        if shutil.which(command[0]) is None:
            return None
        return command

    def require_native_command(self, operation: str) -> tuple[str, ...]:
        """Return an available native command or raise a clear error."""
        command = self.resolve_native_command(operation)
        if command is None:
            raise ProcessExecutionError(
                f"No supported native command is available for '{operation}' on {self.os.value}."
            )
        return command

    def _run_output(
        self,
        args: Sequence[str],
        *,
        timeout: float | None = None,
    ) -> str:
        effective_timeout = timeout if timeout is not None else self._timeout
        result = run_process(list(args), timeout=effective_timeout)
        if result.timed_out:
            raise ProcessExecutionError(
                f"Command timed out after {effective_timeout:g} seconds: {' '.join(args)}"
            )
        if result.returncode != 0:
            detail = (
                result.stderr.strip() or result.stdout.strip() or f"exit code {result.returncode}"
            )
            raise ProcessExecutionError(f"Command failed: {' '.join(args)}: {detail}")
        return result.stdout.rstrip("\n") if result.stdout else result.stderr.rstrip("\n")

    def _run_first_available(
        self,
        commands: Sequence[tuple[str, ...]],
        *,
        timeout: float | None = None,
    ) -> str:
        for command in commands:
            if shutil.which(command[0]) is not None:
                return self._run_output(command, timeout=timeout)
        names = ", ".join(command[0] for command in commands)
        raise ProcessExecutionError(f"No supported command available (tried: {names})")

    @abstractmethod
    def get_ip_info(self) -> str: ...

    @abstractmethod
    def get_dns_info(self) -> str: ...

    @abstractmethod
    def get_interfaces(self) -> str: ...

    @abstractmethod
    def get_arp_table(self) -> str: ...

    @abstractmethod
    def get_network_connections(self) -> str: ...

    @abstractmethod
    def get_open_ports(self) -> str: ...

    @abstractmethod
    def get_firewall_status(self) -> str: ...

    @abstractmethod
    def get_memory_info(self) -> str: ...

    @abstractmethod
    def get_uptime(self) -> str: ...

    @abstractmethod
    def ping_command(self, host: str, count: int = 4) -> list[str]: ...

    @abstractmethod
    def traceroute_command(self, host: str) -> list[str]: ...

    @abstractmethod
    def get_process_list(self) -> str: ...

    @abstractmethod
    def get_process_info(self, pid: int) -> str: ...

    @abstractmethod
    def terminate_process(self, pid: int) -> str: ...

    def get_route_table(self) -> str:
        raise ProcessExecutionError(f"Route table is not supported on {self.os.value}.")

    def get_wifi_status(self) -> str:
        raise ProcessExecutionError(f"Wi-Fi status is not supported on {self.os.value}.")

    def get_services(self) -> str:
        raise ProcessExecutionError(f"Service listing is not supported on {self.os.value}.")

    def get_system_logs(self) -> str:
        raise ProcessExecutionError(f"System logs are not supported on {self.os.value}.")

    def get_system_info(self) -> str:
        return "\n".join(
            [
                f"Operating System: {platform.system()} {platform.release()}",
                f"Version: {platform.version()}",
                f"Machine: {platform.machine()}",
                f"Processor: {platform.processor() or 'Unknown'}",
                f"Hostname: {socket.gethostname()}",
                f"Python: {platform.python_version()}",
                f"Working Directory: {Path.cwd()}",
            ]
        )

    def get_cpu_info(self) -> str:
        return "\n".join(
            [
                f"Processor: {platform.processor() or 'Unknown'}",
                f"Logical CPUs: {os.cpu_count() or 0}",
            ]
        )

    def get_disk_info(self, path: str | Path = ".") -> str:
        target = Path(path).expanduser()
        if not target.exists():
            raise ProcessExecutionError(f"Path does not exist: {target}")
        usage_target = target if target.is_dir() else target.parent
        usage = shutil.disk_usage(usage_target)
        percent = (usage.used / usage.total * 100.0) if usage.total else 0.0
        return "\n".join(
            [
                f"Path: {target}",
                f"Total: {format_bytes(usage.total)}",
                f"Used: {format_bytes(usage.used)}",
                f"Free: {format_bytes(usage.free)}",
                f"Usage: {percent:.1f}%",
            ]
        )

    def get_connection_diagnostics(self, host: str | None = None) -> str:
        if host is None:
            return (
                "IP Configuration:\n"
                + self.get_ip_info()
                + "\n\nDNS Configuration:\n"
                + self.get_dns_info()
            )
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as exc:
            raise ProcessExecutionError(f"Unable to resolve host {host}: {exc}") from exc
        addresses = sorted({info[4][0] for info in infos})
        return f"Host: {host}\nAddresses:\n" + "\n".join(f"  {address}" for address in addresses)

    def get_security_info(self) -> str:
        return "\n".join(
            [
                f"Operating System: {platform.platform()}",
                f"Hostname: {socket.gethostname()}",
                f"User: {getpass.getuser()}",
                f"Working Directory: {Path.cwd()}",
                f"Python: {platform.python_version()}",
            ]
        )
