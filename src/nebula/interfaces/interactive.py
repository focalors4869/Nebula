"""Interactive shell interface for Nebula."""

from __future__ import annotations

import shlex
import sys
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import TextIO

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import CompleteEvent, Completer
from prompt_toolkit.completion import Completion as PromptCompletion
from prompt_toolkit.document import Document
from prompt_toolkit.history import History
from prompt_toolkit.shortcuts import CompleteStyle
from prompt_toolkit.styles import Style

from nebula.commands.aliases.manager import (
    AliasError,
    AliasManager,
    AliasScope,
)
from nebula.commands.builtin.context import SessionControl
from nebula.commands.builtin.session import (
    is_session_marker_active,
    session_marker,
)
from nebula.configuration.schema import ConfigError
from nebula.core.completion import CompletionEngine
from nebula.core.matcher import MatchKind, match_command
from nebula.core.native_commands import (
    NativeCommandCatalog,
    NativeResolutionKind,
    native_catalog_for_platform,
)
from nebula.core.parser import ParsedCommand, ParseError, parse_command_line
from nebula.core.registry import Command, CommandRegistry
from nebula.core.resolver import (
    CommandResolver,
    ResolutionStatus,
    format_ambiguous_message,
)
from nebula.core.tokenizer import TokenizationError, tokenize
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.runtime import Runtime, build_runtime
from nebula.security.confirmation import AFFIRMATIVE_ANSWERS
from nebula.utils.formatter import format_native_command_text
from nebula.utils.history import SanitizedFileHistory, default_history_path
from nebula.utils.platform import UnsupportedPlatformError

PROMPT = "NEBULA> "
CONTINUATION_PROMPT = "... "
SHELL_COMMANDS = ("help", "exit", "alias")
SHELL_COMMAND_HELP = {
    "help": "help - Show available commands or help for a command.",
    "exit": "exit - Exit the interactive shell.",
    "alias": ("alias - List aliases, show an alias, or define: alias <name> = <expansion>."),
}

ANSI_RESET = "\x1b[0m"
ANSI_RED = "\x1b[31m"
ANSI_CYAN = "\x1b[36m"


def _has_continuation_marker(text: str) -> bool:
    stripped = text.rstrip()
    return stripped.endswith("\\") and (len(stripped) == 1 or stripped[-2].isspace())


def _remove_continuation_marker(text: str) -> str:
    stripped = text.rstrip()
    marker_index = stripped.rfind("\\")
    return text[:marker_index]


def line_needs_continuation(text: str) -> bool:
    """Return whether input requires another line (open quote or trailing backslash)."""
    if _has_continuation_marker(text):
        return True
    try:
        tokenize(text)
    except TokenizationError:
        return True
    return False


def ends_with_unquoted_question_mark(text: str) -> bool:
    """Return whether the final character is an unquoted question mark."""
    stripped = text.rstrip()
    if not stripped.endswith("?"):
        return False

    quote: str | None = None
    last_index = len(stripped) - 1
    index = 0
    while index < len(stripped):
        char = stripped[index]
        if quote is None:
            if char in ("'", '"'):
                quote = char
                index += 1
                continue
            if index == last_index:
                return char == "?"
            index += 1
        elif quote == "'":
            if char == "'":
                quote = None
            elif index == last_index:
                return False
            index += 1
        else:
            if char == '"':
                quote = None
                index += 1
                continue
            if char == "\\" and index + 1 < len(stripped) and stripped[index + 1] in ('"', "\\"):
                index += 2
                continue
            if index == last_index:
                return False
            index += 1
    return False


class NebulaCompleter(Completer):
    """Adapt Nebula's CompletionEngine to prompt_toolkit."""

    def __init__(self, completion_engine: CompletionEngine) -> None:
        self._completion_engine = completion_engine

    def get_completions(
        self,
        document: Document,
        complete_event: CompleteEvent,
    ) -> Iterable[PromptCompletion]:
        candidates = self._completion_engine.get_completions(
            document.text,
            document.cursor_position,
        )
        if len(candidates) != 1:
            return
        candidate = candidates[0]
        yield PromptCompletion(
            text=candidate.text,
            start_position=candidate.start_position,
            display=candidate.display or candidate.text,
            display_meta=candidate.display_meta or candidate.description,
        )


