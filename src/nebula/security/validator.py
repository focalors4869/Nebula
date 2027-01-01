"""Security validation and policy decisions for Nebula commands."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from nebula.core.registry import Command
from nebula.execution.native import NativeCommand
from nebula.security.risk import RiskLevel, classify_native_command

DANGEROUS_WARNING = "WARNING: This operation may permanently delete data or change system state."
UNKNOWN_NATIVE_WARNING = (
    "WARNING: Unknown native command; its behavior is not understood by Nebula."
)
UNKNOWN_REGISTERED_WARNING = "WARNING: The risk level of this operation is unknown."


class UnknownNativePolicy(StrEnum):
    """Policy for native commands whose behavior is not understood."""

    CONFIRM = "confirm"
    ALLOW = "allow"
    DENY = "deny"


@dataclass(frozen=True)
class ValidationDecision:
    """Result of validating a command before execution."""

    allowed: bool
    risk_level: RiskLevel
    requires_confirmation: bool = False
    warning: str = ""
    reason: str = ""


class SecurityValidator:
    """Validate registered and native commands against the security policy."""

    def __init__(
        self,
        unknown_native_policy: UnknownNativePolicy = UnknownNativePolicy.CONFIRM,
    ) -> None:
        self._unknown_native_policy = unknown_native_policy

    def validate_registered(
        self,
        command: Command,
        arguments: Sequence[str],
        *,
        negated: bool = False,
    ) -> ValidationDecision:
        """Validate a registered Nebula command invocation."""
        effective_risk = command.metadata.risk_level
        if negated and command.metadata.inverse_risk_level is not None:
            effective_risk = command.metadata.inverse_risk_level

        if any("\x00" in argument for argument in arguments):
            return ValidationDecision(
                allowed=False,
                risk_level=effective_risk,
                reason="Arguments must not contain NUL characters.",
            )

        required = command.metadata.required_arguments
        if len(arguments) < len(required):
            missing = ", ".join(required[len(arguments) :])
            return ValidationDecision(
                allowed=False,
                risk_level=effective_risk,
                reason=f"Missing required argument(s): {missing}",
            )

        requires_confirmation = command.metadata.requires_confirmation or effective_risk in (
            RiskLevel.DANGEROUS,
            RiskLevel.UNKNOWN,
        )
        warning = ""
        if requires_confirmation:
            warning = (
                UNKNOWN_REGISTERED_WARNING
                if effective_risk is RiskLevel.UNKNOWN
                else DANGEROUS_WARNING
            )

        return ValidationDecision(
            allowed=True,
            risk_level=effective_risk,
            requires_confirmation=requires_confirmation,
            warning=warning,
        )

    def validate_native(self, command: NativeCommand) -> ValidationDecision:
        """Validate a native command invocation."""
        if (
            not command.executable
            or "\x00" in command.executable
            or any("\x00" in argument for argument in command.arguments)
        ):
            return ValidationDecision(
                allowed=False,
                risk_level=RiskLevel.UNKNOWN,
                reason="Commands and arguments must not be empty or contain NUL characters.",
            )

        assessment = classify_native_command(command.executable, command.arguments)

        if assessment.risk_level is RiskLevel.DANGEROUS:
            return ValidationDecision(
                allowed=True,
                risk_level=assessment.risk_level,
                requires_confirmation=True,
                warning=DANGEROUS_WARNING,
            )

        if assessment.risk_level is RiskLevel.UNKNOWN:
            if self._unknown_native_policy is UnknownNativePolicy.DENY:
                return ValidationDecision(
                    allowed=False,
                    risk_level=assessment.risk_level,
                    reason="Unknown native commands are denied by the configured security policy.",
                )
            if self._unknown_native_policy is UnknownNativePolicy.CONFIRM:
                return ValidationDecision(
                    allowed=True,
                    risk_level=assessment.risk_level,
                    requires_confirmation=True,
                    warning=UNKNOWN_NATIVE_WARNING,
                )

        return ValidationDecision(
            allowed=True,
            risk_level=assessment.risk_level,
            requires_confirmation=False,
        )
