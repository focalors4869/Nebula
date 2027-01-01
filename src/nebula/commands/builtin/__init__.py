"""Built-in command modules for Nebula."""

from __future__ import annotations

from nebula.commands.builtin import (
    config,
    custom,
    developer,
    file,
    network,
    process,
    security,
    session,
    shell,
    system,
)
from nebula.commands.builtin.context import BuiltinContext

BUILTIN_CATEGORY_MODULES = (
    network,
    system,
    file,
    process,
    security,
    developer,
    custom,
)


def register_builtin_commands(context: BuiltinContext) -> None:
    """Register all built-in command categories and shell built-ins."""
    for module in BUILTIN_CATEGORY_MODULES:
        module.register(context)
    config.register(context)
    shell.register(context)
    session.register(context)


__all__ = [
    "BUILTIN_CATEGORY_MODULES",
    "BuiltinContext",
    "register_builtin_commands",
]
