"""Custom category built-in commands."""

from __future__ import annotations

from nebula.commands.builtin.common import error_result, make_metadata, usage_error
from nebula.commands.builtin.context import BuiltinContext
from nebula.core.registry import Command
from nebula.security.risk import RiskLevel


def _iter_command_paths(
    commands: tuple[Command, ...],
    prefix: tuple[str, ...] = (),
):
    for command in commands:
        path = (*prefix, command.name)
        yield path
        if command.children:
            yield from _iter_command_paths(tuple(command.children.values()), path)


def register(context: BuiltinContext) -> None:
    registry = context.registry

    def commands_handler(*args: str) -> object:
        if args:
            return usage_error("custom commands")
        paths = list(_iter_command_paths(registry.root_commands()))
        lines = ["Available commands:"]
        lines.extend(f"  {' '.join(path)}" for path in paths)
        return "\n".join(lines) + "\n"

    def aliases_handler(*args: str) -> object:
        if args:
            return usage_error("custom aliases")
        manager = context.alias_manager
        if manager is None:
            return error_result("Alias manager is not initialized.")
        aliases = manager.list_aliases()
        if not aliases:
            return "No aliases defined.\n"
        return "\n".join(f"{alias.name} = {alias.expansion}" for alias in aliases) + "\n"

    def plugins_handler(*args: str) -> object:
        if args:
            return usage_error("custom plugins")
        manager = context.plugin_manager
        if manager is None:
            return error_result("Plugin manager is not initialized.")
        results = manager.results
        if not results:
            return "No plugins discovered.\n"
        lines = []
        for result in results:
            line = f"{result.name}: {result.status.value}"
            if result.message:
                line += f" - {result.message}"
            lines.append(line)
        return "\n".join(lines) + "\n"

    registry.register(
        "custom commands",
        commands_handler,
        make_metadata(
            "List registered commands, including custom and plugin commands.",
            "custom commands",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("custom commands",),
            expected_output="Command paths available in the registry.",
        ),
    )
    registry.register(
        "custom aliases",
        aliases_handler,
        make_metadata(
            "List configured custom aliases.",
            "custom aliases",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("custom aliases",),
            expected_output="Alias definitions or a no-aliases message.",
        ),
    )
    registry.register(
        "custom plugins",
        plugins_handler,
        make_metadata(
            "Show discovered plugin load statuses.",
            "custom plugins",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("custom plugins",),
            expected_output="Plugin names, statuses, and any messages.",
        ),
    )
