"""Security built-in commands."""

from __future__ import annotations

from nebula.commands.builtin.common import (
    make_metadata,
    usage_error,
    validate_target,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.execution.executor import CommandResult
from nebula.security.risk import RiskLevel


def register(context: BuiltinContext) -> None:
    registry = context.registry
    adapter = context.adapter

    def ports_handler(*args: str) -> object:
        if args:
            return usage_error("security ports")
        return f"{adapter.get_open_ports()}\n"

    def firewall_handler(*args: str) -> object:
        if args:
            return usage_error("security firewall")
        return f"{adapter.get_firewall_status()}\n"

    def diagnose_handler(*args: str) -> object:
        if len(args) > 1:
            return usage_error("security diagnose [host]")
        if args:
            host = args[0]
            validation_error = validate_target(host)
            if validation_error is not None:
                return CommandResult(exit_code=1, stderr=f"Error: {validation_error}\n")
            return f"{adapter.get_connection_diagnostics(host)}\n"
        return f"{adapter.get_connection_diagnostics()}\n"

    def info_handler(*args: str) -> object:
        if args:
            return usage_error("security info")
        return f"{adapter.get_security_info()}\n"

    registry.register(
        "security ports",
        ports_handler,
        make_metadata(
            "Inspect listening ports.",
            "security ports",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("security ports",),
            expected_output="Listening ports or a no-listeners message.",
        ),
    )
    registry.register(
        "security firewall",
        firewall_handler,
        make_metadata(
            "Show firewall status (read-only).",
            "security firewall",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("security firewall",),
            expected_output="Firewall status information from the platform tool.",
        ),
    )
    registry.register(
        "security diagnose",
        diagnose_handler,
        make_metadata(
            "Show local network diagnostics or resolve a host.",
            "security diagnose [host]",
            risk_level=RiskLevel.SAFE,
            arguments=("host - optional hostname to resolve",),
            examples=("security diagnose", "security diagnose localhost"),
            expected_output="Local IP/DNS diagnostics or resolved host addresses.",
        ),
    )
    registry.register(
        "security info",
        info_handler,
        make_metadata(
            "Show security-related system information.",
            "security info",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("security info",),
            expected_output="Operating system, hostname, user, and runtime details.",
        ),
    )
