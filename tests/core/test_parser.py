import pytest

from nebula.core.parser import (
    EmptyInputError,
    MissingCommandError,
    UnsupportedShellSyntaxError,
    parse_arguments,
    parse_command_line,
)
from nebula.core.tokenizer import TokenizationError


def test_parses_simple_command():
    parsed = parse_command_line("show version")

    assert parsed.tokens == ("show", "version")
    assert parsed.negated is False
    assert parsed.raw == "show version"


def test_empty_input_raises():
    with pytest.raises(EmptyInputError):
        parse_command_line("   ")


def test_negation_prefix_is_detected_and_removed():
    parsed = parse_command_line("no mkdir cli")

    assert parsed.tokens == ("mkdir", "cli")
    assert parsed.negated is True


def test_negation_prefix_is_case_insensitive():
    parsed = parse_command_line("NO mkdir cli")

    assert parsed.tokens == ("mkdir", "cli")
    assert parsed.negated is True


def test_negation_prefix_requires_a_following_command():
    with pytest.raises(MissingCommandError):
        parse_command_line("no")
    with pytest.raises(MissingCommandError):
        parse_command_line("no   ")


def test_words_starting_with_no_are_not_negation():
    parsed = parse_command_line("north star")

    assert parsed.tokens == ("north", "star")
    assert parsed.negated is False


def test_no_token_after_command_is_an_argument():
    parsed = parse_command_line("mkdir no")

    assert parsed.tokens == ("mkdir", "no")
    assert parsed.negated is False


def test_quoted_arguments_with_spaces_are_preserved():
    parsed = parse_command_line('file list "my folder"')

    assert parsed.tokens == ("file", "list", "my folder")
    assert parsed.negated is False


def test_quoted_empty_command_name_raises():
    with pytest.raises(EmptyInputError):
        parse_command_line('"" arg')


def test_tokenization_errors_propagate():
    with pytest.raises(TokenizationError):
        parse_command_line('file list "unterminated')


@pytest.mark.parametrize(
    "line",
    [
        "echo hi | more",
        "echo hi > out.txt",
        "echo hi >> out.txt",
        "echo hi < in.txt",
        "echo a && echo b",
        "echo a ; echo b",
        "echo a & echo b",
    ],
)
def test_unquoted_shell_operators_are_rejected(line):
    with pytest.raises(UnsupportedShellSyntaxError):
        parse_command_line(line)


def test_quoted_shell_operator_is_preserved_as_argument():
    parsed = parse_command_line('echo "a | b"')

    assert parsed.tokens == ("echo", "a | b")
    assert parsed.negated is False


def test_parse_arguments_preserves_already_tokenized_arguments():
    parsed = parse_arguments(["file", "list", "my folder"])

    assert parsed.tokens == ("file", "list", "my folder")
    assert parsed.negated is False


def test_parse_arguments_recognizes_negation():
    parsed = parse_arguments(["no", "mkdir", "cli"])

    assert parsed.tokens == ("mkdir", "cli")
    assert parsed.negated is True


def test_parse_arguments_empty_raises():
    with pytest.raises(EmptyInputError):
        parse_arguments([])


def test_parse_arguments_missing_command_after_no_raises():
    with pytest.raises(MissingCommandError):
        parse_arguments(["no"])
