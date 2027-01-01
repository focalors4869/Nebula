import sys

from nebula.configuration.manager import (
    ConfigManager,
    default_global_config_path,
    default_project_config_path,
)
from nebula.plugins.manager import default_plugin_directories


def test_global_config_path_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))

    path = default_global_config_path()

    assert path == tmp_path / "AppData" / "Nebula" / "config.yaml"


def test_global_config_path_on_linux_uses_xdg(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    path = default_global_config_path()

    assert path == tmp_path / "xdg" / "nebula" / "config.yaml"


def test_global_config_path_on_macos_uses_xdg_when_set(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    path = default_global_config_path()

    assert path == tmp_path / "xdg" / "nebula" / "config.yaml"


def test_plugin_directories_on_linux(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    directories = default_plugin_directories(cwd=tmp_path)

    assert directories == (
        tmp_path / "plugins",
        tmp_path / "xdg" / "nebula" / "plugins",
    )


def test_plugin_directories_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))

    directories = default_plugin_directories(cwd=tmp_path)

    assert directories == (
        tmp_path / "plugins",
        tmp_path / "AppData" / "Nebula" / "plugins",
    )


def test_project_config_candidate_order(tmp_path):
    assert default_project_config_path(tmp_path) == tmp_path / "nebula.yaml"

    (tmp_path / ".nebula").mkdir()
    (tmp_path / ".nebula" / "config.yaml").write_text("", encoding="utf-8")
    assert default_project_config_path(tmp_path) == tmp_path / ".nebula" / "config.yaml"

    (tmp_path / ".nebula.yaml").write_text("", encoding="utf-8")
    assert default_project_config_path(tmp_path) == tmp_path / ".nebula.yaml"

    (tmp_path / "nebula.yaml").write_text("", encoding="utf-8")
    assert default_project_config_path(tmp_path) == tmp_path / "nebula.yaml"


def test_config_manager_loads_dot_nebula_config_candidate(tmp_path):
    config_dir = tmp_path / ".nebula"
    config_dir.mkdir()
    config_file = config_dir / "config.yaml"
    config_file.write_text("settings:\n  timeout: 11\n", encoding="utf-8")
    manager = ConfigManager(
        global_path=None,
        project_path=default_project_config_path(tmp_path),
    )

    config = manager.load()

    assert config.settings.timeout == 11.0
