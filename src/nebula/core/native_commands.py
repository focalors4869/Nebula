"""Platform-aware native command catalog and token abbreviation.

Native commands are original operating-system executables. Each token is
resolved independently against the current context: the first token matches
catalog command names, and later tokens match known options/subcommands of the
resolved command. Unknown or non-keyword tokens are preserved as arguments.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from nebula.core.native_catalog_data import WINDOWS_NATIVE_SPEC_DATA
from nebula.core.native_catalog_linux_data import (
    LINUX_NATIVE_SPEC_DATA,
    LINUX_SHARED_COMMAND_NAMES,
)
from nebula.core.native_catalog_shared_data import (
    SHARED_EXACT_ONLY_NAMES,
    SHARED_NATIVE_SPEC_DATA,
)
from nebula.utils.platform import OperatingSystem, detect_operating_system

_ORIGINAL_WHICH = shutil.which
_WHICH_CACHE: dict[tuple[str, str, str], str | None] = {}


class NativeResolutionKind(StrEnum):
    """Outcome of resolving native command tokens."""

    NONE = "none"
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class NativeCommandSpec:
    """Catalog entry for a native executable and its known option keywords."""

    name: str
    keywords: tuple[str, ...] = ()
    description: str = ""
    case_sensitive_keywords: bool = False
    prefix_match: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Native command name must not be empty.")
        if any(character.isspace() or character == "\x00" for character in self.name):
            raise ValueError("Native command name must not contain whitespace or NUL.")
        seen: set[str] = set()
        for keyword in self.keywords:
            if (
                not isinstance(keyword, str)
                or not keyword
                or any(character.isspace() or character == "\x00" for character in keyword)
            ):
                raise ValueError("Native command keywords must be non-empty tokens.")
            key = keyword if self.case_sensitive_keywords else keyword.casefold()
            if key in seen:
                raise ValueError(f"Duplicate native keyword: {keyword!r}")
            seen.add(key)


@dataclass(frozen=True)
class NativeResolution:
    """Resolution result for native command tokens."""

    kind: NativeResolutionKind
    tokens: tuple[str, ...]
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True)
class _MatchResult:
    kind: NativeResolutionKind
    canonical: str | None = None
    candidates: tuple[str, ...] = ()


def _match_token(
    token: str,
    candidates: tuple[str, ...],
    *,
    case_sensitive: bool = False,
) -> _MatchResult:
    if not token:
        return _MatchResult(NativeResolutionKind.NONE)
    if case_sensitive:
        for candidate in candidates:
            if candidate == token:
                return _MatchResult(NativeResolutionKind.RESOLVED, candidate)
        matches = tuple(candidate for candidate in candidates if candidate.startswith(token))
    else:
        lowered = token.casefold()
        for candidate in candidates:
            if candidate.casefold() == lowered:
                return _MatchResult(NativeResolutionKind.RESOLVED, candidate)
        matches = tuple(
            candidate for candidate in candidates if candidate.casefold().startswith(lowered)
        )
    if not matches:
        return _MatchResult(NativeResolutionKind.NONE)
    if len(matches) == 1:
        return _MatchResult(NativeResolutionKind.RESOLVED, matches[0])
    return _MatchResult(NativeResolutionKind.AMBIGUOUS, candidates=matches)


class NativeCommandCatalog:
    """Catalog of native commands and known contextual keywords."""

    def __init__(self, commands: tuple[NativeCommandSpec, ...] = ()) -> None:
        seen: set[str] = set()
        for command in commands:
            if not isinstance(command, NativeCommandSpec):
                raise TypeError("Catalog entries must be NativeCommandSpec instances.")
            lowered = command.name.casefold()
            if lowered in seen:
                raise ValueError(f"Duplicate native command: {command.name!r}")
            seen.add(lowered)
        self._commands = tuple(commands)

    @property
    def commands(self) -> tuple[NativeCommandSpec, ...]:
        return self._commands

    def get_spec(self, name: str) -> NativeCommandSpec | None:
        """Return the catalog spec for an exact command name, case-insensitively."""
        lowered = name.casefold()
        for command in self._commands:
            if command.name.casefold() == lowered:
                return command
        return None

    def resolve(self, tokens: tuple[str, ...] | list[str]) -> NativeResolution:
        """Resolve native tokens against this catalog."""
        original = tuple(tokens)
        if not original:
            return NativeResolution(NativeResolutionKind.NONE, original)

        exact_spec = self.get_spec(original[0])
        if exact_spec is not None:
            first_match = _MatchResult(NativeResolutionKind.RESOLVED, exact_spec.name)
        else:
            command_names = tuple(
                command.name for command in self._commands if command.prefix_match
            )
            first_match = _match_token(original[0], command_names)
        if first_match.kind is NativeResolutionKind.NONE:
            return NativeResolution(NativeResolutionKind.NONE, original)
        if first_match.kind is NativeResolutionKind.AMBIGUOUS:
            return NativeResolution(
                NativeResolutionKind.AMBIGUOUS,
                original,
                first_match.candidates,
            )
        assert first_match.canonical is not None
        spec = self.get_spec(first_match.canonical)
        assert spec is not None
        resolved = [spec.name]
        for token in original[1:]:
            keyword_match = _match_token(
                token,
                spec.keywords,
                case_sensitive=spec.case_sensitive_keywords,
            )
            if keyword_match.kind is NativeResolutionKind.RESOLVED:
                assert keyword_match.canonical is not None
                resolved.append(keyword_match.canonical)
            elif keyword_match.kind is NativeResolutionKind.AMBIGUOUS:
                return NativeResolution(
                    NativeResolutionKind.AMBIGUOUS,
                    original,
                    tuple(f"{spec.name} {candidate}" for candidate in keyword_match.candidates),
                )
            else:
                resolved.append(token)
        return NativeResolution(
            NativeResolutionKind.RESOLVED,
            tuple(resolved),
        )


def _append_shared_specs(specs: list[NativeCommandSpec]) -> None:
    existing = {spec.name.casefold() for spec in specs}
    for name, keywords, description in SHARED_NATIVE_SPEC_DATA:
        if name.casefold() in existing:
            continue
        specs.append(
            NativeCommandSpec(
                name,
                keywords,
                description,
                case_sensitive_keywords=True,
                prefix_match=name.casefold() not in SHARED_EXACT_ONLY_NAMES,
            )
        )
        existing.add(name.casefold())


def windows_native_catalog() -> NativeCommandCatalog:
    """Return the complete native catalog definitions for Windows."""
    specs = [
        NativeCommandSpec(name, keywords, description)
        for name, keywords, description in WINDOWS_NATIVE_SPEC_DATA
    ]
    _append_shared_specs(specs)
    specs.sort(key=lambda spec: spec.name.casefold())
    return NativeCommandCatalog(tuple(specs))


def linux_native_catalog() -> NativeCommandCatalog:
    """Return the complete native catalog definitions for Linux."""
    shared_specs = {
        name: (keywords, description)
        for name, keywords, description in WINDOWS_NATIVE_SPEC_DATA
        if name in LINUX_SHARED_COMMAND_NAMES
    }
    specs = [
        NativeCommandSpec(name, keywords, description, case_sensitive_keywords=True)
        for name, (keywords, description) in shared_specs.items()
    ]
    specs.extend(
        NativeCommandSpec(name, keywords, description, case_sensitive_keywords=True)
        for name, keywords, description in LINUX_NATIVE_SPEC_DATA
    )
    _append_shared_specs(specs)
    specs.sort(key=lambda spec: spec.name.casefold())
    return NativeCommandCatalog(tuple(specs))


def _cached_which(name: str) -> str | None:
    path_value = os.environ.get("PATH", "")
    pathext = os.environ.get("PATHEXT", "") if os.name == "nt" else ""
    key = (name, path_value, pathext)
    if key not in _WHICH_CACHE:
        _WHICH_CACHE[key] = shutil.which(name)
    return _WHICH_CACHE[key]


def available_native_catalog(
    catalog: NativeCommandCatalog,
    *,
    finder: Callable[[str], str | None] | None = None,
) -> NativeCommandCatalog:
    """Return only catalog entries whose executable is available on PATH."""
    if finder is not None:
        locate = finder
    elif shutil.which is not _ORIGINAL_WHICH:
        locate = shutil.which
    else:
        locate = _cached_which
    return NativeCommandCatalog(
        tuple(spec for spec in catalog.commands if locate(spec.name) is not None)
    )


def native_catalog_for_platform(
    platform: OperatingSystem | None = None,
) -> NativeCommandCatalog:
    """Return the available native command catalog for a platform.

    Returns only commands whose executable is present on PATH so help,
    completion, and resolution do not advertise unavailable tools. Windows and
    Linux catalogs are implemented; macOS currently uses an empty catalog.
    """
    if platform is None:
        try:
            platform = detect_operating_system()
        except RuntimeError:
            return NativeCommandCatalog(())
    if platform is OperatingSystem.WINDOWS:
        full = windows_native_catalog()
    elif platform is OperatingSystem.LINUX:
        full = linux_native_catalog()
    else:
        return NativeCommandCatalog(())
    return available_native_catalog(full)


__all__ = [
    "NativeCommandCatalog",
    "available_native_catalog",
    "NativeCommandSpec",
    "NativeResolution",
    "NativeResolutionKind",
    "linux_native_catalog",
    "native_catalog_for_platform",
    "windows_native_catalog",
]
