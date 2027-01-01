import pytest

from nebula.core.parser import parse_command_line
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.core.resolver import (
    NEGATION_NOT_SUPPORTED_MESSAGE,
    CommandResolver,
    ResolutionStatus,
)


def dummy_handler(*args):
    return None


@pytest.fixture
def registry():
    registry = CommandRegistry()
    registry.register(
        "show",
        dummy_handler,
        CommandMetadata(
            supports_negation=True,
            inverse_operation="Hide items",
        ),
    )
    registry.register("shutdown", dummy_handler)
    registry.register("shell", dummy_handler)
    registry.register(
        "mkdir",
        dummy_handler,
        CommandMetadata(
            supports_negation=True,
            inverse_operation="Remove directory",
        ),
    )
    registry.register("ping", dummy_handler)
    registry.register("network ip", dummy_handler)
    registry.register("network show", dummy_handler)
    registry.register("network shutdown", dummy_handler)
    registry.register("file list", dummy_handler)
    return registry


def resolve(registry, line):
    parsed = parse_command_line(line)
    return CommandResolver(registry).resolve(parsed)


def test_exact_match_has_priority_over_other_prefixes(registry):
    result = resolve(registry, "show")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("show",)
    assert result.negated is False
    assert result.arguments == ()
    assert result.command.name == "show"
    assert result.command.handler is dummy_handler


def test_strict_prefix_unique_match(registry):
    result = resolve(registry, "shu")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("shutdown",)
    assert result.negated is False


def test_ambiguous_command_is_never_resolved(registry):
    result = resolve(registry, "sh")

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.path == ()
    assert result.command is None
    assert result.candidates == ("show", "shutdown", "shell")
    assert result.message == (
        "Ambiguous command:\n  show\n  shutdown\n  shell\n\nPlease specify the command."
    )


def test_ambiguous_command_is_case_insensitive(registry):
    result = resolve(registry, "SH")

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.candidates == ("show", "shutdown", "shell")


def test_unknown_command(registry):
    result = resolve(registry, "foobar")

    assert result.status is ResolutionStatus.UNKNOWN
    assert result.path == ()
    assert result.command is None
    assert result.message == "Unknown command: foobar"


def test_nested_command_resolution(registry):
    result = resolve(registry, "network ip")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("network", "ip")
    assert result.arguments == ()
    assert result.command.name == "ip"


def test_nested_prefix_resolution(registry):
    result = resolve(registry, "network i")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("network", "ip")


def test_arguments_are_never_treated_as_command_tokens(registry):
    result = resolve(registry, "network ip sh")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("network", "ip")
    assert result.arguments == ("sh",)


def test_quoted_argument_that_looks_like_command_is_preserved(registry):
    result = resolve(registry, 'network ip "show"')

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("network", "ip")
    assert result.arguments == ("show",)


def test_argument_with_spaces_is_preserved(registry):
    result = resolve(registry, 'file list "my folder"')

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("file", "list")
    assert result.arguments == ("my folder",)


def test_ambiguity_is_detected_at_nested_level(registry):
    result = resolve(registry, "network sh")

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.path == ("network",)
    assert result.command is None
    assert result.candidates == ("network show", "network shutdown")
    assert "  network show" in result.message


def test_unknown_subcommand_is_reported_with_path(registry):
    result = resolve(registry, "network foo")

    assert result.status is ResolutionStatus.UNKNOWN
    assert result.path == ("network",)
    assert result.message == "Unknown command: network foo"


def test_group_without_subcommand_is_incomplete(registry):
    result = resolve(registry, "network")

    assert result.status is ResolutionStatus.INCOMPLETE
    assert result.path == ("network",)
    assert result.candidates == (
        "network ip",
        "network show",
        "network shutdown",
    )


def test_negation_resolves_supported_command(registry):
    result = resolve(registry, "no mkdir cli")

    assert result.status is ResolutionStatus.RESOLVED
    assert result.negated is True
    assert result.path == ("mkdir",)
    assert result.arguments == ("cli",)
    assert result.command.metadata.inverse_operation == "Remove directory"


def test_negation_applies_exact_match_and_prefix_rules(registry):
    exact = resolve(registry, "no show")
    prefixed = resolve(registry, "no mk cli")

    assert exact.status is ResolutionStatus.RESOLVED
    assert exact.negated is True
    assert exact.path == ("show",)

    assert prefixed.status is ResolutionStatus.RESOLVED
    assert prefixed.negated is True
    assert prefixed.path == ("mkdir",)
    assert prefixed.arguments == ("cli",)


def test_negation_unsupported_command(registry):
    result = resolve(registry, "no ping 8.8.8.8")

    assert result.status is ResolutionStatus.NEGATION_NOT_SUPPORTED
    assert result.negated is True
    assert result.path == ("ping",)
    assert result.arguments == ("8.8.8.8",)
    assert result.message == NEGATION_NOT_SUPPORTED_MESSAGE
    assert result.message == "Error: Negation is not supported for this command."


def test_ambiguous_negation_never_resolves(registry):
    result = resolve(registry, "no sh")

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.negated is True
    assert result.command is None


def test_unknown_negation(registry):
    result = resolve(registry, "no unknown")

    assert result.status is ResolutionStatus.UNKNOWN
    assert result.negated is True


def test_incomplete_negation(registry):
    result = resolve(registry, "no network")

    assert result.status is ResolutionStatus.INCOMPLETE
    assert result.negated is True


def test_resolver_rejects_parsed_command_without_tokens(registry):
    from nebula.core.parser import ParsedCommand

    resolver = CommandResolver(registry)

    with pytest.raises(ValueError):
        resolver.resolve(ParsedCommand(tokens=(), negated=False, raw=""))
