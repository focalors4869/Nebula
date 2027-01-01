from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document

from nebula.core.completion import CompletionEngine
from nebula.core.native_commands import linux_native_catalog, windows_native_catalog
from nebula.core.registry import CommandRegistry
from nebula.interfaces.interactive import NebulaCompleter


def make_completion_engine():
    return CompletionEngine(
        CommandRegistry(),
        native_catalog=windows_native_catalog(),
    )


def texts(candidates):
    return tuple(candidate.text for candidate in candidates)


def test_unique_native_root_prefix_completion():
    engine = make_completion_engine()

    results = engine.get_completions("pi", 2)

    assert texts(results) == ("ping",)
    assert results[0].start_position == -2
    assert results[0].description == "Send ICMP echo requests."


def test_ambiguous_native_root_prefix_lists_candidates():
    engine = make_completion_engine()

    results = engine.get_completions("n", 1)

    assert texts(results) == (
        "nbtstat",
        "nc",
        "net",
        "netsh",
        "netstat",
        "nikto",
        "nmap",
        "node",
        "notepad",
        "npm",
        "npx",
        "nslookup",
    )


def test_contextual_native_option_completion():
    engine = make_completion_engine()

    results = engine.get_completions("ip /a", len("ip /a"))

    assert texts(results) == ("/all",)
    assert results[0].start_position == -2


def test_ambiguous_contextual_native_option_is_not_filled():
    engine = make_completion_engine()
    completer = NebulaCompleter(engine)

    candidates = engine.get_completions("ip /re", len("ip /re"))
    completions = list(
        completer.get_completions(
            Document("ip /re", cursor_position=len("ip /re")),
            CompleteEvent(),
        )
    )

    assert texts(candidates) == (
        "/registerdns",
        "/release",
        "/release6",
        "/renew",
        "/renew6",
    )
    assert completions == []


def test_nebula_completer_fills_only_unique_native_candidate():
    completer = NebulaCompleter(make_completion_engine())
    event = CompleteEvent()

    unique = list(completer.get_completions(Document("pi", cursor_position=2), event))
    ambiguous = list(completer.get_completions(Document("n", cursor_position=1), event))
    contextual = list(completer.get_completions(Document("ip /a", cursor_position=5), event))

    assert [completion.text for completion in unique] == ["ping"]
    assert [completion.start_position for completion in unique] == [-2]
    assert ambiguous == []
    assert [completion.text for completion in contextual] == ["/all"]
    assert [completion.start_position for completion in contextual] == [-2]


def test_linux_native_contextual_completion_is_case_sensitive():
    engine = CompletionEngine(
        CommandRegistry(),
        native_catalog=linux_native_catalog(),
    )

    results = engine.get_completions("systemctl stat", len("systemctl stat"))
    exact_case = engine.get_completions("ping -C", len("ping -C"))

    assert texts(results) == ("status",)
    assert exact_case == ()


def test_exact_only_native_commands_do_not_break_shortcuts():
    engine = make_completion_engine()

    assert texts(engine.get_completions("pi", 2)) == ("ping",)
    assert texts(engine.get_completions("ip", 2)) == ("ipconfig",)
    assert texts(engine.get_completions("pip", 3)) == ("pip",)
    assert texts(engine.get_completions("iperf3", 6)) == ("iperf3",)
