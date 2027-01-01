import sys
from io import StringIO

import pytest

from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.execution.executor import (
    EXIT_CANCELLED,
    EXIT_ERROR,
    EXIT_NOT_FOUND,
    EXIT_SUCCESS,
    EXIT_TIMEOUT,
    EXIT_USAGE_ERROR,
    ExecutionEngine,
    ExecutionSettings,
)
from nebula.execution.process import ProcessCancelledError, ProcessResult
from nebula.security.risk import RiskLevel
from nebula.security.validator import (
    DANGEROUS_WARNING,
    UNKNOWN_NATIVE_WARNING,
    UNKNOWN_REGISTERED_WARNING,
    UnknownNativePolicy,
)


def safe_metadata(**kwargs):
    return CommandMetadata(risk_level=RiskLevel.SAFE, **kwargs)


def make_engine(registry=None, *, settings=None, confirm=None, resolved_command_prefix=None):
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry if registry is not None else CommandRegistry(),
        settings=settings,
        stdout=stdout,
        stderr=stderr,
        confirm=confirm,
        resolved_command_prefix=resolved_command_prefix,
    )
    return engine, stdout, stderr


def test_registered_command_executes_and_prints_preview():
    registry = CommandRegistry()
    calls = []

    def handler(*args):
        calls.append(args)
        return "done\n"

    registry.register("echo", handler, safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("echo hello world")

    assert outcome.exit_code == EXIT_SUCCESS
    assert calls == [("hello", "world")]
    assert stdout.getvalue() == "done\n"
    assert stderr.getvalue() == ""


def test_ambiguous_command_is_not_executed():
    registry = CommandRegistry()
    calls = []
    registry.register("show", lambda *args: calls.append(args), safe_metadata())
    registry.register("shutdown", lambda *args: calls.append(args), safe_metadata())
    registry.register("shell", lambda *args: calls.append(args), safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("sh")

    assert outcome.exit_code == EXIT_USAGE_ERROR
    assert calls == []
    assert stdout.getvalue() == ""
    assert "Ambiguous command:" in stderr.getvalue()
    assert "  show" in stderr.getvalue()


def test_incomplete_command_is_not_executed():
    registry = CommandRegistry()
    registry.register("network ip", lambda *args: None, safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("network")

    assert outcome.exit_code == EXIT_USAGE_ERROR
    assert stdout.getvalue() == ""
    assert "Incomplete command: network" in stderr.getvalue()


def test_unknown_nested_command_does_not_fall_back_to_native(monkeypatch):
    registry = CommandRegistry()
    registry.register("network ip", lambda *args: None, safe_metadata())

    def fail_run_process(*args, **kwargs):
        raise AssertionError("native fallback must not run for nested unknown command")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("network unknown")

    assert outcome.exit_code == EXIT_NOT_FOUND
    assert stdout.getvalue() == ""
    assert "Unknown command: network unknown" in stderr.getvalue()


def test_dangerous_registered_command_declined():
    registry = CommandRegistry()
    calls = []
    registry.register(
        "delete",
        lambda *args: calls.append(args),
        CommandMetadata(risk_level=RiskLevel.DANGEROUS),
    )
    warnings = []
    engine, stdout, stderr = make_engine(
        registry,
        confirm=lambda warning: warnings.append(warning) or False,
    )

    outcome = engine.execute_line("delete file")

    assert outcome.declined is True
    assert outcome.exit_code == EXIT_ERROR
    assert calls == []
    assert warnings == [DANGEROUS_WARNING]
    assert stdout.getvalue() == ""
    assert stderr.getvalue() == ""


def test_dangerous_registered_command_confirmed():
    registry = CommandRegistry()
    calls = []
    registry.register(
        "delete",
        lambda *args: calls.append(args) or "deleted\n",
        CommandMetadata(risk_level=RiskLevel.DANGEROUS),
    )
    engine, stdout, stderr = make_engine(registry, confirm=lambda warning: True)

    outcome = engine.execute_line("delete file")

    assert outcome.exit_code == EXIT_SUCCESS
    assert calls == [("file",)]
    assert stdout.getvalue() == "deleted\n"


def test_unknown_registered_command_requires_confirmation():
    registry = CommandRegistry()
    registry.register("mystery", lambda *args: "ran\n")
    warnings = []
    engine, stdout, stderr = make_engine(
        registry,
        confirm=lambda warning: warnings.append(warning) or False,
    )

    outcome = engine.execute_line("mystery")

    assert outcome.declined is True
    assert warnings == [UNKNOWN_REGISTERED_WARNING]
    assert stdout.getvalue() == ""


def test_safe_command_does_not_ask_for_confirmation():
    registry = CommandRegistry()
    registry.register("show", lambda *args: None, safe_metadata())
    engine, stdout, stderr = make_engine(
        registry,
        confirm=lambda warning: pytest.fail("confirmation must not be requested"),
    )

    outcome = engine.execute_line("show")

    assert outcome.exit_code == EXIT_SUCCESS


def test_missing_required_arguments_are_rejected_before_execution():
    registry = CommandRegistry()
    calls = []
    registry.register(
        "mkdir",
        lambda *args: calls.append(args),
        safe_metadata(required_arguments=("path", "name")),
    )
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("mkdir only-one")

    assert outcome.exit_code == EXIT_ERROR
    assert calls == []
    assert stdout.getvalue() == ""
    assert "Missing required argument(s): name" in stderr.getvalue()


def test_handler_exception_is_reported():
    registry = CommandRegistry()

    def broken_handler(*args):
        raise RuntimeError("boom")

    registry.register("broken", broken_handler, safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("broken")

    assert outcome.exit_code == EXIT_ERROR
    assert "Error: Command failed: boom" in stderr.getvalue()


def test_handler_returning_exit_code():
    registry = CommandRegistry()
    registry.register("exitcode", lambda *args: 5, safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("exitcode")

    assert outcome.exit_code == 5


def test_handler_returning_unsupported_value_is_an_error():
    registry = CommandRegistry()
    registry.register("weird", lambda *args: object(), safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("weird")

    assert outcome.exit_code == EXIT_ERROR
    assert "Unsupported command handler result" in stderr.getvalue()


def test_negated_registered_command_uses_inverse_handler():
    registry = CommandRegistry()
    normal_calls = []
    inverse_calls = []
    registry.register(
        "mkdir",
        lambda *args: normal_calls.append(args) or "created\n",
        safe_metadata(
            supports_negation=True,
            inverse_operation="Remove directory",
        ),
        inverse_handler=lambda *args: inverse_calls.append(args) or "removed\n",
    )
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("no mkdir cli")

    assert outcome.exit_code == EXIT_SUCCESS
    assert normal_calls == []
    assert inverse_calls == [("cli",)]
    assert stdout.getvalue() == "removed\n"


def test_negated_command_without_inverse_handler_is_rejected():
    registry = CommandRegistry()
    calls = []
    registry.register(
        "show",
        lambda *args: calls.append(args),
        safe_metadata(
            supports_negation=True,
            inverse_operation="Hide items",
        ),
    )
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("no show")

    assert outcome.exit_code == EXIT_ERROR
    assert calls == []
    assert "Inverse operation is not available" in stderr.getvalue()


def test_negation_unsupported_for_registered_command():
    registry = CommandRegistry()
    registry.register("ping", lambda *args: None, safe_metadata())
    engine, stdout, stderr = make_engine(registry)

    outcome = engine.execute_line("no ping 8.8.8.8")

    assert outcome.exit_code == EXIT_ERROR
    assert "Negation is not supported for this command." in stderr.getvalue()


def test_negation_does_not_fall_through_to_native(monkeypatch):
    def fail_run_process(*args, **kwargs):
        raise AssertionError("negation must never execute a native command")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    engine, stdout, stderr = make_engine()

    outcome = engine.execute_argv(["no", "mkdir", "cli"])

    assert outcome.exit_code == EXIT_ERROR
    assert "Negation is not supported for this command." in stderr.getvalue()


def test_safe_native_command_executes():
    engine, stdout, stderr = make_engine(
        confirm=lambda warning: pytest.fail("safe native command must not ask")
    )

    outcome = engine.execute_argv([sys.executable, "--version"])

    assert outcome.exit_code == EXIT_SUCCESS
    assert "Python" in stdout.getvalue() + stderr.getvalue()


def test_native_arguments_with_spaces_are_preserved():
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.ALLOW)
    engine, stdout, stderr = make_engine(
        settings=settings,
        confirm=lambda warning: pytest.fail("ALLOW policy must not ask"),
    )

    outcome = engine.execute_argv(
        [sys.executable, "-c", "import sys; print(sys.argv[1])", "hello world"]
    )

    assert outcome.exit_code == EXIT_SUCCESS
    assert "hello world" in stdout.getvalue()


def test_native_invalid_arguments_return_nonzero_exit_code():
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.ALLOW)
    engine, stdout, stderr = make_engine(settings=settings)

    outcome = engine.execute_argv([sys.executable, "--definitely-invalid-option"])

    assert outcome.exit_code != 0
    assert stderr.getvalue() != ""


def test_unknown_command_is_reported():
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.ALLOW)
    engine, stdout, stderr = make_engine(settings=settings)

    outcome = engine.execute_argv(["nebula-definitely-not-real-executable-xyz"])

    assert outcome.exit_code == EXIT_NOT_FOUND
    assert stdout.getvalue() == ""
    assert "Unknown command: nebula-definitely-not-real-executable-xyz" in stderr.getvalue()
    assert "Please check the spelling and type the command again." in stderr.getvalue()
    assert "Executable not found" not in stderr.getvalue()


def test_unknown_command_is_white_and_skips_confirmation(monkeypatch):
    def fail_run_process(*args, **kwargs):
        raise AssertionError("unknown command must not execute")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    engine, stdout, stderr = make_engine(
        settings=ExecutionSettings(color=True),
        confirm=lambda warning: pytest.fail("unknown command must not ask for confirmation"),
    )

    outcome = engine.execute_argv(["pign", "1.1.1.1"])

    assert outcome.exit_code == EXIT_NOT_FOUND
    assert stdout.getvalue() == ""
    assert stderr.getvalue() == (
        "\x1b[37mUnknown command: pign\n"
        "Please check the spelling and type the command again.\n"
        "\x1b[0m"
    )
    assert "WARNING: Unknown native command" not in stderr.getvalue()


def test_native_timeout_is_reported():
    settings = ExecutionSettings(
        timeout=0.3,
        unknown_native_policy=UnknownNativePolicy.ALLOW,
    )
    engine, stdout, stderr = make_engine(settings=settings)

    outcome = engine.execute_argv([sys.executable, "-c", "import time; time.sleep(10)"])

    assert outcome.timed_out is True
    assert outcome.exit_code == EXIT_TIMEOUT
    assert "Command timed out after 0.3 seconds" in stderr.getvalue()


def test_native_cancellation_is_reported(monkeypatch):
    def cancel_run_process(*args, **kwargs):
        raise ProcessCancelledError("cancelled")

    monkeypatch.setattr("nebula.execution.executor.run_process", cancel_run_process)
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.ALLOW)
    engine, stdout, stderr = make_engine(settings=settings)

    outcome = engine.execute_argv([sys.executable, "-c", "pass"])

    assert outcome.cancelled is True
    assert outcome.exit_code == EXIT_CANCELLED
    assert "Execution cancelled." in stderr.getvalue()


def test_dangerous_native_command_declined():
    warnings = []
    engine, stdout, stderr = make_engine(
        confirm=lambda warning: warnings.append(warning) or False,
    )

    outcome = engine.execute_argv(["rm", "-rf", "nebula-nonexistent-target"])

    assert outcome.declined is True
    assert outcome.exit_code == EXIT_ERROR
    assert warnings == [DANGEROUS_WARNING]
    assert stdout.getvalue() == ""
    assert "[Resolved]" not in stdout.getvalue()


def test_dangerous_native_command_confirmed(monkeypatch):
    recorded = []

    def fake_run_process(args, **kwargs):
        recorded.append(args)
        return ProcessResult(returncode=0)

    monkeypatch.setattr("nebula.execution.executor.run_process", fake_run_process)
    engine, stdout, stderr = make_engine(confirm=lambda warning: True)

    outcome = engine.execute_argv(["rm", "-rf", "target"])

    assert outcome.exit_code == EXIT_SUCCESS
    assert recorded == [["rm", "-rf", "target"]]
    assert stdout.getvalue() == ""


def test_unknown_native_confirmation_declined(monkeypatch):
    warnings = []

    def fail_run_process(*args, **kwargs):
        raise AssertionError("declined command must not execute")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    engine, stdout, stderr = make_engine(
        confirm=lambda warning: warnings.append(warning) or False,
    )

    outcome = engine.execute_argv([sys.executable, "-c", "pass"])

    assert outcome.declined is True
    assert warnings == [UNKNOWN_NATIVE_WARNING]


def test_unknown_native_allow_policy_executes_without_confirmation(monkeypatch):
    recorded = []

    def fake_run_process(args, **kwargs):
        recorded.append(args)
        return ProcessResult(returncode=0, stdout="mystery output\n")

    monkeypatch.setattr("nebula.execution.executor.run_process", fake_run_process)
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.ALLOW)
    engine, stdout, stderr = make_engine(
        settings=settings,
        confirm=lambda warning: pytest.fail("ALLOW policy must not ask"),
    )

    outcome = engine.execute_argv([sys.executable, "-c", "print('mystery output')"])

    assert outcome.exit_code == EXIT_SUCCESS
    assert recorded == [[sys.executable, "-c", "print('mystery output')"]]
    assert "mystery output\n" in stdout.getvalue()


def test_unknown_native_deny_policy_rejects(monkeypatch):
    def fail_run_process(*args, **kwargs):
        raise AssertionError("denied command must not execute")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.DENY)
    engine, stdout, stderr = make_engine(
        settings=settings,
        confirm=lambda warning: pytest.fail("DENY policy must not ask"),
    )

    outcome = engine.execute_argv([sys.executable, "-c", "pass"])

    assert outcome.exit_code == EXIT_ERROR
    assert stdout.getvalue() == ""
    assert "denied by the configured security policy" in stderr.getvalue()


