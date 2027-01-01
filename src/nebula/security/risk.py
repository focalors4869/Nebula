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
        "nft",
        "parted",
        "pkill",
        "poweroff",
        "rd",
        "reboot",
        "rm",
        "rmdir",
        "sfdisk",
        "sgdisk",
        "shred",
        "shutdown",
        "sudo",
        "su",
        "taskkill",
        "tskill",
        "ufw",
        "unlink",
        "wipefs",
    }
)

MODERATE_NATIVE_EXECUTABLES = frozenset(
    {
        "attrib",
        "chgrp",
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
        "rsync",
        "touch",
        "truncate",
        "xcopy",
    }
)

VERSION_QUERY_EXECUTABLES = frozenset(
    {"git", "node", "npm", "pip", "pip3", "py", "python", "python3"}
)

VERSION_QUERY_ARGUMENTS = frozenset({("--version",), ("-v",)})

SAFE_NATIVE_EXECUTABLES = frozenset(
    {
        "cat",
        "cmp",
        "comp",
        "dmesg",
        "df",
        "diff",
        "dig",
        "driverquery",
        "du",
        "fc",
        "file",
        "findstr",
        "free",
        "getmac",
        "gpresult",
        "grep",
        "head",
        "host",
        "hostname",
        "id",
        "jq",
        "lsof",
        "ls",
        "lsblk",
        "mtr",
        "netstat",
        "nslookup",
        "pathping",
        "ping",
        "pwd",
        "qwinsta",
        "sensors",
        "sort",
        "ss",
        "stat",
        "systeminfo",
        "tail",
        "tasklist",
        "tr",
        "tracepath",
        "traceroute",
        "tracert",
        "tree",
        "uname",
        "uniq",
        "uptime",
        "w",
        "wc",
        "where",
        "who",
        "whoami",
        "whois",
        "yq",
    }
)
_SAFE_IPCONFIG_ARGUMENTS = frozenset({"/all", "/displaydns", "/?"})
_SAFE_ARP_ARGUMENTS = frozenset({"-a", "-e", "-g", "-n", "-v", "/?"})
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
    "apk": frozenset({"info", "list", "search"}),
    "apt": frozenset({"list", "policy", "search", "show"}),
    "apt-get": frozenset({"check", "source"}),
    "choco": frozenset({"info", "list", "outdated", "search"}),
    "dnf": frozenset({"check-update", "info", "list", "repolist", "search"}),
    "dpkg": frozenset({"-l", "-s", "--get-selections"}),
    "flatpak": frozenset({"info", "list", "search"}),
    "pacman": frozenset({"-q", "-qe", "-qi", "-ql", "-qs", "-ss"}),
    "rpm": frozenset({"-q", "-qa", "-qc", "-qd", "-qf", "-qi", "-ql"}),
    "snap": frozenset({"find", "info", "list", "version"}),
    "scoop": frozenset({"info", "list", "outdated", "search", "status"}),
    "winget": frozenset({"list", "search", "show"}),
    "yum": frozenset({"check-update", "info", "list", "repolist", "search"}),
}
_SAFE_NPM_QUERY_SUBCOMMANDS = frozenset({"explain", "list", "ls", "outdated", "show", "view"})
_SAFE_VERSION_PREFIXES = {
    "adb": frozenset({"version", "--version"}),
    "apk": frozenset({"--version"}),
    "apt": frozenset({"--version"}),
    "apt-get": frozenset({"--version"}),
    "cargo": frozenset({"--version"}),
    "choco": frozenset({"--version"}),
    "cmake": frozenset({"--version"}),
    "code": frozenset({"--list-extensions", "--version"}),
    "docker": frozenset({"version", "--version"}),
    "dotnet": frozenset({"--info", "--version"}),
    "ffmpeg": frozenset({"-version", "--version"}),
    "gh": frozenset({"--version"}),
    "go": frozenset({"version"}),
    "g++": frozenset({"--version"}),
    "gcc": frozenset({"--version"}),
    "gem": frozenset({"--version"}),
    "helm": frozenset({"version", "--version"}),
    "java": frozenset({"-version", "--version"}),
    "javac": frozenset({"-version", "--version"}),
    "kubectl": frozenset({"version"}),
    "journalctl": frozenset({"--version"}),
    "clang": frozenset({"--version"}),
    "dnf": frozenset({"--version"}),
    "flatpak": frozenset({"--version"}),
    "make": frozenset({"--version"}),
    "mysql": frozenset({"--version"}),
    "pacman": frozenset({"--version"}),
    "pnpm": frozenset({"--version"}),
    "podman": frozenset({"version", "--version"}),
    "psql": frozenset({"--version"}),
    "rustc": frozenset({"--version"}),
    "scoop": frozenset({"--version"}),
    "rpm": frozenset({"--version"}),
    "ruby": frozenset({"-v", "--version"}),
    "snap": frozenset({"--version"}),
    "sqlite3": frozenset({"-version", "--version"}),
    "systemctl": frozenset({"--version"}),
    "terraform": frozenset({"version", "--version"}),
    "timedatectl": frozenset({"--version"}),
    "yarn": frozenset({"--version"}),
    "yum": frozenset({"--version"}),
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

    if base == "find":
        if any(
            argument
            in {
                "-delete",
                "-exec",
                "-execdir",
                "-fls",
                "-fprint",
                "-fprint0",
                "-fprintf",
                "-ok",
                "-okdir",
            }
            for argument in lowered_args
        ):
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "find delete/exec action")
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only file search")

    if base == "journalctl":
        if any(
            argument.startswith("--vacuum")
            or argument in {"--flush", "--rotate", "--relinquish-var"}
            for argument in lowered_args
        ):
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "journal cleanup")
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only journal query")

    if base == "systemctl":
        command = next((arg for arg in lowered_args if not arg.startswith("-")), None)
        if command in {
            "halt",
            "hibernate",
            "kexec",
            "poweroff",
            "reboot",
            "soft-reboot",
            "suspend",
        }:
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "system power state change")
        if command in {
            "cat",
            "is-active",
            "is-enabled",
            "is-failed",
            "list-sockets",
            "list-timers",
            "list-unit-files",
            "list-units",
            "show",
            "status",
        }:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only systemd query")

    if base == "crontab":
        if "-r" in lowered_args or "--remove" in lowered_args:
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "crontab removal")
        if "-l" in lowered_args or "--list" in lowered_args:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only crontab listing")

    if base == "date":
        if any(arg in {"-s", "--set"} for arg in lowered_args):
            return NativeRiskAssessment(RiskLevel.DANGEROUS, "System clock modification")
        if not lowered_args or all(
            arg
            in {
                "-d",
                "-i",
                "-r",
                "-u",
                "-R",
                "--date",
                "--iso-8601",
                "--rfc-3339",
                "--utc",
                "--version",
                "--help",
            }
            or arg.startswith("+")
            for arg in lowered_args
        ):
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only date display")

    if base == "hostnamectl":
        command = next((arg for arg in lowered_args if not arg.startswith("-")), None)
        if command is None or command in {"show", "status"}:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only hostname query")

    if base == "timedatectl":
        command = next((arg for arg in lowered_args if not arg.startswith("-")), None)
        if command is None or command in {"list-timezones", "show", "status"}:
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only time configuration query")

    if base == "ip":
        if "exec" in lowered_args:
            return NativeRiskAssessment(RiskLevel.UNKNOWN, "ip exec runs another command")
        if not any(
            argument
            in {
                "add",
                "append",
                "change",
                "del",
                "delete",
                "flush",
                "prepend",
                "replace",
                "restore",
                "save",
                "set",
            }
            for argument in lowered_args
        ):
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only network configuration query")

    if base == "ifconfig":
        if (
            not lowered_args
            or lowered_args[0] in {"-a", "-s", "-v"}
            or (len(lowered_args) == 1 and not lowered_args[0].startswith("-"))
        ):
            return NativeRiskAssessment(RiskLevel.SAFE, "Read-only interface query")

    if base == "route" and all(
        argument in {"-C", "-e", "-ee", "-F", "-n", "-v", "-V", "--help", "--numeric", "--verbose"}
        for argument in lowered_args
    ):
        return NativeRiskAssessment(RiskLevel.SAFE, "Read-only route table query")

    if base == "rsync" and any(arg.startswith("--delete") for arg in lowered_args):
        return NativeRiskAssessment(RiskLevel.DANGEROUS, "rsync with deletion")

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
