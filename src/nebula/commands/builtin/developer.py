"""Developer tool built-in commands."""

from __future__ import annotations

import sys
from collections.abc import Callable

from nebula.commands.builtin.common import make_metadata
from nebula.commands.builtin.context import BuiltinContext
from nebula.execution.executor import CommandResult
from nebula.execution.process import run_process
from nebula.security.risk import RiskLevel

DEVELOPER_TOOLS = (
    ("git", "Git"),
    ("python", "Python"),
    ("node", "Node.js"),
    ("npm", "npm"),
    ("docker", "Docker"),
)


def _executable_for(tool: str) -> str:
    return sys.executable if tool == "python" else tool


def _make_tool_handler(
    context: BuiltinContext,
    tool: str,
) -> Callable[..., CommandResult]:
    executable = _executable_for(tool)

    def handler(*args: str) -> CommandResult:
        result = run_process([executable, *args], timeout=context.timeout)
        return CommandResult(
            exit_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )

    return handler


def register(context: BuiltinContext) -> None:
    registry = context.registry
    for prefix in ("dev", "developer"):
        for tool, label in DEVELOPER_TOOLS:
            registry.register(
                f"{prefix} {tool}",
                _make_tool_handler(context, tool),
                make_metadata(
                    f"Run {label} with the provided arguments.",
                    f"{prefix} {tool} [arguments...]",
                    risk_level=RiskLevel.UNKNOWN,
                    arguments=("arguments - arguments passed to the tool",),
                    examples=(f"{prefix} {tool} --version",),
                    expected_output=(
                        f"Captured output and exit code from {label}. "
                        "Confirmation is required because arguments are arbitrary."
                    ),
                ),
            )
