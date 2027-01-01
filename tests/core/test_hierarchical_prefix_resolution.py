from io import StringIO

from nebula.commands.aliases.manager import AliasManager
from nebula.core.parser import parse_command_line
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.core.resolver import (
    AMBIGUOUS_COMMAND_HINT,
    CommandResolver,
    ResolutionStatus,
)
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.execution.process import ProcessResult
from nebula.security.risk import RiskLevel
from nebula.security.validator import UnknownNativePolicy


def safe(description="", **kwargs):
    return CommandMetadata(description=description, risk_level=RiskLevel.SAFE, **kwargs)


def run_line(
    registry,
    line,
    *,
    alias_manager=None,
    confirm=None,
    settings=None,
):
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry,
        settings=settings or ExecutionSettings(preview=False),
        alias_manager=alias_manager,
        stdout=stdout,
        stderr=stderr,
        confirm=confirm,
    )
    outcome = engine.execute_line(line)
    return outcome, stdout.getvalue(), stderr.getvalue()


def test_exact_match_priority_over_prefix_and_case_insensitivity():
    registry = CommandRegistry()
    calls = []

    def handler(label):
        def inner(*args):
            calls.append((label, args))
            return f"{label}:{args}\n"

        return inner

    registry.register("test", handler("test"), safe())
    registry.register("testing", handler("testing"), safe())
    resolver = CommandResolver(registry)

    exact = resolver.resolve(parse_command_line("test value"))
    prefix = resolver.resolve(parse_command_line("testi value"))
    ambiguous = resolver.resolve(parse_command_line("tes"))
    upper_exact = resolver.resolve(parse_command_line("TEST"))
    ambiguous_lower = resolver.resolve(parse_command_line("TES"))

    assert exact.status is ResolutionStatus.RESOLVED
    assert exact.path == ("test",)
    assert exact.arguments == ("value",)
    assert exact.command is registry.root_commands()[0]
    assert prefix.status is ResolutionStatus.RESOLVED
    assert prefix.path == ("testing",)
    assert prefix.arguments == ("value",)
    assert ambiguous.status is ResolutionStatus.AMBIGUOUS
    assert ambiguous.candidates == ("test", "testing")
    assert AMBIGUOUS_COMMAND_HINT in ambiguous.message
    assert upper_exact.status is ResolutionStatus.RESOLVED
    assert upper_exact.path == ("test",)
    assert ambiguous_lower.status is ResolutionStatus.AMBIGUOUS
    assert ambiguous_lower.candidates == ("test", "testing")

    outcome, stdout, stderr = run_line(registry, "test arg")
    assert outcome.exit_code == 0
    assert stdout == "Executing...\ntest:('arg',)\n"
    assert stderr == ""

    outcome, stdout, stderr = run_line(registry, "testi arg")
    assert outcome.exit_code == 0
    assert stdout == "Executing...\ntesting:('arg',)\n"

    calls.clear()
    outcome, stdout, stderr = run_line(registry, "tes")
    assert outcome.exit_code == 2
    assert stdout == ""
    assert "Ambiguous command:" in stderr
    assert "  test" in stderr and "  testing" in stderr
    assert AMBIGUOUS_COMMAND_HINT in stderr
    assert calls == []

    outcome, stdout, stderr = run_line(registry, "TEST value")
    assert outcome.exit_code == 0
    assert stdout == "Executing...\ntest:('value',)\n"
    outcome, stdout, stderr = run_line(registry, "TeStInG value")
    assert outcome.exit_code == 0
    assert stdout == "Executing...\ntesting:('value',)\n"


