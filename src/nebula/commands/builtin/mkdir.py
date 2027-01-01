"""Root directory creation command retained for cross-platform compatibility."""

from __future__ import annotations

from pathlib import Path

from nebula.commands.builtin.common import error_result, make_metadata, usage_error
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel


def _mkdir_handler(*args: str) -> object:
    if len(args) != 1:
        return usage_error("mkdir <path>")
    target = Path(args[0]).expanduser()
    if target.exists() or target.is_symlink():
        return error_result(f"Path already exists: {target}")
    try:
        target.mkdir()
    except OSError as exc:
        return error_result(f"Unable to create directory {target}: {exc}")
    return f"Directory created: {target}\n"


def _remove_directory_handler(*args: str) -> object:
    if len(args) != 1:
        return usage_error("no mkdir <path>")
    target = Path(args[0]).expanduser()
    if target.is_symlink():
        return error_result(f"Refusing to remove symlink: {target}")
    if not target.exists():
        return error_result(f"Directory does not exist: {target}")
    if not target.is_dir():
        return error_result(f"Not a directory: {target}")
    try:
        resolved = target.resolve()
    except OSError as exc:
        return error_result(f"Unable to resolve path: {exc}")

    if resolved.parent == resolved:
        return error_result(f"Refusing to remove filesystem root: {target}")
    try:
        cwd = Path.cwd().resolve()
    except OSError:
        cwd = Path.cwd()
    if cwd.is_relative_to(resolved):
        return error_result(f"Refusing to remove current working directory or its parent: {target}")
    try:
        has_entries = next(target.iterdir(), None) is not None
    except OSError as exc:
        return error_result(f"Unable to inspect directory {target}: {exc}")
    if has_entries:
        return error_result(f"Directory is not empty; refusing to remove: {target}")
    try:
        target.rmdir()
    except OSError as exc:
        return error_result(f"Unable to remove directory {target}: {exc}")
    return f"Directory removed: {target}\n"


def register(context: BuiltinContext) -> None:
    """Register the ``mkdir`` command and its inverse."""
    context.registry.register(
        "mkdir",
        _mkdir_handler,
        make_metadata(
            "Create a directory.",
            "mkdir <path>",
            risk_level=RiskLevel.MODERATE,
            arguments=("path - directory path to create",),
            required_arguments=("path",),
            examples=("mkdir workspace", "no mkdir workspace"),
            expected_output=(
                "Directory creation result; removal requires confirmation and refuses "
                "non-empty directories, symlinks, and the current directory tree."
            ),
            supports_negation=True,
            inverse_operation="Remove empty directory",
            inverse_risk_level=RiskLevel.DANGEROUS,
        ),
        inverse_handler=_remove_directory_handler,
    )


__all__ = ["register"]
