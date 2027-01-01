from io import StringIO

from prompt_toolkit.history import InMemoryHistory

from nebula.commands.builtin.context import SessionControl
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.core.resolver import AMBIGUOUS_COMMAND_HINT
from nebula.interfaces.interactive import InteractiveShell
from nebula.security.risk import RiskLevel


class FakeReader:
    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def __call__(self, prompt):
        if self.index >= len(self.items):
            raise EOFError
        item = self.items[self.index]
        self.index += 1
        return item


def safe(description=""):
    return CommandMetadata(description=description, risk_level=RiskLevel.SAFE)


def handler(*args):
    return "ok\n"


def make_registry():
    registry = CommandRegistry()
    registry.register("system info", handler, safe("System info"))
    registry.register("security info", handler, safe("Security info"))
    registry.register("network ip", handler, safe("Network IP"))
    registry.register("network interfaces", handler, safe("Network interfaces"))
    registry.register("show", handler, safe("Show info"))
    registry.register("shutdown", handler, safe("Shut down"))
    registry.register("shell", handler, safe("Open shell"))
    return registry


def run_shell(lines):
    stdout = StringIO()
    stderr = StringIO()
    shell = InteractiveShell(
        registry=make_registry(),
        session_control=SessionControl(),
        read_line=FakeReader(lines),
        stdout=stdout,
        stderr=stderr,
        colors=False,
        history=InMemoryHistory(),
    )
    exit_code = shell.run()
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_help_command_uses_hierarchical_prefix_resolution():
    exit_code, stdout, stderr = run_shell(["help sys in", "exit"])

    assert exit_code == 0
    assert "Command: system info" in stdout
    assert "System info" in stdout
    assert stderr == ""


def test_help_command_is_case_insensitive():
    exit_code, stdout, stderr = run_shell(["help SYS IN", "exit"])

    assert exit_code == 0
    assert "Command: system info" in stdout
    assert stderr == ""


def test_help_ambiguous_prefix_reports_candidates_and_hint():
    exit_code, stdout, stderr = run_shell(["help sh", "exit"])

    assert exit_code == 0
    assert "Ambiguous command:" in stdout
    assert "  show" in stdout
    assert "  shutdown" in stdout
    assert "  shell" in stdout
    assert AMBIGUOUS_COMMAND_HINT in stdout
    assert stderr == ""


def test_help_nested_ambiguous_prefix_respects_branch():
    exit_code, stdout, stderr = run_shell(["help net i", "exit"])

    assert exit_code == 0
    assert "Ambiguous command:" in stdout
    assert "  network ip" in stdout
    assert "  network interfaces" in stdout
    assert "network ping" not in stdout
    assert AMBIGUOUS_COMMAND_HINT in stdout
    assert stderr == ""


def test_question_mark_help_uses_hierarchical_prefix_resolution():
    exit_code, stdout, stderr = run_shell(["sys in?", "exit"])

    assert exit_code == 0
    assert "Command: system info" in stdout
    assert stderr == ""


def test_question_mark_help_reports_ambiguous_candidates_and_hint():
    exit_code, stdout, stderr = run_shell(["sh?", "exit"])

    assert exit_code == 0
    assert "Ambiguous command:" in stdout
    assert "  show" in stdout
    assert "  shutdown" in stdout
    assert "  shell" in stdout
    assert AMBIGUOUS_COMMAND_HINT in stdout
    assert stderr == ""
