from stub_adapter import StubAdapter, walk_commands

from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin.context import SessionControl
from nebula.core.registry import CommandRegistry
from nebula.security.risk import RiskLevel

EXPECTED_COMMAND_PATHS = {
    "network ip",
    "network dns",
    "network interfaces",
    "network ping",
    "network traceroute",
    "network arp",
    "network connections",
    "network route",
    "network resolve",
    "network wifi",
    "system info",
    "system cpu",
    "system memory",
    "system disk",
    "system uptime",
    "system services",
    "system logs",
    "file list",
    "file cd",
    "file mkdir",
    "file copy",
    "file move",
    "file delete",
    "file find",
    "file hash",
    "file tree",
    "mkdir",
    "process list",
    "process info",
    "process search",
    "process terminate",
    "security ports",
    "security firewall",
    "security diagnose",
    "security info",
    "dev git",
    "dev python",
    "dev node",
    "dev npm",
    "dev docker",
    "developer git",
    "developer python",
    "developer node",
    "developer npm",
    "developer docker",
    "custom commands",
    "custom aliases",
    "custom plugins",
    "config show",
    "config validate",
    "cd",
    "export",
    "set",
}


def build_registry():
    registry = CommandRegistry()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        timeout=5.0,
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    return registry


def test_all_seven_categories_are_registered():
    registry = build_registry()
    root_names = {command.name for command in registry.root_commands()}

    assert {
        "network",
        "system",
        "file",
        "process",
        "security",
        "dev",
        "developer",
        "custom",
    } <= root_names
    assert "mkdir" in root_names


def test_expected_builtin_commands_exist():
    registry = build_registry()
    paths = {" ".join(path) for path, _ in walk_commands(registry.root_commands())}

    assert EXPECTED_COMMAND_PATHS <= paths


def test_every_builtin_command_has_complete_metadata():
    registry = build_registry()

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
    registry = build_registry()
    commands = {
        " ".join(path): command for path, command in walk_commands(registry.root_commands())
    }

    for name in ("mkdir", "file mkdir"):
        metadata = commands[name].metadata
        assert metadata.risk_level is RiskLevel.MODERATE
        assert metadata.supports_negation is True
        assert metadata.inverse_risk_level is RiskLevel.DANGEROUS
        assert metadata.required_arguments == ("path",)


def test_dangerous_commands_are_marked_dangerous():
    registry = build_registry()
    commands = {
        " ".join(path): command for path, command in walk_commands(registry.root_commands())
    }

    assert commands["file delete"].metadata.risk_level is RiskLevel.DANGEROUS
    assert commands["process terminate"].metadata.risk_level is RiskLevel.DANGEROUS
    assert commands["file delete"].metadata.supports_negation is False
    assert commands["process terminate"].metadata.supports_negation is False


def test_developer_commands_require_confirmation():
    registry = build_registry()
    commands = {
        " ".join(path): command for path, command in walk_commands(registry.root_commands())
    }

    for tool in ("git", "python", "node", "npm", "docker"):
        assert commands[f"dev {tool}"].metadata.risk_level is RiskLevel.UNKNOWN
