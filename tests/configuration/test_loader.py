import pytest

from nebula.configuration.loader import load_config_layer, load_yaml_file
from nebula.configuration.schema import ConfigLoadError


def test_load_valid_yaml_layer(tmp_path):
    path = tmp_path / "nebula.yaml"
    path.write_text(
        "settings:\n  timeout: 12\n  colors: false\naliases:\n  ip: network ip\n",
        encoding="utf-8",
    )

    layer = load_config_layer(path)

    assert layer is not None
    assert layer.settings.timeout == 12.0
    assert layer.settings.colors is False
    assert layer.aliases == {"ip": "network ip"}
    assert layer.source == path


def test_empty_yaml_file_returns_default_layer(tmp_path):
    path = tmp_path / "nebula.yaml"
    path.write_text("", encoding="utf-8")

    layer = load_config_layer(path)

    assert layer is not None
    assert layer.aliases == {}
    assert layer.plugins_enabled is None


def test_missing_optional_file_returns_none(tmp_path):
    assert load_config_layer(tmp_path / "missing.yaml") is None


def test_missing_required_file_raises(tmp_path):
    with pytest.raises(ConfigLoadError, match="not found"):
        load_config_layer(tmp_path / "missing.yaml", required=True)


def test_invalid_yaml_raises_with_path(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text("settings: [unclosed\n", encoding="utf-8")

    with pytest.raises(ConfigLoadError, match="broken.yaml"):
        load_config_layer(path)


def test_duplicate_yaml_keys_are_rejected(tmp_path):
    path = tmp_path / "duplicate.yaml"
    path.write_text(
        "aliases:\n  ip: network ip\n  ip: network other\n",
        encoding="utf-8",
    )

    with pytest.raises(ConfigLoadError, match="duplicate key"):
        load_yaml_file(path)
