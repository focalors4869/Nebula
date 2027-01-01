from io import BytesIO, StringIO, TextIOWrapper

import pytest

from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.execution.executor import CommandResult, ExecutionEngine, ExecutionSettings
from nebula.security.risk import RiskLevel


def safe_metadata(**kwargs):
    return CommandMetadata(risk_level=RiskLevel.SAFE, **kwargs)


def test_write_out_falls_back_for_unencodable_cp1252_text():
    registry = CommandRegistry()
    registry.register("greet", lambda *args: "café ไฟล์\n", safe_metadata())
    out_buffer = BytesIO()
    stdout = TextIOWrapper(
        out_buffer, encoding="cp1252", errors="strict", newline="", write_through=True
    )
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=stdout,
        stderr=StringIO(),
    )

    outcome = engine.execute_line("greet")
    stdout.flush()

    assert outcome.exit_code == 0
    text = out_buffer.getvalue().decode("cp1252")
    expected_escaped = "ไฟล์".encode("ascii", "backslashreplace").decode("ascii")
    assert text == f"Executing...\ncafé {expected_escaped}\n"


def test_write_err_falls_back_for_unencodable_cp1252_text():
    registry = CommandRegistry()
    registry.register(
        "fail",
        lambda *args: CommandResult(
            exit_code=1,
            stderr="ข้อผิดพลาด ไฟล์\n",
        ),
        safe_metadata(),
    )
    err_buffer = BytesIO()
    stderr = TextIOWrapper(
        err_buffer, encoding="cp1252", errors="strict", newline="", write_through=True
    )
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=StringIO(),
        stderr=stderr,
    )

    outcome = engine.execute_line("fail")
    stderr.flush()

    assert outcome.exit_code == 1
    text = err_buffer.getvalue().decode("cp1252")
    expected_escaped = "ข้อผิดพลาด ไฟล์\n".encode("ascii", "backslashreplace").decode("ascii")
    assert text == expected_escaped


def test_error_result_stderr_falls_back_for_unencodable_cp1252_text():
    registry = CommandRegistry()
    registry.register(
        "fail",
        lambda *args: CommandResult(
            exit_code=2,
            stderr="ไม่สำเร็จ\n",
        ),
        safe_metadata(),
    )
    err_buffer = BytesIO()
    stderr = TextIOWrapper(
        err_buffer, encoding="cp1252", errors="strict", newline="", write_through=True
    )
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=StringIO(),
        stderr=stderr,
    )

    outcome = engine.execute_line("fail")
    stderr.flush()

    assert outcome.exit_code == 2
    text = err_buffer.getvalue().decode("cp1252")
    expected_escaped = "ไม่สำเร็จ\n".encode("ascii", "backslashreplace").decode("ascii")
    assert expected_escaped in text


def test_utf8_stream_output_remains_unchanged():
    registry = CommandRegistry()
    registry.register("greet", lambda *args: "สวัสดี café 🚀\n", safe_metadata())
    out_buffer = BytesIO()
    stdout = TextIOWrapper(
        out_buffer, encoding="utf-8", errors="strict", newline="", write_through=True
    )
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=stdout,
        stderr=StringIO(),
    )

    outcome = engine.execute_line("greet")
    stdout.flush()

    assert outcome.exit_code == 0
    assert out_buffer.getvalue().decode("utf-8") == "Executing...\nสวัสดี café 🚀\n"


def test_unrelated_output_error_is_not_swallowed():
    class BrokenStream:
        encoding = "cp1252"

        def write(self, text):
            raise RuntimeError("disk full")

    registry = CommandRegistry()
    registry.register("hello", lambda *args: "hello\n", safe_metadata())
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=BrokenStream(),
        stderr=StringIO(),
    )

    with pytest.raises(RuntimeError, match="disk full"):
        engine.execute_line("hello")
