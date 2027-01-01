from io import StringIO

from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document
from prompt_toolkit.history import InMemoryHistory

from nebula.commands.builtin.context import SessionControl
from nebula.core.completion import CompletionEngine
from nebula.core.native_commands import (
    available_native_catalog,
    linux_native_catalog,
    windows_native_catalog,
)
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.interfaces.interactive import (
    CONTINUATION_PROMPT,
    PROMPT,
    InteractiveShell,
    NebulaCompleter,
    ends_with_unquoted_question_mark,
    line_needs_continuation,
)
from nebula.security.risk import RiskLevel


def safe(description=""):
    return CommandMetadata(description=description, risk_level=RiskLevel.SAFE)


class FakeReader:
    def __init__(self, items):
        self.items = list(items)
        self.index = 0
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if self.index >= len(self.items):
            raise EOFError
        item = self.items[self.index]
        self.index += 1
        if isinstance(item, BaseException):
            raise item
        return item


def run_shell(registry=None, lines=(), colors=False, **kwargs):
    stdout = StringIO()
    stderr = StringIO()
    reader = FakeReader(lines)
    session_control = kwargs.pop("session_control", None)
    if session_control is None:
        session_control = SessionControl()
    shell = InteractiveShell(
        registry=registry,
        session_control=session_control,
        read_line=reader,
        stdout=stdout,
        stderr=stderr,
        colors=colors,
        history=InMemoryHistory(),
        **kwargs,
    )
    exit_code = shell.run()
    return exit_code, stdout.getvalue(), stderr.getvalue(), reader


def test_line_needs_continuation_detection():
    assert line_needs_continuation("echo hello") is False
    assert line_needs_continuation('echo "hello') is True
    assert line_needs_continuation("echo hello \\") is True
    assert line_needs_continuation("echo hello\\") is False


def test_unquoted_question_mark_detection():
    assert ends_with_unquoted_question_mark("?") is True
    assert ends_with_unquoted_question_mark("sh?") is True
    assert ends_with_unquoted_question_mark("echo what?") is True
    assert ends_with_unquoted_question_mark('echo "what?"') is False
    assert ends_with_unquoted_question_mark("'what?'") is False


def test_prompt_is_nebula_prompt():
    exit_code, stdout, stderr, reader = run_shell(lines=["exit"])

    assert exit_code == 0
    assert reader.prompts == [PROMPT]
    assert PROMPT == "NEBULA> "
    assert stdout == ""
    assert stderr == ""


def test_eof_exits_shell():
    exit_code, stdout, stderr, reader = run_shell(lines=[])

    assert exit_code == 0
    assert reader.prompts == [PROMPT]
    assert stdout == "\n"


def test_ctrl_c_cancels_current_input_and_continues():
    exit_code, stdout, stderr, reader = run_shell(lines=[KeyboardInterrupt(), "exit"])

    assert exit_code == 0
    assert len(reader.prompts) == 2
    assert stdout == "\n"


def test_blank_lines_are_ignored():
    exit_code, stdout, stderr, reader = run_shell(lines=["", "   ", "exit"])

    assert exit_code == 0
    assert len(reader.prompts) == 3
    assert stdout == ""
    assert stderr == ""


def test_help_lists_registered_and_shell_commands():
    registry = CommandRegistry()
    registry.register("show", lambda *args: None, safe("Show info"))
    registry.register("network ip", lambda *args: None, safe("Show IP"))

    exit_code, stdout, stderr, _ = run_shell(
        registry=registry,
        lines=["help", "exit"],
    )

    assert exit_code == 0
    assert "Available commands:" in stdout
    assert "  show" in stdout
    assert "  network" in stdout
    assert "  help" in stdout
    assert "  exit" in stdout


def test_help_for_registered_command():
    registry = CommandRegistry()
    registry.register(
        "show",
        lambda *args: None,
        CommandMetadata(
            description="Show info",
            risk_level=RiskLevel.DANGEROUS,
            supports_negation=True,
            inverse_operation="Hide items",
            required_arguments=("target",),
        ),
    )

    _, stdout, _, _ = run_shell(registry=registry, lines=["help show", "exit"])

    assert "Command: show" in stdout
    assert "Description: Show info" in stdout
    assert "Risk level: DANGEROUS" in stdout
    assert "Negation: supported" in stdout
    assert "Required arguments: target" in stdout


