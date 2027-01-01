"""File built-in commands with explicit safety rules."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from nebula.commands.builtin.common import (
    error_result,
    make_metadata,
    usage_error,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel


def _list_handler(*args: str) -> object:
    if len(args) > 1:
        return usage_error("file list [path]")
    raw_path = args[0] if args else "."
    target = Path(raw_path).expanduser()
    if not target.exists():
        return error_result(f"Path does not exist: {target}")
    if not target.is_dir():
        return error_result(f"Not a directory: {target}")
    try:
        entries = sorted(target.iterdir(), key=lambda entry: entry.name.lower())
    except OSError as exc:
        return error_result(f"Unable to list {target}: {exc}")

    lines = [f"Directory: {target}"]
    if not entries:
        lines.append("  (empty)")
    else:
        for entry in entries:
            try:
                is_directory = entry.is_dir()
            except OSError:
                is_directory = False
            kind = "DIR " if is_directory else "FILE"
            lines.append(f"  {kind} {entry.name}")
    return "\n".join(lines) + "\n"


def _cd_handler(*args: str) -> object:
    if len(args) != 1:
        return usage_error("file cd <path>")
    target = Path(args[0]).expanduser()
    if not target.exists():
        return error_result(f"Path does not exist: {target}")
    if not target.is_dir():
        return error_result(f"Not a directory: {target}")
    try:
        resolved = target.resolve()
        os.chdir(resolved)
    except OSError as exc:
        return error_result(f"Unable to change directory: {exc}")
    return f"Changed directory to: {resolved}\n"


def _mkdir_handler(*args: str) -> object:
    if len(args) != 1:
        return usage_error("file mkdir <path>")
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


def _copy_handler(*args: str) -> object:
    if len(args) != 2:
        return usage_error("file copy <source> <destination>")
    source = Path(args[0]).expanduser()
    destination = Path(args[1]).expanduser()
    if not source.exists():
        return error_result(f"Source does not exist: {source}")

    target = destination
    if destination.is_dir():
        target = destination / source.name
        if target.exists() or target.is_symlink():
            return error_result(f"Destination already exists: {target}")
    elif destination.exists() or destination.is_symlink():
        return error_result(f"Destination already exists: {destination}")

    try:
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    except OSError as exc:
        return error_result(f"Unable to copy {source} to {target}: {exc}")
    return f"Copied: {source} -> {target}\n"


def _move_handler(*args: str) -> object:
    if len(args) != 2:
        return usage_error("file move <source> <destination>")
    source = Path(args[0]).expanduser()
    destination = Path(args[1]).expanduser()
    if not source.exists():
        return error_result(f"Source does not exist: {source}")

    target = destination
    if destination.is_dir():
        target = destination / source.name
        if target.exists() or target.is_symlink():
            return error_result(f"Destination already exists: {target}")
    elif destination.exists() or destination.is_symlink():
        return error_result(f"Destination already exists: {destination}")

    try:
        shutil.move(str(source), str(destination))
    except OSError as exc:
        return error_result(f"Unable to move {source} to {target}: {exc}")
    return f"Moved: {source} -> {target}\n"


def _delete_handler(*args: str) -> object:
    if len(args) != 1:
        return usage_error("file delete <path>")
    target = Path(args[0]).expanduser()
    if not os.path.lexists(target):
        return error_result(f"Path does not exist: {target}")
    if target.is_dir() and not target.is_symlink():
        return error_result(f"Refusing to delete directory: {target}. Only files can be deleted.")
    try:
        target.unlink()
    except OSError as exc:
        return error_result(f"Unable to delete {target}: {exc}")
    return f"Deleted: {target}\n"


def register(context: BuiltinContext) -> None:
    registry = context.registry

    registry.register(
        "file list",
        _list_handler,
        make_metadata(
            "List files and directories.",
            "file list [path]",
            risk_level=RiskLevel.SAFE,
            arguments=("path - optional directory path (default: current directory)",),
            examples=("file list", "file list ."),
            expected_output="Directory entries with file/directory markers.",
        ),
    )
    registry.register(
        "file cd",
        _cd_handler,
        make_metadata(
            "Change the current working directory.",
            "file cd <path>",
            risk_level=RiskLevel.SAFE,
            arguments=("path - destination directory",),
            required_arguments=("path",),
            examples=("file cd subdir",),
            expected_output="Confirmation of the new working directory.",
        ),
    )
    mkdir_arguments = ("path - directory path to create",)
    mkdir_examples = ("file mkdir workspace", "no file mkdir workspace")
    mkdir_expected = (
        "Directory creation result; removal requires confirmation and refuses "
        "non-empty directories, symlinks, and the current directory tree."
    )
    file_mkdir_metadata = make_metadata(
        "Create a directory.",
        "file mkdir <path>",
        risk_level=RiskLevel.MODERATE,
        arguments=mkdir_arguments,
        required_arguments=("path",),
        examples=mkdir_examples,
        expected_output=mkdir_expected,
        supports_negation=True,
        inverse_operation="Remove empty directory",
        inverse_risk_level=RiskLevel.DANGEROUS,
    )
    registry.register(
        "file mkdir",
        _mkdir_handler,
        file_mkdir_metadata,
        inverse_handler=_remove_directory_handler,
    )

    top_mkdir_metadata = make_metadata(
        "Create a directory.",
        "mkdir <path>",
        risk_level=RiskLevel.MODERATE,
        arguments=mkdir_arguments,
        required_arguments=("path",),
        examples=("mkdir cli", "no mkdir cli"),
        expected_output=mkdir_expected,
        supports_negation=True,
        inverse_operation="Remove empty directory",
        inverse_risk_level=RiskLevel.DANGEROUS,
    )
    registry.register(
        "mkdir",
        _mkdir_handler,
        top_mkdir_metadata,
        inverse_handler=_remove_directory_handler,
    )
    registry.register(
        "file copy",
        _copy_handler,
        make_metadata(
            "Copy a file or directory without overwriting an existing destination.",
            "file copy <source> <destination>",
            risk_level=RiskLevel.MODERATE,
            arguments=(
                "source - file or directory to copy",
                "destination - destination path or existing directory",
            ),
            required_arguments=("source", "destination"),
            examples=("file copy notes.txt backup/notes.txt",),
            expected_output="Confirmation of copied source and destination.",
        ),
    )
    registry.register(
        "file move",
        _move_handler,
        make_metadata(
            "Move a file or directory without overwriting an existing destination.",
            "file move <source> <destination>",
            risk_level=RiskLevel.MODERATE,
            arguments=(
                "source - file or directory to move",
                "destination - destination path or existing directory",
            ),
            required_arguments=("source", "destination"),
            examples=("file move notes.txt archive/notes.txt",),
            expected_output="Confirmation of moved source and destination.",
        ),
    )
    registry.register(
        "file delete",
        _delete_handler,
        make_metadata(
            "Delete a single file. Directories are not deleted.",
            "file delete <path>",
            risk_level=RiskLevel.DANGEROUS,
            arguments=("path - file path to delete",),
            required_arguments=("path",),
            examples=("file delete temporary.log",),
            expected_output="Confirmation that the file was deleted after confirmation.",
        ),
    )
