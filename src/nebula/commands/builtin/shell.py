"""Shell built-in commands implemented internally (cd, export, set)."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path

from nebula.commands.builtin.common import (
    error_result,
    make_metadata,
    usage_error,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel

ENVIRONMENT_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _cd_command_handler(*args: str) -> object:
    if len(args) != 1:
        return usage_error("cd <path>")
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


def _make_environment_handler(usage: str) -> Callable[..., object]:
    def handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error(usage)
        assignment = args[0]
        if "=" not in assignment:
            return error_result("Invalid assignment; expected NAME=VALUE.")
        name, value = assignment.split("=", 1)
        if not ENVIRONMENT_NAME_PATTERN.fullmatch(name):
            return error_result(f"Invalid environment variable name: {name!r}")
        try:
            os.environ[name] = value
        except (OSError, ValueError) as exc:
            return error_result(f"Unable to set environment variable {name}: {exc}")
        return f"Environment variable set: {name}\n"

    return handler


export_handler = _make_environment_handler("export NAME=VALUE")
set_handler = _make_environment_handler("set NAME=VALUE")


def register(context: BuiltinContext) -> None:
    registry = context.registry

    registry.register(
        "cd",
        _cd_command_handler,
        make_metadata(
            "Change the current working directory.",
            "cd <path>",
            risk_level=RiskLevel.SAFE,
            arguments=("path - destination directory",),
            required_arguments=("path",),
            examples=("cd subdir",),
            expected_output="Confirmation of the new working directory.",
        ),
    )
    registry.register(
        "export",
        export_handler,
        make_metadata(
            "Set an environment variable for subsequent commands.",
            "export NAME=VALUE",
            risk_level=RiskLevel.MODERATE,
            arguments=("NAME=VALUE - environment variable assignment",),
            required_arguments=("NAME=VALUE",),
            examples=("export NEBULA_MODE=dev",),
            expected_output=(
                "Confirmation with the variable name; the value is not echoed "
                "and sensitive assignments are masked in previews/history."
            ),
        ),
    )
    registry.register(
        "set",
        set_handler,
        make_metadata(
            "Set an environment variable for subsequent commands.",
            "set NAME=VALUE",
            risk_level=RiskLevel.MODERATE,
            arguments=("NAME=VALUE - environment variable assignment",),
            required_arguments=("NAME=VALUE",),
            examples=("set NEBULA_MODE=dev",),
            expected_output=(
                "Confirmation with the variable name; the value is not echoed "
                "and sensitive assignments are masked in previews/history."
            ),
        ),
    )
