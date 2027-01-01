"""YAML configuration file loading for Nebula."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from nebula.configuration.schema import (
    ConfigLayer,
    ConfigLoadError,
    validate_config_data,
)


class _UniqueKeyLoader(yaml.SafeLoader):
    """YAML safe loader that rejects duplicate mapping keys."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def load_yaml_file(path: str | Path) -> Any:
    """Read and parse a YAML file safely, rejecting duplicate keys."""
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigLoadError(f"Unable to read configuration file {file_path}: {exc}") from exc
    try:
        return yaml.load(text, Loader=_UniqueKeyLoader)
    except yaml.YAMLError as exc:
        raise ConfigLoadError(f"Invalid YAML in {file_path}: {exc}") from exc


def load_config_layer(
    path: str | Path,
    *,
    required: bool = False,
) -> ConfigLayer | None:
    """Load and validate one configuration file.

    Returns ``None`` for a missing optional file. Missing required files raise
    ``ConfigLoadError``.
    """
    file_path = Path(path)
    if not file_path.exists():
        if required:
            raise ConfigLoadError(f"Configuration file not found: {file_path}")
        return None
    data = load_yaml_file(file_path)
    return validate_config_data(data, source=file_path)