def test_help_for_builtin_shell_commands():
    _, stdout, _, _ = run_shell(lines=["help help", "help exit", "exit"])

    assert "help - Show available commands" in stdout
    assert "exit - Exit the interactive shell." in stdout


def test_help_for_unknown_command():
    _, stdout, _, _ = run_shell(lines=["help missing", "exit"])

    assert "Unknown command: missing" in stdout


def test_exit_with_arguments_is_rejected():
    exit_code, _, stderr, reader = run_shell(lines=["exit now", "exit"])

    assert exit_code == 0
    assert len(reader.prompts) == 2
    assert "exit does not take arguments." in stderr


def test_question_mark_shows_general_help():
    _, stdout, _, _ = run_shell(lines=["?", "exit"])

    assert "Available commands:" in stdout
    assert "  help" in stdout
    assert "  exit" in stdout


def test_question_mark_shows_subcommands():
    registry = CommandRegistry()
    registry.register("network ip", lambda *args: None, safe("Show IP"))

    _, stdout, _, _ = run_shell(registry=registry, lines=["network ?", "exit"])

    assert "Available subcommands:" in stdout
    assert "network ip" in stdout


def test_question_mark_shows_ambiguous_candidates():
    registry = CommandRegistry()
    registry.register("show", lambda *args: None, safe())
    registry.register("shutdown", lambda *args: None, safe())
    registry.register("shell", lambda *args: None, safe())

    _, stdout, _, _ = run_shell(registry=registry, lines=["sh?", "exit"])

    assert "Ambiguous command:" in stdout
    assert "  show" in stdout
    assert "  shutdown" in stdout
    assert "  shell" in stdout


def test_general_help_only_lists_available_native_commands():
    available = available_native_catalog(
        windows_native_catalog(),
        finder=lambda name: "/fake" if name in {"ping", "git"} else None,
    )

    _, stdout, stderr, _ = run_shell(
        lines=["?", "exit"],
        native_catalog=available,
    )

    assert stderr == ""
    assert "  ping" in stdout
    assert "  git" in stdout
    assert "  ipconfig" not in stdout


def test_native_question_mark_shows_resolved_command_and_next_tokens():
    _, stdout, stderr, _ = run_shell(
        lines=["ip ?", "exit"],
        native_catalog=windows_native_catalog(),
    )

    assert stderr == ""
    assert "ipconfig" in stdout
    assert "Display Windows IP configuration." in stdout
    assert "Available next tokens:" in stdout
    assert "  /all" in stdout
    assert "  /flushdns" in stdout


def test_native_question_mark_after_contextual_option_excludes_used_token():
    _, stdout, stderr, _ = run_shell(
        lines=["ip /a ?", "exit"],
        native_catalog=windows_native_catalog(),
    )

    assert stderr == ""
    assert "ipconfig /all" in stdout
    assert "Available next tokens:" in stdout
    assert "  /displaydns" in stdout
    assert "\n  /all\n" not in stdout


def test_native_question_mark_rejects_negation():
    _, stdout, _, _ = run_shell(
        lines=["no ip ?", "exit"],
        native_catalog=windows_native_catalog(),
    )

    assert "Negation is not supported" in stdout


def test_linux_native_question_mark_resolves_contextual_prefix():
    _, stdout, stderr, _ = run_shell(
        lines=["ip a ?", "exit"],
        native_catalog=linux_native_catalog(),
    )

    assert stderr == ""
    assert "ip addr" in stdout
    assert "Available next tokens:" in stdout
    assert "  route" in stdout


