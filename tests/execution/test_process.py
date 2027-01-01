import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

from nebula.execution.process import (
    ExecutableNotFoundError,
    ProcessCancelledError,
    ProcessExecutionError,
    run_process,
)


def test_run_process_captures_stdout_stderr_and_returncode():
    result = run_process(
        [
            sys.executable,
            "-c",
            "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)",
        ]
    )

    assert result.returncode == 3
    assert "out" in result.stdout
    assert "err" in result.stderr
    assert result.timed_out is False


def test_missing_executable_raises_clear_error():
    executable = "nebula-definitely-not-a-real-executable"

    with pytest.raises(ExecutableNotFoundError) as exc_info:
        run_process([executable])

    assert exc_info.value.executable == executable
    assert executable in str(exc_info.value)


def test_arguments_with_spaces_are_preserved():
    result = run_process([sys.executable, "-c", "import sys; print(sys.argv[1])", "hello world"])

    assert result.returncode == 0
    assert result.stdout.strip() == "hello world"


def test_invalid_arguments_return_nonzero_exit_code():
    result = run_process([sys.executable, "--definitely-invalid-option"])

    assert result.returncode != 0
    assert result.stderr != ""
    assert result.timed_out is False


def test_process_timeout_terminates_process():
    started = time.monotonic()

    result = run_process(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout=0.3,
    )
    elapsed = time.monotonic() - started

    assert result.timed_out is True
    assert result.returncode != 0
    assert elapsed < 5


def test_working_directory_is_supported(tmp_path):
    result = run_process(
        [sys.executable, "-c", "import os; print(os.getcwd())"],
        cwd=tmp_path,
    )

    assert result.returncode == 0
    assert Path(result.stdout.strip()).resolve() == tmp_path.resolve()


def test_missing_working_directory_raises(tmp_path):
    with pytest.raises(ProcessExecutionError, match="Working directory does not exist"):
        run_process(
            [sys.executable, "-c", "pass"],
            cwd=tmp_path / "missing",
        )


def test_environment_is_inherited_by_default(monkeypatch):
    monkeypatch.setenv("NEBULA_TEST_INHERIT", "inherited")

    result = run_process(
        [sys.executable, "-c", "import os; print(os.environ.get('NEBULA_TEST_INHERIT', ''))"]
    )

    assert result.stdout.strip() == "inherited"


def test_environment_can_be_overridden(monkeypatch):
    monkeypatch.setenv("NEBULA_TEST_INHERIT", "inherited")
    env = dict(os.environ)
    env["NEBULA_TEST_INHERIT"] = "overridden"

    result = run_process(
        [sys.executable, "-c", "import os; print(os.environ.get('NEBULA_TEST_INHERIT', ''))"],
        env=env,
    )

    assert result.stdout.strip() == "overridden"


def test_process_uses_argument_list_and_shell_false(monkeypatch):
    captured = {}

    def fake_popen(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        process = Mock()
        process.returncode = 0
        process.communicate.return_value = ("ok", "")
        return process

    monkeypatch.setattr("nebula.execution.process.subprocess.Popen", fake_popen)

    result = run_process([sys.executable, "-c", "print(1)"])

    assert result.stdout == "ok"
    assert captured["args"] == [sys.executable, "-c", "print(1)"]
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["stdin"] == subprocess.DEVNULL


def test_cancellation_terminates_direct_process(monkeypatch):
    class FakeProcess:
        def __init__(self):
            self.returncode = None
            self.terminated = False
            self.killed = False
            self.communicate_calls = 0

        def communicate(self, timeout=None):
            self.communicate_calls += 1
            if self.communicate_calls == 1:
                raise KeyboardInterrupt
            self.returncode = -15
            return ("", "")

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            return 0

        def kill(self):
            self.killed = True

    fake_process = FakeProcess()
    monkeypatch.setattr(
        "nebula.execution.process.subprocess.Popen",
        lambda *args, **kwargs: fake_process,
    )

    with pytest.raises(ProcessCancelledError):
        run_process([sys.executable, "-c", "pass"])

    assert fake_process.terminated is True
    assert fake_process.killed is False


def test_invalid_timeout_raises():
    with pytest.raises(ValueError, match="timeout"):
        run_process([sys.executable, "-c", "pass"], timeout=0)


def test_empty_command_raises():
    with pytest.raises(ValueError):
        run_process([])


def test_working_directory_with_spaces_is_supported(tmp_path):
    spaced_dir = tmp_path / "work dir"
    spaced_dir.mkdir()

    result = run_process(
        [sys.executable, "-c", "import os; print(os.getcwd())"],
        cwd=spaced_dir,
    )

    assert result.returncode == 0
    assert Path(result.stdout.strip()).resolve() == spaced_dir.resolve()


def test_timeout_does_not_hang_when_grandchild_keeps_pipes_open():
    child_code = (
        "import subprocess, sys, time; "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(4)']); "
        "time.sleep(30)"
    )
    started = time.monotonic()

    result = run_process([sys.executable, "-c", child_code], timeout=0.2)
    elapsed = time.monotonic() - started

    assert result.timed_out is True
    assert result.returncode != 0
    assert elapsed < 3.0
