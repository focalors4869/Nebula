"""Execution orchestration for Nebula commands."""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TextIO

from nebula.commands.aliases.manager import AliasManager
from nebula.core.parser import (
    ParsedCommand,
    ParseError,
    parse_arguments,
    parse_command_line,
)
from nebula.core.registry import Command, CommandRegistry
from nebula.core.resolver import (
    NEGATION_NOT_SUPPORTED_MESSAGE,
    CommandResolver,
    ResolutionResult,
    ResolutionStatus,
)
from nebula.core.tokenizer import TokenizationError
from nebula.execution.native import build_native_command
from nebula.execution.process import (
    ExecutableNotFoundError,
    ProcessCancelledError,
    ProcessExecutionError,
    run_process,
)
from nebula.security.confirmation import request_confirmation
from nebula.security.validator import (
    SecurityValidator,
    UnknownNativePolicy,
    ValidationDecision,
)
from nebula.utils.formatter import format_native_preview, format_resolved_preview

EXIT_SUCCESS = 0
EXIT_ERROR = 1
EXIT_USAGE_ERROR = 2
EXIT_TIMEOUT = 124
EXIT_NOT_FOUND = 127
EXIT_CANCELLED = 130

CONFIRMATION_PROMPT = "Continue? [y/N]: "

ANSI_RESET = "\x1b[0m"
ANSI_RED = "\x1b[31m"
ANSI_CYAN = "\x1b[36m"
ANSI_GREEN = "\x1b[32m"
ANSI_YELLOW = "\x1b[33m"


def _write_stream_text(stream: TextIO, text: str) -> None:
    """Write text, escaping only unencodable characters if the stream rejects them."""
    try:
        stream.write(text)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            safe_text = text.encode(encoding, errors="backslashreplace").decode(encoding)
        except LookupError:
            safe_text = text.encode("ascii", errors="backslashreplace").decode("ascii")
        stream.write(safe_text)


@dataclass(frozen=True)
class ExecutionSettings:
    """Configurable execution behavior."""

    timeout: float = 30.0
    unknown_native_policy: UnknownNativePolicy = UnknownNativePolicy.CONFIRM
    color: bool = False
    preview: bool = True

    def __post_init__(self) -> None:
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("timeout must be a finite number greater than zero")


@dataclass(frozen=True)
class CommandResult:
    """Structured return value supported from command handlers."""

    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class ExecutionOutcome:
    """Outcome of executing or rejecting a command."""

    exit_code: int
    timed_out: bool = False
    cancelled: bool = False
    declined: bool = False


