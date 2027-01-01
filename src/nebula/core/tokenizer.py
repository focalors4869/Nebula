"""Tokenization for Nebula command lines."""

from __future__ import annotations

from dataclasses import dataclass


class TokenizationError(ValueError):
    """Raised when a command line cannot be tokenized."""


@dataclass(frozen=True)
class Token:
    """A single token extracted from a command line."""

    value: str
    start: int
    end: int
    quoted: bool = False


def tokenize(line: str) -> tuple[Token, ...]:
    """Split a command line into tokens while respecting quotes.

    Whitespace outside quotes separates tokens. Quotes are removed from token
    values. Backslashes are preserved literally except inside double quotes,
    where a backslash escapes ``"`` and ``\\``.
    """
    tokens: list[Token] = []
    index = 0
    length = len(line)

    while index < length:
        while index < length and line[index].isspace():
            index += 1
        if index >= length:
            break

        start = index
        value_parts: list[str] = []
        quote: str | None = None
        quote_start = -1
        was_quoted = False

        while index < length:
            char = line[index]

            if quote is None:
                if char.isspace():
                    break
                if char in ("'", '"'):
                    quote = char
                    quote_start = index
                    was_quoted = True
                    index += 1
                    continue
                value_parts.append(char)
                index += 1
            elif quote == "'":
                if char == "'":
                    quote = None
                    index += 1
                    continue
                value_parts.append(char)
                index += 1
            else:
                if char == '"':
                    quote = None
                    index += 1
                    continue
                if char == "\\" and index + 1 < length and line[index + 1] in ('"', "\\"):
                    value_parts.append(line[index + 1])
                    index += 2
                    continue
                value_parts.append(char)
                index += 1

        if quote is not None:
            raise TokenizationError(f"Unterminated {quote} quote at position {quote_start}")

        tokens.append(Token(value="".join(value_parts), start=start, end=index, quoted=was_quoted))

    return tuple(tokens)
