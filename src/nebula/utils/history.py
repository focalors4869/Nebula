"""History management with sanitization of sensitive values."""

from __future__ import annotations

import shlex
from pathlib import Path

from prompt_toolkit.history import FileHistory

from nebula.core.tokenizer import TokenizationError, tokenize
from nebula.utils.formatter import mask_sensitive_arguments

DEFAULT_HISTORY_FILENAME = ".nebula_history"


def default_history_path() -> Path:
    """Return the default history file path."""
    return Path.home() / DEFAULT_HISTORY_FILENAME


def sanitize_history_line(line: str) -> str | None:
    """Mask sensitive arguments before storing a history entry.

    Returns ``None`` when the line cannot be tokenized safely; such lines are
    not stored in history.
    """
    try:
        tokens = tokenize(line)
    except TokenizationError:
        return None

    if not tokens:
        return line

    values = tuple(token.value for token in tokens)
    masked = mask_sensitive_arguments(values)
    if masked == values:
        return line
    return shlex.join(masked)


class SanitizedFileHistory(FileHistory):
    """File history that masks sensitive values before storing entries."""

    def append_string(self, string: str) -> None:
        sanitized = sanitize_history_line(string)
        if sanitized is None:
            return
        super().append_string(sanitized)

    def store_string(self, string: str) -> None:
        sanitized = sanitize_history_line(string)
        if sanitized is None:
            return
        super().store_string(sanitized)
