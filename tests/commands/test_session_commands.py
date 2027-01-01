import os
from dataclasses import replace
from io import StringIO

import pytest
from prompt_toolkit.history import InMemoryHistory
from stub_adapter import build_builtin_engine

from nebula.commands.builtin.context import SessionControl
from nebula.commands.builtin.session import (
    SESSION_ACTIVE_ENV,
    SESSION_ALREADY_ACTIVE_MESSAGE,
    is_session_marker_active,
)
from nebula.core.parser import parse_command_line
from nebula.core.resolver import CommandResolver, ResolutionStatus
from nebula.interfaces.interactive import InteractiveShell, run_interactive_shell
from nebula.runtime import build_runtime
from nebula.security.risk import RiskLevel


class FakeReader:
    def __init__(self, items):
        self.items = list(items)
        self.index = 0
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if self.index >= len(self.items):
            raise EOFError
        item = self.items[self.index]
        self.index += 1
        if callable(item) and not isinstance(item, str):
            return item()
        if isinstance(item, BaseException):
            raise item
        return item


def make_shell(context, lines):
    stdout = StringIO()
    stderr = StringIO()
    reader = FakeReader(lines)
    shell = InteractiveShell(
        registry=context.registry,
        session_control=context.session_control,
        stdout=stdout,
        stderr=stderr,
        read_line=reader,
        colors=False,
        history=InMemoryHistory(),
    )
    return shell, stdout, stderr, reader


def test_session_command_metadata_and_registration():
    _, _, _, context, _ = build_builtin_engine()
    resolver = CommandResolver(context.registry)
    result = resolver.resolve(parse_command_line("nebula enable"))

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("nebula", "enable")
    assert result.command is not None
    metadata = result.command.metadata
    assert metadata.risk_level is RiskLevel.SAFE
    assert metadata.supports_negation is True
    assert metadata.inverse_operation
    assert metadata.inverse_risk_level is RiskLevel.SAFE
    assert callable(result.command.inverse_handler)
    assert result.command.handler is not None
    assert metadata.arguments
    assert metadata.examples
    assert metadata.expected_output


def test_session_prefix_negation_and_unknown_resolution():
    _, _, _, context, _ = build_builtin_engine()
    resolver = CommandResolver(context.registry)

    prefix = resolver.resolve(parse_command_line("nebula en"))
    assert prefix.status is ResolutionStatus.RESOLVED
    assert prefix.path == ("nebula", "enable")

    single_prefix = resolver.resolve(parse_command_line("nebula e"))
    assert single_prefix.status is ResolutionStatus.RESOLVED
    assert single_prefix.path == ("nebula", "enable")

    negated = resolver.resolve(parse_command_line("no nebula en"))
    assert negated.status is ResolutionStatus.RESOLVED
    assert negated.negated is True
    assert negated.path == ("nebula", "enable")

    incomplete = resolver.resolve(parse_command_line("nebula"))
    assert incomplete.status is ResolutionStatus.INCOMPLETE
    assert incomplete.candidates == ("nebula enable",)

    unknown = resolver.resolve(parse_command_line("nebula xyz"))
    assert unknown.status is ResolutionStatus.UNKNOWN
    assert unknown.path == ("nebula",)


def test_unknown_under_nebula_does_not_fall_back_to_native(monkeypatch):
    engine, _, stderr, _, _ = build_builtin_engine()

    def fail_run_process(*args, **kwargs):
        raise AssertionError("native pass-through must not run for nebula subcommands")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)

    outcome = engine.execute_line("nebula xyz")

    assert outcome.exit_code == 127
    assert "Unknown command: nebula xyz" in stderr.getvalue()


def test_session_handlers_outside_active_session_return_errors():
    engine, _, stderr, _, _ = build_builtin_engine()

    enable = engine.execute_line("nebula enable")
    disable = engine.execute_line("no nebula enable")
    disable_args = engine.execute_line("no nebula enable extra")

    assert enable.exit_code != 0
    assert "Use 'nebula enable' from the native shell" in stderr.getvalue()
    assert disable.exit_code != 0
    assert "No active Nebula interactive session." in stderr.getvalue()
    assert disable_args.exit_code == 2
    assert "Usage: no nebula enable" in stderr.getvalue()


def test_recursive_enable_rejected_but_no_nebula_enable_exits():
    _, _, _, context, _ = build_builtin_engine()
    shell, stdout, stderr, reader = make_shell(
        context,
        [
            "nebula enable",
            "nebula en",
            "no nebula enable",
        ],
    )

    exit_code = shell.run()

    assert exit_code == 0
    assert context.session_control.active is False
    assert context.session_control.exit_requested is False
    assert stderr.getvalue().count(SESSION_ALREADY_ACTIVE_MESSAGE) == 2
    assert "NEBULA> nebula enable" in stdout.getvalue()
    assert "[Resolved]" not in stdout.getvalue()
    assert len(reader.prompts) == 3


