import pytest

from nebula.core.tokenizer import TokenizationError, tokenize


def values(line):
    return tuple(token.value for token in tokenize(line))


def test_empty_and_whitespace_input_returns_no_tokens():
    assert tokenize("") == ()
    assert tokenize("   \t\n ") == ()


def test_splits_simple_tokens():
    assert values("network ip") == ("network", "ip")


def test_collapses_multiple_whitespace_separators():
    assert values("  file \t list   .  ") == ("file", "list", ".")


def test_single_quoted_argument_with_spaces():
    assert values("file list 'my folder'") == ("file", "list", "my folder")


def test_double_quoted_argument_with_spaces():
    assert values('file list "my folder"') == ("file", "list", "my folder")


def test_empty_quoted_argument_is_preserved():
    assert values('echo ""') == ("echo", "")


def test_concatenated_quoted_and_unquoted_segments():
    assert values('echo foo"bar baz"qux') == ("echo", "foobar bazqux")


def test_backslashes_preserved_outside_and_inside_quotes():
    assert values(r"dir C:\Users\Name") == ("dir", r"C:\Users\Name")
    assert values(r'dir "C:\Users\Name"') == ("dir", r"C:\Users\Name")


def test_escaped_quote_and_backslash_inside_double_quotes():
    assert values(r'echo "say \"hi\""') == ("echo", 'say "hi"')
    assert values(r'echo "a\\b"') == ("echo", r"a\b")


def test_backslash_is_literal_inside_single_quotes():
    assert values(r"echo 'a\b'") == ("echo", r"a\b")


def test_token_positions_track_original_input():
    tokens = tokenize('  file "my folder"')

    assert tokens[0].start == 2
    assert tokens[0].end == 6
    assert tokens[1].start == 7
    assert tokens[1].end == 18


def test_token_quoted_flag_tracks_quotes():
    tokens = tokenize('file list "my folder" plain')

    assert [token.quoted for token in tokens] == [False, False, True, False]


def test_unterminated_single_quote_raises():
    with pytest.raises(TokenizationError, match="Unterminated ' quote"):
        tokenize("echo 'unfinished")


def test_unterminated_double_quote_raises():
    with pytest.raises(TokenizationError, match='Unterminated " quote'):
        tokenize('echo "unfinished')
