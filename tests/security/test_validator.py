from nebula.core.registry import Command, CommandMetadata
from nebula.execution.native import NativeCommand
from nebula.security.risk import RiskLevel
from nebula.security.validator import (
    DANGEROUS_WARNING,
    UNKNOWN_NATIVE_WARNING,
    UNKNOWN_REGISTERED_WARNING,
    SecurityValidator,
    UnknownNativePolicy,
)


def make_command(metadata):
    return Command(name="test", handler=lambda *args: None, metadata=metadata)


def test_safe_registered_command_is_allowed_without_confirmation():
    command = make_command(CommandMetadata(risk_level=RiskLevel.SAFE))

    decision = SecurityValidator().validate_registered(command, ("arg",))

    assert decision.allowed is True
    assert decision.risk_level is RiskLevel.SAFE
    assert decision.requires_confirmation is False


def test_dangerous_registered_command_requires_confirmation():
    command = make_command(CommandMetadata(risk_level=RiskLevel.DANGEROUS))

    decision = SecurityValidator().validate_registered(command, ())

    assert decision.allowed is True
    assert decision.requires_confirmation is True
    assert decision.warning == DANGEROUS_WARNING


def test_unknown_registered_command_requires_confirmation():
    command = make_command(CommandMetadata())

    decision = SecurityValidator().validate_registered(command, ())

    assert decision.allowed is True
    assert decision.requires_confirmation is True
    assert decision.warning == UNKNOWN_REGISTERED_WARNING


def test_confirmation_flag_requires_confirmation_for_safe_command():
    command = make_command(CommandMetadata(risk_level=RiskLevel.SAFE, requires_confirmation=True))

    decision = SecurityValidator().validate_registered(command, ())

    assert decision.requires_confirmation is True


def test_missing_required_arguments_are_rejected():
    command = make_command(
        CommandMetadata(
            risk_level=RiskLevel.SAFE,
            required_arguments=("path", "name"),
        )
    )

    decision = SecurityValidator().validate_registered(command, ("only-one",))

    assert decision.allowed is False
    assert "name" in decision.reason


def test_nul_in_registered_arguments_is_rejected():
    command = make_command(CommandMetadata(risk_level=RiskLevel.SAFE))

    decision = SecurityValidator().validate_registered(command, ("bad\x00arg",))

    assert decision.allowed is False


def test_dangerous_native_command_requires_confirmation():
    decision = SecurityValidator().validate_native(NativeCommand("rm", ("-rf", "x")))

    assert decision.allowed is True
    assert decision.risk_level is RiskLevel.DANGEROUS
    assert decision.requires_confirmation is True
    assert decision.warning == DANGEROUS_WARNING


def test_safe_native_command_requires_no_confirmation():
    decision = SecurityValidator().validate_native(NativeCommand("python", ("--version",)))

    assert decision.allowed is True
    assert decision.risk_level is RiskLevel.SAFE
    assert decision.requires_confirmation is False


def test_moderate_native_command_requires_no_confirmation():
    decision = SecurityValidator().validate_native(NativeCommand("mkdir", ("cli",)))

    assert decision.allowed is True
    assert decision.risk_level is RiskLevel.MODERATE
    assert decision.requires_confirmation is False


def test_unknown_native_command_confirm_policy():
    decision = SecurityValidator().validate_native(NativeCommand("mystery", ()))

    assert decision.allowed is True
    assert decision.requires_confirmation is True
    assert decision.warning == UNKNOWN_NATIVE_WARNING


def test_unknown_native_command_allow_policy():
    validator = SecurityValidator(UnknownNativePolicy.ALLOW)

    decision = validator.validate_native(NativeCommand("mystery", ()))

    assert decision.allowed is True
    assert decision.requires_confirmation is False


def test_unknown_native_command_deny_policy():
    validator = SecurityValidator(UnknownNativePolicy.DENY)

    decision = validator.validate_native(NativeCommand("mystery", ()))

    assert decision.allowed is False
    assert "denied" in decision.reason


def test_dangerous_native_command_requires_confirmation_even_under_allow_policy():
    validator = SecurityValidator(UnknownNativePolicy.ALLOW)

    decision = validator.validate_native(NativeCommand("rm", ("x",)))

    assert decision.requires_confirmation is True


def test_nul_in_native_arguments_is_rejected():
    decision = SecurityValidator().validate_native(NativeCommand("python", ("a\x00b",)))

    assert decision.allowed is False