def test_no_nebula_enable_prefix_exits_shell_immediately():
    _, _, _, context, _ = build_builtin_engine()
    shell, stdout, _, _ = make_shell(context, ["no nebula en"])

    exit_code = shell.run()

    assert exit_code == 0
    assert context.session_control.active is False
    assert "NEBULA> no nebula enable" in stdout.getvalue()


@pytest.mark.parametrize(
    "lines",
    [
        ["exit"],
        [],
        [KeyboardInterrupt(), "no nebula enable"],
    ],
)
def test_exit_eof_and_ctrl_c_behavior_preserved(lines):
    _, _, _, context, _ = build_builtin_engine()
    shell, stdout, _, _ = make_shell(context, lines)

    exit_code = shell.run()

    assert exit_code == 0
    assert context.session_control.active is False


def test_session_marker_is_restored_when_absent(monkeypatch):
    monkeypatch.delenv(SESSION_ACTIVE_ENV, raising=False)
    _, _, _, context, _ = build_builtin_engine()
    seen = []
    shell, _, _, _ = make_shell(
        context,
        [lambda: seen.append(is_session_marker_active()) or "no nebula enable"],
    )

    exit_code = shell.run()

    assert exit_code == 0
    assert seen == [True]
    assert SESSION_ACTIVE_ENV not in os.environ
    assert context.session_control.active is False


def test_session_marker_is_restored_to_previous_value(monkeypatch):
    monkeypatch.setenv(SESSION_ACTIVE_ENV, "previous")
    _, _, _, context, _ = build_builtin_engine()
    seen = []
    shell, _, _, _ = make_shell(
        context,
        [lambda: seen.append(is_session_marker_active()) or "exit"],
    )

    exit_code = shell.run()

    assert exit_code == 0
    assert seen == [True]
    assert os.environ[SESSION_ACTIVE_ENV] == "previous"
    assert is_session_marker_active() is False


def test_marker_deleted_or_changed_does_not_bypass_session_state(monkeypatch):
    monkeypatch.delenv(SESSION_ACTIVE_ENV, raising=False)
    _, _, _, context, _ = build_builtin_engine()

    def remove_marker():
        os.environ.pop(SESSION_ACTIVE_ENV, None)
        return "nebula enable"

    def change_marker():
        os.environ[SESSION_ACTIVE_ENV] = "0"
        return "no nebula enable"

    shell, _, stderr, _ = make_shell(context, [remove_marker, change_marker])

    exit_code = shell.run()

    assert exit_code == 0
    assert SESSION_ALREADY_ACTIVE_MESSAGE in stderr.getvalue()
    assert SESSION_ACTIVE_ENV not in os.environ
    assert context.session_control.active is False


def test_runtime_owns_single_session_control_instance(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    runtime = build_runtime(cwd=tmp_path)
    assert runtime.session_control is runtime.builtin_context.session_control

    stdout = StringIO()
    stderr = StringIO()
    reader = FakeReader(["no nebula enable"])
    shell = InteractiveShell(
        registry=runtime.registry,
        alias_manager=runtime.alias_manager,
        session_control=runtime.session_control,
        stdout=stdout,
        stderr=stderr,
        read_line=reader,
        colors=False,
        history=InMemoryHistory(),
    )

    exit_code = shell.run()

    assert exit_code == 0
    assert shell._session_control is runtime.session_control
    assert runtime.session_control.active is False


def test_interactive_shell_uses_supplied_session_control_instance():
    _, _, _, context, _ = build_builtin_engine()
    shell, _, _, _ = make_shell(context, ["exit"])

    assert shell._session_control is context.session_control


def test_interactive_shell_requires_explicit_session_control():
    with pytest.raises(TypeError, match="session_control"):
        InteractiveShell()


@pytest.mark.parametrize("invalid", [None, object()])
def test_interactive_shell_rejects_invalid_session_control(invalid):
    with pytest.raises(TypeError, match="SessionControl"):
        InteractiveShell(session_control=invalid)


def test_run_interactive_shell_rejects_mismatched_runtime_session_control(
    tmp_path,
    monkeypatch,
    capsys,
):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    runtime = build_runtime(cwd=tmp_path)
    mismatched = replace(runtime, session_control=SessionControl())

    exit_code = run_interactive_shell(runtime=mismatched)
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Invalid session control ownership" in captured.err
