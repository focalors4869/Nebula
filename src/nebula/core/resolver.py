"""Command resolution engine for Nebula."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from nebula.commands.aliases.manager import AliasManager, AliasMatchKind
from nebula.core.matcher import MatchKind, match_command
from nebula.core.parser import ParsedCommand
from nebula.core.registry import Command, CommandRegistry

NEGATION_NOT_SUPPORTED_MESSAGE = "Error: Negation is not supported for this command."
AMBIGUOUS_COMMAND_HINT = "Please specify the command."


def format_ambiguous_message(candidates: Sequence[str]) -> str:
    """Format an ambiguous command message with deterministic candidates."""
    lines = ["Ambiguous command:"]
    lines.extend(f"  {candidate}" for candidate in candidates)
    lines.extend(("", AMBIGUOUS_COMMAND_HINT))
    return "\n".join(lines)


class ResolutionStatus(StrEnum):
    """Outcome of resolving parsed input."""

    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"
    INCOMPLETE = "incomplete"
    NEGATION_NOT_SUPPORTED = "negation_not_supported"
    ALIAS_ERROR = "alias_error"


@dataclass(frozen=True)
class ResolutionResult:
    """Structured result returned by the command resolver."""

    status: ResolutionStatus
    negated: bool = False
    path: tuple[str, ...] = ()
    arguments: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()
    command: Command | None = field(default=None, repr=False)
    message: str = ""


class CommandResolver:
    """Resolve parsed input against registered commands and aliases."""

    def __init__(
        self,
        registry: CommandRegistry,
        alias_manager: AliasManager | None = None,
    ) -> None:
        self._registry = registry
        self._alias_manager = alias_manager

    def resolve(self, parsed: ParsedCommand) -> ResolutionResult:
        """Resolve a parsed command line.

        Registered commands are resolved first, then aliases, then (if no
        alias matches) the result is returned as unknown so the caller may
        evaluate native pass-through. Alias expansion re-runs normal
        resolution and preserves the negation flag.
        """
        if not parsed.tokens:
            raise ValueError("ParsedCommand must contain at least one command token")

        tokens = tuple(parsed.tokens)
        alias_visited: set[str] = set()
        alias_chain: list[str] = []

        while True:
            result = self._resolve_tokens(tokens, negated=parsed.negated)
            if result.status is not ResolutionStatus.UNKNOWN or result.path:
                return result
            if self._alias_manager is None:
                return result

            match = self._alias_manager.find(tokens[0])
            if match.kind is AliasMatchKind.NONE:
                return result
            if match.kind is AliasMatchKind.AMBIGUOUS:
                candidates = tuple(alias.name for alias in match.candidates)
                return ResolutionResult(
                    status=ResolutionStatus.AMBIGUOUS,
                    negated=parsed.negated,
                    arguments=tuple(tokens[1:]),
                    candidates=candidates,
                    message=format_ambiguous_message(candidates),
                )

            alias = match.alias
            if alias is None:
                return result
            key = alias.name.lower()
            if key in alias_visited:
                chain = " -> ".join((*alias_chain, alias.name))
                return ResolutionResult(
                    status=ResolutionStatus.ALIAS_ERROR,
                    negated=parsed.negated,
                    arguments=tuple(tokens),
                    message=f"Error: Circular alias detected: {chain}",
                )
            alias_visited.add(key)
            alias_chain.append(alias.name)
            tokens = (*alias.tokens, *tokens[1:])

    def _resolve_tokens(
        self,
        tokens: tuple[str, ...],
        *,
        negated: bool,
    ) -> ResolutionResult:
        children = self._registry.root_commands()
        resolved_path: list[str] = []
        node: Command | None = None
        index = 0
        arguments: tuple[str, ...] = ()

        while index < len(tokens):
            token = tokens[index]
            match = match_command(token, children)

            if match.kind in (MatchKind.EXACT, MatchKind.UNIQUE):
                if match.command is None:
                    raise RuntimeError("Matcher returned no command for a match")
                node = match.command
                resolved_path.append(node.name)
                index += 1
                if node.children:
                    children = tuple(node.children.values())
                    continue
                arguments = tuple(tokens[index:])
                break

            if match.kind is MatchKind.AMBIGUOUS:
                candidates = tuple(
                    " ".join((*resolved_path, candidate.name)) for candidate in match.candidates
                )
                return ResolutionResult(
                    status=ResolutionStatus.AMBIGUOUS,
                    negated=negated,
                    path=tuple(resolved_path),
                    arguments=tuple(tokens[index:]),
                    candidates=candidates,
                    message=format_ambiguous_message(candidates),
                )

            attempted = " ".join((*resolved_path, token))
            return ResolutionResult(
                status=ResolutionStatus.UNKNOWN,
                negated=negated,
                path=tuple(resolved_path),
                arguments=tuple(tokens[index:]),
                message=f"Unknown command: {attempted}",
            )

        if node is None:
            raise RuntimeError("Resolution failed to identify a command")

        path = tuple(resolved_path)
        if node.children:
            candidates = tuple(
                " ".join((*resolved_path, child.name)) for child in node.children.values()
            )
            message = f"Incomplete command: {' '.join(path)}\nAvailable subcommands:\n" + "\n".join(
                f"  {candidate}" for candidate in candidates
            )
            return ResolutionResult(
                status=ResolutionStatus.INCOMPLETE,
                negated=negated,
                path=path,
                candidates=candidates,
                message=message,
            )

        if negated and not node.metadata.supports_negation:
            return ResolutionResult(
                status=ResolutionStatus.NEGATION_NOT_SUPPORTED,
                negated=True,
                path=path,
                arguments=arguments,
                command=node,
                message=NEGATION_NOT_SUPPORTED_MESSAGE,
            )

        return ResolutionResult(
            status=ResolutionStatus.RESOLVED,
            negated=negated,
            path=path,
            arguments=arguments,
            command=node,
        )