def test_question_mark_prefills_original_prefix_for_next_prompt(monkeypatch):
    class FakePromptSession:
        def __init__(self, responses):
            self.responses = iter(responses)
            self.calls = []

        def prompt(self, message, default=""):
            self.calls.append((message, default))
            return next(self.responses)

    class FakeStdin:
        def isatty(self):
            return True

    monkeypatch.setattr("sys.stdin", FakeStdin())
    stdout = StringIO()
    stderr = StringIO()
    shell = InteractiveShell(
        session_control=SessionControl(),
        read_line=None,
        stdout=stdout,
        stderr=stderr,
        history=InMemoryHistory(),
        native_catalog=windows_native_catalog(),
    )
    fake_prompt = FakePromptSession(["ip /a ?", "exit"])
    shell._prompt_session = fake_prompt

    exit_code = shell.run()

    assert exit_code == 0
    assert fake_prompt.calls[0] == (PROMPT, "")
    assert fake_prompt.calls[1] == (PROMPT, "ip /a ")
    assert "ipconfig /all" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_quoted_question_mark_is_an_argument_not_help():
    registry = CommandRegistry()
    calls = []

    def handler(*args):
        calls.append(args)
        return "ok\n"

    registry.register("echo", handler, safe())
    _, stdout, _, _ = run_shell(
        registry=registry,
        lines=['echo "what?"', "exit"],
    )

    assert calls == [("what?",)]
    assert "Available commands:" not in stdout


def test_multiline_input_with_open_quote():
    registry = CommandRegistry()
    calls = []

    def handler(*args):
        calls.append(args)
        return "ok\n"

    registry.register("echo", handler, safe())
    _, stdout, _, reader = run_shell(
        registry=registry,
        lines=['echo "hello', 'world"', "exit"],
    )

    assert reader.prompts == [PROMPT, CONTINUATION_PROMPT, PROMPT]
    assert calls == [("hello\nworld",)]


def test_multiline_input_with_trailing_backslash():
    registry = CommandRegistry()
    calls = []

    def handler(*args):
        calls.append(args)
        return "ok\n"

    registry.register("echo", handler, safe())
    _, stdout, _, reader = run_shell(
        registry=registry,
        lines=["echo hello \\", "world", "exit"],
    )

    assert reader.prompts == [PROMPT, CONTINUATION_PROMPT, PROMPT]
    assert calls == [("hello", "world")]


def test_command_execution_through_shell():
    registry = CommandRegistry()
    registry.register("echo", lambda *args: "done\n", safe())

    exit_code, stdout, stderr, _ = run_shell(
        registry=registry,
        lines=["echo hi", "exit"],
    )

    assert exit_code == 0
    assert stdout == "done\n"
    assert stderr == ""


def test_shell_syntax_error_is_reported():
    _, stdout, stderr, _ = run_shell(lines=["echo hi | more", "exit"])

    assert stdout == ""
    assert "Unsupported shell syntax" in stderr


def test_shell_commands_are_case_insensitive():
    exit_code, stdout, _, _ = run_shell(lines=["HELP", "EXIT"])

    assert exit_code == 0
    assert "Available commands:" in stdout


def test_colored_output_when_enabled():
    registry = CommandRegistry()
    registry.register("echo", lambda *args: "ok\n", safe())

    _, stdout, stderr, _ = run_shell(
        registry=registry,
        colors=True,
        lines=["help", "ech hi", "echo hi | more", "exit"],
    )

    assert "\x1b[36m" in stdout
    assert "\x1b[32mNEBULA> echo hi\x1b[0m" in stdout
    assert "\x1b[31m" in stderr


def test_unknown_command_is_white_in_interactive_shell():
    _, stdout, stderr, _ = run_shell(
        colors=True,
        lines=["pign 1.1.1.1", "exit"],
    )

    assert "\x1b[37mUnknown command: pign\n" in stderr
    assert "Please check the spelling and type the command again." in stderr
    assert "WARNING: Unknown native command" not in stderr


def test_nebula_completer_adapter():
    registry = CommandRegistry()
    registry.register("show", lambda *args: None, safe("Show info"))
    registry.register(
        "shutdown",
        lambda *args: None,
        CommandMetadata(description="Shut down", risk_level=RiskLevel.DANGEROUS),
    )
    completer = NebulaCompleter(CompletionEngine(registry))
    unique = Document("shu", cursor_position=3)
    ambiguous = Document("sh", cursor_position=2)

    unique_completions = list(completer.get_completions(unique, CompleteEvent()))
    ambiguous_completions = list(completer.get_completions(ambiguous, CompleteEvent()))

    assert [completion.text for completion in unique_completions] == ["shutdown"]
    assert [completion.start_position for completion in unique_completions] == [-3]
    assert ambiguous_completions == []


