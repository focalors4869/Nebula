"""Platform-aware native command catalog and token abbreviation.

Native commands are original operating-system executables. Each token is
resolved independently against the current context: the first token matches
catalog command names, and later tokens match known options/subcommands of the
resolved command. Unknown or non-keyword tokens are preserved as arguments.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from nebula.utils.platform import OperatingSystem, detect_operating_system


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
            lowered = keyword.casefold()
            if lowered in seen:
                raise ValueError(f"Duplicate native keyword: {keyword!r}")
            seen.add(lowered)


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


def _match_token(token: str, candidates: tuple[str, ...]) -> _MatchResult:
    if not token:
        return _MatchResult(NativeResolutionKind.NONE)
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

    def resolve(self, tokens: tuple[str, ...] | list[str]) -> NativeResolution:
        """Resolve native tokens against this catalog."""
        original = tuple(tokens)
        if not original:
            return NativeResolution(NativeResolutionKind.NONE, original)

        command_names = tuple(command.name for command in self._commands)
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
        spec = next(
            command
            for command in self._commands
            if command.name.casefold() == first_match.canonical.casefold()
        )
        resolved = [spec.name]
        for token in original[1:]:
            keyword_match = _match_token(token, spec.keywords)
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


def windows_native_catalog() -> NativeCommandCatalog:
    """Return native commands and known options for Windows."""
    return NativeCommandCatalog(
        (
            NativeCommandSpec(
                "arp",
                ("-a", "-d", "-g", "-N", "-s", "-v", "/?"),
                "Display or modify the ARP table.",
            ),
            NativeCommandSpec(
                "findstr",
                (
                    "/b",
                    "/e",
                    "/l",
                    "/r",
                    "/s",
                    "/i",
                    "/x",
                    "/v",
                    "/n",
                    "/m",
                    "/o",
                    "/p",
                    "/c:",
                    "/g:",
                    "/f:",
                    "/d:",
                    "/a:",
                    "/?",
                ),
                "Search for strings in files.",
            ),
            NativeCommandSpec("hostname", (), "Display the computer host name."),
            NativeCommandSpec(
                "ipconfig",
                (
                    "/all",
                    "/displaydns",
                    "/flushdns",
                    "/registerdns",
                    "/release",
                    "/release6",
                    "/renew",
                    "/renew6",
                    "/showclassid",
                    "/setclassid",
                    "/?",
                ),
                "Display Windows IP configuration.",
            ),
            NativeCommandSpec(
                "netstat",
                ("-a", "-b", "-e", "-f", "-n", "-o", "-p", "-r", "-s", "-t", "-v", "-x"),
                "Display network connections and statistics.",
            ),
            NativeCommandSpec(
                "nslookup",
                (
                    "-type=",
                    "-query=",
                    "-timeout=",
                    "-retry=",
                    "-port=",
                    "-vc",
                    "-d",
                    "-debug",
                    "-?",
                ),
                "Query DNS records.",
            ),
            NativeCommandSpec(
                "ping",
                ("-4", "-6", "-a", "-f", "-i", "-l", "-n", "-r", "-s", "-t", "-v", "-w", "/?"),
                "Send ICMP echo requests.",
            ),
            NativeCommandSpec(
                "route",
                ("print", "add", "delete", "change", "/?"),
                "Display or modify the IP routing table.",
            ),
            NativeCommandSpec(
                "sc",
                (
                    "query",
                    "queryex",
                    "start",
                    "stop",
                    "pause",
                    "continue",
                    "config",
                    "description",
                    "delete",
                    "create",
                    "failure",
                    "failureflag",
                    "getdisplayname",
                    "getkeyname",
                    "sdshow",
                    "sdset",
                    "qc",
                    "qdescription",
                    "qfailure",
                    "qfailureflag",
                    "qsidtype",
                    "qtriggerinfo",
                    "querylock",
                    "/?",
                ),
                "Manage Windows services.",
            ),
            NativeCommandSpec(
                "systeminfo",
                ("/fo", "/nh", "/s", "/u", "/p", "/?"),
                "Display system information.",
            ),
            NativeCommandSpec(
                "tasklist",
                ("/fi", "/fo", "/nh", "/s", "/svc", "/u", "/p", "/v", "/?"),
                "Display running processes.",
            ),
            NativeCommandSpec(
                "tracert",
                ("-4", "-6", "-d", "-h", "-j", "-w", "-R", "-S", "/?"),
                "Trace the route to a destination.",
            ),
            NativeCommandSpec(
                "where",
                ("/r", "/f", "/t", "/?"),
                "Locate files on the system.",
            ),
            NativeCommandSpec(
                "whoami",
                ("/all", "/groups", "/priv", "/fo", "/nh", "/user", "/?"),
                "Display the current user identity.",
            ),
        )
    )


def native_catalog_for_platform(
    platform: OperatingSystem | None = None,
) -> NativeCommandCatalog:
    """Return the native command catalog for a platform.

    Windows is implemented first; other platforms currently use an empty
    catalog so their native commands remain exact pass-through until their
    catalogs are added.
    """
    if platform is None:
        try:
            platform = detect_operating_system()
        except RuntimeError:
            return NativeCommandCatalog(())
    if platform is OperatingSystem.WINDOWS:
        return windows_native_catalog()
    return NativeCommandCatalog(())


__all__ = [
    "NativeCommandCatalog",
    "NativeCommandSpec",
    "NativeResolution",
    "NativeResolutionKind",
    "native_catalog_for_platform",
    "windows_native_catalog",
]
