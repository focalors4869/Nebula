"""Plugin discovery and module loading for Nebula."""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from nebula.plugins.api import PluginContext, PluginLoadError, PluginValidationError
from nebula.plugins.manifest import (
    PluginManifest,
    find_manifest_file,
    load_manifest,
)


@dataclass(frozen=True)
class PluginDiscoveryIssue:
    """A discovery failure that should not crash the application."""

    directory: Path
    message: str


def discover_plugins(
    approved_directories: Sequence[str | Path],
) -> tuple[tuple[PluginManifest, ...], tuple[PluginDiscoveryIssue, ...]]:
    """Discover plugins inside approved directories.

    Each direct subdirectory containing a supported manifest is treated as a
    plugin. Non-plugin directories are ignored. Invalid plugins are reported
    as issues rather than raising.
    """
    manifests: list[PluginManifest] = []
    issues: list[PluginDiscoveryIssue] = []

    for directory in approved_directories:
        root = Path(directory)
        try:
            resolved_root = root.resolve()
        except OSError:
            continue
        if not resolved_root.is_dir():
            continue

        if find_manifest_file(resolved_root) is not None:
            candidates = [resolved_root]
        else:
            try:
                candidates = sorted(
                    (entry for entry in resolved_root.iterdir() if entry.is_dir()),
                    key=lambda entry: entry.name.lower(),
                )
            except OSError as exc:
                issues.append(
                    PluginDiscoveryIssue(
                        resolved_root,
                        f"Unable to scan plugin directory: {exc}",
                    )
                )
                continue

        for candidate in candidates:
            try:
                resolved_candidate = candidate.resolve()
            except OSError as exc:
                issues.append(
                    PluginDiscoveryIssue(candidate, f"Unable to resolve plugin path: {exc}")
                )
                continue
            if not resolved_candidate.is_relative_to(resolved_root):
                issues.append(
                    PluginDiscoveryIssue(
                        candidate,
                        "Plugin directory resolves outside the approved directory",
                    )
                )
                continue
            if find_manifest_file(resolved_candidate) is None:
                continue
            try:
                manifest = load_manifest(resolved_candidate)
            except PluginValidationError as exc:
                issues.append(PluginDiscoveryIssue(resolved_candidate, str(exc)))
                continue
            manifests.append(manifest)

    return tuple(manifests), tuple(issues)


def _module_name(plugin_name: str, entry_path: Path) -> str:
    safe_name = re.sub(r"[^A-Za-z0-9_]", "_", plugin_name)
    suffix = abs(hash(str(entry_path))) % 10**8
    return f"_nebula_plugin_{safe_name}_{suffix}"


def load_plugin_module(manifest: PluginManifest) -> ModuleType:
    """Load a plugin's entry module from its validated plugin directory."""
    directory = manifest.directory.resolve()
    entry_path = (directory / manifest.entry_point).resolve()
    if not entry_path.is_relative_to(directory):
        raise PluginLoadError(f"Plugin {manifest.name}: entry point escapes plugin directory")
    if not entry_path.is_file():
        raise PluginLoadError(
            f"Plugin {manifest.name}: entry point not found: {manifest.entry_point}"
        )

    module_name = _module_name(manifest.name, entry_path)
    try:
        spec = importlib.util.spec_from_file_location(module_name, entry_path)
        if spec is None or spec.loader is None:
            raise PluginLoadError(f"Plugin {manifest.name}: unable to create module spec")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    except PluginLoadError:
        sys.modules.pop(module_name, None)
        raise
    except BaseException as exc:
        sys.modules.pop(module_name, None)
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise PluginLoadError(f"Plugin {manifest.name} failed to load module: {exc}") from exc
    return module


def load_plugin_commands(manifest: PluginManifest) -> PluginContext:
    """Load a plugin module and execute its ``register(context)`` function."""
    module = load_plugin_module(manifest)
    register = getattr(module, "register", None)
    if not callable(register):
        raise PluginLoadError(f"Plugin {manifest.name}: entry module must define register(context)")

    context = PluginContext(manifest.name)
    try:
        register(context)
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise PluginLoadError(f"Plugin {manifest.name} failed during registration: {exc}") from exc
    return context
