import sys
import time
from io import StringIO

from nebula.core.native_commands import NativeCommandCatalog
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.execution.process import run_process
from nebula.security.validator import UnknownNativePolicy


class TimingStream:
    def __init__(self):
        self.events = []

    def write(self, text):
        self.events.append((time.monotonic(), text))
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return False

    @property
    def text(self):
        return "".join(text for _, text in self.events)


def make_streaming_engine(stdout, stderr, *, timeout=10.0):
    return ExecutionEngine(
        CommandRegistry(),
        settings=ExecutionSettings(
            preview=False,
            timeout=timeout,
            unknown_native_policy=UnknownNativePolicy.ALLOW,
        ),
        stdout=stdout,
        stderr=stderr,
        native_catalog=NativeCommandCatalog(),
    )


def test_native_output_is_streamed_as_it_arrives():
    stdout = TimingStream()
    stderr = TimingStream()
    engine = make_streaming_engine(stdout, stderr)
    code = (
        "import sys, time; print('alpha', flush=True); time.sleep(0.6); print('omega', flush=True)"
    )

    outcome = engine.execute_argv([sys.executable, "-c", code])

    assert outcome.exit_code == 0
    assert "alpha" in stdout.text
    assert "omega" in stdout.text
    alpha_events = [stamp for stamp, text in stdout.events if "alpha" in text]
    omega_events = [stamp for stamp, text in stdout.events if "omega" in text]
    assert alpha_events and omega_events
    assert min(omega_events) - min(alpha_events) >= 0.25
    assert stderr.text == ""


def test_native_stderr_is_streamed_as_it_arrives():
    stdout = TimingStream()
    stderr = TimingStream()
    engine = make_streaming_engine(stdout, stderr)
    code = (
        "import sys, time; "
        "print('early-error', file=sys.stderr, flush=True); "
        "time.sleep(0.5); "
        "print('done', flush=True)"
    )

    outcome = engine.execute_argv([sys.executable, "-c", code])

    assert outcome.exit_code == 0
    assert "early-error" in stderr.text
    assert "done" in stdout.text
    stderr_events = [stamp for stamp, text in stderr.events if "early-error" in text]
    done_events = [stamp for stamp, text in stdout.events if "done" in text]
    assert stderr_events and done_events
    assert min(done_events) - min(stderr_events) >= 0.2


def test_native_streaming_timeout_keeps_partial_output():
    stdout = TimingStream()
    stderr = TimingStream()
    engine = make_streaming_engine(stdout, stderr, timeout=0.3)
    code = "import time; print('before-timeout', flush=True); time.sleep(10)"
    started = time.monotonic()

    outcome = engine.execute_argv([sys.executable, "-c", code])

    elapsed = time.monotonic() - started
    assert outcome.timed_out is True
    assert outcome.exit_code == 124
    assert "before-timeout" in stdout.text
    assert "Command timed out" in stderr.text
    assert elapsed < 5


def test_run_process_with_callbacks_streams_and_returns_empty_capture():
    stdout_chunks = []
    stderr_chunks = []

    result = run_process(
        [
            sys.executable,
            "-c",
            "import sys; print('out'); print('err', file=sys.stderr)",
        ],
        on_stdout=stdout_chunks.append,
        on_stderr=stderr_chunks.append,
    )

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""
    assert "out" in "".join(stdout_chunks)
    assert "err" in "".join(stderr_chunks)


def test_streaming_engine_with_stringio_still_captures_output():
    stdout = StringIO()
    stderr = StringIO()
    engine = make_streaming_engine(stdout, stderr)

    outcome = engine.execute_argv([sys.executable, "-c", "print('captured-live')"])

    assert outcome.exit_code == 0
    assert "captured-live" in stdout.getvalue()
