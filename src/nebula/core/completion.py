"""Tab completion support for Nebula commands and arguments."""

from __future__ import annotations

import shlex
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from nebula.commands.aliases.manager import AliasManager, AliasMatchKind
from nebula.core.matcher import MatchKind, match_command
from nebula.core.native_commands import (
    NativeCommandCatalog,
    NativeResolutionKind,
)
from nebula.core.registry import Command, CommandRegistry


@dataclass(frozen=True)
class CompletionCandidate:
    """A single completion suggestion."""

    text: str
    description: str = ""
    start_position: int = 0
    display: str | None = None
    display_meta: str = ""


@dataclass(frozen=True)
class CompletionContext:
    """Information about the input at the completion cursor."""

    text: str
    cursor_position: int
    tokens_before: tuple[str, ...]
    current_word: str
    word_start: int
    quote_char: str | None
    command_path: tuple[str, ...] = ()
    argument_index: int | None = None
    is_argument_position: bool = False
    negated: bool = False
    available_commands: tuple[Command, ...] = ()
    native_executable: str | None = None
    at_root_command_position: bool = False


class CompletionProvider(Protocol):
    """Interface for completion providers from built-ins and plugins."""

    def get_completions(self, context: CompletionContext) -> Sequence[CompletionCandidate]:
        """Return completion suggestions for the given context."""


def _analyze_input(
    text: str,
    cursor_position: int,
) -> tuple[tuple[str, ...], str, int, str | None]:
    prefix = text[:cursor_position]
    tokens: list[str] = []
    value_parts: list[str] = []
    quote: str | None = None
    token_quote: str | None = None
    token_started = False
    token_start = 0
    index = 0
    length = len(prefix)

    while index < length:
        char = prefix[index]
        if quote is None:
            if char.isspace():
                if token_started:
                    tokens.append("".join(value_parts))
                    value_parts = []
                    token_started = False
                    token_quote = None
                index += 1
                continue
            if not token_started:
                token_started = True
                token_start = index
            if char in ("'", '"'):
                quote = char
                if token_quote is None:
                    token_quote = char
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
            if char == "\\" and index + 1 < length and prefix[index + 1] in ('"', "\\"):
                value_parts.append(prefix[index + 1])
                index += 2
                continue
            value_parts.append(char)
            index += 1

    if token_started:
        return tuple(tokens), "".join(value_parts), token_start, token_quote
    return tuple(tokens), "", cursor_position, None


def _format_candidate_text(text: str, quote_char: str | None) -> str:
    if quote_char == "'":
        if "'" not in text:
            return f"'{text}'"
        return shlex.quote(text)
    if quote_char == '"':
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return shlex.quote(text)


class FileSystemCompletionProvider:
    """Complete file and directory names for argument positions."""

    def get_completions(self, context: CompletionContext) -> Sequence[CompletionCandidate]:
        if not context.is_argument_position:
            return ()

        word = context.current_word
        separator_index = max(word.rfind("/"), word.rfind("\\"))
        if separator_index >= 0:
            directory_text = word[:separator_index]
            directory_prefix = word[: separator_index + 1]
            name_prefix = word[separator_index + 1 :]
            directory = Path(directory_text) if directory_text else Path(".")
        else:
            directory_prefix = ""
            name_prefix = word
            directory = Path(".")

        try:
            entries = sorted(directory.iterdir(), key=lambda entry: entry.name.lower())
        except OSError:
            return ()

        lookup_prefix = name_prefix.lower()
        candidates: list[CompletionCandidate] = []
        for entry in entries:
            if entry.name.startswith(".") and not name_prefix.startswith("."):
                continue
            if not entry.name.lower().startswith(lookup_prefix):
                continue
            try:
                is_directory = entry.is_dir()
            except OSError:
                is_directory = False
            suffix = "/" if is_directory else ""
            description = "directory" if is_directory else "file"
            candidates.append(
                CompletionCandidate(
                    text=f"{directory_prefix}{entry.name}{suffix}",
                    description=description,
                )
            )
        return tuple(candidates)


