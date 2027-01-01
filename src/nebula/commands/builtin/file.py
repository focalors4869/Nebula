"""File built-in commands with explicit safety rules."""

from __future__ import annotations

import fnmatch
import hashlib
import os
import shutil
import sys
from pathlib import Path

from nebula.commands.builtin.common import (
    error_result,
    make_metadata,
    usage_error,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel

_MAX_FIND_RESULTS = 1000
_MAX_TREE_ENTRIES = 1000
_HASH_ALGORITHMS = {
    "md5": hashlib.md5,
    "sha1": hashlib.sha1,
    "sha256": hashlib.sha256,
    "sha512": hashlib.sha512,
}
_TREE_UNICODE_CONNECTORS = ("├── ", "└── ", "│   ", "    ")
_TREE_ASCII_CONNECTORS = ("|-- ", "`-- ", "|   ", "    ")


def _tree_connectors() -> tuple[str, str, str, str]:
    encoding = getattr(sys.stdout, "encoding", None)
    if encoding:
        try:
            "".join(_TREE_UNICODE_CONNECTORS).encode(encoding)
        except (LookupError, UnicodeEncodeError):
            return _TREE_ASCII_CONNECTORS
    return _TREE_UNICODE_CONNECTORS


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


def _find_handler(*args: str) -> object:
    if len(args) not in (1, 2):
        return usage_error("file find <pattern> [path]")
    pattern = args[0]
    if not pattern:
        return error_result("Pattern must not be empty.")
    if "\x00" in pattern:
        return error_result("Pattern must not contain NUL characters.")
    root = Path(args[1] if len(args) == 2 else ".").expanduser()
    if not root.exists():
        return error_result(f"Path does not exist: {root}")
    if not root.is_dir():
        return error_result(f"Not a directory: {root}")

    matches: list[str] = []
    truncated = False
    lowered_pattern = pattern.lower()
    for current, dirnames, filenames in os.walk(
        root,
        topdown=True,
        onerror=lambda exc: None,
        followlinks=False,
    ):
        current_path = Path(current)
        dirnames[:] = sorted(
            [name for name in dirnames if not (current_path / name).is_symlink()],
            key=str.lower,
        )
        filenames.sort(key=str.lower)
        for name in (*dirnames, *filenames):
            relative = (current_path / name).relative_to(root)
            relative_text = relative.as_posix()
            if fnmatch.fnmatchcase(name.lower(), lowered_pattern) or fnmatch.fnmatchcase(
                relative_text.lower(),
                lowered_pattern,
            ):
                matches.append(relative_text)
                if len(matches) >= _MAX_FIND_RESULTS:
                    truncated = True
                    break
        if truncated:
            break

    if not matches:
        return f"No matches for pattern: {pattern}\n"
    lines = [f"Search root: {root}", f"Pattern: {pattern}"]
    lines.extend(f"  {match}" for match in matches)
    if truncated:
        lines.append(f"  ... results truncated at {_MAX_FIND_RESULTS} entries")
    return "\n".join(lines) + "\n"


def _tree_handler(*args: str) -> object:
    if len(args) > 1:
        return usage_error("file tree [path]")
    target = Path(args[0] if args else ".").expanduser()
    if not target.exists():
        return error_result(f"Path does not exist: {target}")
    if not target.is_dir():
        return error_result(f"Not a directory: {target}")

    lines = [f"{target}{os.sep}"]
    count = 0
    truncated = False
    branch_connector, last_connector, vertical_prefix, indent = _tree_connectors()

    def walk(directory: Path, prefix: str) -> None:
        nonlocal count, truncated
        try:
            entries = sorted(directory.iterdir(), key=lambda entry: entry.name.lower())
        except OSError as exc:
            lines.append(f"{prefix}[error: {exc}]")
            return
        for index, entry in enumerate(entries):
            if count >= _MAX_TREE_ENTRIES:
                truncated = True
                return
            count += 1
            last = index == len(entries) - 1
            connector = last_connector if last else branch_connector
            try:
                is_symlink = entry.is_symlink()
                is_directory = entry.is_dir() and not is_symlink
            except OSError:
                is_symlink = False
                is_directory = False
            suffix = "/" if is_directory else ("@" if is_symlink else "")
            lines.append(f"{prefix}{connector}{entry.name}{suffix}")
            if is_directory:
                walk(entry, prefix + (indent if last else vertical_prefix))

    walk(target, "")
    if truncated:
        lines.append(f"... tree truncated at {_MAX_TREE_ENTRIES} entries")
    return "\n".join(lines) + "\n"


def _hash_handler(*args: str) -> object:
    if len(args) not in (1, 2):
        return usage_error("file hash <path> [algorithm]")
    target = Path(args[0]).expanduser()
    algorithm = (args[1] if len(args) == 2 else "sha256").lower()
    factory = _HASH_ALGORITHMS.get(algorithm)
    if factory is None:
        supported = ", ".join(sorted(_HASH_ALGORITHMS))
        return error_result(
            f"Unsupported hash algorithm: {algorithm}. Supported algorithms: {supported}."
        )
    if not target.exists():
        return error_result(f"Path does not exist: {target}")
    if not target.is_file():
        return error_result(f"Not a file: {target}")
    try:
        hasher = factory()
        with target.open("rb") as handle:
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    break
                hasher.update(chunk)
        size = target.stat().st_size
    except OSError as exc:
        return error_result(f"Unable to hash {target}: {exc}")
    return (
        f"Algorithm: {algorithm}\nPath: {target}\nSize: {size} bytes\nHash: {hasher.hexdigest()}\n"
    )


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
    registry.register(
        "file find",
        _find_handler,
        make_metadata(
            "Find files and directories by name pattern recursively.",
            "file find <pattern> [path]",
            risk_level=RiskLevel.SAFE,
            arguments=(
                "pattern - shell-style name pattern (for example: *.py)",
                "path - optional directory to search (default: current directory)",
            ),
            required_arguments=("pattern",),
            examples=("file find *.py", "file find notes.txt ."),
            expected_output="Matching relative paths under the search root.",
        ),
    )
    registry.register(
        "file hash",
        _hash_handler,
        make_metadata(
            "Compute a cryptographic hash of a file.",
            "file hash <path> [algorithm]",
            risk_level=RiskLevel.SAFE,
            arguments=(
                "path - file to hash",
                "algorithm - optional hash algorithm: md5, sha1, sha256, sha512 (default: sha256)",
            ),
            required_arguments=("path",),
            examples=("file hash notes.txt", "file hash archive.zip sha512"),
            expected_output="Algorithm, file size, and hexadecimal hash digest.",
        ),
    )
    registry.register(
        "file tree",
        _tree_handler,
        make_metadata(
            "Display a recursive directory tree.",
            "file tree [path]",
            risk_level=RiskLevel.SAFE,
            arguments=("path - optional directory path (default: current directory)",),
            examples=("file tree", "file tree src"),
            expected_output="Indented directory tree using box-drawing connectors.",
        ),
    )
