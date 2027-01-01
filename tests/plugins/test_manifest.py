import pytest
import yaml
from plugin_test_utils import default_manifest

from nebula.plugins.api import PluginValidationError
from nebula.plugins.manifest import (
    DEFAULT_ENTRY_POINT,
    load_manifest,
    validate_manifest_data,
)


def write_manifest(plugin_dir, data):
    path = plugin_dir / "plugin.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_load_valid_manifest(make_plugin):
    plugin_dir = make_plugin(
        "demo",
        manifest={"version": "2.0.0", "permissions": ["network"]},
    )

    manifest = load_manifest(plugin_dir)

    assert manifest.name == "demo"
    assert manifest.version == "2.0.0"
    assert manifest.description == "Test plugin"
    assert manifest.author == "Test Author"
    assert manifest.api_version == "1"
    assert manifest.supported_os == ("windows", "linux", "macos")
    assert manifest.commands == ("hello",)
    assert manifest.command_paths == (("hello",),)
    assert manifest.dependencies == ()
    assert manifest.permissions == ("network",)
    assert manifest.entry_point == DEFAULT_ENTRY_POINT
    assert manifest.directory == plugin_dir.resolve()
    assert manifest.manifest_path == plugin_dir.resolve() / "plugin.yaml"


def test_custom_entry_point_is_accepted(make_plugin):
    plugin_dir = make_plugin("demo", manifest={"entry_point": "main.py"})
    (plugin_dir / "main.py").write_text(
        "def register(context):\n    pass\n",
        encoding="utf-8",
    )

    manifest = load_manifest(plugin_dir)

    assert manifest.entry_point == "main.py"


def test_manifest_alternative_filenames(make_plugin):
    plugin_dir = make_plugin("demo", filename="manifest.yaml")

    manifest = load_manifest(plugin_dir)

    assert manifest.name == "demo"


def test_missing_manifest_raises(tmp_path):
    plugin_dir = tmp_path / "empty_plugin"
    plugin_dir.mkdir()

    with pytest.raises(PluginValidationError, match="No plugin manifest"):
        load_manifest(plugin_dir)


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "version",
        "description",
        "author",
        "api_version",
        "supported_os",
        "commands",
        "dependencies",
        "permissions",
    ],
)
def test_missing_required_field_is_rejected(tmp_path, field):
    data = default_manifest()
    data.pop(field)
    manifest_path = tmp_path / "plugin.yaml"
    manifest_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(PluginValidationError, match=field):
        validate_manifest_data(data, directory=tmp_path, manifest_path=manifest_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "bad name"),
        ("name", "-bad"),
        ("version", ""),
        ("version", True),
        ("description", ""),
        ("description", 123),
        ("author", ""),
        ("api_version", ""),
        ("api_version", True),
        ("supported_os", []),
        ("supported_os", "windows"),
        ("supported_os", ["solaris"]),
        ("supported_os", [1]),
        ("commands", "hello"),
        ("commands", [""]),
        ("commands", ["hello", "HELLO"]),
        ("commands", ["help"]),
        ("commands", ["nebula"]),
        ("commands", ["nebula enable"]),
        ("dependencies", "dep"),
        ("dependencies", ["bad dep"]),
        ("permissions", "network"),
        ("permissions", [""]),
        ("entry_point", "/absolute.py"),
        ("entry_point", "../escape.py"),
        ("entry_point", "plugin.txt"),
        ("entry_point", ""),
    ],
)
def test_invalid_manifest_values_are_rejected(tmp_path, field, value):
    data = default_manifest()
    data[field] = value
    manifest_path = tmp_path / "plugin.yaml"
    manifest_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(PluginValidationError):
        validate_manifest_data(data, directory=tmp_path, manifest_path=manifest_path)


def test_unknown_manifest_field_is_rejected(tmp_path):
    data = default_manifest()
    data["extra"] = "unexpected"
    manifest_path = tmp_path / "plugin.yaml"

    with pytest.raises(PluginValidationError, match="unknown manifest field"):
        validate_manifest_data(data, directory=tmp_path, manifest_path=manifest_path)


def test_non_mapping_manifest_root_is_rejected(tmp_path):
    manifest_path = tmp_path / "plugin.yaml"

    with pytest.raises(PluginValidationError, match="mapping"):
        validate_manifest_data(
            ["not", "a", "mapping"], directory=tmp_path, manifest_path=manifest_path
        )


def test_invalid_yaml_manifest_is_reported(make_plugin):
    plugin_dir = make_plugin("demo", filename=None)
    (plugin_dir / "plugin.yaml").write_text("name: [broken\n", encoding="utf-8")

    with pytest.raises(PluginValidationError, match="Invalid YAML"):
        load_manifest(plugin_dir)


def test_duplicate_keys_in_manifest_are_rejected(make_plugin):
    plugin_dir = make_plugin("demo", filename=None)
    (plugin_dir / "plugin.yaml").write_text(
        "name: demo\n"
        "version: '1'\n"
        "description: d\n"
        "author: a\n"
        "api_version: '1'\n"
        "supported_os: [windows, linux, macos]\n"
        "commands: [hello]\n"
        "dependencies: []\n"
        "permissions: []\n"
        "commands: [other]\n",
        encoding="utf-8",
    )

    with pytest.raises(PluginValidationError, match="duplicate key"):
        load_manifest(plugin_dir)
