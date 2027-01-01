"""Plugin manifest loading and validation for Nebula."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nebula.configuration.loader import load_yaml_file
from nebula.configuration.schema import ConfigLoadError
from nebula.plugins.api import RESERVED_PLUGIN_COMMAND_NAMES, PluginValidationError

MANIFEST_FILENAMES = (
    "plugin.yaml",
    "plugin.yml",
    "manifest.yaml",
    "manifest.yml",
)
PLUGIN_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
SUPPORTED_OS_VALUES = frozenset({"windows", "linux", "macos"})
REQUIRED_MANIFEST_FIELDS = frozenset(
    {
        "name",
        "version",
        "description",
        "author",
        "api_version",
        "supported_os",
        "commands",
        "dependencies",
        "permissions",
    }
)
ALLOWED_MANIFEST_FIELDS = REQUIRED_MANIFEST_FIELDS | {"entry_point"}
DEFAULT_ENTRY_POINT = "plugin.py"


@dataclass(frozen=True)
class PluginManifest:
    """Validated metadata for one plugin directory."""

    name: str
    version: str
    description: str
    author: str
    api_version: str
    supported_os: tuple[str, ...]
    commands: tuple[str, ...]
    dependencies: tuple[str, ...]
    permissions: tuple[str, ...]
    entry_point: str
    directory: Path
    manifest_path: Path

    @property
    def command_paths(self) -> tuple[tuple[str, ...], ...]:
        return tuple(tuple(command.split()) for command in self.commands)


def find_manifest_file(directory: str | Path) -> Path | None:
    """Return the first supported manifest file in a directory."""
    plugin_dir = Path(directory)
    for filename in MANIFEST_FILENAMES:
        candidate = plugin_dir / filename
        if candidate.is_file():
            return candidate
    return None


def load_manifest(plugin_directory: str | Path) -> PluginManifest:
    """Load and validate a plugin manifest from a plugin directory."""
    directory = Path(plugin_directory).resolve()
    manifest_path = find_manifest_file(directory)
    if manifest_path is None:
        raise PluginValidationError(f"No plugin manifest found in plugin directory: {directory}")
    try:
        data = load_yaml_file(manifest_path)
    except ConfigLoadError as exc:
        raise PluginValidationError(str(exc)) from exc
    return validate_manifest_data(
        data,
        directory=directory,
        manifest_path=manifest_path,
    )


def _require_non_empty_string(
    data: Mapping[str, Any],
    field: str,
    *,
    manifest_path: Path,
) -> str:
    value = data[field]
    if not isinstance(value, str) or not value.strip():
        raise PluginValidationError(
            f"{manifest_path}: manifest field '{field}' must be a non-empty string"
        )
    return value


def _string_list(
    data: Mapping[str, Any],
    field: str,
    *,
    manifest_path: Path,
    allow_empty: bool = True,
    lowercase: bool = False,
) -> tuple[str, ...]:
    value = data[field]
    if not isinstance(value, list):
        raise PluginValidationError(f"{manifest_path}: manifest field '{field}' must be a list")
    if not allow_empty and not value:
        raise PluginValidationError(f"{manifest_path}: manifest field '{field}' must not be empty")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise PluginValidationError(
                f"{manifest_path}: manifest field '{field}' entries must be non-empty strings"
            )
        normalized = item.strip().lower() if lowercase else item.strip()
        items.append(normalized)
    return tuple(items)


def _validate_commands(
    data: Mapping[str, Any],
    *,
    manifest_path: Path,
) -> tuple[str, ...]:
    commands = _string_list(
        data,
        "commands",
        manifest_path=manifest_path,
        allow_empty=True,
    )
    seen: set[tuple[str, ...]] = set()
    normalized: list[str] = []
    for command in commands:
        parts = tuple(command.split())
        if not parts or any(not part for part in parts):
            raise PluginValidationError(
                f"{manifest_path}: invalid command path in manifest: {command!r}"
            )
        if parts[0].lower() in RESERVED_PLUGIN_COMMAND_NAMES:
            raise PluginValidationError(f"{manifest_path}: command uses reserved name: {parts[0]}")
        key = tuple(part.lower() for part in parts)
        if key in seen:
            raise PluginValidationError(
                f"{manifest_path}: duplicate command in manifest: {command}"
            )
        seen.add(key)
        normalized.append(" ".join(parts))
    return tuple(normalized)


def _validate_entry_point(
    data: Mapping[str, Any],
    *,
    directory: Path,
    manifest_path: Path,
) -> str:
    entry_point = data.get("entry_point", DEFAULT_ENTRY_POINT)
    if not isinstance(entry_point, str) or not entry_point.strip():
        raise PluginValidationError(
            f"{manifest_path}: manifest field 'entry_point' must be a non-empty string"
        )
    entry_path = Path(entry_point)
    if entry_path.is_absolute() or ".." in entry_path.parts:
        raise PluginValidationError(
            f"{manifest_path}: entry_point must be a relative path inside the plugin directory"
        )
    if entry_path.suffix.lower() != ".py":
        raise PluginValidationError(
            f"{manifest_path}: entry_point must refer to a Python (.py) file"
        )
    resolved = (directory / entry_path).resolve()
    if not resolved.is_relative_to(directory.resolve()):
        raise PluginValidationError(f"{manifest_path}: entry_point escapes the plugin directory")
    return entry_point


def validate_manifest_data(
    data: Any,
    *,
    directory: str | Path,
    manifest_path: str | Path,
) -> PluginManifest:
    """Validate raw manifest data and return a PluginManifest."""
    plugin_directory = Path(directory).resolve()
    manifest_file = Path(manifest_path)
    if not isinstance(data, Mapping):
        raise PluginValidationError(f"{manifest_file}: plugin manifest root must be a mapping")

    missing = sorted(REQUIRED_MANIFEST_FIELDS - set(data.keys()))
    if missing:
        raise PluginValidationError(
            f"{manifest_file}: missing required manifest field(s): {', '.join(missing)}"
        )
    unknown = sorted(str(key) for key in data.keys() if key not in ALLOWED_MANIFEST_FIELDS)
    if unknown:
        raise PluginValidationError(
            f"{manifest_file}: unknown manifest field(s): {', '.join(unknown)}"
        )

    name = _require_non_empty_string(data, "name", manifest_path=manifest_file)
    if not PLUGIN_NAME_PATTERN.fullmatch(name):
        raise PluginValidationError(f"{manifest_file}: invalid plugin name: {name!r}")

    version_raw = data["version"]
    if isinstance(version_raw, bool) or not isinstance(version_raw, (str, int, float)):
        raise PluginValidationError(
            f"{manifest_file}: manifest field 'version' must be a string or number"
        )
    version = str(version_raw).strip()
    if not version:
        raise PluginValidationError(f"{manifest_file}: manifest field 'version' must not be empty")

    description = _require_non_empty_string(data, "description", manifest_path=manifest_file)
    author = _require_non_empty_string(data, "author", manifest_path=manifest_file)

    api_version_raw = data["api_version"]
    if isinstance(api_version_raw, bool) or not isinstance(api_version_raw, (str, int, float)):
        raise PluginValidationError(
            f"{manifest_file}: manifest field 'api_version' must be a string or number"
        )
    api_version = str(api_version_raw).strip()
    if not api_version:
        raise PluginValidationError(
            f"{manifest_file}: manifest field 'api_version' must not be empty"
        )

    supported_os = _string_list(
        data,
        "supported_os",
        manifest_path=manifest_file,
        allow_empty=False,
        lowercase=True,
    )
    invalid_os = [value for value in supported_os if value not in SUPPORTED_OS_VALUES]
    if invalid_os:
        raise PluginValidationError(
            f"{manifest_file}: unsupported operating system value(s): {', '.join(invalid_os)}"
        )

    commands = _validate_commands(data, manifest_path=manifest_file)

    dependencies = _string_list(
        data,
        "dependencies",
        manifest_path=manifest_file,
        allow_empty=True,
    )
    for dependency in dependencies:
        if not PLUGIN_NAME_PATTERN.fullmatch(dependency):
            raise PluginValidationError(f"{manifest_file}: invalid dependency name: {dependency!r}")

    permissions = _string_list(
        data,
        "permissions",
        manifest_path=manifest_file,
        allow_empty=True,
    )

    entry_point = _validate_entry_point(
        data,
        directory=plugin_directory,
        manifest_path=manifest_file,
    )

    return PluginManifest(
        name=name,
        version=version,
        description=description,
        author=author,
        api_version=api_version,
        supported_os=supported_os,
        commands=commands,
        dependencies=dependencies,
        permissions=permissions,
        entry_point=entry_point,
        directory=plugin_directory,
        manifest_path=manifest_file,
    )