def test_alias_command_lists_and_defines_aliases():
    registry = CommandRegistry()
    calls = []
    registry.register("network ip", lambda *args: calls.append(args), safe("Show IP"))

    exit_code, stdout, stderr, _ = run_shell(
        registry=registry,
        lines=[
            "alias",
            "alias ip = network ip",
            "alias",
            "ip",
            "exit",
        ],
    )

    assert exit_code == 0
    assert "No aliases defined." in stdout
    assert "ip = network ip" in stdout
    assert calls == [()]
    assert stderr == ""


def test_alias_command_preserves_arguments_with_spaces():
    registry = CommandRegistry()
    calls = []
    registry.register("file list", lambda *args: calls.append(args), safe("List"))

    _, stdout, stderr, _ = run_shell(
        registry=registry,
        lines=[
            "alias ll = file list --long",
            'll "my folder"',
            "exit",
        ],
    )

    assert calls == [("--long", "my folder")]
    assert stderr == ""


def test_alias_command_show_single_alias_and_missing():
    _, stdout, stderr, _ = run_shell(
        lines=[
            "alias missing",
            "alias ip = network ip",
            "alias ip",
            "exit",
        ]
    )

    assert "Alias not found: missing" in stderr
    assert "ip = network ip" in stdout


def test_alias_command_usage_errors():
    _, stdout, stderr, _ = run_shell(
        lines=[
            "alias ip =",
            "alias ip without equals",
            "exit",
        ]
    )

    assert "Usage: alias <name> = <expansion>" in stderr


def test_alias_command_rejects_invalid_definitions():
    registry = CommandRegistry()
    registry.register("show", lambda *args: None, safe("Show"))
    _, stdout, stderr, _ = run_shell(
        registry=registry,
        lines=[
            "alias show = network ip",
            "alias a = b",
            "alias b = a",
            "alias no = network ip",
            "exit",
        ],
    )

    assert "protected command" in stderr
    assert "Circular alias" in stderr
    assert "No aliases defined." not in stdout


def test_no_alias_removes_alias():
    registry = CommandRegistry()
    registry.register("network ip", lambda *args: None, safe("Show IP"))
    _, stdout, stderr, _ = run_shell(
        registry=registry,
        lines=[
            "alias ip = network ip",
            "no alias ip",
            "alias ip",
            "exit",
        ],
    )

    assert "Alias not found: ip" in stderr


def test_no_alias_requires_exactly_one_name():
    _, stdout, stderr, _ = run_shell(lines=["no alias", "exit"])

    assert "Usage: no alias <name>" in stderr


def test_help_includes_alias_shell_command():
    _, stdout, _, _ = run_shell(lines=["help", "help alias", "exit"])

    assert "  alias" in stdout
    assert "alias - List aliases" in stdout


def test_non_tty_fallback_reads_lines_and_exits(monkeypatch):
    import io as _io

    registry = CommandRegistry()
    registry.register("show", lambda *args: None, safe("Show info"))
    stdout = _io.StringIO()
    stderr = _io.StringIO()
    monkeypatch.setattr("sys.stdin", _io.StringIO("help\nexit\n"))
    monkeypatch.setattr("sys.stdout", _io.StringIO())
    shell = InteractiveShell(
        registry=registry,
        session_control=SessionControl(),
        stdout=stdout,
        stderr=stderr,
        colors=False,
        history=InMemoryHistory(),
    )

    exit_code = shell.run()

    assert exit_code == 0
    assert "Available commands:" in stdout.getvalue()
    assert "show" in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_interactive_shell_reports_unsupported_platform(monkeypatch, capsys):
    from nebula.interfaces.interactive import run_interactive_shell
    from nebula.utils.platform import UnsupportedPlatformError

    def fail_adapter(*args, **kwargs):
        raise UnsupportedPlatformError("Unsupported operating system: freebsd")

    monkeypatch.setattr("nebula.runtime.create_adapter", fail_adapter)

    exit_code = run_interactive_shell()
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Unsupported operating system: freebsd" in captured.err
