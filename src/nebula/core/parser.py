"""Input parsing for Nebula command lines."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from nebula.core.tokenizer import TokenizationError, tokenize

NEGATION_PREFIX = "no"
SHELL_SYNTAX_CHARACTERS = frozenset("|><;&")

__all__ = [
    "EmptyInputError",
    "MissingCommandError",
    "NEGATION_PREFIX",
    "ParseError",
    "ParsedCommand",
    "SHELL_SYNTAX_CHARACTERS",
    "TokenizationError",
    "UnsupportedShellSyntaxError",
    "parse_arguments",
    "parse_command_line",
]


class ParseError(ValueError):
    """Raised when a command line is syntactically invalid."""


class EmptyInputError(ParseError):
    """Raised when the command line has no tokens or an empty command name."""


class MissingCommandError(ParseError):
    """Raised when the negation prefix is not followed by a command."""


class UnsupportedShellSyntaxError(ParseError):
    """Raised when unsupported shell operators are present."""


@dataclass(frozen=True)
class ParsedCommand:
    """A parsed command line with the negation prefix separated."""

    tokens: tuple[str, ...]
    negated: bool
    raw: str


def _build_parsed(values: tuple[str, ...], raw: str) -> ParsedCommand:
    if not values:
        raise EmptyInputError("Command input is empty")

    negated = values[0].lower() == NEGATION_PREFIX
    command_values = values[1:] if negated else values
    if negated and not command_values:
        raise MissingCommandError("Missing command after 'no'")
    if not command_values[0]:
        raise EmptyInputError("Command name cannot be empty")

    return ParsedCommand(tokens=command_values, negated=negated, raw=raw)


def parse_command_line(line: str) -> ParsedCommand:
    """Parse raw line input into command tokens and negation metadata.

    Unquoted shell operators are rejected instead of being interpreted.
    """
    raw_tokens = tokenize(line)
    if not raw_tokens:
        raise EmptyInputError("Command input is empty")

    for token in raw_tokens:
        if not token.quoted and any(char in SHELL_SYNTAX_CHARACTERS for char in token.value):
            raise UnsupportedShellSyntaxError(
                f"Unsupported shell syntax in {token.value!r}: "
                "shell operators such as |, >, &&, and ; are not supported."
            )

    return _build_parsed(tuple(token.value for token in raw_tokens), line)


def parse_arguments(argv: Sequence[str]) -> ParsedCommand:
    """Build a parsed command from an already-tokenized argv list."""
    values = tuple(argv)
    if not values:
        raise EmptyInputError("Command input is empty")
    return _build_parsed(values, " ".join(values))
