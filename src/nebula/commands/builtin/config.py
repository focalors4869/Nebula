"""Configuration inspection and validation commands."""

from __future__ import annotations

from pathlib import Path

from nebula.commands.builtin.common import error_result, make_metadata, usage_error
from nebula.commands.builtin.context import BuiltinContext
from nebula.configuration.schema import ConfigError
from nebula.security.risk import RiskLevel


def _describe_path(path: Path | None) -> str:
    if path is None:
        return "disabled"
    status = "found" if path.is_file() else "not found"
    return f"{path} ({status})"


def _settings_lines(config) -> list[str]:
    settings = config.settings
    return [
        f"  timeout: {settings.timeout:g}",
        f"  colors: {'true' if settings.colors else 'false'}",
        f"  preview: {'true' if settings.preview else 'false'}",
        f"  unknown_native_policy: {settings.unknown_native_policy.value}",
    ]


def register(context: BuiltinContext) -> None:
    registry = context.registry

    def show_handler(*args: str) -> object:
        if args:
            return usage_error("config show")
        manager = context.config_manager
        if manager is None:
            return error_result("Configuration manager is not initialized.")
        try:
            config = manager.config
        except ConfigError as exc:
            return error_result(f"Configuration error: {exc}")

        lines = [
            "Configuration:",
            f"  Global config: {_describe_path(manager.global_path)}",
            f"  Project config: {_describe_path(manager.project_path)}",
            "Effective settings:",
            *_settings_lines(config),
            "Plugins enabled:",
        ]
        if config.plugins_enabled:
            lines.extend(f"  {name}" for name in config.plugins_enabled)
        else:
            lines.append("  (none)")
        lines.append("Aliases:")
        if config.aliases:
            for name in sorted(config.aliases, key=str.lower):
                lines.append(f"  {name} = {config.aliases[name]}")
        else:
            lines.append("  (none)")
        return "\n".join(lines) + "\n"

    def validate_handler(*args: str) -> object:
        if args:
            return usage_error("config validate")
        manager = context.config_manager
        if manager is None:
            return error_result("Configuration manager is not initialized.")
        try:
            config = manager.validate()
        except ConfigError as exc:
            return error_result(f"Configuration invalid: {exc}")
        lines = [
            "Configuration is valid.",
            f"  Global config: {_describe_path(manager.global_path)}",
            f"  Project config: {_describe_path(manager.project_path)}",
            "  Effective settings:",
            *_settings_lines(config),
            f"  Plugins enabled: {len(config.plugins_enabled)}",
            f"  Aliases: {len(config.aliases)}",
        ]
        return "\n".join(lines) + "\n"

    registry.register(
        "config show",
        show_handler,
        make_metadata(
            "Display resolved configuration and effective settings.",
            "config show",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("config show",),
            expected_output=(
                "Configuration file paths, effective settings, enabled plugins, "
                "and configured aliases."
            ),
        ),
    )
    registry.register(
        "config validate",
        validate_handler,
        make_metadata(
            "Validate configuration files and alias definitions.",
            "config validate",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("config validate",),
            expected_output="Validation success summary or a clear configuration error.",
        ),
    )
