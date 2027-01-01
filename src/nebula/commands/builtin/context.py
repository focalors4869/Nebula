"""Shared runtime context for built-in commands."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from nebula.adapters.base import OSAdapter
from nebula.core.registry import CommandRegistry

if TYPE_CHECKING:
    from nebula.commands.aliases.manager import AliasManager
    from nebula.plugins.manager import PluginManager


@dataclass
class BuiltinContext:
    """Services available to built-in command handlers."""

    registry: CommandRegistry
    adapter: OSAdapter
    timeout: float = 30.0
    alias_manager: AliasManager | None = None
    plugin_manager: PluginManager | None = None
