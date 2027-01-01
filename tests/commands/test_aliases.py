import pytest

from nebula.commands.aliases.manager import (
    AliasCollisionError,
    AliasCycleError,
    AliasManager,
    AliasMatchKind,
    AliasScope,
    AliasValidationError,
)
from nebula.core.parser import parse_command_line
from nebula.core.registry import CommandRegistry
from nebula.core.resolver import CommandResolver, ResolutionStatus


def dummy_handler(*args):
    return None


def test_set_get_and_list_aliases():
    manager = AliasManager()

    alias = manager.set_alias("ip", "network ip")

    assert alias.name == "ip"
    assert alias.expansion == "network ip"
    assert alias.tokens == ("network", "ip")
    assert alias.scope is AliasScope.PROJECT
    assert manager.get_alias("IP") is alias
    assert manager.list_aliases() == (alias,)


def test_alias_expansion_preserves_quoted_arguments():
    manager = AliasManager()

    alias = manager.set_alias("ll", "file list 'my folder' --long")

    assert alias.tokens == ("file", "list", "my folder", "--long")


def test_alias_match_uses_exact_then_strict_prefix():
    manager = AliasManager()
    manager.set_alias("ip", "network ip")
    manager.set_alias("ipconfig", "network config")

    exact = manager.find("ip")
    unique = manager.find("ipc")
    ambiguous = manager.find("i")
    none = manager.find("zzz")

    assert exact.kind is AliasMatchKind.EXACT
    assert exact.alias.name == "ip"
    assert unique.kind is AliasMatchKind.UNIQUE
    assert unique.alias.name == "ipconfig"
    assert ambiguous.kind is AliasMatchKind.AMBIGUOUS
    assert tuple(alias.name for alias in ambiguous.candidates) == ("ip", "ipconfig")
    assert none.kind is AliasMatchKind.NONE


def test_alias_matching_is_case_insensitive():
    manager = AliasManager()
    manager.set_alias("IP", "network ip")

    assert manager.find("ip").kind is AliasMatchKind.EXACT
    assert manager.get_alias("Ip").name == "IP"


def test_duplicate_alias_in_same_scope_is_rejected():
    manager = AliasManager()
    manager.set_alias("ip", "network ip", scope=AliasScope.GLOBAL)

    with pytest.raises(AliasCollisionError):
        manager.set_alias("IP", "network other", scope=AliasScope.GLOBAL)


def test_project_alias_overrides_global_alias():
    manager = AliasManager()
    manager.set_alias("ip", "network ip", scope=AliasScope.GLOBAL)

    alias = manager.set_alias("ip", "network other", scope=AliasScope.PROJECT)

    assert alias.expansion == "network other"
    assert manager.find("ip").alias.scope is AliasScope.PROJECT


def test_session_alias_overrides_project_alias():
    manager = AliasManager()
    manager.set_alias("ip", "network ip", scope=AliasScope.PROJECT)

    alias = manager.set_alias("ip", "network show", scope=AliasScope.SESSION)

    assert alias.scope is AliasScope.SESSION
    assert manager.get_alias("ip").expansion == "network show"


def test_lower_precedence_alias_cannot_override_higher_scope():
    manager = AliasManager()
    manager.set_alias("ip", "network ip", scope=AliasScope.PROJECT)

    with pytest.raises(AliasCollisionError):
        manager.set_alias("ip", "network other", scope=AliasScope.GLOBAL)


@pytest.mark.parametrize("name", ["", "bad name", "-ip", "ip|x", "a;b"])
def test_invalid_alias_names_are_rejected(name):
    manager = AliasManager()

    with pytest.raises(AliasValidationError):
        manager.set_alias(name, "network ip")


@pytest.mark.parametrize("name", ["no", "help", "exit", "alias", "nebula"])
def test_reserved_alias_names_are_rejected(name):
    manager = AliasManager()

    with pytest.raises(AliasCollisionError):
        manager.set_alias(name, "network ip")