class CompletionEngine:
    """Compute completion candidates using the registry and providers."""

    def __init__(
        self,
        registry: CommandRegistry,
        *,
        command_filter: Callable[[Command], bool] | None = None,
        providers: Sequence[CompletionProvider] = (),
        alias_manager: AliasManager | None = None,
        native_catalog: NativeCommandCatalog | None = None,
    ) -> None:
        self._registry = registry
        self._command_filter = command_filter
        self._providers = list(providers)
        self._argument_providers: dict[tuple[str, ...], list[CompletionProvider]] = {}
        self._filesystem_provider = FileSystemCompletionProvider()
        self._alias_manager = alias_manager
        self._native_catalog = native_catalog

    def register_provider(self, provider: CompletionProvider) -> None:
        """Register a provider that runs for command and argument contexts."""
        self._providers.append(provider)

    def register_argument_provider(
        self,
        command_path: str | Sequence[str],
        provider: CompletionProvider,
    ) -> None:
        """Register a provider for arguments of a specific command path."""
        if isinstance(command_path, str):
            path = tuple(command_path.split())
        else:
            path = tuple(command_path)
        if not path:
            raise ValueError("Command path must not be empty")
        key = tuple(part.lower() for part in path)
        self._argument_providers.setdefault(key, []).append(provider)

    def get_completions(self, text: str, cursor_position: int) -> tuple[CompletionCandidate, ...]:
        """Return completion candidates for the text at the cursor position."""
        cursor = max(0, min(cursor_position, len(text)))
        tokens_before, current_word, word_start, quote_char = _analyze_input(text, cursor)
        context = self._build_context(
            text,
            cursor,
            tokens_before,
            current_word,
            word_start,
            quote_char,
        )

        native_candidates = self._native_candidates(
            tokens_before,
            current_word,
            negated=context.negated,
        )
        if native_candidates is not None and tokens_before:
            return self._finalize(
                native_candidates,
                current_word,
                word_start,
                quote_char,
                cursor,
            )

        provided: list[CompletionCandidate] = []
        if not context.is_argument_position:
            for command in context.available_commands:
                if not self._is_allowed(command):
                    continue
                if command.name.lower().startswith(current_word.lower()):
                    provided.append(
                        CompletionCandidate(
                            command.name,
                            description=command.metadata.description,
                        )
                    )

        if context.at_root_command_position and self._alias_manager is not None:
            for alias in self._alias_manager.list_aliases():
                if alias.name.lower().startswith(current_word.lower()):
                    provided.append(
                        CompletionCandidate(
                            alias.name,
                            description=f"alias for {alias.expansion}",
                        )
                    )

        if native_candidates:
            provided.extend(native_candidates)

        for provider in self._providers:
            provided.extend(provider.get_completions(context))

        if context.is_argument_position:
            provided.extend(self._filesystem_provider.get_completions(context))
            key = tuple(part.lower() for part in context.command_path)
            for provider in self._argument_providers.get(key, ()):
                provided.extend(provider.get_completions(context))

        return self._finalize(provided, current_word, word_start, quote_char, cursor)

    def _native_candidates(
        self,
        tokens_before: tuple[str, ...],
        current_word: str,
        *,
        negated: bool,
    ) -> tuple[CompletionCandidate, ...] | None:
        if self._native_catalog is None or negated or not self._native_catalog.commands:
            return None
        lookup = current_word.casefold()
        if not tokens_before:
            return tuple(
                CompletionCandidate(spec.name, description=spec.description)
                for spec in self._native_catalog.commands
                if spec.name.casefold().startswith(lookup)
                and (spec.prefix_match or spec.name.casefold() == lookup)
            )
        expanded, alias_cycle = self._expand_alias_tokens(tokens_before)
        if alias_cycle or expanded is None:
            return ()
        if not expanded:
            return None
        root_match = match_command(expanded[0], self._registry.root_commands())
        if root_match.kind in (
            MatchKind.EXACT,
            MatchKind.UNIQUE,
            MatchKind.AMBIGUOUS,
        ):
            return None
        resolution = self._native_catalog.resolve(expanded)
        if resolution.kind is NativeResolutionKind.AMBIGUOUS:
            return ()
        if resolution.kind is not NativeResolutionKind.RESOLVED:
            return None
        spec_name = resolution.tokens[0]
        spec = self._native_catalog.get_spec(spec_name)
        if spec is None or not spec.keywords:
            return None
        if not current_word:
            matches = spec.keywords
        elif spec.case_sensitive_keywords:
            matches = tuple(
                keyword for keyword in spec.keywords if keyword.startswith(current_word)
            )
        else:
            matches = tuple(
                keyword for keyword in spec.keywords if keyword.casefold().startswith(lookup)
            )
        if matches:
            return tuple(
                CompletionCandidate(
                    keyword,
                    description=f"option for {spec.name}",
                )
                for keyword in matches
            )
        if current_word.startswith(("-", "/")):
            return ()
        return None

    def _is_allowed(self, command: Command) -> bool:
        return self._command_filter is None or self._command_filter(command)

    def _build_context(
        self,
        text: str,
        cursor: int,
        tokens_before: tuple[str, ...],
        current_word: str,
        word_start: int,
        quote_char: str | None,
    ) -> CompletionContext:
        negated = bool(tokens_before and tokens_before[0].lower() == "no")
        command_tokens = tokens_before[1:] if negated else tokens_before
        expanded_tokens, alias_cycle = self._expand_alias_tokens(command_tokens)
        if alias_cycle or expanded_tokens is None:
            return CompletionContext(
                text=text,
                cursor_position=cursor,
                tokens_before=tokens_before,
                current_word=current_word,
                word_start=word_start,
                quote_char=quote_char,
                negated=negated,
            )
        command_tokens = expanded_tokens

        children = self._registry.root_commands()
        node: Command | None = None
        resolved_path: list[str] = []
        is_argument = False
        argument_index: int | None = None
        available: tuple[Command, ...] = ()
        native_executable: str | None = None
        valid = True
        index = 0

        while index < len(command_tokens):
            token = command_tokens[index]
            match = match_command(token, children)
            if match.kind in (MatchKind.EXACT, MatchKind.UNIQUE):
                if match.command is None:
                    valid = False
                    break
                command = match.command
                if not self._is_allowed(command):
                    valid = False
                    break
                node = command
                resolved_path.append(node.name)
                index += 1
                if node.children:
                    children = tuple(node.children.values())
                    continue
                is_argument = True
                argument_index = len(command_tokens) - index
                break
            if match.kind is MatchKind.AMBIGUOUS:
                valid = False
                break
            if node is None:
                native_executable = token
                is_argument = True
                argument_index = len(command_tokens) - (index + 1)
                break
            valid = False
            break
        else:
            if node is None:
                available = self._registry.root_commands()
            elif node.children:
                available = tuple(node.children.values())
            else:
                is_argument = True
                argument_index = 0

        if not valid:
            return CompletionContext(
                text=text,
                cursor_position=cursor,
                tokens_before=tokens_before,
                current_word=current_word,
                word_start=word_start,
                quote_char=quote_char,
                negated=negated,
            )

        command_path = tuple(resolved_path)
        return CompletionContext(
            text=text,
            cursor_position=cursor,
            tokens_before=tokens_before,
            current_word=current_word,
            word_start=word_start,
            quote_char=quote_char,
            command_path=command_path,
            argument_index=argument_index,
            is_argument_position=is_argument,
            negated=negated,
            available_commands=available,
            native_executable=native_executable,
            at_root_command_position=not is_argument and not resolved_path,
        )

    def _expand_alias_tokens(
        self,
        command_tokens: tuple[str, ...],
    ) -> tuple[tuple[str, ...] | None, bool]:
        if self._alias_manager is None or not command_tokens:
            return command_tokens, False

        tokens = list(command_tokens)
        visited: set[str] = set()
        while tokens:
            first = tokens[0]
            registered_match = match_command(first, self._registry.root_commands())
            if registered_match.kind in (
                MatchKind.EXACT,
                MatchKind.UNIQUE,
                MatchKind.AMBIGUOUS,
            ):
                break
            alias_match = self._alias_manager.find(first)
            if alias_match.kind in (AliasMatchKind.NONE, AliasMatchKind.AMBIGUOUS):
                break
            alias = alias_match.alias
            if alias is None:
                break
            key = alias.name.lower()
            if key in visited:
                return None, True
            visited.add(key)
            tokens = [*alias.tokens, *tokens[1:]]
        return tuple(tokens), False

    @staticmethod
    def _finalize(
        provided: Sequence[CompletionCandidate],
        current_word: str,
        word_start: int,
        quote_char: str | None,
        cursor: int,
    ) -> tuple[CompletionCandidate, ...]:
        start_position = -(cursor - word_start)
        lookup_prefix = current_word.lower()
        results: list[CompletionCandidate] = []
        seen: set[str] = set()
        for candidate in provided:
            if not candidate.text:
                continue
            if lookup_prefix and not candidate.text.lower().startswith(lookup_prefix):
                continue
            text = _format_candidate_text(candidate.text, quote_char)
            if text in seen:
                continue
            seen.add(text)
            results.append(
                CompletionCandidate(
                    text=text,
                    description=candidate.description,
                    start_position=start_position,
                    display=candidate.display or candidate.text,
                    display_meta=candidate.display_meta or candidate.description,
                )
            )
        return tuple(results)
