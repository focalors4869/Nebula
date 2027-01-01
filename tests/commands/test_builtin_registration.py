from stub_adapter import build_builtin_engine, walk_commands

from nebula.security.risk import RiskLevel

EXPECTED_COMMAND_PATHS = {
    "mkdir",
    "cd",
    "export",
    "set",
    "nebula enable",
    "update",
}

REMOVED_WRAPPER_ROOTS = {
    "network",
    "system",
    "file",
    "process",
    "security",
    "dev",
    "developer",
    "custom",
    "config",
}


def test_only_framework_commands_are_registered():
    _, _, _, context, _ = build_builtin_engine()
    registry = context.registry
    paths = {" ".join(path) for path, _ in walk_commands(registry.root_commands())}
    root_names = {command.name for command in registry.root_commands()}

    assert paths == EXPECTED_COMMAND_PATHS
    assert not (root_names & REMOVED_WRAPPER_ROOTS)


def test_every_framework_command_has_complete_metadata():
    _, _, _, context, _ = build_builtin_engine()
    registry = context.registry

    for path, command in walk_commands(registry.root_commands()):
        metadata = command.metadata
        label = " ".join(path)
        assert metadata.description, label
        assert metadata.usage, label
        assert metadata.arguments, label
        assert metadata.examples, label
        assert metadata.supported_os, label
        assert set(metadata.supported_os) <= {"windows", "linux", "macos"}, label
        assert isinstance(metadata.risk_level, RiskLevel), label
        assert isinstance(metadata.supports_negation, bool), label
        assert metadata.expected_output, label
        if metadata.supports_negation:
            assert metadata.inverse_operation, label
            assert callable(command.inverse_handler), label


def test_mkdir_negation_has_dangerous_inverse_risk():
    _, _, _, context, _ = build_builtin_engine()
    commands = {
        " ".join(path): command for path, command in walk_commands(context.registry.root_commands())
    }

    metadata = commands["mkdir"].metadata
    assert metadata.risk_level is RiskLevel.MODERATE
    assert metadata.supports_negation is True
    assert metadata.inverse_risk_level is RiskLevel.DANGEROUS
    assert metadata.required_arguments == ("path",)