def test_hierarchical_token_by_token_prefix_matching_and_branch_isolation():
    registry = CommandRegistry()
    calls = []

    def handler(label):
        def inner(*args):
            calls.append((label, args))
            return f"{label}:{args}\n"

        return inner

    registry.register("network ip", handler("network ip"), safe())
    registry.register("network interfaces", handler("network interfaces"), safe())
    registry.register("network ping", handler("network ping"), safe())
    registry.register("system info", handler("system info"), safe())
    registry.register("security info", handler("security info"), safe())
    registry.register("process info", handler("process info"), safe())
    registry.register("file list", handler("file list"), safe())

    cases = [
        ("sys in", "system info:()\n"),
        ("SYS IN", "system info:()\n"),
        ("sec in", "security info:()\n"),
        ("pro in", "process info:()\n"),
        ("net pi 8.8.8.8", "network ping:('8.8.8.8',)\n"),
        ("net p 8.8.8.8", "network ping:('8.8.8.8',)\n"),
        ("fi li", "file list:()\n"),
    ]
    for line, expected in cases:
        outcome, stdout, stderr = run_line(registry, line)
        assert outcome.exit_code == 0, (line, stderr)
        assert stdout == "Executing...\n" + expected, (line, stdout)
        assert stderr == ""

    calls.clear()
    outcome, stdout, stderr = run_line(registry, "net i")
    assert outcome.exit_code == 2
    assert stdout == ""
    assert "Ambiguous command:" in stderr
    assert "  network ip" in stderr
    assert "  network interfaces" in stderr
    assert AMBIGUOUS_COMMAND_HINT in stderr
    assert calls == []


def test_multiple_hierarchy_levels_preserve_arguments_and_scope():
    registry = CommandRegistry()
    calls = []

    def make_handler(label):
        def inner(*args):
            calls.append((label, args))
            return f"{label}:{args}\n"

        return inner

    registry.register("app config show", make_handler("app config show"), safe())
    registry.register("app config set", make_handler("app config set"), safe())
    registry.register("app other show", make_handler("app other show"), safe())

    outcome, stdout, stderr = run_line(registry, "ap co sh")
    assert outcome.exit_code == 0
    assert stdout == "Executing...\napp config show:()\n"

    outcome, stdout, stderr = run_line(registry, "ap o sh")
    assert outcome.exit_code == 0
    assert stdout == "Executing...\napp other show:()\n"

    outcome, stdout, stderr = run_line(registry, 'ap co sh "my argument"')
    assert outcome.exit_code == 0
    assert stdout == "Executing...\napp config show:('my argument',)\n"

    calls.clear()
    outcome, stdout, stderr = run_line(registry, "ap co s")
    assert outcome.exit_code == 2
    assert stdout == ""
    assert "Ambiguous command:" in stderr
    assert "  app config show" in stderr
    assert "  app config set" in stderr
    assert "app other show" not in stderr
    assert calls == []


def test_hierarchical_prefix_negation_uses_inverse_handler():
    registry = CommandRegistry()
    inverse_calls = []

    def create_handler(*args):
        return f"created:{args}\n"

    def inverse_handler(*args):
        inverse_calls.append(args)
        return f"removed:{args}\n"

    metadata = CommandMetadata(
        description="Create directory",
        risk_level=RiskLevel.MODERATE,
        supports_negation=True,
        inverse_operation="Remove directory",
        inverse_risk_level=RiskLevel.DANGEROUS,
    )
    registry.register("mkdir", create_handler, metadata, inverse_handler=inverse_handler)
    registry.register(
        "file mkdir",
        create_handler,
        metadata,
        inverse_handler=inverse_handler,
    )

    outcome, stdout, stderr = run_line(registry, "mk dir", confirm=lambda _: True)
    assert outcome.exit_code == 0
    assert stdout == "Executing...\ncreated:('dir',)\n"

    outcome, stdout, stderr = run_line(
        registry,
        "no mk dir",
        confirm=lambda warning: True,
    )
    assert outcome.exit_code == 0
    assert stdout == "Executing...\nremoved:('dir',)\n"
    assert inverse_calls == [("dir",)]

    outcome, stdout, stderr = run_line(
        registry,
        "no fi mk dir",
        confirm=lambda warning: True,
    )
    assert outcome.exit_code == 0
    assert stdout == "Executing...\nremoved:('dir',)\n"
    assert inverse_calls == [("dir",), ("dir",)]

    outcome, stdout, stderr = run_line(
        registry,
        "no mk dir",
        confirm=lambda warning: False,
    )
    assert outcome.declined is True
    assert outcome.exit_code != 0
    assert stdout == ""


