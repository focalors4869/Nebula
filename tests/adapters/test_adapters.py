import sys

import pytest

from nebula.adapters import (
    LinuxAdapter,
    MacOSAdapter,
    WindowsAdapter,
    create_adapter,
)
from nebula.adapters.base import format_bytes, format_duration
from nebula.execution.process import ProcessExecutionError, ProcessResult
from nebula.utils.platform import OperatingSystem


def test_create_adapter_selects_platform_class():
    assert isinstance(create_adapter(OperatingSystem.WINDOWS), WindowsAdapter)
    assert isinstance(create_adapter(OperatingSystem.LINUX), LinuxAdapter)
    assert isinstance(create_adapter(OperatingSystem.MACOS), MacOSAdapter)


def test_create_adapter_matches_current_operating_system():
    from nebula.utils.platform import detect_operating_system

    adapter = create_adapter()

    assert adapter.os is detect_operating_system()


def test_adapters_expose_native_command_maps():
    assert WindowsAdapter().native_commands["ip_configuration"] == ("ipconfig",)
    assert WindowsAdapter().native_commands["traceroute"] == ("tracert",)
    assert LinuxAdapter().native_commands["ip_configuration"] == ("ip", "addr")
    assert MacOSAdapter().native_commands["ip_configuration"] == ("ifconfig",)


def test_ping_and_traceroute_command_variants():
    assert WindowsAdapter().ping_command("127.0.0.1") == ["ping", "-n", "4", "127.0.0.1"]
    assert WindowsAdapter().traceroute_command("example.com") == ["tracert", "example.com"]
    assert LinuxAdapter().ping_command("127.0.0.1") == ["ping", "-c", "4", "127.0.0.1"]
    assert LinuxAdapter().traceroute_command("example.com") == ["traceroute", "example.com"]
    assert MacOSAdapter().ping_command("127.0.0.1") == ["ping", "-c", "4", "127.0.0.1"]


def test_format_helpers():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1024) == "1.00 KiB"
    assert format_bytes(1024 * 1024) == "1.00 MiB"
    assert format_duration(0) == "0s"
    assert format_duration(3661) == "1h 1m 1s"
    assert format_duration(90000) == "1d 1h 0m 0s"


def test_windows_adapter_commands_use_argument_lists(monkeypatch):
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append((list(args), timeout))
        return ProcessResult(returncode=0, stdout="output\n")

    monkeypatch.setattr("nebula.adapters.base.run_process", fake_run_process)
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: name)
    adapter = WindowsAdapter(timeout=7.0)

    assert adapter.get_ip_info() == "output"
    assert adapter.get_firewall_status() == "output"
    assert adapter.get_network_connections() == "output"
    assert recorded == [
        (["ipconfig"], 7.0),
        (["netsh", "advfirewall", "show", "allprofiles", "state"], 7.0),
        (["netstat", "-ano"], 7.0),
    ]


def test_linux_adapter_commands_use_argument_lists(monkeypatch):
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append((list(args), timeout))
        return ProcessResult(returncode=0, stdout="output\n")

    monkeypatch.setattr("nebula.adapters.base.run_process", fake_run_process)
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: name)
    adapter = LinuxAdapter(timeout=5.0)

    assert adapter.get_ip_info() == "output"
    assert adapter.get_network_connections() == "output"
    assert adapter.get_process_info(42) == "output"
    assert recorded[0][0] == ["ip", "addr"]
    assert recorded[1][0] == ["ss", "-tuna"]
    assert recorded[2][0] == [
        "ps",
        "-p",
        "42",
        "-o",
        "pid,ppid,user,%cpu,%mem,stat,comm,args",
    ]


def test_macos_adapter_commands_use_argument_lists(monkeypatch):
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append(list(args))
        return ProcessResult(returncode=0, stdout="output\n")

    monkeypatch.setattr("nebula.adapters.base.run_process", fake_run_process)
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: name)
    adapter = MacOSAdapter()

    assert adapter.get_ip_info() == "output"
    assert adapter.get_network_connections() == "output"

    assert recorded == [["ifconfig"], ["netstat", "-an"]]


def test_adapter_route_wifi_services_logs_commands(monkeypatch):
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append(list(args))
        return ProcessResult(returncode=0, stdout="output\n")

    monkeypatch.setattr("nebula.adapters.base.run_process", fake_run_process)
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: name)

    windows = WindowsAdapter()
    assert windows.get_route_table() == "output"
    assert windows.get_wifi_status() == "output"
    assert windows.get_services() == "output"
    assert windows.get_system_logs() == "output"

    linux = LinuxAdapter()
    assert linux.get_route_table() == "output"
    assert linux.get_wifi_status() == "output"
    assert linux.get_services() == "output"
    assert linux.get_system_logs() == "output"

    macos = MacOSAdapter()
    assert macos.get_route_table() == "output"
    assert macos.get_wifi_status() == "output"
    assert macos.get_services() == "output"
    assert macos.get_system_logs() == "output"

    assert recorded == [
        ["route", "print"],
        ["netsh", "wlan", "show", "interfaces"],
        ["sc", "query", "type=", "service", "state=", "all"],
        ["wevtutil", "qe", "System", "/c:20", "/rd:true", "/f:text"],
        ["ip", "route"],
        ["nmcli", "device", "wifi"],
        ["systemctl", "list-units", "--type=service", "--no-pager"],
        ["journalctl", "-n", "20", "--no-pager"],
        ["netstat", "-rn"],
        ["networksetup", "-listallhardwareports"],
        ["launchctl", "list"],
        ["log", "show", "--last", "1m", "--style", "compact"],
    ]


def test_missing_native_command_raises_clear_error(monkeypatch):
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: None)
    adapter = LinuxAdapter()

    assert adapter.resolve_native_command("ip_configuration") is None
    with pytest.raises(ProcessExecutionError, match="No supported native command"):
        adapter.require_native_command("ip_configuration")
    with pytest.raises(ProcessExecutionError, match="tried: ufw, firewall-cmd, nft"):
        adapter.get_firewall_status()


def test_adapter_system_info_and_disk_info(tmp_path):
    adapter = LinuxAdapter()
    info = adapter.get_system_info()
    disk = adapter.get_disk_info(tmp_path)

    assert "Operating System:" in info
    assert "Hostname:" in info
    assert "Total:" in disk
    assert "Usage:" in disk


def test_adapter_connection_diagnostics_for_localhost():
    adapter = MacOSAdapter()

    output = adapter.get_connection_diagnostics("localhost")

    assert "Host: localhost" in output
    assert "Addresses:" in output


def test_adapter_connection_diagnostics_without_host(monkeypatch):
    adapter = LinuxAdapter()
    monkeypatch.setattr(adapter, "get_ip_info", lambda: "ip-data")
    monkeypatch.setattr(adapter, "get_dns_info", lambda: "dns-data")

    output = adapter.get_connection_diagnostics()

    assert "IP Configuration:\nip-data" in output
    assert "DNS Configuration:\ndns-data" in output


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows-specific adapter checks")
def test_windows_adapter_memory_and_uptime():
    adapter = WindowsAdapter()

    memory = adapter.get_memory_info()
    uptime = adapter.get_uptime()

    assert "Total:" in memory
    assert "Available:" in memory
    assert uptime.startswith("Uptime:")
