"""Built-in command modules for Nebula."""

from __future__ import annotations

from nebula.commands.builtin import mkdir, session, shell, update
from nebula.commands.builtin.context import BuiltinContext


# Native operating-system commands are resolved through the platform native
# command catalog rather than legacy wrapper modules.
def register_builtin_commands(context: BuiltinContext) -> None:
    """Register framework shell commands and native-aware Nebula commands."""
    mkdir.register(context)
    shell.register(context)
    session.register(context)
    update.register(context)


__all__ = [
    "BuiltinContext",
    "register_builtin_commands",
]
