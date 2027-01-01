"""Configuration schema and validation for Nebula."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nebula.security.validator import UnknownNativePolicy

ALLOWED_TOP_LEVEL_KEYS = frozenset({"settings", "plugins", "aliases"})
ALLOWED_SETTINGS_KEYS = frozenset({"timeout", "colors", "preview", "unknown_native_policy"})
ALLOWED_PLUGINS_KEYS = frozenset({"enabled"})


class ConfigError(Exception):
    """Base error for configuration loading and validation."""


class ConfigLoadError(ConfigError):
    """Raised when a configuration file cannot be read or parsed."""


class ConfigValidationError(ConfigError):
    """Raised when configuration data fails schema validation."""


@dataclass(frozen=True)
class SettingsLayer:
    """Settings explicitly provided by one configuration layer."""

    timeout: float | None = None
    colors: bool | None = None
    preview: bool | None = None
    unknown_native_policy: UnknownNativePolicy | None = None


@dataclass(frozen=True)
class ConfigLayer:
    """Validated contents of one configuration file."""

    settings: SettingsLayer = field(default_factory=SettingsLayer)
    plugins_enabled: tuple[str, ...] | None = None
    aliases: dict[str, str] = field(default_factory=dict)
    source: Path | None = None


@dataclass(frozen=True)
class NebulaSettings:
    """Resolved settings after applying configuration precedence."""

    timeout: float = 30.0
    colors: bool = True
    preview: bool = True
    unknown_native_policy: UnknownNativePolicy = UnknownNativePolicy.CONFIRM


@dataclass(frozen=True)
class NebulaConfig:
    """Resolved configuration after merging global and project layers."""

    settings: NebulaSettings = field(default_factory=NebulaSettings)
    plugins_enabled: tuple[str, ...] = ()
    aliases: dict[str, str] = field(default_factory=dict)
    global_aliases: dict[str, str] = field(default_factory=dict)
    project_aliases: dict[str, str] = field(default_factory=dict)


def _error_prefix(source: Path | str | None) -> str:
    return f"{source}: " if source is not None else ""


def _validate_settings(data: Any, source: Path | str | None) -> SettingsLayer:
    prefix = _error_prefix(source)
    if not isinstance(data, Mapping):
        raise ConfigValidationError(f"{prefix}settings must be a mapping")
    unknown = [key for key in data if key not in ALLOWED_SETTINGS_KEYS]
    if unknown:
        raise ConfigValidationError(
            f"{prefix}unknown settings key(s): {', '.join(map(str, unknown))}"
        )

    timeout: float | None = None
    if "timeout" in data:
        raw_timeout = data["timeout"]
        if (
            isinstance(raw_timeout, bool)
            or not isinstance(raw_timeout, (int, float))
            or not math.isfinite(raw_timeout)
            or raw_timeout <= 0
        ):
            raise ConfigValidationError(f"{prefix}settings.timeout must be a positive number")
        timeout = float(raw_timeout)

    colors: bool | None = None
    if "colors" in data:
        if not isinstance(data["colors"], bool):
            raise ConfigValidationError(f"{prefix}settings.colors must be a boolean")
        colors = data["colors"]

    preview: bool | None = None
    if "preview" in data:
        if not isinstance(data["preview"], bool):
            raise ConfigValidationError(f"{prefix}settings.preview must be a boolean")
        preview = data["preview"]

    policy: UnknownNativePolicy | None = None
    if "unknown_native_policy" in data:
        raw_policy = data["unknown_native_policy"]
        if not isinstance(raw_policy, str):
            raise ConfigValidationError(
                f"{prefix}settings.unknown_native_policy must be one of: confirm, allow, deny"
            )
        try:
            policy = UnknownNativePolicy(raw_policy.lower())
        except ValueError as exc:
            raise ConfigValidationError(
                f"{prefix}settings.unknown_native_policy must be one of: confirm, allow, deny"
            ) from exc

    return SettingsLayer(
        timeout=timeout,
        colors=colors,
        preview=preview,
        unknown_native_policy=policy,
    )


def _validate_plugins(data: Any, source: Path | str | None) -> tuple[str, ...] | None:
    prefix = _error_prefix(source)
    if not isinstance(data, Mapping):
        raise ConfigValidationError(f"{prefix}plugins must be a mapping")
    unknown = [key for key in data if key not in ALLOWED_PLUGINS_KEYS]
    if unknown:
        raise ConfigValidationError(
            f"{prefix}unknown plugins key(s): {', '.join(map(str, unknown))}"
        )
    if "enabled" not in data:
        return None
    enabled = data["enabled"]
    if not isinstance(enabled, list):
        raise ConfigValidationError(f"{prefix}plugins.enabled must be a list")
    names: list[str] = []
    for item in enabled:
        if not isinstance(item, str) or not item.strip():
            raise ConfigValidationError(
                f"{prefix}plugins.enabled entries must be non-empty strings"
            )
        names.append(item)
    return tuple(names)


def _validate_aliases(data: Any, source: Path | str | None) -> dict[str, str]:
    prefix = _error_prefix(source)
    if not isinstance(data, Mapping):
        raise ConfigValidationError(f"{prefix}aliases must be a mapping")
    aliases: dict[str, str] = {}
    for name, expansion in data.items():
        if not isinstance(name, str) or not name.strip():
            raise ConfigValidationError(f"{prefix}alias names must be non-empty strings")
        if not isinstance(expansion, str) or not expansion.strip():
            raise ConfigValidationError(
                f"{prefix}alias {name!r} expansion must be a non-empty string"
            )
        aliases[name] = expansion
    return aliases


def validate_config_data(
    data: Any,
    *,
    source: Path | str | None = None,
) -> ConfigLayer:
    """Validate raw YAML data and return a configuration layer."""
    if data is None:
        return ConfigLayer(source=Path(source) if source is not None else None)
    if not isinstance(data, Mapping):
        raise ConfigValidationError(f"{_error_prefix(source)}configuration root must be a mapping")

    unknown = [key for key in data if key not in ALLOWED_TOP_LEVEL_KEYS]
    if unknown:
        raise ConfigValidationError(
            f"{_error_prefix(source)}unknown configuration key(s): {', '.join(map(str, unknown))}"
        )

    settings = _validate_settings(data.get("settings", {}), source)
    plugins_enabled = _validate_plugins(data["plugins"], source) if "plugins" in data else None
    aliases = _validate_aliases(data.get("aliases", {}), source)
    return ConfigLayer(
        settings=settings,
        plugins_enabled=plugins_enabled,
        aliases=aliases,
        source=Path(source) if source is not None else None,
    )


_POLICY_STRICTNESS = {
    UnknownNativePolicy.ALLOW: 0,
    UnknownNativePolicy.CONFIRM: 1,
    UnknownNativePolicy.DENY: 2,
}


def merge_settings(
    global_settings: SettingsLayer,
    project_settings: SettingsLayer,
) -> NebulaSettings:
    """Resolve settings with precedence: defaults -> global -> project.

    Project settings may not relax ``unknown_native_policy`` to a less
    restrictive level; they may only match or tighten the global/default policy.
    """
    defaults = NebulaSettings()

    def pick(name: str, default: object) -> object:
        project_value = getattr(project_settings, name)
        if project_value is not None:
            return project_value
        global_value = getattr(global_settings, name)
        if global_value is not None:
            return global_value
        return default

    base_policy = (
        global_settings.unknown_native_policy
        if global_settings.unknown_native_policy is not None
        else defaults.unknown_native_policy
    )
    project_policy = project_settings.unknown_native_policy
    if (
        project_policy is None
        or _POLICY_STRICTNESS[project_policy] < _POLICY_STRICTNESS[base_policy]
    ):
        policy = base_policy
    else:
        policy = project_policy

    return NebulaSettings(
        timeout=float(pick("timeout", defaults.timeout)),
        colors=bool(pick("colors", defaults.colors)),
        preview=bool(pick("preview", defaults.preview)),
        unknown_native_policy=policy,
    )


def merge_plugins_enabled(
    global_enabled: tuple[str, ...] | None,
    project_enabled: tuple[str, ...] | None,
) -> tuple[str, ...]:
    """Merge plugin enablement so project config can only narrow global approvals.

    Only the global configuration (or explicit ``PluginManager.approve`` calls)
    can approve plugin names; project configuration cannot add new approvals.
    """
    approved = tuple(global_enabled or ())
    if project_enabled is None:
        return approved
    approved_names = {name.lower() for name in approved}
    return tuple(name for name in project_enabled if name.lower() in approved_names)


def merge_aliases(
    global_aliases: Mapping[str, str],
    project_aliases: Mapping[str, str],
) -> dict[str, str]:
    """Merge aliases case-insensitively with project definitions taking precedence."""
    merged = dict(global_aliases)
    for name, expansion in project_aliases.items():
        existing_key = next(
            (key for key in merged if key.lower() == name.lower()),
            None,
        )
        if existing_key is not None:
            del merged[existing_key]
        merged[name] = expansion
    return merged
