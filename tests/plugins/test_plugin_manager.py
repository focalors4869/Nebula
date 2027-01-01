from io import StringIO

import pytest

from nebula.core.completion import CompletionEngine
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine
from nebula.plugins.manager import PluginManager, PluginStatus, default_plugin_directories
from nebula.runtime import build_runtime
from nebula.utils.platform import OperatingSystem


def make_manager(registry, plugins_dir, *, approved=("demo",), current_os=OperatingSystem.WINDOWS):
    return PluginManager(
        registry,
        plugin_directories=[plugins_dir],
        approved_plugins=approved,
        current_os=current_os,
    )


def statuses_by_name(results):
    return {result.name: result.status for result in results}


def test_approved_plugin_loads_and_registers_command(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin("demo")
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert len(results) == 1
    result = results[0]
    assert result.name == "demo"
    assert result.status is PluginStatus.LOADED
    assert result.commands_registered == ("hello",)
    assert tuple(command.name for command in registry.root_commands()) == ("hello",)
    assert manager.loaded_plugins == ("demo",)

    stdout = StringIO()
    engine = ExecutionEngine(registry, stdout=stdout, stderr=StringIO())
    outcome = engine.execute_line("hello world")
    assert outcome.exit_code == 0
    assert stdout.getvalue().endswith("hello\n")


def test_unapproved_plugin_is_not_executed(make_plugin, tmp_path):
    registry = CommandRegistry()
    marker = tmp_path / "marker.txt"
    code = f"""
from pathlib import Path

def register(context):
    Path({str(marker)!r}).write_text("executed", encoding="utf-8")
"""
    make_plugin("demo", manifest={"commands": []}, code=code)
    manager = make_manager(registry, tmp_path / "plugins", approved=())

    results = manager.load_plugins()

    assert statuses_by_name(results)["demo"] is PluginStatus.PENDING_APPROVAL
    assert marker.exists() is False
    assert registry.root_commands() == ()


def test_explicit_approval_allows_loading(make_plugin, tmp_path):
    registry = CommandRegistry()
    marker = tmp_path / "marker.txt"
    code = f"""
from pathlib import Path

def register(context):
    Path({str(marker)!r}).write_text("executed", encoding="utf-8")
"""
    make_plugin("demo", manifest={"commands": []}, code=code)
    manager = make_manager(registry, tmp_path / "plugins", approved=())
    manager.approve("demo")

    results = manager.load_plugins()

    assert statuses_by_name(results)["demo"] is PluginStatus.LOADED
    assert marker.read_text(encoding="utf-8") == "executed"


def test_incompatible_api_version_is_rejected(make_plugin, tmp_path):
    registry = CommandRegistry()
    marker = tmp_path / "marker.txt"
    code = f"""
from pathlib import Path

def register(context):
    Path({str(marker)!r}).write_text("executed", encoding="utf-8")
"""
    make_plugin(
        "demo",
        manifest={"api_version": "2", "commands": []},
        code=code,
    )
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    result = results[0]
    assert result.status is PluginStatus.INCOMPATIBLE
    assert "Incompatible plugin API version" in result.message
    assert marker.exists() is False


def test_unsupported_operating_system_is_rejected(make_plugin, tmp_path):
    registry = CommandRegistry()
    marker = tmp_path / "marker.txt"
    code = f"""
from pathlib import Path

def register(context):
    Path({str(marker)!r}).write_text("executed", encoding="utf-8")
"""
    make_plugin(
        "demo",
        manifest={"supported_os": ["linux"], "commands": []},
        code=code,
    )
    manager = make_manager(
        registry,
        tmp_path / "plugins",
        current_os=OperatingSystem.WINDOWS,
    )

    results = manager.load_plugins()

    result = results[0]
    assert result.status is PluginStatus.UNSUPPORTED_OS
    assert "windows" in result.message
    assert marker.exists() is False


def test_missing_dependency_is_reported(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin("demo", manifest={"dependencies": ["missing"]})
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    result = results[0]
    assert result.status is PluginStatus.MISSING_DEPENDENCY
    assert "Missing plugin dependency: missing" in result.message
    assert registry.root_commands() == ()


def test_dependencies_are_loaded_first(make_plugin, tmp_path):
    registry = CommandRegistry()
    base_code = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "basecmd",
        lambda *args: "base\\n",
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""
    demo_code = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "hellocmd",
        lambda *args: "hello\\n",
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""
    make_plugin(
        "base",
        dirname="zzz_base",
        root=tmp_path / "plugins",
        manifest={"commands": ["basecmd"]},
        code=base_code,
    )
    make_plugin(
        "demo",
        dirname="aaa_demo",
        root=tmp_path / "plugins",
        manifest={"commands": ["hellocmd"], "dependencies": ["base"]},
        code=demo_code,
    )
    manager = make_manager(
        registry,
        tmp_path / "plugins",
        approved=("demo", "base"),
    )

    results = manager.load_plugins()

    assert statuses_by_name(results) == {
        "base": PluginStatus.LOADED,
        "demo": PluginStatus.LOADED,
    }
    assert manager.loaded_plugins == ("base", "demo")


def test_dependency_failure_isolated_from_other_plugins(make_plugin, tmp_path):
    registry = CommandRegistry()
    failing_code = """
def register(context):
    raise RuntimeError("boom")
"""
    good_code = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "goodcmd",
        lambda *args: "good\\n",
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""
    make_plugin(
        "base",
        root=tmp_path / "plugins",
        manifest={"commands": ["basecmd"]},
        code=failing_code,
    )
    make_plugin(
        "demo",
        root=tmp_path / "plugins",
        manifest={"commands": ["hellocmd"], "dependencies": ["base"]},
        code=good_code,
    )
    make_plugin(
        "good",
        root=tmp_path / "plugins",
        manifest={"commands": ["goodcmd"]},
        code=good_code,
    )
    manager = make_manager(
        registry,
        tmp_path / "plugins",
        approved=("base", "demo", "good"),
    )

    results = manager.load_plugins()
    statuses = statuses_by_name(results)

    assert statuses["base"] is PluginStatus.ERROR
    assert statuses["demo"] is PluginStatus.MISSING_DEPENDENCY
    assert statuses["good"] is PluginStatus.LOADED
    assert tuple(command.name for command in registry.root_commands()) == ("goodcmd",)


def test_circular_dependency_is_reported(make_plugin, tmp_path):
    registry = CommandRegistry()
    code_a = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "acmd",
        lambda *args: None,
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""
    code_b = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "bcmd",
        lambda *args: None,
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""
    make_plugin(
        "a",
        root=tmp_path / "plugins",
        manifest={"commands": ["acmd"], "dependencies": ["b"]},
        code=code_a,
    )
    make_plugin(
        "b",
        root=tmp_path / "plugins",
        manifest={"commands": ["bcmd"], "dependencies": ["a"]},
        code=code_b,
    )
    manager = make_manager(registry, tmp_path / "plugins", approved=("a", "b"))

    results = manager.load_plugins()

    assert statuses_by_name(results)["a"] is PluginStatus.MISSING_DEPENDENCY
    assert statuses_by_name(results)["b"] is PluginStatus.MISSING_DEPENDENCY
    assert registry.root_commands() == ()


def test_self_dependency_is_reported(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin(
        "demo",
        manifest={"dependencies": ["demo"]},
    )
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert results[0].status is PluginStatus.MISSING_DEPENDENCY
    assert "depends on itself" in results[0].message


def test_plugin_cannot_overwrite_existing_command(make_plugin, tmp_path):
    registry = CommandRegistry()

    def original_handler(*args):
        return "original\n"

    registry.register("hello", original_handler)
    make_plugin("demo")
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert results[0].status is PluginStatus.ERROR
    assert "already registered" in results[0].message
    assert registry.root_commands()[0].handler is original_handler


def test_duplicate_command_between_plugins_is_rejected(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin("first", root=tmp_path / "plugins")
    make_plugin("second", root=tmp_path / "plugins")
    manager = make_manager(
        registry,
        tmp_path / "plugins",
        approved=("first", "second"),
    )

    results = manager.load_plugins()
    by_name = {result.name: result for result in results}

    assert by_name["first"].status is PluginStatus.LOADED
    assert by_name["second"].status is PluginStatus.ERROR
    assert "already registered" in by_name["second"].message
    assert len(registry.root_commands()) == 1


def test_duplicate_plugin_name_is_rejected(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin("demo", dirname="one", root=tmp_path / "plugins")
    make_plugin("demo", dirname="two", root=tmp_path / "plugins")
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()
    names_statuses = [result.status for result in results]

    assert names_statuses == [PluginStatus.ERROR, PluginStatus.ERROR]
    assert all("Duplicate plugin name" in result.message for result in results)
    assert registry.root_commands() == ()


def test_invalid_plugin_does_not_block_valid_plugin(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin(
        "broken",
        root=tmp_path / "plugins",
        remove_fields=("author",),
    )
    make_plugin("good", root=tmp_path / "plugins")
    manager = make_manager(registry, tmp_path / "plugins", approved=("broken", "good"))

    results = manager.load_plugins()
    statuses = statuses_by_name(results)

    assert statuses["broken"] is PluginStatus.ERROR
    assert statuses["good"] is PluginStatus.LOADED
    assert tuple(command.name for command in registry.root_commands()) == ("hello",)


def test_registered_command_must_be_declared_in_manifest(make_plugin, tmp_path):
    registry = CommandRegistry()
    code = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "other",
        lambda *args: None,
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
"""
    make_plugin(
        "demo",
        manifest={"commands": ["hello"]},
        code=code,
    )
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert results[0].status is PluginStatus.ERROR
    assert "undeclared command" in results[0].message
    assert registry.root_commands() == ()


def test_declared_command_must_be_registered(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin("demo", manifest={"commands": ["hello", "other"]})
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert results[0].status is PluginStatus.ERROR
    assert "did not register declared command" in results[0].message
    assert registry.root_commands() == ()


@pytest.mark.parametrize("command", ["help", "nebula enable", "nebula"])
def test_reserved_command_in_manifest_is_rejected(make_plugin, tmp_path, command):
    registry = CommandRegistry()
    make_plugin("demo", manifest={"commands": [command]})
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert results[0].status is PluginStatus.ERROR
    assert "reserved" in results[0].message


def test_non_callable_handler_is_rejected_during_plugin_registration(make_plugin, tmp_path):
    registry = CommandRegistry()
    code = """
def register(context):
    context.register_command("hello", "not callable")
"""
    make_plugin("demo", manifest={"commands": ["hello"]}, code=code)
    manager = make_manager(registry, tmp_path / "plugins")

    results = manager.load_plugins()

    assert results[0].status is PluginStatus.ERROR
    assert "callable" in results[0].message
    assert registry.root_commands() == ()


def test_plugin_command_supports_negation_inverse_handler(make_plugin, tmp_path):
    registry = CommandRegistry()
    code = """
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

def register(context):
    context.register_command(
        "manage",
        lambda *args: "created\\n",
        metadata=CommandMetadata(
            risk_level=RiskLevel.SAFE,
            supports_negation=True,
            inverse_operation="Remove managed item",
        ),
        inverse_handler=lambda *args: "removed\\n",
    )
"""
    make_plugin(
        "demo",
        manifest={"commands": ["manage"]},
        code=code,
    )
    manager = make_manager(registry, tmp_path / "plugins")
    manager.load_plugins()

    stdout = StringIO()
    engine = ExecutionEngine(registry, stdout=stdout, stderr=StringIO())
    normal = engine.execute_line("manage item")
    inverse = engine.execute_line("no manage item")

    assert normal.exit_code == 0
    assert inverse.exit_code == 0
    assert "created\n" in stdout.getvalue()
    assert "removed\n" in stdout.getvalue()


def test_plugin_completion_provider_is_registered(make_plugin, tmp_path, monkeypatch):
    registry = CommandRegistry()
    code = """
from nebula.core.completion import CompletionCandidate
from nebula.core.registry import CommandMetadata
from nebula.security.risk import RiskLevel

class Provider:
    def get_completions(self, context):
        return (
            CompletionCandidate("alpha"),
            CompletionCandidate("beta"),
        )

def register(context):
    context.register_command(
        "pick",
        lambda *args: None,
        metadata=CommandMetadata(risk_level=RiskLevel.SAFE),
    )
    context.register_completion_provider("pick", Provider())
"""
    make_plugin(
        "demo",
        manifest={"commands": ["pick"]},
        code=code,
    )
    manager = make_manager(registry, tmp_path / "plugins")
    manager.load_plugins()
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    monkeypatch.chdir(empty_dir)
    completion_engine = CompletionEngine(registry)
    manager.register_completion_providers(completion_engine)

    results = completion_engine.get_completions("pick ", len("pick "))

    assert tuple(candidate.text for candidate in results) == ("alpha", "beta")


def test_load_plugins_is_idempotent(make_plugin, tmp_path):
    registry = CommandRegistry()
    make_plugin("demo")
    manager = make_manager(registry, tmp_path / "plugins")

    first = manager.load_plugins()
    second = manager.load_plugins()

    assert first == second
    assert len(registry.root_commands()) == 1


def test_default_plugin_directories_include_project_and_global(tmp_path):
    directories = default_plugin_directories(cwd=tmp_path)

    assert len(directories) == 2
    assert directories[0] == tmp_path / "plugins"


def test_build_runtime_loads_configured_plugin(make_plugin, tmp_path, monkeypatch):
    from nebula.configuration.manager import default_global_config_path

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    make_plugin("demo", root=tmp_path / "plugins")
    global_config = default_global_config_path()
    global_config.parent.mkdir(parents=True, exist_ok=True)
    global_config.write_text(
        "plugins:\n  enabled:\n    - demo\n",
        encoding="utf-8",
    )
    (tmp_path / "nebula.yaml").write_text(
        "plugins:\n  enabled:\n    - demo\n",
        encoding="utf-8",
    )

    runtime = build_runtime(cwd=tmp_path)

    assert runtime.plugin_manager.loaded_plugins == ("demo",)
    assert "hello" in {command.name for command in runtime.registry.root_commands()}


def test_build_runtime_does_not_load_unconfigured_plugin(make_plugin, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    make_plugin("demo", root=tmp_path / "plugins")

    runtime = build_runtime(cwd=tmp_path)

    assert runtime.plugin_manager.loaded_plugins == ()
    assert "hello" not in {command.name for command in runtime.registry.root_commands()}
    assert runtime.plugin_manager.results[0].status is PluginStatus.PENDING_APPROVAL


def test_build_runtime_project_config_cannot_approve_plugin(make_plugin, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    make_plugin("demo", root=tmp_path / "plugins")
    (tmp_path / "nebula.yaml").write_text(
        "plugins:\n  enabled:\n    - demo\n",
        encoding="utf-8",
    )

    runtime = build_runtime(cwd=tmp_path)

    assert runtime.plugin_manager.loaded_plugins == ()
    assert "hello" not in {command.name for command in runtime.registry.root_commands()}
    assert runtime.plugin_manager.results[0].status is PluginStatus.PENDING_APPROVAL
