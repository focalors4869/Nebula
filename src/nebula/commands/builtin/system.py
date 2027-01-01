"""System built-in commands."""

from __future__ import annotations

from nebula.commands.builtin.common import make_metadata, usage_error
from nebula.commands.builtin.context import BuiltinContext
from nebula.security.risk import RiskLevel


def register(context: BuiltinContext) -> None:
    registry = context.registry
    adapter = context.adapter

    def info_handler(*args: str) -> object:
        if args:
            return usage_error("system info")
        return f"{adapter.get_system_info()}\n"

    def cpu_handler(*args: str) -> object:
        if args:
            return usage_error("system cpu")
        return f"{adapter.get_cpu_info()}\n"

    def memory_handler(*args: str) -> object:
        if args:
            return usage_error("system memory")
        return f"{adapter.get_memory_info()}\n"

    def disk_handler(*args: str) -> object:
        if len(args) > 1:
            return usage_error("system disk [path]")
        path = args[0] if args else "."
        return f"{adapter.get_disk_info(path)}\n"

    def uptime_handler(*args: str) -> object:
        if args:
            return usage_error("system uptime")
        return f"{adapter.get_uptime()}\n"

    def services_handler(*args: str) -> object:
        if args:
            return usage_error("system services")
        return f"{adapter.get_services()}\n"

    def logs_handler(*args: str) -> object:
        if args:
            return usage_error("system logs")
        output = adapter.get_system_logs()
        lines = output.splitlines()
        if len(lines) > 40:
            lines = lines[-40:]
        if not lines:
            return "(no log entries)\n"
        return "\n".join(lines) + "\n"

    registry.register(
        "system info",
        info_handler,
        make_metadata(
            "Display operating system information.",
            "system info",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("system info",),
            expected_output="Operating system, version, hostname, and environment details.",
        ),
    )
    registry.register(
        "system cpu",
        cpu_handler,
        make_metadata(
            "Display CPU information.",
            "system cpu",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("system cpu",),
            expected_output="Processor description and logical CPU count.",
        ),
    )
    registry.register(
        "system memory",
        memory_handler,
        make_metadata(
            "Display memory usage information.",
            "system memory",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("system memory",),
            expected_output="Total, available, and used memory information.",
        ),
    )
    registry.register(
        "system disk",
        disk_handler,
        make_metadata(
            "Display disk usage for a path.",
            "system disk [path]",
            risk_level=RiskLevel.SAFE,
            arguments=("path - optional path to inspect (default: current directory)",),
            examples=("system disk", "system disk ."),
            expected_output="Total, used, and free disk space with usage percentage.",
        ),
    )
    registry.register(
        "system uptime",
        uptime_handler,
        make_metadata(
            "Display system uptime.",
            "system uptime",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("system uptime",),
            expected_output="System uptime duration.",
        ),
    )
    registry.register(
        "system services",
        services_handler,
        make_metadata(
            "List system services.",
            "system services",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("system services",),
            expected_output="System service status listing.",
        ),
    )
    registry.register(
        "system logs",
        logs_handler,
        make_metadata(
            "Display recent system log entries.",
            "system logs",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("system logs",),
            expected_output="Recent system log entries (bounded output).",
        ),
    )
