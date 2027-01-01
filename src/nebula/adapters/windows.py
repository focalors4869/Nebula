"""Windows OS adapter for Nebula."""

from __future__ import annotations

import ctypes

from nebula.adapters.base import OSAdapter, format_bytes, format_duration
from nebula.execution.process import ProcessExecutionError
from nebula.utils.platform import OperatingSystem


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class WindowsAdapter(OSAdapter):
    """Adapter for Windows-specific behavior."""

    os = OperatingSystem.WINDOWS

    @property
    def native_commands(self) -> dict[str, tuple[str, ...]]:
        return {
            "ip_configuration": ("ipconfig",),
            "traceroute": ("tracert",),
            "dns_lookup": ("nslookup",),
            "network_connections": ("netstat",),
        }

    def get_ip_info(self) -> str:
        return self._run_first_available([("ipconfig",)])

    def get_dns_info(self) -> str:
        return self._run_first_available([("ipconfig", "/all")])

    def get_interfaces(self) -> str:
        return self._run_first_available([("ipconfig",)])

    def get_arp_table(self) -> str:
        return self._run_first_available([("arp", "-a")])

    def get_network_connections(self) -> str:
        return self._run_first_available([("netstat", "-ano")])

    def get_open_ports(self) -> str:
        output = self._run_first_available([("netstat", "-ano")])
        lines = [line for line in output.splitlines() if "LISTENING" in line.upper()]
        return "\n".join(lines) if lines else "No listening ports found."

    def get_firewall_status(self) -> str:
        return self._run_first_available([("netsh", "advfirewall", "show", "allprofiles", "state")])

    def get_memory_info(self) -> str:
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise ProcessExecutionError("Unable to read Windows memory information")
        used = status.ullTotalPhys - status.ullAvailPhys
        return "\n".join(
            [
                f"Total: {format_bytes(status.ullTotalPhys)}",
                f"Available: {format_bytes(status.ullAvailPhys)}",
                f"Used: {format_bytes(used)}",
                f"Memory Load: {status.dwMemoryLoad}%",
            ]
        )

    def get_uptime(self) -> str:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        milliseconds = kernel32.GetTickCount64()
        return f"Uptime: {format_duration(milliseconds / 1000.0)}"

    def ping_command(self, host: str, count: int = 4) -> list[str]:
        return ["ping", "-n", str(count), host]

    def traceroute_command(self, host: str) -> list[str]:
        return ["tracert", host]

    def get_process_list(self) -> str:
        return self._run_first_available([("tasklist",)])

    def get_process_info(self, pid: int) -> str:
        return self._run_first_available([("tasklist", "/FI", f"PID eq {pid}")])

    def terminate_process(self, pid: int) -> str:
        return self._run_first_available([("taskkill", "/PID", str(pid))])

    def get_route_table(self) -> str:
        return self._run_first_available([("route", "print")])

    def get_wifi_status(self) -> str:
        return self._run_first_available([("netsh", "wlan", "show", "interfaces")])

    def get_services(self) -> str:
        return self._run_first_available([("sc", "query", "type=", "service", "state=", "all")])

    def get_system_logs(self) -> str:
        return self._run_first_available(
            [("wevtutil", "qe", "System", "/c:20", "/rd:true", "/f:text")]
        )
