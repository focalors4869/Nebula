"""Alias definitions, validation, and lookup for Nebula."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from nebula.core.matcher import MatchKind, match_command
from nebula.core.parser import ParseError, parse_command_line
from nebula.core.registry import CommandRegistry
from nebula.core.tokenizer import TokenizationError

ALIAS_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
RESERVED_ALIAS_NAMES = frozenset({"no", "help", "exit", "alias", "nebula"})
RESERVED_ALIAS_TARGETS = frozenset({"no", "help", "exit", "alias", "nebula"})


class AliasError(ValueError):
    """Base error for alias operations."""


class AliasValidationError(AliasError):
    """Raised when an alias name or expansion is invalid."""


class AliasCollisionError(AliasError):
    """Raised when an alias duplicates or conflicts with another definition."""


class AliasCycleError(AliasError):
    """Raised when aliases form a circular chain."""


class AliasScope(StrEnum):
    """Scope at which an alias was defined."""

    GLOBAL = "global"
    PROJECT = "project"
    SESSION = "session"


_SCOPE_PRIORITY = {
    AliasScope.GLOBAL: 1,
    AliasScope.PROJECT: 2,
    AliasScope.SESSION: 3,
}


@dataclass(frozen=True)
class Alias:
    """An alias definition."""

    name: str
    expansion: str
    tokens: tuple[str, ...]
    scope: AliasScope = AliasScope.PROJECT


class AliasMatchKind(StrEnum):
    """Outcome of matching a token against alias names."""

    EXACT = "exact"
    UNIQUE = "unique"
    AMBIGUOUS = "ambiguous"
    NONE = "none"


@dataclass(frozen=True)
class AliasMatch:
    """Result of looking up an alias token."""

    kind: AliasMatchKind
    alias: Alias | None = None
    candidates: tuple[Alias, ...] = ()


class AliasManager:
    """Manage global, project, and session aliases with validation."""

    def __init__(
        self,
        registry: CommandRegistry | None = None,
        protected_names: Iterable[str] = (),
    ) -> None:
        self._aliases: dict[str, Alias] = {}
        self._registry = registry
        self._protected_names = {name.lower() for name in protected_names} | set(
            RESERVED_ALIAS_NAMES
        )

    def set_alias(
        self,
        name: str,
        expansion: str,
        *,
        scope: AliasScope = AliasScope.PROJECT,
    ) -> Alias:
        """Define an alias after validating its name, expansion, and cycles."""
        key = self._validate_name(name)
        tokens = self._parse_expansion(expansion)

        existing = self._aliases.get(key)
        if existing is not None:
            if existing.scope is scope:
                raise AliasCollisionError(f"Alias already defined: {name}")
            if _SCOPE_PRIORITY[scope] < _SCOPE_PRIORITY[existing.scope]:
                raise AliasCollisionError(
                    f"Alias {name} is defined in higher-precedence scope {existing.scope.value}"
                )

        alias = Alias(
            name=name,
            expansion=expansion.strip(),
            tokens=tokens,
            scope=scope,
        )
        tentative = dict(self._aliases)
        tentative[key] = alias
        self._validate_cycles(tentative)
        self._aliases = tentative
        return alias

    def remove_alias(self, name: str) -> bool:
        """Remove an alias by name. Return whether it existed."""
        if not isinstance(name, str):
            return False
        return self._aliases.pop(name.lower(), None) is not None

    def get_alias(self, name: str) -> Alias | None:
        """Return an alias by case-insensitive name."""
        return self._aliases.get(name.lower())

    def list_aliases(self) -> tuple[Alias, ...]:
        """Return aliases in definition order."""
        return tuple(self._aliases.values())

    def find(self, token: str) -> AliasMatch:
        """Match a token using exact match priority and strict prefix matching."""
        if not token:
            return AliasMatch(AliasMatchKind.NONE)

        lowered = token.lower()
        exact = self._aliases.get(lowered)
        if exact is not None:
            return AliasMatch(AliasMatchKind.EXACT, alias=exact)

        candidates = tuple(
            alias for alias in self._aliases.values() if alias.name.lower().startswith(lowered)
        )
        if not candidates:
            return AliasMatch(AliasMatchKind.NONE)
        if len(candidates) == 1:
            return AliasMatch(AliasMatchKind.UNIQUE, alias=candidates[0])
        return AliasMatch(AliasMatchKind.AMBIGUOUS, candidates=candidates)

    def _validate_name(self, name: str) -> str:
        if not isinstance(name, str) or not ALIAS_NAME_PATTERN.fullmatch(name):
            raise AliasValidationError(
                "Alias names must start with an alphanumeric character and contain "
                "only letters, numbers, '.', '_', and '-'."
            )
        lowered = name.lower()
        if lowered in self._protected_names:
            raise AliasCollisionError(f"Alias cannot replace protected command: {name}")
        if self._registry is not None:
            for command in self._registry.root_commands():
                if command.name.lower() == lowered:
                    raise AliasCollisionError(f"Alias cannot replace protected command: {name}")
        return lowered

    def _parse_expansion(self, expansion: str) -> tuple[str, ...]:
        if not isinstance(expansion, str) or not expansion.strip():
            raise AliasValidationError("Alias expansion must not be empty")
        try:
            parsed = parse_command_line(expansion)
        except (ParseError, TokenizationError) as exc:
            raise AliasValidationError(f"Invalid alias expansion: {exc}") from exc
        if parsed.negated:
            raise AliasValidationError("Alias expansion must not begin with 'no'")
        if parsed.tokens and parsed.tokens[0].lower() in RESERVED_ALIAS_TARGETS:
            raise AliasValidationError(
                f"Alias expansion cannot target reserved command: {parsed.tokens[0]}"
            )
        if self._registry is not None and parsed.tokens:
            match = match_command(parsed.tokens[0], self._registry.root_commands())
            if (
                match.kind in (MatchKind.EXACT, MatchKind.UNIQUE)
                and match.command is not None
                and match.command.name.lower() in RESERVED_ALIAS_TARGETS
            ):
                raise AliasValidationError(
                    f"Alias expansion cannot target reserved command: {match.command.name}"
                )
        return parsed.tokens

    @staticmethod
    def _validate_cycles(aliases: dict[str, Alias]) -> None:
        for key, alias in aliases.items():
            chain = [alias.name]
            seen = {key}
            current = alias
            while current.tokens:
                target_key = current.tokens[0].lower()
                target = aliases.get(target_key)
                if target is None:
                    break
                if target_key in seen:
                    chain.append(target.name)
                    raise AliasCycleError(f"Circular alias detected: {' -> '.join(chain)}")
                seen.add(target_key)
                chain.append(target.name)
                current = target
