from io import StringIO

from prompt_toolkit.history import InMemoryHistory
from stub_adapter import build_builtin_engine

from nebula.commands.builtin.session import SESSION_ALREADY_ACTIVE_MESSAGE
from nebula.interfaces.interactive import InteractiveShell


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


def make_shell(lines):
    _, _, _, context, _ = build_builtin_engine()
    stdout = StringIO()
    stderr = StringIO()
    shell = InteractiveShell(
        registry=context.registry,
        session_control=context.session_control,
        stdout=stdout,
        stderr=stderr,
        read_line=FakeReader(lines),
        colors=False,
        history=InMemoryHistory(),
    )
    return shell, stdout, stderr, context


def test_session_hierarchical_prefix_abbreviations_and_inverse_exit():
    shell, stdout, stderr, context = make_shell(
        [
            "NEBULA EN",
            "no nebula e",
        ]
    )

    exit_code = shell.run()

    assert exit_code == 0
    assert context.session_control.active is False
    assert SESSION_ALREADY_ACTIVE_MESSAGE in stderr.getvalue()
    assert "[Resolved] no nebula enable" in stdout.getvalue()


def test_session_exact_and_prefix_are_not_shadowed_by_other_commands():
    shell, stdout, stderr, context = make_shell(["nebula enable", "no nebula en"])

    exit_code = shell.run()

    assert exit_code == 0
    assert context.session_control.active is False
    assert SESSION_ALREADY_ACTIVE_MESSAGE in stderr.getvalue()
    assert "[Resolved] no nebula enable" in stdout.getvalue()
