import pytest

from nebula.commands.aliases.manager import AliasManager
from nebula.core.completion import (
    CompletionCandidate,
    CompletionEngine,
)
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.security.risk import RiskLevel


def dummy_handler(*args):
    return None


def safe(description=""):
    return CommandMetadata(description=description, risk_level=RiskLevel.SAFE)


@pytest.fixture
def registry():
    registry = CommandRegistry()
    registry.register("show", dummy_handler, safe("Show info"))
    registry.register(
        "shutdown",
        dummy_handler,
        CommandMetadata(description="Shut down", risk_level=RiskLevel.DANGEROUS),
    )
    registry.register("shell", dummy_handler, safe("Open shell"))
    registry.register("network ip", dummy_handler, safe("Show IP"))
    registry.register("network dns", dummy_handler, safe("Show DNS"))
    registry.register("network show", dummy_handler, safe("Show network"))
    registry.register("file list", dummy_handler, safe("List files"))
    registry.register("login", dummy_handler, safe("Login"))
    registry.register(
        "mkdir",
        dummy_handler,
        CommandMetadata(
            description="Make directory",
            supports_negation=True,
            inverse_operation="Remove directory",
            risk_level=RiskLevel.MODERATE,
        ),
    )
    return registry


def texts(candidates):
    return tuple(candidate.text for candidate in candidates)


class RecordingProvider:
    def __init__(self, values):
        self.values = values
        self.contexts = []

    def get_completions(self, context):
        self.contexts.append(context)
        return tuple(
            CompletionCandidate(value, description=f"{value} format") for value in self.values
        )


class StaticProvider:
    def __init__(self, values):
        self.values = values

    def get_completions(self, context):
        if context.is_argument_position:
            return ()
        return tuple(CompletionCandidate(value) for value in self.values)


def test_unique_command_completion(registry):
    engine = CompletionEngine(registry)

    results = engine.get_completions("shu", 3)

    assert texts(results) == ("shutdown",)
    assert results[0].start_position == -3
    assert results[0].display == "shutdown"
    assert results[0].display_meta == "Shut down"


def test_multiple_command_completions(registry):
    engine = CompletionEngine(registry)

    results = engine.get_completions("sh", 2)

    assert texts(results) == ("show", "shutdown", "shell")
    assert all(candidate.start_position == -2 for candidate in results)


def test_no_command_matches(registry):
    engine = CompletionEngine(registry)

    assert engine.get_completions("zzz", 3) == ()


def test_subcommand_completion(registry):
    engine = CompletionEngine(registry)

    results = engine.get_completions("network ", len("network "))

    assert texts(results) == ("ip", "dns", "show")
    assert all(candidate.start_position == 0 for candidate in results)


def test_subcommand_prefix_completion(registry):
    engine = CompletionEngine(registry)

    results = engine.get_completions("network d", len("network d"))

    assert texts(results) == ("dns",)
    assert results[0].start_position == -1


def test_abbreviated_group_resolves_subcommands(registry):
    engine = CompletionEngine(registry)

    results = engine.get_completions("net ", len("net "))

    assert texts(results) == ("ip", "dns", "show")


def test_negation_command_completion(registry):
    engine = CompletionEngine(registry)

    results = engine.get_completions("no mk", len("no mk"))

    assert texts(results) == ("mkdir",)
    assert results[0].start_position == -2


def test_cursor_middle_preserves_remaining_text(registry):
    engine = CompletionEngine(registry)
    text = "sh status"
    cursor = 2

    results = engine.get_completions(text, cursor)

    assert texts(results) == ("show", "shutdown", "shell")
    assert results[0].start_position == -2
    replaced = text[: cursor + results[0].start_position] + results[0].text + text[cursor:]
    assert replaced == "show status"


