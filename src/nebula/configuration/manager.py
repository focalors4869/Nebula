"""Global and project configuration management for Nebula."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from pathlib import Path

from nebula.commands.aliases.manager import AliasError, AliasManager, AliasScope
from nebula.configuration.loader import load_config_layer
from nebula.configuration.schema import (
    ConfigError,
    ConfigLayer,
    ConfigValidationError,
    NebulaConfig,
    NebulaSettings,
    merge_aliases,
    merge_plugins_enabled,
    merge_settings,
)
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionSettings

PROJECT_CONFIG_CANDIDATES = (
    "nebula.yaml",
    ".nebula.yaml",
    Path(".nebula") / "config.yaml",
)

_UNSET = object()


def default_global_config_path() -> Path:
    """Return the default global configuration file path for the platform."""
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "Nebula" / "config.yaml"
    xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config_home) if xdg_config_home else Path.home() / ".config"
    return base / "nebula" / "config.yaml"


def default_project_config_path(cwd: str | Path | None = None) -> Path:
    """Discover the project configuration file in the given working directory."""
    base = Path(cwd) if cwd is not None else Path.cwd()
    for candidate in PROJECT_CONFIG_CANDIDATES:
        path = base / candidate
        if path.is_file():
            return path
    return base / PROJECT_CONFIG_CANDIDATES[0]


class ConfigManager:
    """Load global and project YAML configuration with precedence."""

    def __init__(
        self,
        *,
        global_path: str | Path | None | object = _UNSET,
        project_path: str | Path | None | object = _UNSET,
        cwd: str | Path | None = None,
        registry: CommandRegistry | None = None,
        protected_commands: Iterable[str] = (),
    ) -> None:
        base = Path(cwd) if cwd is not None else Path.cwd()
        self._registry = registry
        self._protected_commands = tuple(protected_commands)

        if global_path is _UNSET:
            self.global_path: Path | None = default_global_config_path()
            self._global_required = False
        elif global_path is None:
            self.global_path = None
            self._global_required = False
        else:
            self.global_path = Path(global_path)
            self._global_required = True

        if project_path is _UNSET:
            self.project_path: Path | None = default_project_config_path(base)
            self._project_required = False
        elif project_path is None:
            self.project_path = None
            self._project_required = False
        else:
            self.project_path = Path(project_path)
            self._project_required = True

        self._global_layer = ConfigLayer()
        self._project_layer = ConfigLayer()
        self._config: NebulaConfig | None = None
        self._loaded = False

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def config(self) -> NebulaConfig:
        self._ensure_loaded()
        assert self._config is not None
        return self._config

    @property
    def settings(self) -> NebulaSettings:
        return self.config.settings

    @property
    def plugins_enabled(self) -> tuple[str, ...]:
        return self.config.plugins_enabled

    @property
    def global_layer(self) -> ConfigLayer:
        self._ensure_loaded()
        return self._global_layer

    @property
    def project_layer(self) -> ConfigLayer:
        self._ensure_loaded()
        return self._project_layer

    def _read_layers(self) -> tuple[ConfigLayer, ConfigLayer]:
        global_layer = (
            load_config_layer(self.global_path, required=self._global_required)
            if self.global_path is not None
            else None
        ) or ConfigLayer()
        project_layer = (
            load_config_layer(self.project_path, required=self._project_required)
            if self.project_path is not None
            else None
        ) or ConfigLayer()
        return global_layer, project_layer

    @staticmethod
    def _merge_layers(
        global_layer: ConfigLayer,
        project_layer: ConfigLayer,
    ) -> NebulaConfig:
        settings = merge_settings(global_layer.settings, project_layer.settings)
        plugins_enabled = merge_plugins_enabled(
            global_layer.plugins_enabled,
            project_layer.plugins_enabled,
        )
        global_aliases = dict(global_layer.aliases)
        project_aliases = dict(project_layer.aliases)
        aliases = merge_aliases(global_aliases, project_aliases)
        return NebulaConfig(
            settings=settings,
            plugins_enabled=plugins_enabled,
            aliases=aliases,
            global_aliases=global_aliases,
            project_aliases=project_aliases,
        )

    def load(self) -> NebulaConfig:
        """Load and merge configuration layers atomically."""
        global_layer, project_layer = self._read_layers()
        config = self._merge_layers(global_layer, project_layer)
        self._global_layer = global_layer
        self._project_layer = project_layer
        self._config = config
        self._loaded = True
        return config

    def validate(self) -> NebulaConfig:
        """Validate current configuration files and alias rules without mutating state."""
        global_layer, project_layer = self._read_layers()
        config = self._merge_layers(global_layer, project_layer)
        self._build_alias_manager_for_config(config)
        return config

    def execution_settings(self) -> ExecutionSettings:
        """Build execution settings from the resolved configuration."""
        settings = self.settings
        return ExecutionSettings(
            timeout=settings.timeout,
            unknown_native_policy=settings.unknown_native_policy,
            color=settings.colors,
            preview=settings.preview,
        )

    def build_alias_manager(
        self,
        registry: CommandRegistry | None = None,
    ) -> AliasManager:
        """Validate and build an AliasManager from resolved configuration."""
        return self._build_alias_manager_for_config(self.config, registry=registry)

    def _build_alias_manager_for_config(
        self,
        config: NebulaConfig,
        *,
        registry: CommandRegistry | None = None,
    ) -> AliasManager:
        manager = AliasManager(
            registry=registry if registry is not None else self._registry,
            protected_names=self._protected_commands,
        )
        try:
            for name, expansion in config.global_aliases.items():
                manager.set_alias(name, expansion, scope=AliasScope.GLOBAL)
            for name, expansion in config.project_aliases.items():
                manager.set_alias(name, expansion, scope=AliasScope.PROJECT)
        except AliasError as exc:
            raise ConfigValidationError(f"Invalid alias configuration: {exc}") from exc
        return manager

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()


__all__ = [
    "ConfigError",
    "ConfigManager",
    "PROJECT_CONFIG_CANDIDATES",
    "default_global_config_path",
    "default_project_config_path",
]
