"""Formatting helpers for command previews and safe display."""

from __future__ import annotations

import shlex
from collections.abc import Sequence

MASK = "***"
SENSITIVE_ARGUMENT_MARKERS = (
    "password",
    "passwd",
    "token",
    "secret",
    "apikey",
    "api-key",
    "authorization",
    "credential",
    "private-key",
    "access-key",
    "client-secret",
    "refresh-token",
)


def _is_sensitive_name(name: str) -> bool:
    lowered = name.lstrip("-").lower()
    return any(marker in lowered for marker in SENSITIVE_ARGUMENT_MARKERS)


def mask_sensitive_arguments(arguments: Sequence[str]) -> tuple[str, ...]:
    """Mask values that look like passwords, tokens, or secrets."""
    masked: list[str] = []
    mask_next = False

    for argument in arguments:
        if mask_next:
            masked.append(MASK)
            mask_next = False
            continue

        name, separator, _ = argument.partition("=")
        if separator and _is_sensitive_name(name):
            masked.append(f"{name}={MASK}")
            continue

        if argument.startswith("-") and "=" not in argument and _is_sensitive_name(argument):
            masked.append(argument)
            mask_next = True
            continue

        masked.append(argument)

    return tuple(masked)


def _format_display_token(token: str) -> str:
    if token == MASK or token.endswith(f"={MASK}"):
        return token
    return shlex.quote(token)


def format_command_text(
    path: Sequence[str],
    arguments: Sequence[str] = (),
    *,
    negated: bool = False,
) -> str:
    """Format a registered command line with safely quoted, masked arguments."""
    parts = [*path]
    if negated:
        parts.insert(0, "no")
    parts.extend(mask_sensitive_arguments(arguments))
    return " ".join(_format_display_token(part) for part in parts)


def format_native_command_text(executable: str, arguments: Sequence[str] = ()) -> str:
    """Format a native command line with safely quoted, masked arguments."""
    parts = [executable, *mask_sensitive_arguments(arguments)]
    return " ".join(_format_display_token(part) for part in parts)