def test_alias_cannot_collide_with_registered_command():
    registry = CommandRegistry()
    registry.register("show", dummy_handler)
    manager = AliasManager(registry=registry)

    with pytest.raises(AliasCollisionError, match="protected command"):
        manager.set_alias("SHOW", "network ip")


def test_alias_cannot_collide_with_extra_protected_names():
    manager = AliasManager(protected_names=("protected",))

    with pytest.raises(AliasCollisionError, match="protected command"):
        manager.set_alias("protected", "network ip")


@pytest.mark.parametrize(
    "expansion",
    [
        "",
        "   ",
        "no mkdir cli",
        "help",
        "exit",
        "alias",
        "nebula",
        "nebula enable",
        "file list | more",
        'file "unterminated',
    ],
)
def test_invalid_alias_expansions_are_rejected(expansion):
    manager = AliasManager()

    with pytest.raises(AliasValidationError):
        manager.set_alias("x", expansion)


def test_self_referential_alias_is_rejected():
    manager = AliasManager()

    with pytest.raises(AliasCycleError, match="Circular alias"):
        manager.set_alias("a", "a arg")


def test_three_alias_cycle_is_rejected():
    manager = AliasManager()
    manager.set_alias("a", "b")
    manager.set_alias("b", "c")

    with pytest.raises(AliasCycleError, match="Circular alias"):
        manager.set_alias("c", "a")


def test_cycle_detection_includes_arrow_chain():
    manager = AliasManager()
    manager.set_alias("a", "b")
    manager.set_alias("b", "c")

    with pytest.raises(AliasCycleError) as exc_info:
        manager.set_alias("c", "a")

    message = str(exc_info.value)
    assert "a" in message
    assert "->" in message


def test_alias_chain_is_allowed():
    manager = AliasManager()
    manager.set_alias("a", "b")
    manager.set_alias("b", "show")

    assert manager.get_alias("a").tokens == ("b",)
    assert manager.get_alias("b").tokens == ("show",)


def test_remove_alias():
    manager = AliasManager()
    manager.set_alias("ip", "network ip")

    assert manager.remove_alias("IP") is True
    assert manager.remove_alias("ip") is False
    assert manager.list_aliases() == ()


def make_alias_registry():
    registry = CommandRegistry()
    registry.register("nebula enable", dummy_handler)
    registry.register("network ip", dummy_handler)
    registry.register("export", dummy_handler)
    return registry


@pytest.mark.parametrize("expansion", ["nebula enable", "NEBULA ENABLE"])
def test_alias_expansion_rejects_exact_reserved_namespace_target(expansion):
    manager = AliasManager(registry=make_alias_registry())

    with pytest.raises(AliasValidationError, match="reserved command"):
        manager.set_alias("x", expansion)


@pytest.mark.parametrize("expansion", ["nebu enable", "neb enable", "nebu", "NEBU ENABLE"])
def test_alias_expansion_rejects_unique_prefix_of_reserved_namespace(expansion):
    manager = AliasManager(registry=make_alias_registry())

    with pytest.raises(AliasValidationError, match="reserved command"):
        manager.set_alias("x", expansion)


@pytest.mark.parametrize("expansion", ["ne enable", "n enable"])
def test_alias_expansion_allows_ambiguous_reserved_prefix(expansion):
    registry = make_alias_registry()
    manager = AliasManager(registry=registry)

    alias = manager.set_alias("x", expansion)
    result = CommandResolver(registry, manager).resolve(parse_command_line("x"))

    assert alias.tokens == tuple(expansion.split())
    assert result.status is ResolutionStatus.AMBIGUOUS
    assert set(result.candidates) == {"nebula", "network"}


def test_alias_expansion_allows_non_reserved_prefix_target():
    registry = make_alias_registry()
    manager = AliasManager(registry=registry)

    alias = manager.set_alias("ip", "net ip")
    result = CommandResolver(registry, manager).resolve(parse_command_line("ip"))

    assert alias.tokens == ("net", "ip")
    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("network", "ip")
