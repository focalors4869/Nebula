import pytest

from nebula.utils.formatter import (
    MASK,
    format_native_preview,
    format_resolved_preview,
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


def test_format_resolved_preview():
    assert format_resolved_preview(("network", "ip")) == "[Resolved] network ip"
    assert format_resolved_preview(("mkdir",), ("cli",), negated=True) == "[Resolved] no mkdir cli"


def test_format_resolved_preview_quotes_arguments_with_spaces():
    preview = format_resolved_preview(("file", "list"), ("my folder",))

    assert preview.startswith("[Resolved] file list ")
    assert "my folder" in preview


def test_format_native_preview_masks_sensitive_arguments():
    preview = format_native_preview(
        "python",
        ("script.py", "--token", "secret-value", "--password=hidden"),
    )

    assert preview.startswith("[Resolved] python script.py")
    assert "secret-value" not in preview
    assert "hidden" not in preview