class InteractiveShell:
    """Cisco-like interactive shell for Nebula."""

    def __init__(
        self,
        *,
        registry: CommandRegistry | None = None,
        engine: ExecutionEngine | None = None,
        completion_engine: CompletionEngine | None = None,
        native_catalog: NativeCommandCatalog | None = None,
        settings: ExecutionSettings | None = None,
        alias_manager: AliasManager | None = None,
        session_control: SessionControl,
        history: History | None = None,
        history_path: str | Path | None = None,
        colors: bool | None = None,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        read_line: Callable[[str], str] | None = None,
        confirm: Callable[[str], bool] | None = None,
    ) -> None:
        if not isinstance(session_control, SessionControl):
            raise TypeError("session_control must be a SessionControl instance")
        self._registry = registry if registry is not None else CommandRegistry()
        self._alias_manager = (
            alias_manager if alias_manager is not None else AliasManager(registry=self._registry)
        )
        self._session_control = session_control
        base_settings = settings or ExecutionSettings()
        if colors is None:
            if settings is not None:
                effective_colors = base_settings.color
            else:
                stream = stdout if stdout is not None else sys.stdout
                effective_colors = bool(stream.isatty())
        else:
            effective_colors = colors
        self._settings = replace(base_settings, color=effective_colors)
        self._colors = effective_colors
        self._stdout = stdout
        self._stderr = stderr
        self._read_line_func = read_line
        self._native_catalog = (
            native_catalog if native_catalog is not None else native_catalog_for_platform()
        )
        self._pending_prefill = ""

        if engine is not None:
            self._engine = engine
        else:
            self._engine = ExecutionEngine(
                self._registry,
                settings=self._settings,
                alias_manager=self._alias_manager,
                stdout=stdout,
                stderr=stderr,
                confirm=confirm,
                resolved_command_prefix=PROMPT,
            )

        self._completion_engine = completion_engine or CompletionEngine(
            self._registry,
            alias_manager=self._alias_manager,
            native_catalog=self._native_catalog,
        )
        self._history: History = (
            history
            if history is not None
            else SanitizedFileHistory(history_path or default_history_path())
        )
        self._prompt_session: PromptSession[str] | None = None

    def run(self) -> int:
        """Run the interactive input loop until exit or EOF."""
        self._session_control.activate()
        try:
            with session_marker():
                while True:
                    try:
                        line = self._read_command()
                    except EOFError:
                        self._write_out("\n")
                        return 0
                    except KeyboardInterrupt:
                        self._write_out("\n")
                        continue

                    stripped = line.strip()
                    if not stripped:
                        continue

                    if ends_with_unquoted_question_mark(stripped):
                        help_text = self._question_mark_help(stripped)
                        self._write_out(self._color_first_line(help_text) + "\n")
                        prefix_text = stripped[:-1].rstrip()
                        self._pending_prefill = f"{prefix_text} " if prefix_text else ""
                        continue

                    try:
                        parsed = parse_command_line(line)
                    except (ParseError, TokenizationError) as exc:
                        self._write_error(f"Error: {exc}\n")
                        continue

                    if parsed.tokens:
                        first_token = parsed.tokens[0].lower()
                        if first_token == "alias":
                            if parsed.negated:
                                self._handle_alias_removal(parsed.tokens[1:])
                            else:
                                self._handle_alias_command(parsed.tokens[1:])
                            continue
                        if not parsed.negated:
                            if first_token == "exit":
                                if len(parsed.tokens) == 1:
                                    return 0
                                self._write_error("Error: exit does not take arguments.\n")
                                continue
                            if first_token == "help":
                                self._show_help(parsed.tokens[1:])
                                continue

                    self._engine.execute_parsed(parsed)
                    if self._session_control.consume_exit_request():
                        return 0
        finally:
            self._session_control.deactivate()

    def _write_out(self, text: str) -> None:
        stream = self._stdout if self._stdout is not None else sys.stdout
        stream.write(text)

    def _write_err(self, text: str) -> None:
        stream = self._stderr if self._stderr is not None else sys.stderr
        stream.write(text)

    def _write_error(self, text: str) -> None:
        self._write_err(self._color(text, ANSI_RED))

    def _color(self, text: str, code: str) -> str:
        if not self._colors:
            return text
        return f"{code}{text}{ANSI_RESET}"

    def _color_first_line(self, text: str) -> str:
        if not self._colors or not text:
            return text
        first_line, separator, remainder = text.partition("\n")
        colored = self._color(first_line, ANSI_CYAN)
        return colored + (separator + remainder if separator else "")

    def _read_line(self, prompt: str) -> str:
        prefill = self._pending_prefill
        self._pending_prefill = ""
        if self._read_line_func is not None:
            return self._read_line_func(prompt)
        if not sys.stdin.isatty():
            return input(prompt)
        if self._prompt_session is None:
            self._prompt_session = self._build_prompt_session()
        message = [("class:prompt", prompt)] if self._colors else prompt
        if prefill:
            return self._prompt_session.prompt(message, default=prefill)
        return self._prompt_session.prompt(message)

    def _build_prompt_session(self) -> PromptSession[str]:
        style = Style.from_dict({"prompt": "ansicyan bold"}) if self._colors else None
        return PromptSession(
            completer=NebulaCompleter(self._completion_engine),
            history=self._history,
            complete_while_typing=False,
            complete_style=CompleteStyle.COLUMN,
            multiline=False,
            style=style,
        )

    def _read_command(self) -> str:
        buffer = self._read_line(PROMPT)
        while line_needs_continuation(buffer):
            if _has_continuation_marker(buffer):
                buffer = _remove_continuation_marker(buffer)
            next_line = self._read_line(CONTINUATION_PROMPT)
            buffer = f"{buffer}\n{next_line}"
        return buffer

    def _general_help_text(self) -> str:
        names = [command.name for command in self._registry.root_commands()]
        seen = {name.lower() for name in names}
        for shell_command in SHELL_COMMANDS:
            if shell_command not in seen:
                names.append(shell_command)
                seen.add(shell_command)
        lines = ["Available commands:"]
        lines.extend(f"  {name}" for name in names)
        native_names = [spec.name for spec in self._native_catalog.commands]
        if native_names:
            lines.append("")
            lines.append("Native commands:")
            lines.extend(f"  {name}" for name in native_names)
        return "\n".join(lines)

    def _format_command_info(self, command: Command, path: tuple[str, ...]) -> str:
        metadata = command.metadata
        lines = [f"Command: {' '.join(path)}"]
        if metadata.description:
            lines.append(f"Description: {metadata.description}")
        if metadata.usage:
            lines.append(f"Usage: {metadata.usage}")
        lines.append(f"Risk level: {metadata.risk_level.value}")
        negation = "supported" if metadata.supports_negation else "not supported"
        lines.append(f"Negation: {negation}")
        if metadata.required_arguments:
            lines.append(f"Required arguments: {', '.join(metadata.required_arguments)}")
        if metadata.arguments:
            lines.append(f"Arguments: {'; '.join(metadata.arguments)}")
        if metadata.examples:
            lines.append(f"Examples: {'; '.join(metadata.examples)}")
        if metadata.supported_os:
            lines.append(f"Supported OS: {', '.join(metadata.supported_os)}")
        if metadata.expected_output:
            lines.append(f"Expected output: {metadata.expected_output}")
        return "\n".join(lines)

    def _show_help(self, args: tuple[str, ...]) -> None:
        if not args:
            text = self._general_help_text()
        else:
            lowered = tuple(arg.lower() for arg in args)
            if len(lowered) == 1 and lowered[0] in SHELL_COMMAND_HELP:
                text = SHELL_COMMAND_HELP[lowered[0]]
            else:
                alias = self._alias_manager.get_alias(args[0]) if len(args) == 1 else None
                command_match = any(
                    command.name.lower() == args[0].lower()
                    for command in self._registry.root_commands()
                )
                if alias is not None and not command_match:
                    text = f"Alias: {alias.name} = {alias.expansion}"
                else:
                    parsed = ParsedCommand(
                        tokens=tuple(args),
                        negated=False,
                        raw=" ".join(args),
                    )
                    result = CommandResolver(self._registry).resolve(parsed)
                    if result.status is ResolutionStatus.RESOLVED and result.command is not None:
                        text = self._format_command_info(result.command, result.path)
                    else:
                        text = result.message or "Unable to show help for that command."
        self._write_out(self._color_first_line(text) + "\n")

    def _handle_alias_command(self, args: tuple[str, ...]) -> None:
        if not args:
            aliases = self._alias_manager.list_aliases()
            if not aliases:
                self._write_out("No aliases defined.\n")
                return
            for alias in aliases:
                self._write_out(f"{alias.name} = {alias.expansion}\n")
            return

        if len(args) == 1:
            alias = self._alias_manager.get_alias(args[0])
            if alias is None:
                self._write_error(f"Error: Alias not found: {args[0]}\n")
            else:
                self._write_out(f"{alias.name} = {alias.expansion}\n")
            return

        if len(args) < 3 or args[1] != "=":
            self._write_error("Error: Usage: alias <name> = <expansion>\n")
            return

        name = args[0]
        expansion = shlex.join(args[2:])
        try:
            self._alias_manager.set_alias(
                name,
                expansion,
                scope=AliasScope.SESSION,
            )
        except AliasError as exc:
            self._write_error(f"Error: {exc}\n")

    def _handle_alias_removal(self, args: tuple[str, ...]) -> None:
        if len(args) != 1:
            self._write_error("Error: Usage: no alias <name>\n")
            return
        if not self._alias_manager.remove_alias(args[0]):
            self._write_error(f"Error: Alias not found: {args[0]}\n")

    def _question_mark_help(self, stripped_input: str) -> str:
        prefix_text = stripped_input[:-1].rstrip()
        if not prefix_text:
            return self._general_help_text()

        try:
            tokens = tuple(token.value for token in tokenize(prefix_text))
        except TokenizationError as exc:
            return f"Error: {exc}"

        command_tokens = tokens
        if tokens and tokens[0].lower() == "no":
            command_tokens = tokens[1:]
        if not command_tokens:
            return self._general_help_text()

        if len(command_tokens) == 1 and command_tokens[0].lower() in SHELL_COMMAND_HELP:
            return SHELL_COMMAND_HELP[command_tokens[0].lower()]

        root_match = match_command(command_tokens[0], self._registry.root_commands())
        if root_match.kind is MatchKind.NONE:
            native_help = self._native_question_mark_help(
                command_tokens,
                negated=bool(tokens and tokens[0].lower() == "no"),
            )
            if native_help is not None:
                return native_help

        children = self._registry.root_commands()
        resolved_path: list[str] = []
        index = 0
        while index < len(command_tokens):
            token = command_tokens[index]
            is_last = index == len(command_tokens) - 1
            match = match_command(token, children)
            if match.kind in (MatchKind.EXACT, MatchKind.UNIQUE):
                if match.command is None:
                    break
                node = match.command
                resolved_path.append(node.name)
                index += 1
                if node.children:
                    children = tuple(node.children.values())
                    continue
                return self._format_command_info(node, tuple(resolved_path))
            if match.kind is MatchKind.AMBIGUOUS:
                candidates = tuple(
                    " ".join((*resolved_path, candidate.name)) for candidate in match.candidates
                )
                return format_ambiguous_message(candidates)
            if is_last:
                return f"No matches for '{token}'."
            return f"Unknown command: {' '.join((*resolved_path, token))}"

        if not resolved_path:
            return self._general_help_text()
        available = [
            " ".join((*resolved_path, child.name))
            + (f" - {child.metadata.description}" if child.metadata.description else "")
            for child in children
        ]
        return "Available subcommands:\n" + "\n".join(f"  {item}" for item in available)

    def _native_question_mark_help(
        self,
        command_tokens: tuple[str, ...],
        *,
        negated: bool,
    ) -> str | None:
        resolution = self._native_catalog.resolve(command_tokens)
        if resolution.kind is NativeResolutionKind.NONE:
            return None
        if negated:
            return "Error: Negation is not supported for this command."
        if resolution.kind is NativeResolutionKind.AMBIGUOUS:
            return format_ambiguous_message(resolution.candidates)

        spec = self._native_catalog.get_spec(resolution.tokens[0])
        if spec is None:
            return None
        canonical = format_native_command_text(spec.name, resolution.tokens[1:])
        used = {token.casefold() for token in resolution.tokens[1:]}
        remaining = [keyword for keyword in spec.keywords if keyword.casefold() not in used]
        lines = [canonical]
        if spec.description:
            lines.append(spec.description)
        lines.append("")
        if remaining:
            lines.append("Available next tokens:")
            lines.extend(f"  {keyword}" for keyword in remaining)
        else:
            lines.append("No additional known tokens; values or arguments may follow.")
        return "\n".join(lines)


