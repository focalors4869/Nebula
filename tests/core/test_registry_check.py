import pytest

from nebula.core.registry import (
    CommandConflictError,
    CommandRegistry,
    DuplicateCommandError,
)


def dummy_handler(*args):
    return None


def test_check_available_does_not_mutate_registry():
    registry = CommandRegistry()

    registry.check_available("network ip")

    assert registry.root_commands() == ()


def test_check_available_rejects_duplicate_command():
    registry = CommandRegistry()
    registry.register("show", dummy_handler)

    with pytest.raises(DuplicateCommandError):
        registry.check_available("show")


def test_check_available_rejects_subcommand_under_executable():
    registry = CommandRegistry()
    registry.register("show", dummy_handler)

    with pytest.raises(CommandConflictError):
        registry.check_available("show detail")


def test_check_available_rejects_existing_group_path():
    registry = CommandRegistry()
    registry.register("network ip", dummy_handler)

    with pytest.raises(DuplicateCommandError):
        registry.check_available("network")
