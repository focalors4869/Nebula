import pytest

from nebula.configuration.schema import (
    ConfigValidationError,
    NebulaSettings,
    SettingsLayer,
    merge_aliases,
    merge_plugins_enabled,
    merge_settings,
    validate_config_data,
)
from nebula.security.validator import UnknownNativePolicy


def test_empty_data_returns_empty_layer():
    layer = validate_config_data(None)

    assert layer.settings.timeout is None
    assert layer.settings.colors is None
    assert layer.settings.preview is None
    assert layer.settings.unknown_native_policy is None
    assert layer.plugins_enabled is None
    assert layer.aliases == {}


def test_valid_full_configuration():
    layer = validate_config_data(
        {
            "settings": {
                "timeout": 45,
                "colors": False,
                "preview": False,
                "unknown_native_policy": "allow",
            },
            "plugins": {"enabled": ["network", "developer"]},
            "aliases": {"ip": "network ip", "ll": "file list --long"},
        }
    )

    assert layer.settings.timeout == 45.0
    assert layer.settings.colors is False
    assert layer.settings.preview is False
    assert layer.settings.unknown_native_policy is UnknownNativePolicy.ALLOW
    assert layer.plugins_enabled == ("network", "developer")
    assert layer.aliases == {"ip": "network ip", "ll": "file list --long"}


def test_unknown_native_policy_case_insensitive():
    layer = validate_config_data({"settings": {"unknown_native_policy": "DENY"}})

    assert layer.settings.unknown_native_policy is UnknownNativePolicy.DENY


@pytest.mark.parametrize(
    "data",
    [
        [],
        "string",
        123,
        {"unknown": {}},
        {"settings": []},
        {"settings": {"unknown": 1}},
        {"settings": {"timeout": 0}},
        {"settings": {"timeout": -5}},
        {"settings": {"timeout": True}},
        {"settings": {"timeout": "30"}},
        {"settings": {"timeout": float("inf")}},
        {"settings": {"colors": "yes"}},
        {"settings": {"preview": 1}},
        {"settings": {"unknown_native_policy": "invalid"}},
        {"settings": {"unknown_native_policy": 1}},
        {"plugins": []},
        {"plugins": {"unknown": []}},
        {"plugins": {"enabled": "network"}},
        {"plugins": {"enabled": [1]}},
        {"plugins": {"enabled": [""]}},
        {"aliases": []},
        {"aliases": {"": "network ip"}},
        {"aliases": {"ip": ""}},
        {"aliases": {"ip": 123}},
    ],
)
def test_invalid_configuration_is_rejected(data):
    with pytest.raises(ConfigValidationError):
        validate_config_data(data)


def test_validation_error_includes_source():
    with pytest.raises(ConfigValidationError, match="config.yaml"):
        validate_config_data({"unknown": 1}, source="config.yaml")


def test_settings_precedence_project_over_global():
    global_settings = SettingsLayer(timeout=60.0, colors=False, preview=True)
    project_settings = SettingsLayer(colors=True)

    merged = merge_settings(global_settings, project_settings)

    assert merged.timeout == 60.0
    assert merged.colors is True
    assert merged.preview is True
    assert merged.unknown_native_policy is UnknownNativePolicy.CONFIRM


def test_settings_defaults_when_unset():
    merged = merge_settings(SettingsLayer(), SettingsLayer())

    assert merged == NebulaSettings()


def test_alias_merge_project_overrides_global_case_insensitively():
    merged = merge_aliases(
        {"ip": "network ip", "ll": "file list"},
        {"IP": "network other"},
    )

    assert merged == {"ll": "file list", "IP": "network other"}


def test_project_policy_cannot_relax_default_confirm():
    merged = merge_settings(
        SettingsLayer(),
        SettingsLayer(unknown_native_policy=UnknownNativePolicy.ALLOW),
    )

    assert merged.unknown_native_policy is UnknownNativePolicy.CONFIRM


def test_project_policy_can_tighten_default_confirm():
    merged = merge_settings(
        SettingsLayer(),
        SettingsLayer(unknown_native_policy=UnknownNativePolicy.DENY),
    )

    assert merged.unknown_native_policy is UnknownNativePolicy.DENY


def test_global_policy_governs_project_relaxation():
    merged = merge_settings(
        SettingsLayer(unknown_native_policy=UnknownNativePolicy.DENY),
        SettingsLayer(unknown_native_policy=UnknownNativePolicy.ALLOW),
    )

    assert merged.unknown_native_policy is UnknownNativePolicy.DENY


def test_global_allow_can_be_tightened_by_project():
    merged = merge_settings(
        SettingsLayer(unknown_native_policy=UnknownNativePolicy.ALLOW),
        SettingsLayer(unknown_native_policy=UnknownNativePolicy.CONFIRM),
    )

    assert merged.unknown_native_policy is UnknownNativePolicy.CONFIRM


def test_project_plugins_can_only_narrow_global_approvals():
    assert merge_plugins_enabled(None, ("demo",)) == ()
    assert merge_plugins_enabled(("network", "developer"), ("developer",)) == ("developer",)
    assert merge_plugins_enabled(("network", "developer"), ("evil",)) == ()
    assert merge_plugins_enabled(("network",), None) == ("network",)
