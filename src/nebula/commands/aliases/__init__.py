"""Alias management for Nebula."""

from nebula.commands.aliases.manager import (
    Alias,
    AliasCollisionError,
    AliasCycleError,
    AliasError,
    AliasManager,
    AliasMatch,
    AliasMatchKind,
    AliasScope,
    AliasValidationError,
)

__all__ = [
    "Alias",
    "AliasCollisionError",
    "AliasCycleError",
    "AliasError",
    "AliasManager",
    "AliasMatch",
    "AliasMatchKind",
    "AliasScope",
    "AliasValidationError",
]
