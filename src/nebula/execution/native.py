"""Native command representation for Nebula."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class NativeCommand:
    """A native OS executable invocation."""

    executable: str
    arguments: tuple[str, ...] = ()


def build_native_command(tokens: Sequence[str]) -> NativeCommand:
    """Build a native command from unresolved input tokens."""
    if not tokens or not tokens[0]:
        raise ValueError("Native command requires an executable token")
    return NativeCommand(executable=tokens[0], arguments=tuple(tokens[1:]))
