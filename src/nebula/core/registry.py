"""Command registry and command metadata for Nebula."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from nebula.security.risk import RiskLevel

CommandHandler = Callable[..., Any]


class RegistryError(ValueError):
    """Base error for command registry operations."""


class InvalidCommandError(RegistryError):
    """Raised when a command definition is invalid."""


class DuplicateCommandError(RegistryError):
    """Raised when a command path is already registered."""


class CommandConflictError(RegistryError):
    """Raised when a command conflicts with an existing command hierarchy."""


@dataclass(frozen=True)
class CommandMetadata:
    """Behavioral metadata declared by every registered command."""

    description: str = ""
    supports_negation: bool = False
    inverse_operation: str | None = None
    required_arguments: tuple[str, ...] = ()
    risk_level: RiskLevel = RiskLevel.UNKNOWN
    requires_confirmation: bool = False
    usage: str = ""
    arguments: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    supported_os: tuple[str, ...] = ("windows", "linux", "macos")
    expected_output: str = ""
    inverse_risk_level: RiskLevel | None = None

    def __post_init__(self) -> None:
        if self.supports_negation and not self.inverse_operation:
            raise ValueError("Commands that support negation must define inverse_operation")
        if not self.supports_negation and self.inverse_operation:
            raise ValueError("inverse_operation requires supports_negation=True")


@dataclass
class Command:
    """A registered command node in the command hierarchy."""

    name: str
    handler: CommandHandler | None = None
    metadata: CommandMetadata = field(default_factory=CommandMetadata)
    inverse_handler: CommandHandler | None = None
    children: dict[str, Command] = field(default_factory=dict, repr=False)

    @property
    def is_group(self) -> bool:
        """Return whether this node is a non-executable command group."""
        return self.handler is None


class CommandRegistry:
    """Store and organize commands in a case-insensitive hierarchy."""

    def __init__(self) -> None:
        self._roots: dict[str, Command] = {}

    def register(
        self,
        path: str | Sequence[str],
        handler: CommandHandler,
        metadata: CommandMetadata | None = None,
        *,
        inverse_handler: CommandHandler | None = None,
    ) -> Command:
        """Register an executable command at ``path``.

        Intermediate path segments create command groups automatically.
        Duplicate paths and attempts to extend an executable command raise
        registry errors.
        """
        parts = self._normalize_path(path)
        if not callable(handler):
            raise InvalidCommandError("Command handler must be callable")
        if inverse_handler is not None and not callable(inverse_handler):
            raise InvalidCommandError("Inverse command handler must be callable")

        current_children = self._roots
        for part in parts[:-1]:
            key = part.lower()
            existing = current_children.get(key)
            if existing is None:
                existing = Command(name=part)
                current_children[key] = existing
            elif existing.handler is not None:
                raise CommandConflictError(
                    f"Cannot register subcommand under executable command: {existing.name}"
                )
            current_children = existing.children

        last = parts[-1]
        key = last.lower()
        if key in current_children:
            raise DuplicateCommandError(f"Command already registered: {' '.join(parts)}")

        command = Command(
            name=last,
            handler=handler,
            metadata=metadata or CommandMetadata(),
            inverse_handler=inverse_handler,
        )
        current_children[key] = command
        return command

    def check_available(self, path: str | Sequence[str]) -> None:
        """Validate that a command path can be registered without mutating state."""
        parts = self._normalize_path(path)
        current_children = self._roots
        for part in parts[:-1]:
            key = part.lower()
            existing = current_children.get(key)
            if existing is None:
                return
            if existing.handler is not None:
                raise CommandConflictError(
                    f"Cannot register subcommand under executable command: {existing.name}"
                )
            current_children = existing.children

        last = parts[-1]
        if last.lower() in current_children:
            raise DuplicateCommandError(f"Command already registered: {' '.join(parts)}")

    def root_commands(self) -> tuple[Command, ...]:
        """Return root commands in registration order."""
        return tuple(self._roots.values())

    @staticmethod
    def _normalize_path(path: str | Sequence[str]) -> tuple[str, ...]:
        parts = tuple(path.split()) if isinstance(path, str) else tuple(path)
        if not parts:
            raise InvalidCommandError("Command path must not be empty")
        for part in parts:
            if not isinstance(part, str) or not part or any(char.isspace() for char in part):
                raise InvalidCommandError(f"Invalid command name: {part!r}")
        return parts
