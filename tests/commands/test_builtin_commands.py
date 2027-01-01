import os
import sys
from pathlib import Path
from types import SimpleNamespace

from stub_adapter import build_builtin_engine

from nebula.commands.aliases.manager import AliasManager
from nebula.execution.process import ProcessResult
from nebula.plugins.manager import PluginLoadResult, PluginStatus
from nebula.security.validator import DANGEROUS_WARNING


def fake_run_process_factory(recorded, stdout="command output\n", returncode=0, stderr=""):
    def fake_run_process(args, timeout=None):
        recorded.append((list(args), timeout))
        return ProcessResult(
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        )

    return fake_run_process


def test_network_status_commands_use_adapter():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    results = [
        engine.execute_line(command)
        for command in (
            "network ip",
            "network dns",
            "network interfaces",
            "network arp",
            "network connections",
        )
    ]

    assert all(result.exit_code == 0 for result in results)
    output = stdout.getvalue()
    assert "ip-info" in output
    assert "dns-info" in output
    assert "interfaces" in output
    assert "arp-table" in output
    assert "connections" in output
    assert stderr.getvalue() == ""


def test_network_dns_resolves_localhost():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("network dns localhost")

    assert result.exit_code == 0
    assert "Host: localhost" in stdout.getvalue()
    assert "Addresses:" in stdout.getvalue()


def test_network_dns_rejects_invalid_target():
    engine, _, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("network dns -bad")

    assert result.exit_code != 0
    assert "must not start with '-'" in stderr.getvalue()


def test_network_ping_uses_argument_list_and_platform_command(monkeypatch):
    recorded = []
    monkeypatch.setattr(
        "nebula.commands.builtin.network.run_process",
        fake_run_process_factory(recorded, stdout="ping reply\n"),
    )
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("network ping 127.0.0.1")

    assert result.exit_code == 0
    assert recorded == [(["ping", "-c", "4", "127.0.0.1"], 5.0)]
    assert "ping reply" in stdout.getvalue()


def test_network_ping_requires_host():
    engine, _, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("network ping")

    assert result.exit_code != 0
    assert "Missing required argument(s): host" in stderr.getvalue()


def test_network_traceroute_uses_platform_command(monkeypatch):
    recorded = []
    monkeypatch.setattr(
        "nebula.commands.builtin.network.run_process",
        fake_run_process_factory(recorded, stdout="route info\n"),
    )
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("network traceroute example.com")

    assert result.exit_code == 0
    assert recorded == [(["traceroute", "example.com"], 5.0)]
    assert "route info" in stdout.getvalue()


def test_system_commands_use_adapter(tmp_path):
    engine, stdout, stderr, _, _ = build_builtin_engine()

    results = [
        engine.execute_line("system info"),
        engine.execute_line("system cpu"),
        engine.execute_line("system memory"),
        engine.execute_line("system uptime"),
        engine.execute_line(f"system disk {tmp_path}"),
    ]

    assert all(result.exit_code == 0 for result in results)
    output = stdout.getvalue()
    assert "system-info" in output
    assert "cpu-info" in output
    assert "memory-info" in output
    assert "uptime-info" in output
    assert f"disk-info:{tmp_path}" in output
    assert stderr.getvalue() == ""


def test_security_commands_use_adapter():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    results = [
        engine.execute_line("security ports"),
        engine.execute_line("security firewall"),
        engine.execute_line("security diagnose"),
        engine.execute_line("security diagnose localhost"),
        engine.execute_line("security info"),
    ]

    assert all(result.exit_code == 0 for result in results)
    output = stdout.getvalue()
    assert "ports" in output
    assert "firewall-status" in output
    assert "diagnostics-local" in output
    assert "diagnostics:localhost" in output
    assert "security-info" in output
    assert stderr.getvalue() == ""


def test_security_diagnose_rejects_invalid_target():
    engine, _, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("security diagnose bad host")

    assert result.exit_code != 0


def test_process_list_info_and_search():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    list_result = engine.execute_line("process list")
    info_result = engine.execute_line("process info 42")
    search_result = engine.execute_line("process search alpha")
    no_match_result = engine.execute_line("process search zzz")

    assert list_result.exit_code == 0
    assert info_result.exit_code == 0
    assert search_result.exit_code == 0
    assert no_match_result.exit_code == 0
    output = stdout.getvalue()
    assert "process-info:42" in output
    assert "alpha" in output
    assert "No processes matching: zzz" in output
    assert stderr.getvalue() == ""


def test_process_invalid_pid_is_rejected():
    engine, _, stderr, _, _ = build_builtin_engine(confirm=lambda warning: True)

    info = engine.execute_line("process info notapid")
    terminate = engine.execute_line("process terminate -1")

    assert info.exit_code != 0
    assert "Invalid process ID" in stderr.getvalue()
    assert terminate.exit_code != 0


def test_process_terminate_refuses_to_kill_nebula():
    engine, _, stderr, _, stub = build_builtin_engine(confirm=lambda warning: True)

    result = engine.execute_line(f"process terminate {__import__('os').getpid()}")

    assert result.exit_code != 0
    assert "Refusing to terminate Nebula itself" in stderr.getvalue()
    assert stub.terminated == []


def test_process_terminate_requires_confirmation():
    warnings = []
    engine, _, _, _, stub = build_builtin_engine(
        confirm=lambda warning: warnings.append(warning) or False
    )

    result = engine.execute_line("process terminate 1234")

    assert result.declined is True
    assert stub.terminated == []
    assert warnings == [DANGEROUS_WARNING]


