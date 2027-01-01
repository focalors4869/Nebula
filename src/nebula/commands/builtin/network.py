"""Network built-in commands."""

from __future__ import annotations

import socket

from nebula.commands.builtin.common import (
    make_metadata,
    usage_error,
    validate_target,
)
from nebula.commands.builtin.context import BuiltinContext
from nebula.execution.executor import CommandResult
from nebula.execution.process import run_process
from nebula.security.risk import RiskLevel


def register(context: BuiltinContext) -> None:
    registry = context.registry
    adapter = context.adapter

    def ip_handler(*args: str) -> object:
        if args:
            return usage_error("network ip")
        return f"{adapter.get_ip_info()}\n"

    def dns_handler(*args: str) -> object:
        if len(args) > 1:
            return usage_error("network dns [hostname]")
        if not args:
            return f"{adapter.get_dns_info()}\n"
        host = args[0]
        validation_error = validate_target(host)
        if validation_error is not None:
            return CommandResult(exit_code=1, stderr=f"Error: {validation_error}\n")
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as exc:
            return CommandResult(
                exit_code=1,
                stderr=f"Error: DNS lookup failed for {host}: {exc}\n",
            )
        addresses = sorted({info[4][0] for info in infos})
        return (
            f"Host: {host}\nAddresses:\n"
            + "\n".join(f"  {address}" for address in addresses)
            + "\n"
        )

    def interfaces_handler(*args: str) -> object:
        if args:
            return usage_error("network interfaces")
        return f"{adapter.get_interfaces()}\n"

    def ping_handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error("network ping <host>")
        host = args[0]
        validation_error = validate_target(host)
        if validation_error is not None:
            return CommandResult(exit_code=1, stderr=f"Error: {validation_error}\n")
        result = run_process(adapter.ping_command(host), timeout=context.timeout)
        return CommandResult(
            exit_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )

    def traceroute_handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error("network traceroute <host>")
        host = args[0]
        validation_error = validate_target(host)
        if validation_error is not None:
            return CommandResult(exit_code=1, stderr=f"Error: {validation_error}\n")
        result = run_process(
            adapter.traceroute_command(host),
            timeout=context.timeout,
        )
        return CommandResult(
            exit_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )

    def arp_handler(*args: str) -> object:
        if args:
            return usage_error("network arp")
        return f"{adapter.get_arp_table()}\n"

    def connections_handler(*args: str) -> object:
        if args:
            return usage_error("network connections")
        return f"{adapter.get_network_connections()}\n"

    def route_handler(*args: str) -> object:
        if args:
            return usage_error("network route")
        return f"{adapter.get_route_table()}\n"

    def resolve_handler(*args: str) -> object:
        if len(args) != 1:
            return usage_error("network resolve <host>")
        host = args[0]
        validation_error = validate_target(host)
        if validation_error is not None:
            return CommandResult(exit_code=1, stderr=f"Error: {validation_error}\n")
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError as exc:
            return CommandResult(
                exit_code=1,
                stderr=f"Error: Host resolution failed for {host}: {exc}\n",
            )
        addresses = sorted({info[4][0] for info in infos})
        return (
            f"Host: {host}\nAddresses:\n"
            + "\n".join(f"  {address}" for address in addresses)
            + "\n"
        )

    def wifi_handler(*args: str) -> object:
        if args:
            return usage_error("network wifi")
        return f"{adapter.get_wifi_status()}\n"

    registry.register(
        "network ip",
        ip_handler,
        make_metadata(
            "Display IP configuration for the current system.",
            "network ip",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("network ip",),
            expected_output="IP configuration information for the current system.",
        ),
    )
    registry.register(
        "network dns",
        dns_handler,
        make_metadata(
            "Show DNS configuration or resolve a hostname.",
            "network dns [hostname]",
            risk_level=RiskLevel.SAFE,
            arguments=("hostname - optional hostname to resolve",),
            examples=("network dns", "network dns example.com"),
            expected_output="Configured DNS servers or resolved host addresses.",
        ),
    )
    registry.register(
        "network interfaces",
        interfaces_handler,
        make_metadata(
            "List network interfaces on the current system.",
            "network interfaces",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("network interfaces",),
            expected_output="Network interface details.",
        ),
    )
    registry.register(
        "network ping",
        ping_handler,
        make_metadata(
            "Ping a host using the platform ping command.",
            "network ping <host>",
            risk_level=RiskLevel.SAFE,
            arguments=("host - hostname or IP address to ping",),
            required_arguments=("host",),
            examples=("network ping 127.0.0.1",),
            expected_output="Ping replies and statistics from the host.",
        ),
    )
    registry.register(
        "network traceroute",
        traceroute_handler,
        make_metadata(
            "Trace the network route to a host.",
            "network traceroute <host>",
            risk_level=RiskLevel.SAFE,
            arguments=("host - hostname or IP address to trace",),
            required_arguments=("host",),
            examples=("network traceroute example.com",),
            expected_output="Hop-by-hop route information to the host.",
        ),
    )
    registry.register(
        "network arp",
        arp_handler,
        make_metadata(
            "Display the ARP/neighbor table.",
            "network arp",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("network arp",),
            expected_output="ARP or neighbor table entries.",
        ),
    )
    registry.register(
        "network connections",
        connections_handler,
        make_metadata(
            "Display active network connections.",
            "network connections",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("network connections",),
            expected_output="Active network connection listings.",
        ),
    )
    registry.register(
        "network route",
        route_handler,
        make_metadata(
            "Display the system routing table.",
            "network route",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("network route",),
            expected_output="Routing table entries from the operating system.",
        ),
    )
    registry.register(
        "network resolve",
        resolve_handler,
        make_metadata(
            "Resolve a hostname to IP addresses.",
            "network resolve <host>",
            risk_level=RiskLevel.SAFE,
            arguments=("host - hostname or IP address to resolve",),
            required_arguments=("host",),
            examples=("network resolve localhost", "network resolve example.com"),
            expected_output="Resolved hostname and IP address list.",
        ),
    )
    registry.register(
        "network wifi",
        wifi_handler,
        make_metadata(
            "Display Wi-Fi interface/status information.",
            "network wifi",
            risk_level=RiskLevel.SAFE,
            arguments=("none",),
            examples=("network wifi",),
            expected_output="Wi-Fi interface or wireless status details.",
        ),
    )
