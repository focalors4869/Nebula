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
        "chmod",
        "chown",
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
        "touch",
    }
)

VERSION_QUERY_EXECUTABLES = frozenset(
    {"git", "node", "npm", "pip", "pip3", "py", "python", "python3"}
)

VERSION_QUERY_ARGUMENTS = frozenset({("--version",), ("-v",)})

SAFE_NATIVE_EXECUTABLES = frozenset(
    {
        "findstr",
        "hostname",
        "netstat",
        "nslookup",
        "ping",
        "systeminfo",
        "tasklist",
        "tracert",
        "where",
        "whoami",
    }
)
_SAFE_IPCONFIG_ARGUMENTS = frozenset({"/all", "/displaydns", "/?"})
_SAFE_ARP_ARGUMENTS = frozenset({"-a", "-g", "-v", "/?"})
_SAFE_SC_SUBCOMMANDS = frozenset({"query", "queryex", "/?"})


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
        if lowered_args[:1] == ("status",):
            return NativeRiskAssessment(RiskLevel.SAFE, "git status is read-only")

    if base == "reg" and lowered_args[:1] == ("delete",):
        return NativeRiskAssessment(RiskLevel.DANGEROUS, "Registry key deletion")

    if base in VERSION_QUERY_EXECUTABLES and lowered_args in VERSION_QUERY_ARGUMENTS:
        return NativeRiskAssessment(RiskLevel.SAFE, "Version query")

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

    if base in MODERATE_NATIVE_EXECUTABLES:
        return NativeRiskAssessment(
            RiskLevel.MODERATE,
            f"Executable may modify files or configuration: {base}",
        )

    return NativeRiskAssessment(RiskLevel.UNKNOWN, "Behavior is not understood by Nebula")
