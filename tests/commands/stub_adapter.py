from io import StringIO

from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin.context import SessionControl
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine


class StubAdapter:
    def __init__(self):
        self.terminated = []

    def get_ip_info(self):
        return "ip-info"

    def get_dns_info(self):
        return "dns-info"

    def get_interfaces(self):
        return "interfaces"

    def get_arp_table(self):
        return "arp-table"

    def get_network_connections(self):
        return "connections"

    def get_route_table(self):
        return "route-table"

    def get_wifi_status(self):
        return "wifi-status"

    def get_open_ports(self):
        return "ports"

    def get_firewall_status(self):
        return "firewall-status"

    def get_memory_info(self):
        return "memory-info"

    def get_uptime(self):
        return "uptime-info"

    def get_services(self):
        return "services-info"

    def get_system_logs(self):
        return "logs-info"

    def get_system_info(self):
        return "system-info"

    def get_cpu_info(self):
        return "cpu-info"

    def get_disk_info(self, path="."):
        return f"disk-info:{path}"

    def ping_command(self, host, count=4):
        return ["ping", "-c", str(count), host]

    def traceroute_command(self, host):
        return ["traceroute", host]

    def get_process_list(self):
        return "PID NAME\n1 alpha\n2 beta"

    def get_process_info(self, pid):
        return f"process-info:{pid}"

    def terminate_process(self, pid):
        self.terminated.append(pid)
        return f"terminated:{pid}"

    def get_connection_diagnostics(self, host=None):
        if host is None:
            return "diagnostics-local"
        return f"diagnostics:{host}"

    def get_security_info(self):
        return "security-info"


def build_builtin_engine(stub=None, confirm=None):
    registry = CommandRegistry()
    stub = stub if stub is not None else StubAdapter()
    context = BuiltinContext(
        registry=registry,
        adapter=stub,
        timeout=5.0,
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry,
        stdout=stdout,
        stderr=stderr,
        confirm=confirm,
    )
    return engine, stdout, stderr, context, stub


def walk_commands(commands, prefix=()):
    for command in commands:
        path = (*prefix, command.name)
        if command.handler is not None:
            yield path, command
        if command.children:
            yield from walk_commands(tuple(command.children.values()), path)
