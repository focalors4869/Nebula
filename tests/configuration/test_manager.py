import sys

import pytest

from nebula.commands.aliases.manager import AliasScope
from nebula.configuration.manager import (
    ConfigManager,
    default_global_config_path,
    default_project_config_path,
)
from nebula.configuration.schema import ConfigLoadError, ConfigValidationError
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionSettings
from nebula.runtime import build_runtime
from nebula.security.validator import UnknownNativePolicy


def write_config(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_global_and_project_config_precedence(tmp_path):
    global_path = write_config(
        tmp_path / "global.yaml",
        "settings:\n"
        "  timeout: 60\n"
        "  colors: false\n"
        "  preview: true\n"
        "plugins:\n"
        "  enabled:\n"
        "    - network\n"
        "    - developer\n"
        "aliases:\n"
        "  ip: network ip\n"
        "  pingit: ping 8.8.8.8\n",
    )
    project_path = write_config(
        tmp_path / "project.yaml",
        "settings:\n"
        "  timeout: 10\n"
        "  colors: true\n"
        "plugins:\n"
        "  enabled:\n"
        "    - developer\n"
        "aliases:\n"
        "  IP: network other\n",
    )
    manager = ConfigManager(global_path=global_path, project_path=project_path)

    config = manager.load()

    assert config.settings.timeout == 10.0
    assert config.settings.colors is True
    assert config.settings.preview is True
    assert config.settings.unknown_native_policy is UnknownNativePolicy.CONFIRM
    assert config.plugins_enabled == ("developer",)
    assert config.aliases == {"pingit": "ping 8.8.8.8", "IP": "network other"}

    alias_manager = manager.build_alias_manager()
    assert alias_manager.get_alias("ip").scope is AliasScope.PROJECT
    assert alias_manager.get_alias("ip").expansion == "network other"
    assert alias_manager.get_alias("pingit").scope is AliasScope.GLOBAL


def test_project_only_config_overrides_defaults(tmp_path):
    project_path = write_config(
        tmp_path / "nebula.yaml",
        "settings:\n  unknown_native_policy: allow\n  preview: false\n",
    )
    manager = ConfigManager(global_path=None, project_path=project_path)

    config = manager.load()

    assert config.settings.timeout == 30.0
    assert config.settings.colors is True
    assert config.settings.preview is False
    assert config.settings.unknown_native_policy is UnknownNativePolicy.CONFIRM
    assert config.plugins_enabled == ()


def test_missing_optional_layers_use_defaults(tmp_path):
    manager = ConfigManager(
        cwd=tmp_path,
        global_path=None,
        project_path=None,
    )

    config = manager.load()

    assert config.settings.timeout == 30.0
    assert config.settings.colors is True
    assert config.settings.preview is True
    assert config.plugins_enabled == ()
    assert config.aliases == {}


def test_explicit_missing_config_path_raises(tmp_path):
    manager = ConfigManager(
        global_path=tmp_path / "missing.yaml",
        project_path=None,
    )

    with pytest.raises(ConfigLoadError):
        manager.load()


def test_invalid_project_config_does_not_corrupt_loaded_state(tmp_path):
    global_path = write_config(
        tmp_path / "global.yaml",
        "settings:\n  timeout: 42\n",
    )
    project_path = tmp_path / "project.yaml"
    write_config(project_path, "settings:\n  timeout: 10\n")
    manager = ConfigManager(global_path=global_path, project_path=project_path)
    first = manager.load()
    assert first.settings.timeout == 10.0

    write_config(project_path, "settings:\n  timeout: -1\n")
    with pytest.raises(ConfigValidationError):
        manager.load()

    assert manager.loaded is True
    assert manager.config.settings.timeout == 10.0


def test_build_alias_manager_rejects_cycles_across_scopes(tmp_path):
    global_path = write_config(tmp_path / "global.yaml", "aliases:\n  a: b\n")
    project_path = write_config(tmp_path / "project.yaml", "aliases:\n  b: a\n")
    manager = ConfigManager(global_path=global_path, project_path=project_path)
    manager.load()

    with pytest.raises(ConfigValidationError, match="Circular alias"):
        manager.build_alias_manager()


def test_build_alias_manager_rejects_protected_command_collision(tmp_path):
    project_path = write_config(tmp_path / "project.yaml", "aliases:\n  show: network ip\n")
    registry = CommandRegistry()
    registry.register("show", lambda *args: None)
    manager = ConfigManager(
        global_path=None,
        project_path=project_path,
        registry=registry,
    )

    with pytest.raises(ConfigValidationError, match="protected command"):
        manager.build_alias_manager()


def test_execution_settings_mapping(tmp_path):
    project_path = write_config(
        tmp_path / "project.yaml",
        "settings:\n"
        "  timeout: 12.5\n"
        "  colors: false\n"
        "  preview: false\n"
        "  unknown_native_policy: deny\n",
    )
    manager = ConfigManager(global_path=None, project_path=project_path)
    manager.load()

    settings = manager.execution_settings()

    assert settings == ExecutionSettings(
        timeout=12.5,
        unknown_native_policy=UnknownNativePolicy.DENY,
        color=False,
        preview=False,
    )


def test_config_property_auto_loads(tmp_path):
    project_path = write_config(tmp_path / "nebula.yaml", "settings:\n  timeout: 7\n")
    manager = ConfigManager(global_path=None, project_path=project_path)

    assert manager.config.settings.timeout == 7.0
    assert manager.loaded is True


def test_validate_rechecks_files_without_mutating_loaded_state(tmp_path):
    project_path = write_config(tmp_path / "project.yaml", "settings:\n  timeout: 7\n")
    manager = ConfigManager(global_path=None, project_path=project_path)
    manager.load()

    valid = manager.validate()
    assert valid.settings.timeout == 7.0

    write_config(project_path, "settings:\n  timeout: -1\n")
    with pytest.raises(ConfigValidationError):
        manager.validate()

    assert manager.config.settings.timeout == 7.0


def test_validate_rejects_reserved_namespace_alias_target(tmp_path):
    project_path = write_config(tmp_path / "project.yaml", "aliases:\n  bad: nebu enable\n")
    registry = CommandRegistry()
    registry.register("nebula enable", lambda *args: None)
    manager = ConfigManager(
        global_path=None,
        project_path=project_path,
        registry=registry,
    )
    manager.load()

    with pytest.raises(ConfigValidationError, match="reserved command"):
        manager.validate()


def test_default_project_config_path_discovers_files(tmp_path):
    assert default_project_config_path(tmp_path) == tmp_path / "nebula.yaml"
    (tmp_path / "nebula.yaml").write_text("", encoding="utf-8")
    assert default_project_config_path(tmp_path) == tmp_path / "nebula.yaml"

    tmp2 = tmp_path / "other"
    tmp2.mkdir()
    (tmp2 / ".nebula.yaml").write_text("", encoding="utf-8")
    assert default_project_config_path(tmp2) == tmp2 / ".nebula.yaml"


def test_default_global_config_path_is_platform_appropriate():
    path = default_global_config_path()

    assert path.name == "config.yaml"
    if sys.platform.startswith("win"):
        assert "nebula" in str(path).lower()
    else:
        assert "nebula" in str(path).lower()


def test_build_runtime_loads_project_config(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    (tmp_path / "nebula.yaml").write_text(
        "settings:\n  timeout: 9\n  colors: false\naliases:\n  ip: network ip\n",
        encoding="utf-8",
    )

    runtime = build_runtime(cwd=tmp_path)

    assert runtime.settings.timeout == 9.0
    assert runtime.settings.color is False
    assert runtime.alias_manager.get_alias("ip").expansion == "network ip"
    assert runtime.plugins_enabled == ()
