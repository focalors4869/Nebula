"""Native CLI invocation interface for Nebula."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from nebula.commands.aliases.manager import AliasManager
from nebula.commands.builtin.session import is_session_marker_active
from nebula.configuration.schema import ConfigError
from nebula.core.parser import ParseError, parse_arguments
from nebula.core.registry import Command, CommandRegistry
from nebula.core.resolver import format_ambiguous_message
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.interfaces.interactive import run_interactive_shell
from nebula.runtime import Runtime, build_runtime
from nebula.security.confirmation import confirm_prompt
from nebula.utils.platform import UnsupportedPlatformError

EXIT_ERROR = 1
EXIT_USAGE_ERROR = 2


class CLIResolutionKind(StrEnum):
    """Outcome of matching a CLI first token against commands."""

    EXACT = "exact"
    PREFIX = "prefix"
    AMBIGUOUS = "ambiguous"
    NONE = "none"


@dataclass(frozen=True)
class CLICandidate:
    """A first-token candidate for the native CLI invocation."""

    name: str
    kind: str
    command: Command | None = None


@dataclass(frozen=True)
class CLIResolution:
    """Result of matching the first CLI token."""

    kind: CLIResolutionKind
    candidate: CLICandidate | None = None
    candidates: tuple[CLICandidate, ...] = ()


def _session_candidates(registry: CommandRegistry) -> tuple[CLICandidate, ...]:
    for command in registry.root_commands():
        if command.name.lower() == "nebula":
            return tuple(
                CLICandidate(child.name, "session", child) for child in command.children.values()
            )
    return ()


def resolve_cli_entry(token: str, registry: CommandRegistry) -> CLIResolution:
    """Match a CLI first token against registered roots and session commands."""
    if not token:
        return CLIResolution(CLIResolutionKind.NONE)

    candidates = [
        CLICandidate(command.name, "registered", command) for command in registry.root_commands()
    ]
    candidates.extend(_session_candidates(registry))

    lowered = token.lower()
    exact = tuple(candidate for candidate in candidates if candidate.name.lower() == lowered)
    if exact:
        if len(exact) == 1:
            return CLIResolution(CLIResolutionKind.EXACT, exact[0], exact)
        return CLIResolution(CLIResolutionKind.AMBIGUOUS, candidates=exact)

    prefix = tuple(
        candidate for candidate in candidates if candidate.name.lower().startswith(lowered)
    )
    if not prefix:
        return CLIResolution(CLIResolutionKind.NONE)
    if len(prefix) == 1:
        return CLIResolution(CLIResolutionKind.PREFIX, prefix[0], prefix)
    return CLIResolution(CLIResolutionKind.AMBIGUOUS, candidates=prefix)


def run_native_invocation(
    argv: Sequence[str],
    *,
    registry: CommandRegistry | None = None,
    settings: ExecutionSettings | None = None,
    alias_manager: AliasManager | None = None,
    runtime: Runtime | None = None,
) -> int:
    """Execute command arguments supplied to the native CLI."""
    try:
        if runtime is None:
            runtime = build_runtime(registry=registry)
    except (ConfigError, UnsupportedPlatformError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    _wire_update_callbacks(runtime)

    try:
        parsed = parse_arguments(argv)
    except ParseError:
        parsed = None

    if parsed is not None and not parsed.negated and parsed.tokens:
        resolution = resolve_cli_entry(parsed.tokens[0], runtime.registry)
        if resolution.kind is CLIResolutionKind.AMBIGUOUS:
            names = tuple(candidate.name for candidate in resolution.candidates)
            print(format_ambiguous_message(names), file=sys.stderr)
            return EXIT_USAGE_ERROR
        if resolution.candidate is not None and resolution.candidate.kind == "session":
            if len(parsed.tokens) > 1:
                print(
                    "Error: Invalid arguments.\nUsage: nebula enable",
                    file=sys.stderr,
                )
                return EXIT_USAGE_ERROR
            if is_session_marker_active():
                print(
                    "Error: Nebula interactive shell is already active.",
                    file=sys.stderr,
                )
                return EXIT_ERROR
            return run_interactive_shell(runtime=runtime)

    engine = ExecutionEngine(
        runtime.registry,
        settings=settings if settings is not None else runtime.settings,
        alias_manager=(alias_manager if alias_manager is not None else runtime.alias_manager),
    )
    return engine.execute_argv(argv).exit_code


def _wire_update_callbacks(runtime: Runtime) -> None:
    context = runtime.builtin_context
    if context.write_out is None:
        context.write_out = sys.stdout.write
    if context.confirm is None:

        def _cli_confirm(prompt: str) -> bool:
            return confirm_prompt(prompt, write=sys.stdout.write, read_line=input)

        context.confirm = _cli_confirm
