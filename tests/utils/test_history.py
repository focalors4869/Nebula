from pathlib import Path

from nebula.utils.history import (
    DEFAULT_HISTORY_FILENAME,
    SanitizedFileHistory,
    default_history_path,
    sanitize_history_line,
)


def test_sanitize_keeps_plain_commands():
    assert sanitize_history_line("echo hello") == "echo hello"


def test_sanitize_masks_password_flag():
    sanitized = sanitize_history_line("login --password secret")

    assert sanitized is not None
    assert "secret" not in sanitized
    assert "***" in sanitized
    assert sanitized.startswith("login")


def test_sanitize_masks_equals_form():
    sanitized = sanitize_history_line("tool --token=abc123")

    assert sanitized is not None
    assert "abc123" not in sanitized
    assert "***" in sanitized


def test_sanitize_rejects_unterminated_quote():
    assert sanitize_history_line('echo "unterminated') is None


def test_sanitized_file_history_masks_written_entries(tmp_path):
    history_path = tmp_path / "history"
    history = SanitizedFileHistory(history_path)

    history.append_string("login --password secret")

    content = history_path.read_text(encoding="utf-8")
    assert "secret" not in content
    assert "***" in content
    assert "login" in content


def test_sanitized_file_history_does_not_store_unparseable_lines(tmp_path):
    history_path = tmp_path / "history"
    history = SanitizedFileHistory(history_path)

    history.append_string('echo "unterminated')

    assert not history_path.exists() or history_path.read_text(encoding="utf-8") == ""


def test_sanitized_file_history_store_string_masks(tmp_path):
    history_path = tmp_path / "history"
    history = SanitizedFileHistory(history_path)

    history.store_string("tool --api-key keyvalue")

    content = history_path.read_text(encoding="utf-8")
    assert "keyvalue" not in content
    assert "***" in content


def test_default_history_path():
    path = default_history_path()

    assert path.name == DEFAULT_HISTORY_FILENAME
    assert path.parent == Path.home()