def test_process_terminate_confirmed():
    engine, stdout, _, _, stub = build_builtin_engine(confirm=lambda warning: True)

    result = engine.execute_line("process terminate 1234")

    assert result.exit_code == 0
    assert stub.terminated == [1234]
    assert "terminated:1234" in stdout.getvalue()


def test_developer_command_runs_tool_with_arguments(monkeypatch):
    recorded = []
    monkeypatch.setattr(
        "nebula.commands.builtin.developer.run_process",
        fake_run_process_factory(recorded, stdout="Python 3.x\n"),
    )
    engine, stdout, stderr, _, _ = build_builtin_engine(confirm=lambda warning: True)

    result = engine.execute_line("dev python --version")

    assert result.exit_code == 0
    assert recorded == [([sys.executable, "--version"], 5.0)]
    assert "Python 3.x" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_developer_command_requires_confirmation():
    engine, _, _, _, _ = build_builtin_engine(confirm=lambda warning: False)

    result = engine.execute_line("dev git status")

    assert result.declined is True


def test_developer_prefix_alias_works(monkeypatch):
    recorded = []
    monkeypatch.setattr(
        "nebula.commands.builtin.developer.run_process",
        fake_run_process_factory(recorded, stdout="v1\n"),
    )
    engine, stdout, _, _, _ = build_builtin_engine(confirm=lambda warning: True)

    result = engine.execute_line("developer node --version")

    assert result.exit_code == 0
    assert recorded == [(["node", "--version"], 5.0)]
    assert "v1" in stdout.getvalue()


def test_custom_commands_lists_registered_paths():
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("custom commands")

    assert result.exit_code == 0
    output = stdout.getvalue()
    assert "Available commands:" in output
    assert "network ip" in output
    assert "file list" in output


def test_custom_aliases_requires_manager_and_lists_aliases():
    engine, stdout, stderr, context, _ = build_builtin_engine()

    unset = engine.execute_line("custom aliases")
    assert unset.exit_code != 0
    assert "Alias manager is not initialized" in stderr.getvalue()

    alias_manager = AliasManager(registry=context.registry)
    alias_manager.set_alias("ip", "network ip")
    context.alias_manager = alias_manager

    listed = engine.execute_line("custom aliases")
    assert listed.exit_code == 0
    assert "ip = network ip" in stdout.getvalue()


def test_custom_plugins_lists_plugin_results():
    engine, stdout, stderr, context, _ = build_builtin_engine()

    unset = engine.execute_line("custom plugins")
    assert unset.exit_code != 0
    assert "Plugin manager is not initialized" in stderr.getvalue()

    context.plugin_manager = SimpleNamespace(
        results=(
            PluginLoadResult(
                name="demo",
                directory=None,
                status=PluginStatus.PENDING_APPROVAL,
                message="not approved",
            ),
        )
    )

    listed = engine.execute_line("custom plugins")
    assert listed.exit_code == 0
    output = stdout.getvalue()
    assert "demo: pending_approval" in output
    assert "not approved" in output


def test_top_level_cd_changes_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subdir = tmp_path / "subdir"
    subdir.mkdir()
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("cd subdir")

    assert result.exit_code == 0
    assert Path.cwd() == subdir.resolve()
    assert "Changed directory to:" in stdout.getvalue()


def test_export_sets_environment_variable_without_echoing_value(monkeypatch):
    monkeypatch.setenv("NEBULA_TEST_VAR", "initial")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("export NEBULA_TEST_VAR=changed-value")

    assert result.exit_code == 0
    assert os.environ["NEBULA_TEST_VAR"] == "changed-value"
    assert "Environment variable set: NEBULA_TEST_VAR\n" in stdout.getvalue()
    assert "Environment variable set: NEBULA_TEST_VAR=changed-value" not in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_export_masks_sensitive_assignment_in_preview(monkeypatch):
    monkeypatch.setenv("NEBULA_SECRET_PASSWORD", "initial")
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("export NEBULA_SECRET_PASSWORD=topsecret")

    assert result.exit_code == 0
    assert os.environ["NEBULA_SECRET_PASSWORD"] == "topsecret"
    assert "topsecret" not in stdout.getvalue()
    assert "NEBULA_SECRET_PASSWORD=***" in stdout.getvalue()


def test_set_sets_environment_variable(monkeypatch):
    monkeypatch.setenv("NEBULA_SET_VAR", "initial")
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("set NEBULA_SET_VAR=value1")

    assert result.exit_code == 0
    assert os.environ["NEBULA_SET_VAR"] == "value1"
    assert "Environment variable set: NEBULA_SET_VAR" in stdout.getvalue()


def test_environment_commands_validate_arguments():
    engine, _, stderr, _, _ = build_builtin_engine()

    invalid_name = engine.execute_line("export 1BAD=value")
    missing_value = engine.execute_line("export ONLYNAME")
    missing_arg = engine.execute_line("set")

    assert invalid_name.exit_code != 0
    assert "Invalid environment variable name" in stderr.getvalue()
    assert missing_value.exit_code != 0
    assert "expected NAME=VALUE" in stderr.getvalue()
    assert missing_arg.exit_code != 0
    assert "Missing required argument(s): NAME=VALUE" in stderr.getvalue()


def test_network_target_rejects_option_like_prefixes():
    engine, _, stderr, _, _ = build_builtin_engine()

    dash = engine.execute_line("network dns -bad")
    slash = engine.execute_line("network ping /bad")

    assert dash.exit_code != 0
    assert slash.exit_code != 0
    assert "must not start with '-' or '/'" in stderr.getvalue()
