import shlex
import sys
from io import StringIO

from nebula.commands.aliases.manager import AliasManager, AliasScope
from nebula.core.parser import parse_command_line
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.core.resolver import (
    NEGATION_NOT_SUPPORTED_MESSAGE,
    CommandResolver,
    ResolutionStatus,
)
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.security.risk import RiskLevel


def dummy_handler(*args):
    return None


def safe(**kwargs):
    return CommandMetadata(risk_level=RiskLevel.SAFE, **kwargs)


def resolve(registry, alias_manager, line):
    return CommandResolver(registry, alias_manager=alias_manager).resolve(parse_command_line(line))


def test_alias_expands_to_registered_command():
    registry = CommandRegistry()
    registry.register("network ip", dummy_handler, safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("ip", "network ip")

    result = resolve(registry, alias_manager, "ip")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("network", "ip")
    assert result.negated is False


def test_alias_preserves_arguments():
    registry = CommandRegistry()
    seen = []
    registry.register("file list", lambda *args: seen.append(args), safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("ll", "file list --long")

    output = StringIO()
    engine = ExecutionEngine(
        registry,
        alias_manager=alias_manager,
        stdout=output,
        stderr=StringIO(),
    )
    outcome = engine.execute_line('ll "my folder"')

    assert outcome.exit_code == 0
    assert seen == [("--long", "my folder")]
    assert "[Resolved] file list --long 'my folder'" in output.getvalue()


def test_alias_chain_expands_to_command():
    registry = CommandRegistry()
    registry.register("show", dummy_handler, safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("a", "b")
    alias_manager.set_alias("b", "show")

    result = resolve(registry, alias_manager, "a value")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("show",)
    assert result.arguments == ("value",)


def test_registered_commands_take_priority_over_aliases():
    registry = CommandRegistry()
    registry.register("show", dummy_handler, safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("sho", "network ip")

    result = resolve(registry, alias_manager, "sho")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("show",)


def test_registered_ambiguity_is_not_bypassed_by_alias():
    registry = CommandRegistry()
    registry.register("show", dummy_handler, safe())
    registry.register("shutdown", dummy_handler, safe())
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("sh", "network ip")

    result = resolve(registry, alias_manager, "sh")

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.candidates == ("show", "shutdown")


def test_ambiguous_alias_is_reported_without_native_fallback():
    registry = CommandRegistry()
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("ip", "network ip")
    alias_manager.set_alias("ipconfig", "network config")

    result = resolve(registry, alias_manager, "i")

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.candidates == ("ip", "ipconfig")
    assert result.message == ("Ambiguous command:\n  ip\n  ipconfig\n\nPlease specify the command.")


def test_alias_preserves_negation_rules():
    registry = CommandRegistry()
    registry.register(
        "mkdir",
        dummy_handler,
        CommandMetadata(
            risk_level=RiskLevel.MODERATE,
            supports_negation=True,
            inverse_operation="Remove directory",
        ),
    )
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("mk", "mkdir")

    supported = resolve(registry, alias_manager, "no mk cli")
    assert supported.status is ResolutionStatus.RESOLVED
    assert supported.negated is True
    assert supported.path == ("mkdir",)
    assert supported.arguments == ("cli",)

    registry.register("ping", dummy_handler, safe())
    unsupported = resolve(registry, alias_manager, "no ping 8.8.8.8")
    assert unsupported.status is ResolutionStatus.NEGATION_NOT_SUPPORTED
    assert unsupported.message == NEGATION_NOT_SUPPORTED_MESSAGE


def test_alias_to_native_command_executes_expanded_tokens():
    alias_manager = AliasManager()
    alias_manager.set_alias(
        "pyver",
        f"{shlex.quote(sys.executable)} --version",
        scope=AliasScope.SESSION,
    )
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        CommandRegistry(),
        settings=ExecutionSettings(),
        alias_manager=alias_manager,
        stdout=stdout,
        stderr=stderr,
        confirm=lambda warning: True,
    )

    outcome = engine.execute_argv(["pyver"])

    assert outcome.exit_code == 0
    assert "Python" in stdout.getvalue() + stderr.getvalue()


def test_negated_alias_to_native_does_not_execute():
    alias_manager = AliasManager()
    alias_manager.set_alias(
        "pyver",
        f"{shlex.quote(sys.executable)} --version",
        scope=AliasScope.SESSION,
    )
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        CommandRegistry(),
        alias_manager=alias_manager,
        stdout=stdout,
        stderr=stderr,
    )

    outcome = engine.execute_argv(["no", "pyver"])

    assert outcome.exit_code != 0
    assert NEGATION_NOT_SUPPORTED_MESSAGE in stderr.getvalue()
    assert "Python" not in stdout.getvalue()


def test_runtime_alias_cycle_from_prefix_matching_is_reported():
    alias_manager = AliasManager()
    alias_manager.set_alias("a", "b")
    alias_manager.set_alias("bb", "a")

    result = resolve(CommandRegistry(), alias_manager, "a")

    assert result.status is ResolutionStatus.ALIAS_ERROR
    assert "Circular alias detected" in result.message
