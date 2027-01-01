import os
import subprocess
import sys
from io import BytesIO, TextIOWrapper
from pathlib import Path
from types import SimpleNamespace

from stub_adapter import StubAdapter, build_builtin_engine

from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin.context import SessionControl
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine


def make_utf8_tree(tmp_path):
    thai_dir = tmp_path / "โฟลเดอร์"
    thai_dir.mkdir()
    (thai_dir / "ไฟล์ทดสอบ.txt").write_text("data\n", encoding="utf-8")
    (tmp_path / "empty").mkdir()
    deep = tmp_path / "level1" / "level2" / "level3"
    deep.mkdir(parents=True)
    (deep / "deep.txt").write_text("deep\n", encoding="utf-8")
    return thai_dir, deep


def test_file_tree_utf8_uses_unicode_connectors_and_thai_names(tmp_path, monkeypatch):
    thai_dir, deep = make_utf8_tree(tmp_path)
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(encoding="utf-8"))
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line(f"file tree {tmp_path}")

    assert result.exit_code == 0
    output = stdout.getvalue()
    assert "├──" in output
    assert "└──" in output
    assert "│" in output
    assert thai_dir.name in output
    assert "ไฟล์ทดสอบ.txt" in output
    assert "empty/" in output
    assert "level3/" in output
    assert str(deep / "deep.txt") not in output
    assert "deep.txt" in output
    assert stderr.getvalue() == ""


def test_file_tree_cp1252_falls_back_to_ascii_connectors_and_escaped_names(tmp_path, monkeypatch):
    thai_dir, _ = make_utf8_tree(tmp_path)
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(encoding="cp1252"))
    registry = CommandRegistry()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        timeout=5.0,
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    out_buffer = BytesIO()
    err_buffer = BytesIO()
    stdout = TextIOWrapper(out_buffer, encoding="cp1252", errors="strict", write_through=True)
    stderr = TextIOWrapper(err_buffer, encoding="cp1252", errors="strict", write_through=True)
    engine = ExecutionEngine(registry, stdout=stdout, stderr=stderr, confirm=lambda _: True)

    result = engine.execute_line(f"file tree {tmp_path}")
    stdout.flush()
    stderr.flush()

    assert result.exit_code == 0
    output = out_buffer.getvalue().decode("cp1252")
    assert "|-- " in output
    assert "`-- " in output
    assert "|   " in output
    assert "├" not in output
    assert "└" not in output
    assert "│" not in output
    escaped_dir = thai_dir.name.encode("ascii", "backslashreplace").decode("ascii")
    escaped_file = "ไฟล์ทดสอบ.txt".encode("ascii", "backslashreplace").decode("ascii")
    assert escaped_dir in output
    assert escaped_file in output
    assert "level3/" in output
    assert "deep.txt" in output
    assert err_buffer.getvalue() == b""


def test_file_tree_empty_directory_both_encodings(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    engine, stdout, stderr, _, _ = build_builtin_engine()
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(encoding="utf-8"))

    utf8_result = engine.execute_line(f"file tree {empty}")
    assert utf8_result.exit_code == 0
    assert "empty" in stdout.getvalue()
    assert stderr.getvalue() == ""

    monkeypatch.setattr(sys, "stdout", SimpleNamespace(encoding="cp1252"))
    registry = CommandRegistry()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        timeout=5.0,
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    out_buffer = BytesIO()
    stdout_cp = TextIOWrapper(out_buffer, encoding="cp1252", errors="strict", write_through=True)
    engine_cp = ExecutionEngine(
        registry,
        stdout=stdout_cp,
        stderr=TextIOWrapper(BytesIO(), encoding="cp1252", errors="strict", write_through=True),
        confirm=lambda _: True,
    )

    cp1252_result = engine_cp.execute_line(f"file tree {empty}")
    stdout_cp.flush()

    assert cp1252_result.exit_code == 0
    text = out_buffer.getvalue().decode("cp1252")
    assert "empty" in text
    assert "|-- " not in text
    assert "`-- " not in text


def run_cli_file_tree(tmp_path: Path, encoding: str):
    repo_root = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    python_path = [str(repo_root / "src")]
    for raw in env.get("PYTHONPATH", "").split(os.pathsep):
        if raw:
            path = Path(raw)
            if not path.is_absolute():
                path = (repo_root / path).resolve()
            python_path.append(str(path))
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(python_path))
    env["PYTHONIOENCODING"] = encoding
    env.pop("_NEBULA_INTERNAL_SESSION_ACTIVE", None)
    return subprocess.run(
        [sys.executable, "-m", "nebula", "file", "tree", str(tmp_path)],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        timeout=30,
    )


def test_file_tree_subprocess_utf8_and_cp1252(tmp_path):
    thai_dir, _ = make_utf8_tree(tmp_path)

    utf8_result = run_cli_file_tree(tmp_path, "utf-8")
    utf8_output = utf8_result.stdout.decode("utf-8", errors="replace")
    assert utf8_result.returncode == 0
    assert "Traceback" not in utf8_output
    assert "├──" in utf8_output or "└──" in utf8_output
    assert thai_dir.name in utf8_output
    assert "ไฟล์ทดสอบ.txt" in utf8_output

    cp_result = run_cli_file_tree(tmp_path, "cp1252")
    cp_output = cp_result.stdout.decode("cp1252", errors="replace")
    assert cp_result.returncode == 0
    assert "Traceback" not in cp_output
    assert "|-- " in cp_output or "`-- " in cp_output
    assert "├" not in cp_output
    assert "└" not in cp_output
    escaped_dir = thai_dir.name.encode("ascii", "backslashreplace").decode("ascii")
    assert escaped_dir in cp_output
    assert "deep.txt" in cp_output
