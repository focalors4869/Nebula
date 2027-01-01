"""Process execution utilities for Nebula."""

from __future__ import annotations

import codecs
import locale
import os
import shutil
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

TERMINATE_GRACE_SECONDS = 1.0
OUTPUT_GRACE_SECONDS = 1.0


class ProcessExecutionError(RuntimeError):
    """Raised when a process cannot be started or executed."""


class ExecutableNotFoundError(ProcessExecutionError):
    """Raised when the requested executable cannot be found on PATH."""

    def __init__(self, executable: str) -> None:
        self.executable = executable
        super().__init__(f"Executable not found: {executable}")


class ProcessCancelledError(ProcessExecutionError):
    """Raised when process execution is cancelled by the user."""


@dataclass(frozen=True)
class ProcessResult:
    """Captured result of a finished process."""

    returncode: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False


def resolve_executable(executable: str) -> str:
    """Resolve an executable using PATH without launching it."""
    if not executable:
        raise ExecutableNotFoundError(executable)
    found = shutil.which(executable)
    if found is None:
        raise ExecutableNotFoundError(executable)
    return found


def _terminate_process(process: subprocess.Popen[str]) -> None:
    """Terminate the direct child process, escalating to kill after a grace period."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _to_text(value: str | bytes | None, encoding: str) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode(encoding, errors="replace")
    return value


def _close_process_streams(process: subprocess.Popen[str]) -> None:
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


def _collect_output_after_termination(
    process: subprocess.Popen[str],
    encoding: str,
    first_timeout: subprocess.TimeoutExpired | None = None,
) -> tuple[str, str]:
    """Collect remaining output with a bounded wait.

    A grandchild process can keep inherited pipe handles open after the direct
    child is terminated. The bounded wait prevents Nebula from hanging while
    still returning any output captured before the deadline.
    """
    try:
        stdout, stderr = process.communicate(timeout=OUTPUT_GRACE_SECONDS)
        return stdout or "", stderr or ""
    except subprocess.TimeoutExpired as exc:
        if os.name == "posix":
            _close_process_streams(process)
        try:
            process.wait(timeout=OUTPUT_GRACE_SECONDS)
        except (subprocess.TimeoutExpired, OSError):
            pass
        output = exc.output or (first_timeout.output if first_timeout is not None else None)
        error = exc.stderr or (first_timeout.stderr if first_timeout is not None else None)
        return _to_text(output, encoding), _to_text(error, encoding)
    except OSError:
        if os.name == "posix":
            _close_process_streams(process)
        if first_timeout is None:
            return "", ""
        return (
            _to_text(first_timeout.output, encoding),
            _to_text(first_timeout.stderr, encoding),
        )


def _pump_stream(
    stream,
    encoding: str,
    callback: Callable[[str], None] | None,
    errors: list[BaseException],
) -> None:
    decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
    try:
        while True:
            try:
                chunk = os.read(stream.fileno(), 4096)
            except (OSError, ValueError):
                break
            if not chunk:
                break
            text = decoder.decode(chunk)
            if text and callback is not None:
                callback(text)
        tail = decoder.decode(b"", final=True)
        if tail and callback is not None:
            callback(tail)
    except BaseException as exc:
        errors.append(exc)


def _join_stream_threads(
    threads: list[tuple[threading.Thread, object]],
    process: subprocess.Popen,
) -> None:
    for thread, _ in threads:
        thread.join(timeout=OUTPUT_GRACE_SECONDS)
    if not any(thread.is_alive() for thread, _ in threads):
        return
    if os.name == "posix":
        _close_process_streams(process)
    for thread, stream in threads:
        if thread.is_alive():
            try:
                stream.close()
            except OSError:
                pass
            thread.join(timeout=OUTPUT_GRACE_SECONDS)


def _run_streaming_process(
    args: Sequence[str],
    *,
    timeout: float,
    cwd: str | Path | None,
    env: Mapping[str, str] | None,
    encoding: str,
    on_stdout: Callable[[str], None] | None,
    on_stderr: Callable[[str], None] | None,
) -> ProcessResult:
    try:
        process = subprocess.Popen(
            list(args),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            text=False,
            cwd=cwd,
            env=dict(env) if env is not None else None,
        )
    except OSError as exc:
        raise ProcessExecutionError(f"Failed to start process: {exc}") from exc

    errors: list[BaseException] = []
    threads: list[tuple[threading.Thread, object]] = []
    for stream, callback in (
        (process.stdout, on_stdout),
        (process.stderr, on_stderr),
    ):
        thread = threading.Thread(
            target=_pump_stream,
            args=(stream, encoding, callback, errors),
            daemon=True,
        )
        thread.start()
        threads.append((thread, stream))

    timed_out = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process(process)
    except KeyboardInterrupt:
        _terminate_process(process)
        _join_stream_threads(threads, process)
        raise ProcessCancelledError("Process execution cancelled") from None

    _join_stream_threads(threads, process)
    if errors:
        raise errors[0]
    return ProcessResult(
        returncode=process.returncode if process.returncode is not None else -1,
        stdout="",
        stderr="",
        timed_out=timed_out,
    )


def run_process(
    args: Sequence[str],
    *,
    timeout: float = 30.0,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    on_stdout: Callable[[str], None] | None = None,
    on_stderr: Callable[[str], None] | None = None,
) -> ProcessResult:
    """Run a native process using an argument list and capture its output.

    When ``on_stdout``/``on_stderr`` callbacks are supplied, output is streamed
    to those callbacks as it arrives and the returned ``ProcessResult`` keeps
    empty stdout/stderr fields. The current environment is inherited when
    ``env`` is omitted. Only the direct child process is terminated on timeout
    or cancellation; process tree termination is not implemented.
    """
    if not args or not args[0]:
        raise ValueError("Command must contain an executable")
    if timeout <= 0:
        raise ValueError("timeout must be greater than zero")

    resolve_executable(args[0])
    if cwd is not None and not Path(cwd).is_dir():
        raise ProcessExecutionError(f"Working directory does not exist: {cwd}")

    encoding = locale.getpreferredencoding(False) or "utf-8"
    if on_stdout is not None or on_stderr is not None:
        return _run_streaming_process(
            list(args),
            timeout=timeout,
            cwd=cwd,
            env=env,
            encoding=encoding,
            on_stdout=on_stdout,
            on_stderr=on_stderr,
        )

    try:
        process = subprocess.Popen(
            list(args),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            text=True,
            encoding=encoding,
            errors="replace",
            cwd=cwd,
            env=dict(env) if env is not None else None,
        )
    except OSError as exc:
        raise ProcessExecutionError(f"Failed to start process: {exc}") from exc

    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        _terminate_process(process)
        stdout, stderr = _collect_output_after_termination(process, encoding, exc)
        returncode = process.returncode if process.returncode is not None else -1
        return ProcessResult(
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
            timed_out=True,
        )
    except KeyboardInterrupt:
        _terminate_process(process)
        _collect_output_after_termination(process, encoding)
        raise ProcessCancelledError("Process execution cancelled") from None

    return ProcessResult(
        returncode=process.returncode if process.returncode is not None else -1,
        stdout=stdout or "",
        stderr=stderr or "",
    )
