import pytest

from nebula.plugins.api import PluginLoadError, PluginValidationError
from nebula.plugins.loader import discover_plugins, load_plugin_commands, load_plugin_module
from nebula.plugins.manifest import load_manifest


def test_discover_plugins_finds_valid_manifests(make_plugin, tmp_path):
    root = tmp_path / "plugins"
    make_plugin("beta", root=root, manifest={"commands": ["hello"]})
    make_plugin("alpha", root=root, manifest={"commands": ["hello"]})
    (root / "not_a_plugin").mkdir()

    manifests, issues = discover_plugins([root])

    assert issues == ()
    assert tuple(manifest.name for manifest in manifests) == ("alpha", "beta")


def test_discover_plugins_reports_invalid_manifest_without_raising(make_plugin, tmp_path):
    root = tmp_path / "plugins"
    make_plugin("good", root=root)
    make_plugin("broken", root=root, remove_fields=("author",))

    manifests, issues = discover_plugins([root])

    assert tuple(manifest.name for manifest in manifests) == ("good",)
    assert len(issues) == 1
    assert "author" in issues[0].message


def test_discover_plugins_ignores_missing_directory(tmp_path):
    manifests, issues = discover_plugins([tmp_path / "missing"])

    assert manifests == ()
    assert issues == ()


def test_discover_plugins_accepts_root_directory_as_plugin(make_plugin, tmp_path):
    plugin_dir = make_plugin("single", root=tmp_path / "single_root")

    manifests, issues = discover_plugins([plugin_dir])

    assert issues == ()
    assert len(manifests) == 1
    assert manifests[0].name == "single"


def test_load_plugin_commands_collects_registrations(make_plugin):
    plugin_dir = make_plugin("demo")
    manifest = load_manifest(plugin_dir)

    context = load_plugin_commands(manifest)

    assert len(context.commands) == 1
    spec = context.commands[0]
    assert spec.path == ("hello",)
    assert callable(spec.handler)
    assert spec.metadata.risk_level.value == "SAFE"


def test_plugin_without_register_function_fails(make_plugin):
    plugin_dir = make_plugin("demo", code="x = 1\n")
    manifest = load_manifest(plugin_dir)

    with pytest.raises(PluginLoadError, match="register"):
        load_plugin_commands(manifest)


def test_plugin_missing_entry_module_fails(make_plugin):
    plugin_dir = make_plugin("demo")
    manifest = load_manifest(plugin_dir)
    (plugin_dir / "plugin.py").unlink()

    with pytest.raises(PluginLoadError, match="entry point not found"):
        load_plugin_commands(manifest)


def test_plugin_syntax_error_is_isolated(make_plugin):
    plugin_dir = make_plugin("demo", code="def register(context:\n    pass\n")
    manifest = load_manifest(plugin_dir)

    with pytest.raises(PluginLoadError, match="failed to load module"):
        load_plugin_commands(manifest)


def test_plugin_registration_exception_is_isolated(make_plugin):
    code = """
def register(context):
    raise RuntimeError("boom")
"""
    plugin_dir = make_plugin("demo", code=code)
    manifest = load_manifest(plugin_dir)

    with pytest.raises(PluginLoadError, match="failed during registration"):
        load_plugin_commands(manifest)


def test_plugin_sys_exit_is_isolated(make_plugin):
    code = """
import sys

def register(context):
    sys.exit(3)
"""
    plugin_dir = make_plugin("demo", code=code)
    manifest = load_manifest(plugin_dir)

    with pytest.raises(PluginLoadError, match="failed during registration"):
        load_plugin_commands(manifest)


def test_load_plugin_module_returns_module(make_plugin):
    plugin_dir = make_plugin("demo")
    manifest = load_manifest(plugin_dir)

    module = load_plugin_module(manifest)

    assert callable(module.register)


def test_manifest_entry_point_escaping_directory_is_rejected(tmp_path):
    import yaml
    from plugin_test_utils import default_manifest

    from nebula.plugins.manifest import validate_manifest_data

    data = default_manifest()
    data["entry_point"] = "../outside.py"
    manifest_path = tmp_path / "plugin.yaml"
    manifest_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(PluginValidationError):
        validate_manifest_data(data, directory=tmp_path, manifest_path=manifest_path)
