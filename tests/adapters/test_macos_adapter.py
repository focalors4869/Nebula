import pytest

from nebula.adapters.macos import MacOSAdapter
from nebula.execution.process import ProcessExecutionError, ProcessResult


def test_macos_memory_info_parses_sysctl_and_vm_stat():
    adapter = MacOSAdapter()
    outputs = {
        ("sysctl", "-n", "hw.memsize"): "8589934592",
        ("sysctl", "-n", "hw.pagesize"): "4096",
        ("vm_stat",): (
            "Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
            "Pages free:                          1000.\n"
            "Pages inactive:                       500.\n"
        ),
    }

    adapter._run_output = lambda args, timeout=None: outputs[tuple(args)]

    memory = adapter.get_memory_info()

    assert "Total: 8.00 GiB" in memory
    assert "Available: 5.86 MiB" in memory
    assert "Used: 7.99 GiB" in memory
    assert "Usage:" in memory


def test_macos_uptime_parses_boottime():
    adapter = MacOSAdapter()
    adapter._run_output = lambda args, timeout=None: "{ sec = 1, usec = 0 }"

    uptime = adapter.get_uptime()

    assert uptime.startswith("Uptime:")
    assert "d" in uptime


def test_macos_open_ports_filters_listeners(monkeypatch):
    adapter = MacOSAdapter()
    monkeypatch.setattr(
        adapter,
        "_run_first_available",
        lambda commands, timeout=None: (
            "tcp4 0 0 127.0.0.1.8080 *.* LISTEN\ntcp4 0 0 1.2.3.4.80 5.6.7.8.1234 ESTABLISHED\n"
        ),
    )

    output = adapter.get_open_ports()

    assert "LISTEN" in output
    assert "ESTABLISHED" not in output


def test_macos_firewall_status_prefers_socketfilterfw(monkeypatch):
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append(list(args))
        return ProcessResult(returncode=0, stdout="Firewall is enabled\n")

    monkeypatch.setattr("nebula.adapters.base.run_process", fake_run_process)
    monkeypatch.setattr(
        "nebula.adapters.base.shutil.which",
        lambda name: name if "socketfilterfw" in name else None,
    )
    adapter = MacOSAdapter(timeout=4.0)

    output = adapter.get_firewall_status()

    assert "Firewall is enabled" in output
    assert recorded == [["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"]]


def test_macos_process_info_command_shape(monkeypatch):
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append(list(args))
        return ProcessResult(returncode=0, stdout="process output\n")

    monkeypatch.setattr("nebula.adapters.base.run_process", fake_run_process)
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: name)

    output = MacOSAdapter().get_process_info(99)

    assert output == "process output"
    assert recorded == [
        [
            "ps",
            "-p",
            "99",
            "-o",
            "pid,ppid,user,%cpu,%mem,stat,comm,args",
        ]
    ]


def test_macos_missing_firewall_tool_error(monkeypatch):
    monkeypatch.setattr("nebula.adapters.base.shutil.which", lambda name: None)

    with pytest.raises(ProcessExecutionError, match="No supported command available"):
        MacOSAdapter().get_firewall_status()
