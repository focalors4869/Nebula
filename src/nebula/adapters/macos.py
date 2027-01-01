"""macOS OS adapter for Nebula."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from nebula.adapters.base import OSAdapter, format_bytes, format_duration
from nebula.execution.process import ProcessExecutionError
from nebula.utils.platform import OperatingSystem


class MacOSAdapter(OSAdapter):
    """Adapter for macOS-specific behavior."""

    os = OperatingSystem.MACOS

    @property
    def native_commands(self) -> dict[str, tuple[str, ...]]:
        return {
            "ip_configuration": ("ifconfig",),
            "traceroute": ("traceroute",),
            "dns_lookup": ("nslookup",),
            "network_connections": ("netstat",),
        }

    def get_ip_info(self) -> str:
        return self._run_first_available([("ifconfig",)])

    def get_dns_info(self) -> str:
        resolv_conf = Path("/etc/resolv.conf")
        if resolv_conf.exists():
            try:
                text = resolv_conf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            lines = [
                line.strip()
                for line in text.splitlines()
                if line.strip().startswith(("nameserver", "search", "domain"))
            ]
            if lines:
                return "\n".join(lines)
        return self._run_first_available([("scutil", "--dns")])

    def get_interfaces(self) -> str:
        return self._run_first_available([("ifconfig",)])

    def get_arp_table(self) -> str:
        return self._run_first_available([("arp", "-a")])

    def get_network_connections(self) -> str:
        return self._run_first_available([("netstat", "-an")])

    def get_open_ports(self) -> str:
        output = self._run_first_available([("netstat", "-an")])
        lines = [line for line in output.splitlines() if "LISTEN" in line.upper()]
        return "\n".join(lines) if lines else "No listening ports found."

    def get_firewall_status(self) -> str:
        return self._run_first_available(
            [
                (
                    "/usr/libexec/ApplicationFirewall/socketfilterfw",
                    "--getglobalstate",
                ),
                ("socketfilterfw", "--getglobalstate"),
                ("pfctl", "-s", "info"),
            ]
        )

    def get_memory_info(self) -> str:
        total = int(self._run_output(["sysctl", "-n", "hw.memsize"]).strip())
        try:
            page_size = int(self._run_output(["sysctl", "-n", "hw.pagesize"]).strip())
        except (ValueError, ProcessExecutionError):
            page_size = 4096

        free_pages: int | None = None
        inactive_pages: int | None = None
        try:
            vm_stat = self._run_output(["vm_stat"])
        except ProcessExecutionError:
            vm_stat = ""
        free_match = re.search(r"Pages free:\s+(\d+)", vm_stat)
        inactive_match = re.search(r"Pages inactive:\s+(\d+)", vm_stat)
        if free_match:
            free_pages = int(free_match.group(1))
        if inactive_match:
            inactive_pages = int(inactive_match.group(1))

        lines = [f"Total: {format_bytes(total)}"]
        if free_pages is not None:
            available_pages = free_pages + (inactive_pages or 0)
            available = min(total, available_pages * page_size)
            used = total - available
            percent = (used / total * 100.0) if total else 0.0
            lines.extend(
                [
                    f"Available: {format_bytes(available)}",
                    f"Used: {format_bytes(used)}",
                    f"Usage: {percent:.1f}%",
                ]
            )
        return "\n".join(lines)

    def get_uptime(self) -> str:
        boot_time_output = self._run_output(["sysctl", "-n", "kern.boottime"])
        match = re.search(r"sec\s*=\s*(\d+)", boot_time_output)
        if not match:
            raise ProcessExecutionError("Unable to parse macOS uptime information")
        boot_seconds = int(match.group(1))
        return f"Uptime: {format_duration(time.time() - boot_seconds)}"

    def get_cpu_info(self) -> str:
        try:
            processor = self._run_output(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
        except ProcessExecutionError:
            return super().get_cpu_info()
        if not processor:
            return super().get_cpu_info()
        return "\n".join(
            [
                f"Processor: {processor}",
                f"Logical CPUs: {os.cpu_count() or 0}",
            ]
        )

    def ping_command(self, host: str, count: int = 4) -> list[str]:
        return ["ping", "-c", str(count), host]

    def traceroute_command(self, host: str) -> list[str]:
        return ["traceroute", host]

    def get_process_list(self) -> str:
        return self._run_first_available([("ps", "-axo", "pid,ppid,comm,args")])

    def get_process_info(self, pid: int) -> str:
        return self._run_first_available(
            [
                (
                    "ps",
                    "-p",
                    str(pid),
                    "-o",
                    "pid,ppid,user,%cpu,%mem,stat,comm,args",
                )
            ]
        )

    def terminate_process(self, pid: int) -> str:
        return self._run_first_available([("kill", str(pid))])

    def get_route_table(self) -> str:
        return self._run_first_available([("netstat", "-rn")])

    def get_wifi_status(self) -> str:
        return self._run_first_available(
            [
                ("networksetup", "-listallhardwareports"),
                ("airport", "-I"),
            ]
        )

    def get_services(self) -> str:
        return self._run_first_available([("launchctl", "list")])

    def get_system_logs(self) -> str:
        return self._run_first_available(
            [
                ("log", "show", "--last", "1m", "--style", "compact"),
                ("syslog", "-n", "20"),
            ]
        )
