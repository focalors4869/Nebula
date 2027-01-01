"""Shared helpers for built-in command modules."""

from __future__ import annotations

from nebula.core.registry import CommandMetadata
from nebula.execution.executor import CommandResult
from nebula.security.risk import RiskLevel

ALL_OS = ("windows", "linux", "macos")


def make_metadata(
    description: str,
    usage: str,
    *,
    risk_level: RiskLevel,
    examples: tuple[str, ...],
    expected_output: str,
    arguments: tuple[str, ...] = (),
    required_arguments: tuple[str, ...] = (),
    supported_os: tuple[str, ...] = ALL_OS,
    supports_negation: bool = False,
    inverse_operation: str | None = None,
    inverse_risk_level: RiskLevel | None = None,
    requires_confirmation: bool = False,
) -> CommandMetadata:
    """Build complete command metadata for a built-in command."""
    return CommandMetadata(
        description=description,
        usage=usage,
        arguments=arguments,
        required_arguments=required_arguments,
        examples=examples,
        supported_os=supported_os,
        expected_output=expected_output,
        risk_level=risk_level,
        supports_negation=supports_negation,
        inverse_operation=inverse_operation,
        inverse_risk_level=inverse_risk_level,
        requires_confirmation=requires_confirmation,
    )


def usage_error(usage: str) -> CommandResult:
    """Return a standard usage error result."""
    return CommandResult(
        exit_code=2,
        stderr=f"Error: Invalid arguments.\nUsage: {usage}\n",
    )


def error_result(message: str, exit_code: int = 1) -> CommandResult:
    """Return a standard error result."""
    return CommandResult(exit_code=exit_code, stderr=f"Error: {message}\n")


def validate_target(value: str) -> str | None:
    """Validate a host/target value and return an error message if invalid."""
    if not value:
        return "Target must not be empty."
    if value.startswith(("-", "/")):
        return "Target must not start with '-' or '/'."
    if any(char.isspace() for char in value):
        return "Target must not contain whitespace."
    if "\x00" in value:
        return "Target must not contain NUL characters."
    if len(value) > 253:
        return "Target is too long."
    return None


def parse_pid(value: str) -> int | None:
    """Parse a positive integer process ID."""
    if not value.isdigit():
        return None
    pid = int(value)
    return pid if pid > 0 else None
