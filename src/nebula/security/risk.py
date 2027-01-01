"""Risk level definitions and native command classification for Nebula."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class RiskLevel(StrEnum):
    """Risk classification for Nebula commands."""

    SAFE = "SAFE"
    MODERATE = "MODERATE"
    DANGEROUS = "DANGEROUS"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class NativeRiskAssessment:
    """Risk assessment for a native executable invocation."""

    risk_level: RiskLevel
    reason: str = ""


DANGEROUS_NATIVE_EXECUTABLES = frozenset(
    {
        "bcdedit",
        "del",
        "diskpart",
        "dd",
        "erase",
        "fdisk",
        "firewall-cmd",
        "format",
        "halt",
        "ip6tables",
        "iptables",
        "kill",
        "killall",
        "logoff",
        "mkfs",
        "pkill",
        "poweroff",
        "rd",
        "reboot",
        "rm",
        "rmdir",
        "shred",
        "shutdown",
        "taskkill",
        "tskill",
        "ufw",
        "unlink",
    }
)

MODERATE_NATIVE_EXECUTABLES = frozenset(
    {
        "attrib",
        "chmod",
        "chown",
        "compact",
        "copy",
        "cp",
        "ln",
        "link",
        "md",
        "mkdir",
        "mklink",
        "move",
        "mv",
        "ren",
        "rename",
        "robocopy",
        "touch",
        "xcopy",
    }
)

VERSION_QUERY_EXECUTABLES = frozenset(
    {"git", "node", "npm", "pip", "pip3", "py", "python", "python3"}
)

VERSION_QUERY_ARGUMENTS = frozenset({("--version",), ("-v",)})

SAFE_NATIVE_EXECUTABLES = frozenset(
    {
        "comp",
        "driverquery",
        "fc",
        "findstr",
        "getmac",
        "gpresult",
        "hostname",
        "netstat",
        "nslookup",
        "pathping",
        "ping",
        "qwinsta",
        "systeminfo",
        "tasklist",
        "tracert",
        "tree",
        "where",
        "whoami",
    }
)
_SAFE_IPCONFIG_ARGUMENTS = frozenset({"/all", "/displaydns", "/?"})
_SAFE_ARP_ARGUMENTS = frozenset({"-a", "-g", "-v", "/?"})
_SAFE_SC_SUBCOMMANDS = frozenset({"query", "queryex", "/?"})
_SAFE_GIT_SUBCOMMANDS = frozenset(
    {
        "blame",
        "describe",
        "diff",
        "grep",
        "log",
        "ls-files",
        "rev-parse",
        "shortlog",
        "show",
        "status",
    }
)
_SAFE_DOCKER_SUBCOMMANDS = frozenset(
    {"images", "info", "inspect", "logs", "ps", "search", "stats", "top", "version"}
)
_SAFE_KUBECTL_SUBCOMMANDS = frozenset(
    {
        "api-resources",
        "api-versions",
        "cluster-info",
        "describe",
        "explain",
        "get",
        "logs",
        "top",
        "version",
    }
)
_SAFE_PACKAGE_QUERY_SUBCOMMANDS = {
    "choco": frozenset({"info", "list", "outdated", "search"}),
    "scoop": frozenset({"info", "list", "outdated", "search", "status"}),
    "winget": frozenset({"list", "search", "show"}),
}
_SAFE_NPM_QUERY_SUBCOMMANDS = frozenset({"explain", "list", "ls", "outdated", "show", "view"})
_SAFE_VERSION_PREFIXES = {
    "adb": frozenset({"version", "--version"}),
    "cargo": frozenset({"--version"}),
    "choco": frozenset({"--version"}),
    "cmake": frozenset({"--version"}),
    "code": frozenset({"--list-extensions", "--version"}),
    "docker": frozenset({"version", "--version"}),
    "dotnet": frozenset({"--info", "--version"}),
    "ffmpeg": frozenset({"-version", "--version"}),
    "gh": frozenset({"--version"}),
    "go": frozenset({"version"}),
    "java": frozenset({"-version", "--version"}),
    "javac": frozenset({"-version", "--version"}),
    "kubectl": frozenset({"version"}),
    "make": frozenset({"--version"}),
    "mysql": frozenset({"--version"}),
    "pnpm": frozenset({"--version"}),
    "psql": frozenset({"--version"}),
    "rustc": frozenset({"--version"}),
    "scoop": frozenset({"--version"}),
    "sqlite3": frozenset({"-version", "--version"}),
    "yarn": frozenset({"--version"}),
}
_CHKDSK_MUTATING_ARGUMENTS = frozenset({"/b", "/f", "/offlinescanandfix", "/r", "/spotfix", "/x"})
_DANGEROUS_VSSADMIN_SUBCOMMANDS = frozenset({"delete", "resize"})


def _normalize_executable(executable: str) -> str:
    name = executable.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for suffix in (".exe", ".cmd", ".bat", ".com"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def classify_native_command(executable: str, arguments: Sequence[str]) -> NativeRiskAssessment:
    """Classify a native command using command-specific rules."""
    base = _normalize_executable(executable)
    lowered_args = tuple(argument.lower() for argument in arguments)

    if base in DANGEROUS_NATIVE_EXECUTABLES:
        return NativeRiskAssessment(
            RiskLevel.DANGEROUS,
            f"Executable is classified as dangerous: {base}",
        )

    if base == "git":
        if "reset" in lowered_args and "--hard" in lowered_args:
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "git reset --hard discards changes")
        if lowered_args[:1] == ("clean",) and any(
            argument == "--force"
            or (argument.startswith("-") and not argument.startswith("--") and "f" in argument[1:])
            for argument in lowered_args[1:]
        ):
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "git clean with force deletes files")
        if lowered_args[:1] and lowered_args[0] in _SAFE_GIT_SUBCOMMANDS:
            return NativeRiskAssessment(RiskLevel.SAFE, f"Read-only git command: {lowered_args[0]}")

    if base == "reg" and lowered_args[:1] == ("delete",):
        return NativeRiskAssessment(RiskLevel.DANGEROUS, "Registry key deletion")

    if base == "robocopy" and any(
        argument in {"/mir", "/move", "/purge"} for argument in lowered_args
    ):
        return NativeRiskAssessment(RiskLevel.DANGEROUS, "robocopy mirror/move/purge deletes files")

    if base == "chkdsk" and any(
        argument in _CHKDSK_MUTATING_ARGUMENTS for argument in lowered_args
    ):
        return NativeRiskAssessment(RiskLevel.DANGEROUS, "chkdsk repair options modify the disk")

    if base == "vssadmin":
        if lowered_args[:1] == ("list",):
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only shadow copy query")
        if lowered_args[:1] and lowered_args[0] in _DANGEROUS_VSSADMIN_SUBCOMMANDS:
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "Shadow copy modification")

    if base in VERSION_QUERY_EXECUTABLES and lowered_args in VERSION_QUERY_ARGUMENTS:
        return NativeRiskAssessment(RiskLevel.SAFE, "Version query")

    if (
        base in _SAFE_VERSION_PREFIXES
        and lowered_args
        and lowered_args[0] in _SAFE_VERSION_PREFIXES[base]
    ):
        return NativeRiskAssessment(RiskLevel.SAFE, "Version or read-only query")

    if base in SAFE_NATIVE_EXECUTABLES:
        return NativeRiskAssessment(RiskLevel.SAFE, f"Read-only native command: {base}")

    if base == "ipconfig" and all(
        argument in _SAFE_IPCONFIG_ARGUMENTS for argument in lowered_args
    ):
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only IP configuration query")

    if base == "arp" and all(argument in _SAFE_ARP_ARGUMENTS for argument in lowered_args):
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only ARP table query")

    if base == "route" and lowered_args[:1] == ("print",):
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only route table query")

    if base == "sc" and lowered_args[:1] and lowered_args[0] in _SAFE_SC_SUBCOMMANDS:
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only service query")

    if base == "nbtstat" and lowered_args and lowered_args[0] in {"-c", "-n", "/?"}:
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only NetBIOS query")

    if base == "docker" and lowered_args[:1] and lowered_args[0] in _SAFE_DOCKER_SUBCOMMANDS:
        return NativeRiskAssessment(RiskLevel.SAFE, f"Read-only docker command: {lowered_args[0]}")

    if base == "kubectl" and lowered_args[:1] and lowered_args[0] in _SAFE_KUBECTL_SUBCOMMANDS:
        return NativeRiskAssessment(RiskLevel.SAFE, f"Read-only kubectl command: {lowered_args[0]}")

    if base in _SAFE_PACKAGE_QUERY_SUBCOMMANDS and lowered_args[:1]:
        if lowered_args[0] in _SAFE_PACKAGE_QUERY_SUBCOMMANDS[base]:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only package query")

    if base in {"npm", "pnpm", "yarn"} and lowered_args[:1]:
        if lowered_args[0] in _SAFE_NPM_QUERY_SUBCOMMANDS or (
            base == "yarn" and lowered_args[0] in {"info", "why"}
        ):
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only package query")

    if base in {"pip", "pip3"} and lowered_args[:1]:
        if lowered_args[0] in {"check", "freeze", "list", "show"}:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only pip query")

    if base == "gh":
        if lowered_args[:1] in {("status",), ("--version",), ("-v",)}:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only GitHub CLI query")
        if (
            len(lowered_args) >= 2
            and lowered_args[0]
            in {"auth", "gist", "issue", "pr", "release", "repo", "run", "workflow"}
            and lowered_args[1] in {"checks", "list", "status", "view"}
        ):
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only GitHub CLI query")

    if base in MODERATE_NATIVE_EXECUTABLES:
        return NativeRiskAssessment(
            RiskLevel.MODERATE,
            f"Executable may modify files or configuration: {base}",
        )

    return NativeRiskAssessment(RiskLevel.UNKNOWN, "Behavior is not understood by Nebula")
