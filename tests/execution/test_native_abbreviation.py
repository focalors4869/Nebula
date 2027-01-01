import sys
from io import StringIO

from nebula.core.native_commands import windows_native_catalog
from nebula.core.registry import CommandRegistry
from nebula.core.resolver import AMBIGUOUS_COMMAND_HINT
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.execution.process import ProcessResult
from nebula.security.validator import UnknownNativePolicy


def make_engine(
    monkeypatch,
    *,
    recorded,
    preview: bool = False,
    color: bool = False,
    resolved_command_prefix: str | None = None,
):
    def fake_run_process(args, timeout=None):
        recorded.append((list(args), timeout))
        return ProcessResult(returncode=0, stdout="native-output\n")

    monkeypatch.setattr("nebula.execution.executor.run_process", fake_run_process)
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        CommandRegistry(),
        settings=ExecutionSettings(
            color=color,
            preview=preview,
            unknown_native_policy=UnknownNativePolicy.ALLOW,
        ),
        stdout=stdout,
        stderr=stderr,
        native_catalog=windows_native_catalog(),
        resolved_command_prefix=resolved_command_prefix,
    )
    return engine, stdout, stderr


def test_engine_executes_native_command_and_contextual_option_abbreviation(monkeypatch):
    recorded = []
    engine, stdout, stderr = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("ip /a")

    assert outcome.exit_code == 0
    assert recorded == [(["ipconfig", "/all"], 30.0)]
    assert "native-output" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_engine_resolves_ping_prefix_without_touching_arguments(monkeypatch):
    recorded = []
    engine, stdout, stderr = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("pi 8.8.8.8")

    assert outcome.exit_code == 0
    assert recorded == [(["ping", "8.8.8.8"], 30.0)]
    assert stderr.getvalue() == ""


def test_engine_preserves_exact_ping_arguments(monkeypatch):
    recorded = []
    engine, _, _ = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("pin -n 4 8.8.8.8")

    assert outcome.exit_code == 0
    assert recorded == [(["ping", "-n", "4", "8.8.8.8"], 30.0)]


def test_engine_rejects_ambiguous_native_command_without_execution(monkeypatch):
    recorded = []
    engine, stdout, stderr = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("n")

    assert outcome.exit_code == 2
    assert recorded == []
    assert stdout.getvalue() == ""
    assert "Ambiguous command:" in stderr.getvalue()
    assert "  netstat" in stderr.getvalue()
    assert "  nslookup" in stderr.getvalue()
    assert AMBIGUOUS_COMMAND_HINT in stderr.getvalue()


def test_engine_rejects_ambiguous_native_option_without_execution(monkeypatch):
    recorded = []
    engine, stdout, stderr = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("ip /re")

    assert outcome.exit_code == 2
    assert recorded == []
    assert stdout.getvalue() == ""
    assert "  ipconfig /release" in stderr.getvalue()
    assert "  ipconfig /renew" in stderr.getvalue()
    assert AMBIGUOUS_COMMAND_HINT in stderr.getvalue()


def test_engine_does_not_negate_native_aliases(monkeypatch):
    recorded = []
    engine, _, stderr = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("no pi 8.8.8.8")

    assert outcome.exit_code == 1
    assert recorded == []
    assert "Negation is not supported" in stderr.getvalue()


def test_engine_keeps_unknown_native_pass_through(monkeypatch):
    recorded = []
    engine, _, _ = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line(f'"{sys.executable}" arg')

    assert outcome.exit_code == 0
    assert recorded == [([sys.executable, "arg"], 30.0)]


def test_engine_rejects_misspelled_native_command_as_unknown(monkeypatch):
    recorded = []
    engine, stdout, stderr = make_engine(monkeypatch, recorded=recorded)

    outcome = engine.execute_line("pign 1.1.1.1")

    assert outcome.exit_code == 127
    assert recorded == []
    assert stdout.getvalue() == ""
    assert "Unknown command: pign" in stderr.getvalue()
    assert "Please check the spelling and type the command again." in stderr.getvalue()
    assert "WARNING: Unknown native command" not in stderr.getvalue()


def test_abbreviated_native_command_shows_green_resolved_line(monkeypatch):
    recorded = []
    engine, stdout, stderr = make_engine(
        monkeypatch,
        recorded=recorded,
        preview=True,
        color=True,
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("pi 1.1.1.1")

    assert outcome.exit_code == 0
    assert recorded == [(["ping", "1.1.1.1"], 30.0)]
    assert stdout.getvalue() == ("\x1b[32mNEBULA> ping 1.1.1.1\x1b[0m\nnative-output\n")
    assert stderr.getvalue() == ""


def test_contextual_option_abbreviation_shows_green_resolved_line(monkeypatch):
    recorded = []
    engine, stdout, _ = make_engine(
        monkeypatch,
        recorded=recorded,
        preview=True,
        color=True,
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("ip /a")

    assert outcome.exit_code == 0
    assert recorded == [(["ipconfig", "/all"], 30.0)]
    assert stdout.getvalue() == ("\x1b[32mNEBULA> ipconfig /all\x1b[0m\nnative-output\n")


def test_canonical_native_command_does_not_show_resolved_line(monkeypatch):
    recorded = []
    engine, stdout, _ = make_engine(
        monkeypatch,
        recorded=recorded,
        preview=True,
        color=True,
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("ping 1.1.1.1")

    assert outcome.exit_code == 0
    assert recorded == [(["ping", "1.1.1.1"], 30.0)]
    assert stdout.getvalue() == "native-output\n"
    assert "Executing..." not in stdout.getvalue()


def test_case_variant_canonical_native_command_does_not_show_resolved_line(monkeypatch):
    recorded = []
    engine, stdout, _ = make_engine(
        monkeypatch,
        recorded=recorded,
        preview=True,
        color=True,
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("PING 1.1.1.1")

    assert outcome.exit_code == 0
    assert recorded == [(["ping", "1.1.1.1"], 30.0)]
    assert stdout.getvalue() == "native-output\n"
