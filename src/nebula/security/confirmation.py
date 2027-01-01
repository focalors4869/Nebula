"""Confirmation prompts for potentially dangerous operations."""

from __future__ import annotations

import sys
from collections.abc import Callable

AFFIRMATIVE_ANSWERS = frozenset({"y", "yes"})


def confirm_prompt(
    prompt: str,
    *,
    write: Callable[[str], None],
    read_line: Callable[[], str] = input,
) -> bool:
    """Display a confirmation prompt and return whether the answer is yes."""
    write(prompt)
    try:
        answer = read_line()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in AFFIRMATIVE_ANSWERS


def request_confirmation(
    warning: str,
    *,
    write: Callable[[str], None] | None = None,
    read_line: Callable[[], str] = input,
) -> bool:
    """Ask the user to confirm an operation. The default answer is No."""
    writer = write if write is not None else sys.stdout.write
    writer(f"{warning}\n\n")
    return confirm_prompt("Continue? [y/N]: ", write=writer, read_line=read_line)
