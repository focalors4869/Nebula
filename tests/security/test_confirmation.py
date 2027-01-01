import pytest

from nebula.security.confirmation import request_confirmation


@pytest.mark.parametrize("answer", ["y", "Y", "yes", " YES "])
def test_affirmative_answers_confirm(answer):
    written = []

    result = request_confirmation(
        "WARNING: test",
        write=written.append,
        read_line=lambda: answer,
    )

    output = "".join(written)
    assert result is True
    assert "WARNING: test\n" in output
    assert "Continue? [y/N]: " in output


@pytest.mark.parametrize("answer", ["", "n", "N", "no", "anything"])
def test_non_affirmative_answers_cancel(answer):
    result = request_confirmation(
        "WARNING: test",
        write=lambda text: None,
        read_line=lambda: answer,
    )

    assert result is False


def test_empty_answer_defaults_to_no():
    assert (
        request_confirmation("WARNING: test", write=lambda text: None, read_line=lambda: "")
        is False
    )


def test_end_of_input_cancels():
    def raise_eof():
        raise EOFError

    assert (
        request_confirmation("WARNING: test", write=lambda text: None, read_line=raise_eof) is False
    )


def test_keyboard_interrupt_cancels():
    def raise_interrupt():
        raise KeyboardInterrupt

    assert (
        request_confirmation(
            "WARNING: test",
            write=lambda text: None,
            read_line=raise_interrupt,
        )
        is False
    )