def test_shell_syntax_is_rejected_before_execution():
    engine, stdout, stderr = make_engine()

    outcome = engine.execute_line("echo hello | more")

    assert outcome.exit_code == EXIT_USAGE_ERROR
    assert stdout.getvalue() == ""
    assert "Unsupported shell syntax" in stderr.getvalue()


def test_command_injection_characters_are_passed_literally():
    settings = ExecutionSettings(unknown_native_policy=UnknownNativePolicy.ALLOW)
    engine, stdout, stderr = make_engine(settings=settings)

    outcome = engine.execute_argv(
        [
            sys.executable,
            "-c",
            "import sys; print(sys.argv[1])",
            "hello; echo INJECTED",
        ]
    )

    assert outcome.exit_code == EXIT_SUCCESS
    assert "hello; echo INJECTED" in stdout.getvalue()
    assert "hello\nINJECTED" not in stdout.getvalue()


def test_sensitive_arguments_are_masked_in_resolved_line_but_passed_to_handler():
    registry = CommandRegistry()
    calls = []
    registry.register("login", lambda *args: calls.append(args), safe_metadata())
    engine, stdout, stderr = make_engine(
        registry,
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("log --password=secret")

    assert outcome.exit_code == EXIT_SUCCESS
    assert calls == [("--password=secret",)]
    assert stdout.getvalue() == "NEBULA> login --password=***\n"
    assert "secret" not in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_resolved_line_is_not_shown_when_command_is_already_canonical():
    registry = CommandRegistry()
    registry.register("echo", lambda *args: "done\n", safe_metadata())
    engine, stdout, stderr = make_engine(
        registry,
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("echo hi")

    assert outcome.exit_code == EXIT_SUCCESS
    assert stdout.getvalue() == "done\n"
    assert stderr.getvalue() == ""


def test_preview_can_be_disabled_by_settings():
    registry = CommandRegistry()
    registry.register("echo", lambda *args: "done\n", safe_metadata())
    engine, stdout, stderr = make_engine(
        registry,
        settings=ExecutionSettings(preview=False),
        resolved_command_prefix="NEBULA> ",
    )

    outcome = engine.execute_line("ech hi")

    assert outcome.exit_code == EXIT_SUCCESS
    assert "[Resolved]" not in stdout.getvalue()
    assert stdout.getvalue() == "done\n"
    assert stderr.getvalue() == ""