def run_interactive_shell(runtime: Runtime | None = None) -> int:
    """Run the default Nebula interactive shell with loaded configuration."""
    try:
        if runtime is None:
            runtime = build_runtime()
    except (ConfigError, UnsupportedPlatformError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if (
        not isinstance(runtime.session_control, SessionControl)
        or runtime.builtin_context.session_control is not runtime.session_control
    ):
        print("Error: Invalid session control ownership in runtime.", file=sys.stderr)
        return 1
    if is_session_marker_active() or runtime.session_control.active:
        print("Error: Nebula interactive shell is already active.", file=sys.stderr)
        return 1
    completion_engine = CompletionEngine(
        runtime.registry,
        alias_manager=runtime.alias_manager,
        native_catalog=native_catalog_for_platform(),
    )
    runtime.plugin_manager.register_completion_providers(completion_engine)
    shell = InteractiveShell(
        registry=runtime.registry,
        settings=runtime.settings,
        alias_manager=runtime.alias_manager,
        session_control=runtime.session_control,
        completion_engine=completion_engine,
    )
    context = runtime.builtin_context
    if context.write_out is None:
        context.write_out = shell._write_out
    if context.confirm is None:

        def _interactive_confirm(prompt: str) -> bool:
            try:
                answer = shell._read_line(prompt)
            except (EOFError, KeyboardInterrupt):
                return False
            return answer.strip().lower() in AFFIRMATIVE_ANSWERS

        context.confirm = _interactive_confirm
    return shell.run()
