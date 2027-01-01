"""Shared runtime context for built-in commands."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from nebula.adapters.base import OSAdapter
from nebula.core.registry import CommandRegistry

if TYPE_CHECKING:
    from nebula.commands.aliases.manager import AliasManager
    from nebula.configuration.manager import ConfigManager
    from nebula.plugins.manager import PluginManager
    from nebula.update.service import UpdateService


@dataclass
class SessionControl:
    """Shared state controlling an active interactive shell session."""

    active: bool = False
    exit_requested: bool = False

    def activate(self) -> None:
        """Mark the session active and clear any stale exit request."""
        self.active = True
        self.exit_requested = False

    def deactivate(self) -> None:
        """Mark the session inactive and clear exit state."""
        self.active = False
        self.exit_requested = False

    def request_exit(self) -> None:
        """Request that the active interactive shell exit."""
        if self.active:
            self.exit_requested = True

    def consume_exit_request(self) -> bool:
        """Return and clear whether an exit was requested."""
        requested = self.exit_requested
        self.exit_requested = False
        return requested


@dataclass
class BuiltinContext:
    """Services available to built-in command handlers."""

    registry: CommandRegistry
    adapter: OSAdapter
    timeout: float = 30.0
    alias_manager: AliasManager | None = None
    plugin_manager: PluginManager | None = None
    config_manager: ConfigManager | None = None
    session_control: SessionControl = field(default_factory=SessionControl)
    update_service: UpdateService | None = None
    write_out: Callable[[str], None] | None = None
    confirm: Callable[[str], bool] | None = None
