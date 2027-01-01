import pytest

from nebula.core.registry import (
    CommandConflictError,
    CommandMetadata,
    CommandRegistry,
    DuplicateCommandError,
    InvalidCommandError,
)
from nebula.security.risk import RiskLevel


def dummy_handler(*args):
    return None


def test_register_root_command():
    registry = CommandRegistry()
    metadata = CommandMetadata(
        description="Show system information",
        risk_level=RiskLevel.SAFE,
    )

    command = registry.register("show", dummy_handler, metadata)

    assert command.name == "show"
    assert command.handler is dummy_handler
    assert command.metadata is metadata
    assert registry.root_commands() == (command,)


def test_register_nested_command_creates_command_groups():
    registry = CommandRegistry()

    ip_command = registry.register("network ip", dummy_handler)

    roots = registry.root_commands()
    assert len(roots) == 1
    assert roots[0].name == "network"
    assert roots[0].is_group is True
    assert roots[0].handler is None
    assert roots[0].children["ip"] is ip_command
    assert ip_command.is_group is False


def test_register_accepts_sequence_path():
    registry = CommandRegistry()

    command = registry.register(["system", "info"], dummy_handler)

    assert registry.root_commands()[0].children["info"] is command


def test_root_commands_preserve_registration_order():
    registry = CommandRegistry()
    registry.register("show", dummy_handler)
    registry.register("shutdown", dummy_handler)
    registry.register("shell", dummy_handler)

    assert tuple(command.name for command in registry.root_commands()) == (
        "show",
        "shutdown",
        "shell",
    )


def test_duplicate_registration_is_rejected_case_insensitively():
    registry = CommandRegistry()
    registry.register("show", dummy_handler)

    with pytest.raises(DuplicateCommandError):
        registry.register("SHOW", dummy_handler)


def test_registering_leaf_under_executable_command_is_rejected():
    registry = CommandRegistry()
    registry.register("show", dummy_handler)

    with pytest.raises(CommandConflictError):
        registry.register("show detail", dummy_handler)


def test_registering_existing_group_path_is_rejected():
    registry = CommandRegistry()
    registry.register("network ip", dummy_handler)

    with pytest.raises(DuplicateCommandError):
        registry.register("network", dummy_handler)


@pytest.mark.parametrize("path", ["", "   ", ["network", ""], ["network", "bad name"]])
def test_invalid_command_paths_are_rejected(path):
    registry = CommandRegistry()

    with pytest.raises(InvalidCommandError):
        registry.register(path, dummy_handler)


def test_non_callable_handler_is_rejected():
    registry = CommandRegistry()

    with pytest.raises(InvalidCommandError):
        registry.register("show", "not callable")  # type: ignore[arg-type]


def test_negative_support_requires_inverse_operation():
    with pytest.raises(ValueError, match="inverse_operation"):
        CommandMetadata(supports_negation=True)


def test_inverse_operation_requires_negation_support():
    with pytest.raises(ValueError, match="supports_negation"):
        CommandMetadata(inverse_operation="Remove directory")


def test_valid_negation_metadata():
    metadata = CommandMetadata(
        supports_negation=True,
        inverse_operation="Remove directory",
    )

    assert metadata.supports_negation is True
    assert metadata.inverse_operation == "Remove directory"


def test_register_stores_explicit_inverse_handler():
    registry = CommandRegistry()

    def inverse_handler(*args):
        return None

    command = registry.register(
        "mkdir",
        dummy_handler,
        CommandMetadata(
            supports_negation=True,
            inverse_operation="Remove directory",
        ),
        inverse_handler=inverse_handler,
    )

    assert command.inverse_handler is inverse_handler


def test_non_callable_inverse_handler_is_rejected():
    registry = CommandRegistry()

    with pytest.raises(InvalidCommandError):
        registry.register(
            "mkdir",
            dummy_handler,
            inverse_handler="not callable",  # type: ignore[arg-type]
        )