class ExecutionEngine:
    """Resolve, validate, preview, confirm, and execute Nebula input."""

    def __init__(
        self,
        registry: CommandRegistry,
        *,
        settings: ExecutionSettings | None = None,
        validator: SecurityValidator | None = None,
        alias_manager: AliasManager | None = None,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        confirm: Callable[[str], bool] | None = None,
    ) -> None:
        self._registry = registry
        self._settings = settings or ExecutionSettings()
        self._validator = validator or SecurityValidator(self._settings.unknown_native_policy)
        self._resolver = CommandResolver(registry, alias_manager=alias_manager)
        self._stdout = stdout
        self._stderr = stderr
        self._confirm = confirm

    def execute_line(self, line: str) -> ExecutionOutcome:
        """Parse and execute a command line."""
        try:
            parsed = parse_command_line(line)
        except (ParseError, TokenizationError) as exc:
            self._write_err(f"Error: {exc}\n")
            return ExecutionOutcome(EXIT_USAGE_ERROR)
        return self._execute(parsed)

    def execute_argv(self, argv: Sequence[str]) -> ExecutionOutcome:
        """Parse and execute an already-tokenized argv list."""
        try:
            parsed = parse_arguments(argv)
        except ParseError as exc:
            self._write_err(f"Error: {exc}\n")
            return ExecutionOutcome(EXIT_USAGE_ERROR)
        return self._execute(parsed)

    def execute_parsed(self, parsed: ParsedCommand) -> ExecutionOutcome:
        """Execute an already-parsed command."""
        return self._execute(parsed)

    def _style(self, text: str, code: str) -> str:
        if not self._settings.color:
            return text
        return f"{code}{text}{ANSI_RESET}"

    def _write_out(self, text: str) -> None:
        stream = self._stdout if self._stdout is not None else sys.stdout
        _write_stream_text(stream, text)

    def _write_err(self, text: str) -> None:
        stream = self._stderr if self._stderr is not None else sys.stderr
        _write_stream_text(stream, self._style(text, ANSI_RED))

    def _confirm_action(self, warning: str) -> bool:
        if self._confirm is not None:
            return bool(self._confirm(warning))
        return request_confirmation(warning, write=self._write_out, read_line=input)

    def _execute(self, parsed: ParsedCommand) -> ExecutionOutcome:
        result = self._resolver.resolve(parsed)

        if result.status is ResolutionStatus.AMBIGUOUS:
            self._write_err(f"{result.message}\n")
            return ExecutionOutcome(EXIT_USAGE_ERROR)
        if result.status is ResolutionStatus.INCOMPLETE:
            self._write_err(f"{result.message}\n")
            return ExecutionOutcome(EXIT_USAGE_ERROR)
        if result.status is ResolutionStatus.NEGATION_NOT_SUPPORTED:
            self._write_err(f"{result.message}\n")
            return ExecutionOutcome(EXIT_ERROR)
        if result.status is ResolutionStatus.ALIAS_ERROR:
            self._write_err(f"{result.message}\n")
            return ExecutionOutcome(EXIT_ERROR)
        if result.status is ResolutionStatus.UNKNOWN:
            if parsed.negated:
                self._write_err(f"{NEGATION_NOT_SUPPORTED_MESSAGE}\n")
                return ExecutionOutcome(EXIT_ERROR)
            if result.path:
                self._write_err(f"{result.message}\n")
                return ExecutionOutcome(EXIT_NOT_FOUND)
            native_tokens = result.arguments if result.arguments else parsed.tokens
            return self._execute_native(native_tokens)

        return self._execute_registered(parsed, result)

    def _execute_registered(
        self,
        parsed: ParsedCommand,
        result: ResolutionResult,
    ) -> ExecutionOutcome:
        command = result.command
        if command is None:
            raise RuntimeError("Resolved command is missing")

        decision = self._validator.validate_registered(
            command,
            result.arguments,
            negated=parsed.negated,
        )
        if not decision.allowed:
            self._write_err(f"Error: {decision.reason}\n")
            return ExecutionOutcome(EXIT_ERROR)

        handler = self._select_handler(command, negated=parsed.negated)
        if handler is None:
            self._write_err("Error: Inverse operation is not available for this command.\n")
            return ExecutionOutcome(EXIT_ERROR)

        if self._settings.preview:
            preview = format_resolved_preview(
                result.path,
                result.arguments,
                negated=parsed.negated,
            )
            self._write_out(self._style(preview, ANSI_CYAN) + "\n")
        if not self._handle_confirmation(decision):
            return ExecutionOutcome(EXIT_ERROR, declined=True)

        self._write_out(self._style("Executing...", ANSI_GREEN) + "\n")
        try:
            handler_result = handler(*result.arguments)
        except ExecutableNotFoundError as exc:
            self._write_err(f"Error: {exc}\n")
            return ExecutionOutcome(EXIT_NOT_FOUND)
        except ProcessCancelledError:
            self._write_err("Execution cancelled.\n")
            return ExecutionOutcome(EXIT_CANCELLED, cancelled=True)
        except ProcessExecutionError as exc:
            self._write_err(f"Error: {exc}\n")
            return ExecutionOutcome(EXIT_ERROR)
        except KeyboardInterrupt:
            self._write_err("Execution cancelled.\n")
            return ExecutionOutcome(EXIT_CANCELLED, cancelled=True)
        except Exception as exc:
            self._write_err(f"Error: Command failed: {exc}\n")
            return ExecutionOutcome(EXIT_ERROR)

        return self._interpret_handler_result(handler_result)

    @staticmethod
    def _select_handler(
        command: Command,
        *,
        negated: bool,
    ) -> Callable[..., object] | None:
        if negated:
            return command.inverse_handler
        return command.handler

    def _interpret_handler_result(self, handler_result: object) -> ExecutionOutcome:
        if handler_result is None:
            return ExecutionOutcome(EXIT_SUCCESS)
        if isinstance(handler_result, str):
            if handler_result:
                self._write_out(handler_result)
            return ExecutionOutcome(EXIT_SUCCESS)
        if isinstance(handler_result, CommandResult):
            if handler_result.stdout:
                self._write_out(handler_result.stdout)
            if handler_result.stderr:
                self._write_err(handler_result.stderr)
            return ExecutionOutcome(handler_result.exit_code)
        if isinstance(handler_result, int) and not isinstance(handler_result, bool):
            return ExecutionOutcome(handler_result)
        self._write_err("Error: Unsupported command handler result.\n")
        return ExecutionOutcome(EXIT_ERROR)

    def _handle_confirmation(self, decision: ValidationDecision) -> bool:
        if not decision.requires_confirmation:
            return True
        return self._confirm_action(self._style(decision.warning, ANSI_YELLOW))

    def _execute_native(self, tokens: tuple[str, ...]) -> ExecutionOutcome:
        native = build_native_command(tokens)
        decision = self._validator.validate_native(native)
        if not decision.allowed:
            self._write_err(f"Error: {decision.reason}\n")
            return ExecutionOutcome(EXIT_ERROR)

        if self._settings.preview:
            preview = format_native_preview(native.executable, native.arguments)
            self._write_out(self._style(preview, ANSI_CYAN) + "\n")
        if not self._handle_confirmation(decision):
            return ExecutionOutcome(EXIT_ERROR, declined=True)

        self._write_out(self._style("Executing...", ANSI_GREEN) + "\n")
        try:
            process_result = run_process(
                [native.executable, *native.arguments],
                timeout=self._settings.timeout,
            )
        except ExecutableNotFoundError as exc:
            self._write_err(f"Error: {exc}\n")
            return ExecutionOutcome(EXIT_NOT_FOUND)
        except ProcessCancelledError:
            self._write_err("Execution cancelled.\n")
            return ExecutionOutcome(EXIT_CANCELLED, cancelled=True)
        except ProcessExecutionError as exc:
            self._write_err(f"Error: {exc}\n")
            return ExecutionOutcome(EXIT_ERROR)

        if process_result.stdout:
            self._write_out(process_result.stdout)
        if process_result.stderr:
            self._write_err(process_result.stderr)

        if process_result.timed_out:
            self._write_err(f"Error: Command timed out after {self._settings.timeout:g} seconds.\n")
            return ExecutionOutcome(EXIT_TIMEOUT, timed_out=True)

        return ExecutionOutcome(process_result.returncode)
