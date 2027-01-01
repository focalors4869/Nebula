"""Runtime composition of configuration, registry, plugins, aliases, and settings."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from nebula.adapters import OSAdapter, create_adapter
from nebula.commands.aliases.manager import AliasManager
from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin.context import SessionControl
from nebula.configuration.manager import ConfigManager
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionSettings
from nebula.plugins.manager import PluginManager, default_plugin_directories
from nebula.update.service import UpdateService


@dataclass(frozen=True)
class Runtime:
    """Assembled runtime components for CLI and interactive shell."""

    registry: CommandRegistry
    settings: ExecutionSettings
    alias_manager: AliasManager
    plugins_enabled: tuple[str, ...]
    config_manager: ConfigManager
    plugin_manager: PluginManager
    adapter: OSAdapter
    builtin_context: BuiltinContext
    session_control: SessionControl


def build_runtime(
    registry: CommandRegistry | None = None,
    *,
    cwd: str | Path | None = None,
    plugin_directories: Sequence[str | Path] | None = None,
) -> Runtime:
    """Load configuration, built-ins, and plugins, then build runtime components."""
    registry = registry if registry is not None else CommandRegistry()
    config_manager = ConfigManager(registry=registry, cwd=cwd)
    config_manager.load()
    settings = config_manager.execution_settings()

    adapter = create_adapter(timeout=settings.timeout)
    session_control = SessionControl()
    update_service = UpdateService()
    builtin_context = BuiltinContext(
        registry=registry,
        adapter=adapter,
        timeout=settings.timeout,
        config_manager=config_manager,
        session_control=session_control,
        update_service=update_service,
    )
    register_builtin_commands(builtin_context)

    directories = (
        plugin_directories if plugin_directories is not None else default_plugin_directories(cwd)
    )
    plugin_manager = PluginManager(
        registry,
        plugin_directories=directories,
        approved_plugins=config_manager.plugins_enabled,
    )
    plugin_manager.load_plugins()

    alias_manager = config_manager.build_alias_manager(registry)
    builtin_context.alias_manager = alias_manager
    builtin_context.plugin_manager = plugin_manager

    return Runtime(
        registry=registry,
        settings=settings,
        alias_manager=alias_manager,
        plugins_enabled=config_manager.plugins_enabled,
        config_manager=config_manager,
        plugin_manager=plugin_manager,
        adapter=adapter,
        builtin_context=builtin_context,
        session_control=session_control,
    )
