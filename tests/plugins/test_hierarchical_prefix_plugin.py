from io import StringIO

from nebula.core.completion import CompletionEngine
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.plugins.manager import PluginManager, PluginStatus
from nebula.utils.platform import OperatingSystem

PLUGIN_CODE = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel


def register(context):
    context.register_command(
        "network hello",
        lambda *args: "hello:" + repr(args) + "\\n",
        metadata=CommandMetadata(description="Plugin hello", risk_level=RiskLevel.SAFE),
    )
"""


def test_plugin_command_hierarchical_prefix_executes_and_completes(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin(
        "demo",
        manifest={"commands": ["network hello"]},
        code=PLUGIN_CODE,
    )
    manager = PluginManager(
        registry,
        plugin_directories=[tmp_path / "plugins"],
        approved_plugins=("demo",),
        current_os=OperatingSystem.WINDOWS,
    )

    results = manager.load_plugins()
    assert results[0].status is PluginStatus.LOADED

    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=stdout,
        stderr=stderr,
    )

    outcome = engine.execute_line("net he value")

    assert outcome.exit_code == 0
    assert stdout.getvalue() == "Executing...\nhello:('value',)\n"
    assert stderr.getvalue() == ""

    completions = CompletionEngine(registry).get_completions("net he", len("net he"))
    assert tuple(candidate.text for candidate in completions) == ("hello",)


def test_plugin_command_case_insensitive_prefix_executes(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin(
        "demo",
        manifest={"commands": ["network hello"]},
        code=PLUGIN_CODE,
    )
    manager = PluginManager(
        registry,
        plugin_directories=[tmp_path / "plugins"],
        approved_plugins=("demo",),
        current_os=OperatingSystem.WINDOWS,
    )
    manager.load_plugins()
    stdout = StringIO()
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=stdout,
        stderr=StringIO(),
    )

    outcome = engine.execute_line("NET HE")

    assert outcome.exit_code == 0
    assert stdout.getvalue() == "Executing...\nhello:()\n"
