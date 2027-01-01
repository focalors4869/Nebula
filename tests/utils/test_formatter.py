import pytest

from nebula.utils.formatter import (
    MASK,
    format_command_text,
    format_native_command_text,
    mask_sensitive_arguments,
)


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (("--password=secret",), ("--password=***",)),
        (("--password", "secret"), ("--password", "***")),
        (("--token", "abc", "--port", "8080"), ("--token", "***", "--port", "8080")),
        (("PASSWORD=secret",), ("PASSWORD=***",)),
        (("--api-key", "key123"), ("--api-key", "***")),
        (("--PASSWORD=Secret",), ("--PASSWORD=***",)),
        (("--port", "8080"), ("--port", "8080")),
        (("--token",), ("--token",)),
    ],
)
def test_mask_sensitive_arguments(arguments, expected):
    assert mask_sensitive_arguments(arguments) == expected


def test_mask_does_not_leak_secret_value():
    masked = mask_sensitive_arguments(("--password=super-secret",))

    assert "super-secret" not in " ".join(masked)
    assert MASK in masked[0]


def test_format_command_text():
    assert format_command_text(("mkdir",)) == "mkdir"
    assert format_command_text(("mkdir",), ("my folder",)) == "mkdir 'my folder'"
    assert format_command_text(("mkdir",), ("cli",), negated=True) == "no mkdir cli"


def test_format_command_text_masks_sensitive_arguments():
    formatted = format_command_text(
        ("login",),
        ("--password=secret-value", "--token", "hidden"),
    )

    assert formatted == "login --password=*** --token ***"
    assert "secret-value" not in formatted
    assert "hidden" not in formatted


def test_format_native_command_text():
    formatted = format_native_command_text(
        "python",
        ("script.py", "--token", "secret-value", "--password=hidden"),
    )

    assert formatted.startswith("python script.py")
    assert "--token ***" in formatted
    assert "--password=***" in formatted
    assert "secret-value" not in formatted
    assert "hidden" not in formatted
