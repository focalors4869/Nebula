from nebula.core.matcher import MatchKind, match_command
from nebula.core.registry import Command


def make_commands(*names):
    return tuple(Command(name=name, handler=lambda *args: None) for name in names)


def candidate_names(match):
    return tuple(candidate.name for candidate in match.candidates)


def test_exact_match_has_priority_over_prefix_matches():
    commands = make_commands("show", "shutdown", "shell")

    match = match_command("show", commands)

    assert match.kind is MatchKind.EXACT
    assert match.command.name == "show"
    assert match.candidates == ()


def test_strict_prefix_match_returns_ambiguous_candidates_in_order():
    commands = make_commands("show", "shutdown", "shell")

    match = match_command("sh", commands)

    assert match.kind is MatchKind.AMBIGUOUS
    assert match.command is None
    assert candidate_names(match) == ("show", "shutdown", "shell")


def test_strict_prefix_match_returns_unique_command():
    commands = make_commands("show", "shutdown", "shell")

    match = match_command("shu", commands)

    assert match.kind is MatchKind.UNIQUE
    assert match.command.name == "shutdown"


def test_matching_is_case_insensitive():
    commands = make_commands("show", "shutdown", "shell")

    assert match_command("SHOW", commands).kind is MatchKind.EXACT
    assert match_command("SH", commands).kind is MatchKind.AMBIGUOUS


def test_matching_is_not_fuzzy():
    commands = make_commands("show", "shutdown", "shell")

    match = match_command("shw", commands)

    assert match.kind is MatchKind.NONE
    assert match.command is None
    assert match.candidates == ()


def test_empty_token_matches_nothing():
    commands = make_commands("show")

    assert match_command("", commands).kind is MatchKind.NONE
