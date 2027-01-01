from nebula.commands.aliases.manager import AliasManager
from nebula.core.completion import CompletionEngine
from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.security.risk import RiskLevel


def safe(description=""):
    return CommandMetadata(description=description, risk_level=RiskLevel.SAFE)


def handler(*args):
    return None


def texts(candidates):
    return tuple(candidate.text for candidate in candidates)


def make_registry():
    registry = CommandRegistry()
    registry.register("system info", handler, safe("System info"))
    registry.register("security info", handler, safe("Security info"))
    registry.register("process info", handler, safe("Process info"))
    registry.register("network ping", handler, safe("Network ping"))
    registry.register("network ip", handler, safe("Network ip"))
    registry.register("file list", handler, safe("File list"))
    registry.register("file listing", handler, safe("File listing"))
    return registry


def test_root_prefix_completion_uses_only_matching_root_commands():
    engine = CompletionEngine(make_registry())

    results = engine.get_completions("s", 1)

    assert texts(results) == ("system", "security")


def test_abbreviated_group_completion_shows_only_its_children():
    engine = CompletionEngine(make_registry())

    system_children = engine.get_completions("sys ", len("sys "))
    security_children = engine.get_completions("sec ", len("sec "))
    network_children = engine.get_completions("net ", len("net "))
    file_children = engine.get_completions("fi ", 3)

    assert texts(system_children) == ("info",)
    assert texts(security_children) == ("info",)
    assert texts(network_children) == ("ping", "ip")
    assert texts(file_children) == ("list", "listing")


def test_prefix_completion_at_nested_level_and_requery():
    engine = CompletionEngine(make_registry())

    assert texts(engine.get_completions("sys in", len("sys in"))) == ("info",)
    assert texts(engine.get_completions("sec i", len("sec i"))) == ("info",)
    assert texts(engine.get_completions("net p", len("net p"))) == ("ping",)
    assert texts(engine.get_completions("fi li", len("fi li"))) == ("list", "listing")
    assert texts(engine.get_completions("fi lis", len("fi lis"))) == ("list", "listing")


def test_ambiguous_group_prefix_does_not_suggest_unrelated_branches():
    engine = CompletionEngine(make_registry())

    assert engine.get_completions("s ", 2) == ()
    assert engine.get_completions("net z", len("net z")) == ()


def test_completion_after_negation_respects_hierarchy():
    registry = CommandRegistry()
    registry.register(
        "mkdir",
        handler,
        CommandMetadata(
            description="Make directory",
            risk_level=RiskLevel.MODERATE,
            supports_negation=True,
            inverse_operation="Remove directory",
        ),
    )
    engine = CompletionEngine(registry)

    assert texts(engine.get_completions("no mk", len("no mk"))) == ("mkdir",)


def test_completion_after_alias_expands_hierarchical_prefix():
    registry = make_registry()
    alias_manager = AliasManager(registry=registry)
    alias_manager.set_alias("sysinfo", "sys")
    engine = CompletionEngine(registry, alias_manager=alias_manager)

    results = engine.get_completions("sysinfo ", len("sysinfo "))

    assert texts(results) == ("info",)