def test_negation_unsupported_prefix_does_not_fall_through_to_native(monkeypatch):
    registry = CommandRegistry()
    registry.register("system info", lambda *args: "system\n", safe())

    def fail_run_process(*args, **kwargs):
        raise AssertionError("unsupported negation must not invoke native")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    outcome, stdout, stderr = run_line(registry, "no sys in")

    assert outcome.exit_code != 0
    assert stdout == ""
    assert "Negation is not supported" in stderr


def test_ambiguous_prefix_never_falls_through_alias_or_native(monkeypatch):
    registry = CommandRegistry()
    handlers = []
    registry.register("show", lambda *args: handlers.append("show") or "show\n", safe())
    registry.register("shutdown", lambda *args: handlers.append("shutdown") or "shutdown\n", safe())
    registry.register("shell", lambda *args: handlers.append("shell") or "shell\n", safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("sh", "show")

    def fail_run_process(*args, **kwargs):
        raise AssertionError("ambiguous command must not invoke native")

    monkeypatch.setattr("nebula.execution.executor.run_process", fail_run_process)
    outcome, stdout, stderr = run_line(
        registry,
        "sh",
        alias_manager=alias_manager,
    )

    assert outcome.exit_code == 2
    assert stdout == ""
    assert handlers == []
    assert "Ambiguous command:" in stderr
    assert "  show" in stderr
    assert "  shutdown" in stderr
    assert "  shell" in stderr
    assert AMBIGUOUS_COMMAND_HINT in stderr


def test_alias_fallback_expands_to_hierarchical_prefix_and_preserves_negation():
    registry = CommandRegistry()
    inverse_calls = []

    def create_handler(*args):
        return "created\n"

    def inverse_handler(*args):
        inverse_calls.append(args)
        return f"removed:{args}\n"

    registry.register("system info", lambda *args: f"sys-info:{args}\n", safe())
    metadata = CommandMetadata(
        risk_level=RiskLevel.MODERATE,
        supports_negation=True,
        inverse_operation="Remove directory",
        inverse_risk_level=RiskLevel.DANGEROUS,
    )
    registry.register("mkdir", create_handler, metadata, inverse_handler=inverse_handler)
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("si", "sys in")
    alias_manager.set_alias("rmk", "mk")

    outcome, stdout, stderr = run_line(
        registry,
        "si arg",
        alias_manager=alias_manager,
    )
    assert outcome.exit_code == 0
    assert stdout == "Executing...\nsys-info:('arg',)\n"

    outcome, stdout, stderr = run_line(
        registry,
        "no rmk dir",
        alias_manager=alias_manager,
        confirm=lambda warning: True,
    )
    assert outcome.exit_code == 0
    assert stdout == "Executing...\nremoved:('dir',)\n"
    assert inverse_calls == [("dir",)]


def test_native_pass_through_still_works_after_alias_stage(monkeypatch):
    registry = CommandRegistry()
    registry.register("show", lambda *args: "show\n", safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("si", "sys in")
    registry.register("system info", lambda *args: "info\n", safe())
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append((list(args), timeout))
        return ProcessResult(returncode=0, stdout="native-output\n")

    monkeypatch.setattr("nebula.execution.executor.run_process", fake_run_process)
    outcome, stdout, stderr = run_line(
        registry,
        "unknown-native-tool arg",
        alias_manager=alias_manager,
        settings=ExecutionSettings(
            preview=False,
            unknown_native_policy=UnknownNativePolicy.ALLOW,
        ),
    )

    assert outcome.exit_code == 0
    assert stdout == "Executing...\nnative-output\n"
    assert recorded == [(["unknown-native-tool", "arg"], 30.0)]
