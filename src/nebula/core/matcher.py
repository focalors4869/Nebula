"""Command name matching for Nebula."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from nebula.core.registry import Command


class MatchKind(StrEnum):
    """Outcome of matching a single token against command names."""

    EXACT = "exact"
    UNIQUE = "unique"
    AMBIGUOUS = "ambiguous"
    NONE = "none"


@dataclass(frozen=True)
class CommandMatch:
    """Result of matching a token against a set of command nodes."""

    kind: MatchKind
    command: Command | None = None
    candidates: tuple[Command, ...] = ()


def match_command(token: str, commands: Sequence[Command]) -> CommandMatch:
    """Match a token using exact match priority, then strict prefix matching."""
    if not token:
        return CommandMatch(MatchKind.NONE)

    lowered = token.lower()
    for command in commands:
        if command.name.lower() == lowered:
            return CommandMatch(MatchKind.EXACT, command=command)

    candidates = tuple(command for command in commands if command.name.lower().startswith(lowered))
    if not candidates:
        return CommandMatch(MatchKind.NONE)
    if len(candidates) == 1:
        return CommandMatch(MatchKind.UNIQUE, command=candidates[0])
    return CommandMatch(MatchKind.AMBIGUOUS, candidates=candidates)
