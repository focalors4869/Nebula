from io import StringIO

from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin.context import SessionControl
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine


class StubAdapter:
    """Minimal adapter placeholder for framework command tests."""


def build_builtin_engine(stub=None, confirm=None, resolved_command_prefix=None):
    registry = CommandRegistry()
    stub = stub if stub is not None else StubAdapter()
    context = BuiltinContext(
        registry=registry,
        adapter=stub,
        timeout=5.0,
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry,
        stdout=stdout,
        stderr=stderr,
        confirm=confirm,
        resolved_command_prefix=resolved_command_prefix,
    )
    return engine, stdout, stderr, context, stub


def walk_commands(commands, prefix=()):
    for command in commands:
        path = (*prefix, command.name)
        if command.handler is not None:
            yield path, command
        if command.children:
            yield from walk_commands(tuple(command.children.values()), path)
