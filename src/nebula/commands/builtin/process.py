"""Process built-in commands."""

from __future__ import annotations

import os

from nebula.commands.builtin.common import (
    error_result,
    make_metadata,
    parse_pid,
    usage_error,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel


def register(context: BuiltinContext) -> None:
    registry = context.registry
    adapter = context.adapter

    def list_handler(*args: str) -> object:
        if args:
            return usage_error("process list")
        return f"{adapter.get_process_list()}\n"

    def info_handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error("process info <pid>")
        pid = parse_pid(args[0])
        if pid is None:
            return error_result(f"Invalid process ID: {args[0]}")
        return f"{adapter.get_process_info(pid)}\n"

    def search_handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error("process search <pattern>")
        pattern = args[0]
        if not pattern:
            return error_result("Search pattern must not be empty.")
        output = adapter.get_process_list()
        matches = [line for line in output.splitlines() if pattern.lower() in line.lower()]
        if not matches:
            return f"No processes matching: {pattern}\n"
        return "\n".join(matches) + "\n"

    def terminate_handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error("process terminate <pid>")
        pid = parse_pid(args[0])
        if pid is None:
            return error_result(f"Invalid process ID: {args[0]}")
        if pid == os.getpid():
            return error_result("Refusing to terminate Nebula itself.")
        return f"{adapter.terminate_process(pid)}\n"

    registry.register(
        "process list",
        list_handler,
        make_metadata(
            "List running processes.",
            "process list",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("process list",),
            expected_output="Running process listing.",
        ),
    )
    registry.register(
        "process info",
        info_handler,
        make_metadata(
            "Show information for a specific process.",
            "process info <pid>",
            risk_level=RiskLevel.SAFE,
            arguments=("pid - positive integer process ID",),
            required_arguments=("pid",),
            examples=("process info 1234",),
            expected_output="Details for the requested process ID.",
        ),
    )
    registry.register(
        "process search",
        search_handler,
        make_metadata(
            "Search running processes by text.",
            "process search <pattern>",
            risk_level=RiskLevel.SAFE,
            arguments=("pattern - text to match in process listings",),
            required_arguments=("pattern",),
            examples=("process search python",),
            expected_output="Matching process lines or a no-match message.",
        ),
    )
    registry.register(
        "process terminate",
        terminate_handler,
        make_metadata(
            "Terminate a process by PID; requires confirmation.",
            "process terminate <pid>",
            risk_level=RiskLevel.DANGEROUS,
            arguments=("pid - positive integer process ID",),
            required_arguments=("pid",),
            examples=("process terminate 1234",),
            expected_output=(
                "Confirmation prompt, then the platform termination result. "
                "Termination does not reverse effects already performed."
            ),
        ),
    )
