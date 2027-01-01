"""Linux OS adapter for Nebula."""

from __future__ import annotations

import os
from pathlib import Path

from nebula.adapters.base import OSAdapter, format_bytes, format_duration
from nebula.execution.process import ProcessExecutionError
from nebula.utils.platform import OperatingSystem


class LinuxAdapter(OSAdapter):
    """Adapter for Linux-specific behavior."""

    os = OperatingSystem.LINUX

    @property
    def native_commands(self) -> dict[str, tuple[str, ...]]:
        return {
            "ip_configuration": ("ip", "addr"),
            "traceroute": ("traceroute",),
            "dns_lookup": ("nslookup",),
            "network_connections": ("ss",),
        }

    def get_ip_info(self) -> str:
        return self._run_first_available([("ip", "addr"), ("ifconfig",)])

    def get_dns_info(self) -> str:
        resolv_conf = Path("/etc/resolv.conf")
        try:
            text = resolv_conf.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ProcessExecutionError(
                "Unable to read DNS configuration: /etc/resolv.conf not available"
            ) from exc
        lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip().startswith(("nameserver", "search", "domain"))
        ]
        return "\n".join(lines) if lines else "No DNS configuration entries found."

    def get_interfaces(self) -> str:
        return self._run_first_available([("ip", "link", "show"), ("ifconfig",)])

    def get_arp_table(self) -> str:
        return self._run_first_available([("ip", "neigh"), ("arp", "-a")])

    def get_network_connections(self) -> str:
        return self._run_first_available([("ss", "-tuna"), ("netstat", "-tuna")])

    def get_open_ports(self) -> str:
        return self._run_first_available([("ss", "-tuln"), ("netstat", "-tuln")])

    def get_firewall_status(self) -> str:
        return self._run_first_available(
            [
                ("ufw", "status"),
                ("firewall-cmd", "--state"),
                ("nft", "list", "ruleset"),
            ]
        )

    def get_memory_info(self) -> str:
        meminfo = Path("/proc/meminfo")
        try:
            text = meminfo.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ProcessExecutionError(
                "Unable to read memory information: /proc/meminfo not available"
            ) from exc
        values: dict[str, int] = {}
        for line in text.splitlines():
            if ":" not in line:
                continue
            key, remainder = line.split(":", 1)
            parts = remainder.strip().split()
            if not parts:
                continue
            try:
                number = int(parts[0])
            except ValueError:
                continue
            if len(parts) > 1 and parts[1].lower() == "kb":
                number *= 1024
            values[key] = number
        total = values.get("MemTotal")
        available = values.get("MemAvailable", values.get("MemFree"))
        if total is None or available is None:
            raise ProcessExecutionError("Unable to parse Linux memory information")
        used = total - available
        percent = (used / total * 100.0) if total else 0.0
        return "\n".join(
            [
                f"Total: {format_bytes(total)}",
                f"Available: {format_bytes(available)}",
                f"Used: {format_bytes(used)}",
                f"Usage: {percent:.1f}%",
            ]
        )

    def get_uptime(self) -> str:
        uptime_file = Path("/proc/uptime")
        try:
            text = uptime_file.read_text(encoding="utf-8", errors="replace")
            seconds = float(text.split()[0])
        except (OSError, ValueError, IndexError) as exc:
            raise ProcessExecutionError("Unable to read Linux uptime information") from exc
        return f"Uptime: {format_duration(seconds)}"

    def get_cpu_info(self) -> str:
        processor = "Unknown"
        cpuinfo = Path("/proc/cpuinfo")
        try:
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("model name") and ":" in line:
                    processor = line.split(":", 1)[1].strip() or "Unknown"
                    break
        except OSError:
            pass
        if processor == "Unknown":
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
        return self._run_first_available([("ps", "-eo", "pid,ppid,comm,args")])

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
        return self._run_first_available([("ip", "route"), ("route", "-n")])

    def get_wifi_status(self) -> str:
        return self._run_first_available([("nmcli", "device", "wifi"), ("iwconfig",)])

    def get_services(self) -> str:
        return self._run_first_available(
            [
                ("systemctl", "list-units", "--type=service", "--no-pager"),
                ("service", "--status-all"),
            ]
        )

    def get_system_logs(self) -> str:
        return self._run_first_available(
            [
                ("journalctl", "-n", "20", "--no-pager"),
                ("tail", "-n", "20", "/var/log/syslog"),
            ]
        )