def test_argument_completion_uses_registered_provider(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    engine = CompletionEngine(registry)
    provider = RecordingProvider(("json", "yaml"))
    engine.register_argument_provider(("file", "list"), provider)

    results = engine.get_completions("file list ", len("file list "))

    assert texts(results) == ("json", "yaml")
    context = provider.contexts[0]
    assert context.command_path == ("file", "list")
    assert context.argument_index == 0
    assert context.is_argument_position is True
    assert context.current_word == ""
    assert results[0].display_meta == "json format"


def test_argument_completion_is_filtered_by_prefix(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    engine = CompletionEngine(registry)
    provider = RecordingProvider(("json", "yaml"))
    engine.register_argument_provider(("file", "list"), provider)

    results = engine.get_completions("file list j", len("file list j"))

    assert texts(results) == ("json",)
    assert provider.contexts[0].current_word == "j"
    assert results[0].start_position == -1


def test_argument_index_counts_previous_arguments(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    engine = CompletionEngine(registry)
    provider = RecordingProvider(("json",))
    engine.register_argument_provider(("file", "list"), provider)

    engine.get_completions("file list one ", len("file list one "))

    assert provider.contexts[0].argument_index == 1


def test_argument_provider_matches_abbreviated_command_path(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    engine = CompletionEngine(registry)
    provider = RecordingProvider(("arg1",))
    engine.register_argument_provider("file list", provider)

    results = engine.get_completions("file li ", len("file li "))

    assert texts(results) == ("arg1",)
    assert provider.contexts[0].command_path == ("file", "list")


@pytest.fixture
def files(tmp_path, monkeypatch):
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    (tmp_path / "beta.log").write_text("b", encoding="utf-8")
    (tmp_path / "my report.txt").write_text("c", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    (tmp_path / ".hidden").write_text("h", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_file_and_directory_completion(registry, files):
    engine = CompletionEngine(registry)

    results = engine.get_completions("file list ", len("file list "))
    names = texts(results)

    assert "alpha.txt" in names
    assert "beta.log" in names
    assert "subdir/" in names
    assert ".hidden" not in names


def test_file_completion_prefix(registry, files):
    engine = CompletionEngine(registry)

    results = engine.get_completions("file list al", len("file list al"))

    assert texts(results) == ("alpha.txt",)
    assert results[0].display_meta == "file"


def test_directory_completion_prefix(registry, files):
    engine = CompletionEngine(registry)

    results = engine.get_completions("file list su", len("file list su"))

    assert texts(results) == ("subdir/",)
    assert results[0].display_meta == "directory"


def test_file_with_spaces_is_quoted(registry, files):
    engine = CompletionEngine(registry)

    results = engine.get_completions("file list my", len("file list my"))

    assert texts(results) == ("'my report.txt'",)
    assert results[0].display == "my report.txt"


def test_quoted_file_completion_preserves_quote_style(registry, files):
    engine = CompletionEngine(registry)
    text = 'file list "my '

    results = engine.get_completions(text, len(text))

    assert texts(results) == ('"my report.txt"',)
    assert results[0].start_position == -4
    replaced = text[: len(text) + results[0].start_position] + results[0].text
    assert replaced == 'file list "my report.txt"'


def test_dotfile_completion_with_dot_prefix(registry, files):
    engine = CompletionEngine(registry)

    results = engine.get_completions("file list .", len("file list ."))

    assert texts(results) == (".hidden",)


def test_file_completion_after_native_command(registry, files):
    engine = CompletionEngine(registry)

    results = engine.get_completions("python al", len("python al"))

    assert texts(results) == ("alpha.txt",)


def test_cursor_between_arguments_preserves_suffix(registry, files):
    engine = CompletionEngine(registry)
    text = "file list al --flag"
    cursor = len("file list al")

    results = engine.get_completions(text, cursor)

    assert texts(results) == ("alpha.txt",)
    replaced = text[: cursor + results[0].start_position] + results[0].text + text[cursor:]
    assert replaced == "file list alpha.txt --flag"


def test_alias_provider_supports_unique_and_multiple_matches():
    registry = CommandRegistry()
    registry.register("show", dummy_handler, safe())
    engine = CompletionEngine(
        registry,
        providers=[StaticProvider(("ll", "long-list"))],
    )

    multiple = engine.get_completions("l", 1)
    unique = engine.get_completions("lo", 2)

    assert texts(multiple) == ("ll", "long-list")
    assert texts(unique) == ("long-list",)
    assert unique[0].start_position == -2


def test_completion_respects_command_filter(registry):
    engine = CompletionEngine(
        registry,
        command_filter=lambda command: command.name != "show",
    )

    assert texts(engine.get_completions("sh", 2)) == ("shutdown", "shell")
    assert texts(engine.get_completions("network ", len("network "))) == ("ip", "dns")


def test_filtered_command_does_not_receive_argument_completion(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    provider = RecordingProvider(("json",))
    engine = CompletionEngine(
        registry,
        command_filter=lambda command: command.name != "list",
    )
    engine.register_argument_provider(("file", "list"), provider)

    results = engine.get_completions("file list ", len("file list "))

    assert results == ()
    assert provider.contexts == []


def test_completion_does_not_execute_handlers():
    registry = CommandRegistry()

    def fail_handler(*args):
        raise AssertionError("completion must not execute commands")

    registry.register("show", fail_handler, safe())
    engine = CompletionEngine(registry)

    assert texts(engine.get_completions("sh", 2)) == ("show",)


def test_alias_names_are_completed(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("ll", "file list --long")
    engine = CompletionEngine(registry, alias_manager=alias_manager)

    results = engine.get_completions("ll", 2)

    assert texts(results) == ("ll",)
    assert results[0].display_meta == "alias for file list --long"


def test_multiple_alias_completions_are_displayed(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("ip", "network ip")
    alias_manager.set_alias("ipconfig", "network config")
    engine = CompletionEngine(registry, alias_manager=alias_manager)

    results = engine.get_completions("ip", 2)

    assert texts(results) == ("ip", "ipconfig")


def test_argument_completion_after_alias(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    provider = RecordingProvider(("json",))
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("ll", "file list --long")
    engine = CompletionEngine(registry, alias_manager=alias_manager)
    engine.register_argument_provider(("file", "list"), provider)

    results = engine.get_completions("ll ", len("ll "))

    assert texts(results) == ("json",)
    assert provider.contexts[0].command_path == ("file", "list")
    assert provider.contexts[0].argument_index == 1


def test_subcommand_completion_after_alias(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("nw", "network")
    engine = CompletionEngine(registry, alias_manager=alias_manager)

    results = engine.get_completions("nw ", len("nw "))

    assert texts(results) == ("ip", "dns", "show")


def test_alias_cycle_produces_no_completions(tmp_path, monkeypatch, registry):
    monkeypatch.chdir(tmp_path)
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("a", "b")
    alias_manager.set_alias("bb", "a")
    engine = CompletionEngine(registry, alias_manager=alias_manager)

    assert engine.get_completions("a ", len("a ")) == ()
