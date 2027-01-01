"""Plugin API for Nebula."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from nebula.core.completion import CompletionProvider
from nebula.core.registry import CommandMetadata

PLUGIN_API_VERSION = "1"
RESERVED_PLUGIN_COMMAND_NAMES = frozenset({"no", "help", "exit", "alias", "nebula"})


class PluginError(ValueError):
    """Base error for plugin operations."""


class PluginValidationError(PluginError):
    """Raised when plugin metadata or registration is invalid."""


class PluginLoadError(PluginError):
    """Raised when a plugin module cannot be loaded or registered."""


@dataclass(frozen=True)
class PluginCommandSpec:
    """A command registered by a plugin."""

    path: tuple[str, ...]
    handler: Callable[..., Any]
    metadata: CommandMetadata
    inverse_handler: Callable[..., Any] | None = None


@dataclass(frozen=True)
class PluginCompletionSpec:
    """A completion provider registered by a plugin."""

    command_path: tuple[str, ...]
    provider: CompletionProvider


def _normalize_command_path(path: str | Sequence[str]) -> tuple[str, ...]:
    parts = tuple(path.split()) if isinstance(path, str) else tuple(path)
    if not parts:
        raise PluginValidationError("Command path must not be empty")
    for part in parts:
        if not isinstance(part, str) or not part or any(char.isspace() for char in part):
            raise PluginValidationError(f"Invalid command path segment: {part!r}")
    if parts[0].lower() in RESERVED_PLUGIN_COMMAND_NAMES:
        raise PluginValidationError(f"Command cannot use reserved name: {parts[0]}")
    return parts


class PluginContext:
    """Registration context passed to a plugin's ``register`` function."""

    def __init__(self, plugin_name: str) -> None:
        self.plugin_name = plugin_name
        self._commands: list[PluginCommandSpec] = []
        self._completion_providers: list[PluginCompletionSpec] = []

    @property
    def commands(self) -> tuple[PluginCommandSpec, ...]:
        return tuple(self._commands)

    @property
    def completion_providers(self) -> tuple[PluginCompletionSpec, ...]:
        return tuple(self._completion_providers)

    def register_command(
        self,
        path: str | Sequence[str],
        handler: Callable[..., Any],
        *,
        metadata: CommandMetadata | None = None,
        inverse_handler: Callable[..., Any] | None = None,
    ) -> None:
        """Register a command for this plugin (staged until plugin commit)."""
        parts = _normalize_command_path(path)
        if not callable(handler):
            raise PluginValidationError("Command handler must be callable")
        if inverse_handler is not None and not callable(inverse_handler):
            raise PluginValidationError("Inverse command handler must be callable")
        if metadata is None:
            metadata = CommandMetadata()
        if not isinstance(metadata, CommandMetadata):
            raise PluginValidationError("metadata must be a CommandMetadata instance")

        key = tuple(part.lower() for part in parts)
        for existing in self._commands:
            if tuple(part.lower() for part in existing.path) == key:
                raise PluginValidationError(
                    f"Command already registered by plugin: {' '.join(parts)}"
                )
        self._commands.append(
            PluginCommandSpec(
                path=parts,
                handler=handler,
                metadata=metadata,
                inverse_handler=inverse_handler,
            )
        )

    def register_completion_provider(
        self,
        command_path: str | Sequence[str],
        provider: CompletionProvider,
    ) -> None:
        """Register an argument completion provider for a command path."""
        parts = _normalize_command_path(command_path)
        if not hasattr(provider, "get_completions") or not callable(provider.get_completions):
            raise PluginValidationError("Completion provider must define get_completions(context)")
        self._completion_providers.append(
            PluginCompletionSpec(command_path=parts, provider=provider)
        )
