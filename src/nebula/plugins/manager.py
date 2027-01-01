"""Plugin discovery, approval, validation, and loading manager for Nebula."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from nebula.core.completion import CompletionEngine
from nebula.core.registry import CommandRegistry
from nebula.plugins.api import (
    PLUGIN_API_VERSION,
    PluginCommandSpec,
    PluginCompletionSpec,
    PluginValidationError,
)
from nebula.plugins.loader import discover_plugins, load_plugin_commands
from nebula.plugins.manifest import PluginManifest
from nebula.utils.platform import OperatingSystem, UnsupportedPlatformError, detect_operating_system


class PluginStatus(StrEnum):
    """Outcome status for a discovered or loaded plugin."""

    LOADED = "loaded"
    PENDING_APPROVAL = "pending_approval"
    INCOMPATIBLE = "incompatible"
    UNSUPPORTED_OS = "unsupported_os"
    MISSING_DEPENDENCY = "missing_dependency"
    ERROR = "error"


@dataclass(frozen=True)
class PluginLoadResult:
    """Result for one plugin in a load pass."""

    name: str
    directory: Path | None
    status: PluginStatus
    message: str = ""
    commands_registered: tuple[str, ...] = ()


def default_plugin_directories(cwd: str | Path | None = None) -> tuple[Path, ...]:
    """Return approved default plugin discovery directories."""
    base = Path(cwd) if cwd is not None else Path.cwd()
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        config_base = (
            Path(appdata) / "Nebula" if appdata else Path.home() / "AppData" / "Roaming" / "Nebula"
        )
    else:
        xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
        config_base = (
            Path(xdg_config_home) if xdg_config_home else Path.home() / ".config"
        ) / "nebula"
    return (base / "plugins", config_base / "plugins")


class PluginManager:
    """Discover, approve, validate, load, and register plugins."""

    def __init__(
        self,
        registry: CommandRegistry,
        *,
        plugin_directories: Sequence[str | Path] | None = None,
        approved_plugins: Iterable[str] = (),
        current_os: OperatingSystem | None = None,
        protected_names: Iterable[str] = (),
        api_version: str = PLUGIN_API_VERSION,
    ) -> None:
        self._registry = registry
        self._plugin_directories = tuple(
            Path(directory)
            for directory in (
                plugin_directories
                if plugin_directories is not None
                else default_plugin_directories()
            )
        )
        self._approved_plugins = {name.lower() for name in approved_plugins}
        if current_os is None:
            try:
                current_os = detect_operating_system()
            except UnsupportedPlatformError:
                current_os = None
        self._current_os = current_os
        self._api_version = api_version
        self._protected_names = {name.lower() for name in protected_names}
        self._results: tuple[PluginLoadResult, ...] = ()
        self._loaded_manifests: dict[str, PluginManifest] = {}
        self._completion_specs: list[PluginCompletionSpec] = []
        self._loaded = False

    @property
    def results(self) -> tuple[PluginLoadResult, ...]:
        return self._results

    @property
    def loaded_plugins(self) -> tuple[str, ...]:
        return tuple(manifest.name for manifest in self._loaded_manifests.values())

    @property
    def completion_specs(self) -> tuple[PluginCompletionSpec, ...]:
        return tuple(self._completion_specs)

    @property
    def errors(self) -> tuple[PluginLoadResult, ...]:
        return tuple(
            result
            for result in self._results
            if result.status
            in {
                PluginStatus.ERROR,
                PluginStatus.MISSING_DEPENDENCY,
                PluginStatus.INCOMPATIBLE,
                PluginStatus.UNSUPPORTED_OS,
            }
        )

    def approve(self, plugin_name: str) -> None:
        """Explicitly approve a plugin for loading."""
        self._approved_plugins.add(plugin_name.lower())

    def is_approved(self, plugin_name: str) -> bool:
        return plugin_name.lower() in self._approved_plugins

    def load_plugins(self) -> tuple[PluginLoadResult, ...]:
        """Discover and load approved plugins, isolating failures per plugin."""
        if self._loaded:
            return self._results

        manifests, issues = discover_plugins(self._plugin_directories)
        results: list[PluginLoadResult] = [
            PluginLoadResult(
                name=issue.directory.name,
                directory=issue.directory,
                status=PluginStatus.ERROR,
                message=issue.message,
            )
            for issue in issues
        ]

        manifests_by_name: dict[str, list[PluginManifest]] = {}
        for manifest in manifests:
            manifests_by_name.setdefault(manifest.name.lower(), []).append(manifest)

        candidates: dict[str, PluginManifest] = {}
        for key, matching in manifests_by_name.items():
            if len(matching) > 1:
                for manifest in matching:
                    results.append(
                        PluginLoadResult(
                            name=manifest.name,
                            directory=manifest.directory,
                            status=PluginStatus.ERROR,
                            message="Duplicate plugin name discovered",
                        )
                    )
                continue
            candidates[key] = matching[0]

        eligible: dict[str, PluginManifest] = {}
        for key, manifest in candidates.items():
            if key not in self._approved_plugins:
                results.append(
                    PluginLoadResult(
                        name=manifest.name,
                        directory=manifest.directory,
                        status=PluginStatus.PENDING_APPROVAL,
                        message=("Plugin is discovered but not explicitly approved/enabled"),
                    )
                )
                continue
            if not self._is_compatible(manifest):
                results.append(
                    PluginLoadResult(
                        name=manifest.name,
                        directory=manifest.directory,
                        status=PluginStatus.INCOMPATIBLE,
                        message=(
                            f"Incompatible plugin API version {manifest.api_version}; "
                            f"expected {self._api_version}"
                        ),
                    )
                )
                continue
            if not self._is_supported_os(manifest):
                os_name = self._current_os.value if self._current_os else "unknown"
                results.append(
                    PluginLoadResult(
                        name=manifest.name,
                        directory=manifest.directory,
                        status=PluginStatus.UNSUPPORTED_OS,
                        message=f"Plugin does not support operating system: {os_name}",
                    )
                )
                continue
            eligible[key] = manifest

        order, dependency_errors = self._dependency_order(eligible)
        for key, message in dependency_errors.items():
            manifest = eligible[key]
            results.append(
                PluginLoadResult(
                    name=manifest.name,
                    directory=manifest.directory,
                    status=PluginStatus.MISSING_DEPENDENCY,
                    message=message,
                )
            )

        loaded_keys: set[str] = set()
        for key in order:
            manifest = eligible[key]
            missing = [
                dependency
                for dependency in manifest.dependencies
                if dependency.lower() not in loaded_keys
            ]
            if missing:
                results.append(
                    PluginLoadResult(
                        name=manifest.name,
                        directory=manifest.directory,
                        status=PluginStatus.MISSING_DEPENDENCY,
                        message=(
                            "Plugin dependency failed or was not loaded: " + ", ".join(missing)
                        ),
                    )
                )
                continue

            try:
                command_specs, completion_specs = self._load_and_validate_plugin(manifest)
                for spec in command_specs:
                    self._registry.register(
                        spec.path,
                        spec.handler,
                        spec.metadata,
                        inverse_handler=spec.inverse_handler,
                    )
                self._completion_specs.extend(completion_specs)
                self._loaded_manifests[key] = manifest
                loaded_keys.add(key)
                results.append(
                    PluginLoadResult(
                        name=manifest.name,
                        directory=manifest.directory,
                        status=PluginStatus.LOADED,
                        commands_registered=tuple(" ".join(spec.path) for spec in command_specs),
                    )
                )
            except Exception as exc:
                results.append(
                    PluginLoadResult(
                        name=manifest.name,
                        directory=manifest.directory,
                        status=PluginStatus.ERROR,
                        message=str(exc),
                    )
                )

        self._results = tuple(results)
        self._loaded = True
        return self._results

    def register_completion_providers(self, completion_engine: CompletionEngine) -> None:
        """Register completion providers from loaded plugins."""
        for spec in self._completion_specs:
            completion_engine.register_argument_provider(
                spec.command_path,
                spec.provider,
            )

    def _is_compatible(self, manifest: PluginManifest) -> bool:
        expected_major = self._api_version.split(".", 1)[0]
        actual_major = manifest.api_version.split(".", 1)[0]
        return actual_major == expected_major

    def _is_supported_os(self, manifest: PluginManifest) -> bool:
        if self._current_os is None:
            return False
        return self._current_os.value.lower() in manifest.supported_os

    @staticmethod
    def _dependency_order(
        eligible: dict[str, PluginManifest],
    ) -> tuple[list[str], dict[str, str]]:
        order: list[str] = []
        ordered: set[str] = set()
        errors: dict[str, str] = {}

        def visit(key: str, stack: set[str]) -> bool:
            if key in ordered or key in errors:
                return key in ordered
            manifest = eligible[key]
            for dependency in manifest.dependencies:
                dep_key = dependency.lower()
                if dep_key == key:
                    errors[key] = f"Plugin depends on itself: {dependency}"
                    return False
                if dep_key not in eligible:
                    errors[key] = f"Missing plugin dependency: {dependency}"
                    return False
                if dep_key in stack:
                    errors[key] = f"Circular plugin dependency: {dependency}"
                    return False
                if dep_key in errors:
                    errors[key] = f"Plugin dependency failed: {dependency}"
                    return False
                if not visit(dep_key, stack | {key}):
                    errors[key] = f"Plugin dependency failed: {dependency}"
                    return False
            order.append(key)
            ordered.add(key)
            return True

        for key in eligible:
            visit(key, set())
        return order, errors

    def _load_and_validate_plugin(
        self,
        manifest: PluginManifest,
    ) -> tuple[tuple[PluginCommandSpec, ...], tuple[PluginCompletionSpec, ...]]:
        context = load_plugin_commands(manifest)
        declared = {
            tuple(part.lower() for part in command.split()) for command in manifest.commands
        }
        registered = {tuple(part.lower() for part in spec.path) for spec in context.commands}
        undeclared = sorted(" ".join(path) for path in registered - declared)
        if undeclared:
            raise PluginValidationError(
                f"Plugin {manifest.name} registered undeclared command(s): {', '.join(undeclared)}"
            )
        missing = sorted(" ".join(path) for path in declared - registered)
        if missing:
            raise PluginValidationError(
                f"Plugin {manifest.name} did not register declared command(s): {', '.join(missing)}"
            )

        normalized_paths = [tuple(part.lower() for part in spec.path) for spec in context.commands]
        for index, spec in enumerate(context.commands):
            path = normalized_paths[index]
            if path[0] in self._protected_names:
                raise PluginValidationError(
                    f"Plugin {manifest.name} cannot register protected command: {' '.join(path)}"
                )
            for other in normalized_paths[index + 1 :]:
                if path == other:
                    raise PluginValidationError(
                        f"Plugin {manifest.name} registered duplicate command: {' '.join(path)}"
                    )
                shorter, longer = (path, other) if len(path) <= len(other) else (other, path)
                if longer[: len(shorter)] == shorter:
                    raise PluginValidationError(
                        f"Plugin {manifest.name} has conflicting command hierarchy: "
                        f"{' '.join(path)} / {' '.join(other)}"
                    )
            self._registry.check_available(spec.path)
        return context.commands, context.completion_providers
