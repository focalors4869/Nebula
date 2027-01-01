from io import StringIO

from nebula.core.registry import CommandMetadata, CommandRegistry
from nebula.core.resolver import AMBIGUOUS_COMMAND_HINT
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.interfaces.cli import (
    CLIResolutionKind,
    resolve_cli_entry,
    run_native_invocation,
)
from nebula.interfaces.interactive import run_interactive_shell
from nebula.runtime import build_runtime
from nebula.security.risk import RiskLevel
from nebula.update.models import (
    InstallationInfo,
    InstallationKind,
    ReleaseAsset,
    ReleaseInfo,
    UpdateCheckResult,
    UpdateResult,
    UpdateStatus,
)
from nebula.update.versioning import SemanticVersion


def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return build_runtime(cwd=tmp_path)


def make_release(version="0.2.0"):
    return ReleaseInfo(
        tag=f"v{version}",
        version=SemanticVersion(*map(int, version.split("."))),
        html_url=f"https://github.com/focalors4869/Nebula/releases/tag/v{version}",
        assets=(
            ReleaseAsset(
                name=f"nebula-{version}-py3-none-any.whl",
                download_url=(
                    "https://github.com/focalors4869/Nebula/releases/download/"
                    f"v{version}/nebula-{version}-py3-none-any.whl"
                ),
                sha256="a" * 64,
            ),
            ReleaseAsset(
                name="SHA256SUMS",
                download_url=(
                    "https://github.com/focalors4869/Nebula/releases/download/"
                    f"v{version}/SHA256SUMS"
                ),
            ),
        ),
    )


def make_result(
    status,
    *,
    current="0.1.0",
    latest=None,
    auto=False,
    message="",
):
    release = make_release(latest) if latest is not None else None
    return UpdateCheckResult(
        status=status,
        current_version=SemanticVersion(*map(int, current.split("."))),
        latest_version=(SemanticVersion(*map(int, latest.split("."))) if latest else None),
        release=release,
        installation=InstallationInfo(
            kind=InstallationKind.PIP_MANAGED_VENV,
            version=SemanticVersion(*map(int, current.split("."))),
            auto_update_supported=auto,
        ),
        message=message,
    )


class FakeUpdateService:
    def __init__(self, result, *, apply_result=None, apply_error=None):
        self.result = result
        self.apply_result = apply_result
        self.apply_error = apply_error
        self.check_calls = 0
        self.apply_calls = []

    def check(self):
        self.check_calls += 1
        return self.result

    def apply(self, result):
        self.apply_calls.append(result)
        if self.apply_error is not None:
            raise self.apply_error
        return self.apply_result


def test_cli_prefix_up_executes_update_check(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    service = FakeUpdateService(make_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))
    runtime.builtin_context.update_service = service

    exit_code = run_native_invocation(["up"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert service.check_calls == 1
    assert "Nebula Update" in captured.out
    assert "Nebula is already up to date." in captured.out


def test_cli_update_prompt_decline_uses_interface_streams(
    tmp_path,
    monkeypatch,
    capsys,
):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    service = FakeUpdateService(
        make_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            auto=True,
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=SemanticVersion(0, 2, 0),
        ),
    )
    runtime.builtin_context.update_service = service
    monkeypatch.setattr("builtins.input", lambda: "n")

    exit_code = run_native_invocation(["upd"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Do you want to update Nebula? [y/N] " in captured.out
    assert "Update cancelled." in captured.out
    assert service.apply_calls == []
    assert captured.err == ""


def test_cli_update_confirm_accepts_and_applies(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    service = FakeUpdateService(
        make_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            auto=True,
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=SemanticVersion(0, 2, 0),
        ),
    )
    runtime.builtin_context.update_service = service
    monkeypatch.setattr("builtins.input", lambda: "yes")

    exit_code = run_native_invocation(["update"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Do you want to update Nebula? [y/N] " in captured.out
    assert len(service.apply_calls) == 1
    assert "Update completed successfully." in captured.out
    assert "Installed version: 0.2.0" in captured.out


def test_cli_update_failure_returns_nonzero(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    service = FakeUpdateService(
        make_result(
            UpdateStatus.UNABLE_TO_CHECK,
            message="offline",
            current="0.1.0",
        )
    )
    runtime.builtin_context.update_service = service

    exit_code = run_native_invocation(["up"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Status          : Unable to check for updates" in captured.out
    assert "Error: Unable to check for updates: offline" in captured.err
    assert "Up to date" not in captured.out


def test_cli_ambiguous_update_prefix_never_executes_either_handler():
    registry = CommandRegistry()
    calls = []
    metadata = CommandMetadata(description="test", risk_level=RiskLevel.SAFE)
    registry.register("update", lambda *args: calls.append("update"), metadata)
    registry.register("upgrade", lambda *args: calls.append("upgrade"), metadata)

    resolution = resolve_cli_entry("up", registry)
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=stdout,
        stderr=stderr,
    )
    outcome = engine.execute_line("up")

    assert resolution.kind is CLIResolutionKind.AMBIGUOUS
    assert tuple(candidate.name for candidate in resolution.candidates) == (
        "update",
        "upgrade",
    )
    assert outcome.exit_code == 2
    assert calls == []
    assert "Ambiguous command:" in stderr.getvalue()
    assert "  update" in stderr.getvalue()
    assert "  upgrade" in stderr.getvalue()
    assert AMBIGUOUS_COMMAND_HINT in stderr.getvalue()


def test_interactive_shell_wires_update_confirmation_callbacks(
    tmp_path,
    monkeypatch,
    capsys,
):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    monkeypatch.delenv("_NEBULA_INTERNAL_SESSION_ACTIVE", raising=False)
    service = FakeUpdateService(
        make_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            auto=True,
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=SemanticVersion(0, 2, 0),
        ),
    )
    runtime.builtin_context.update_service = service
    answers = iter(["up", "n", "exit"])
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", fake_input)

    exit_code = run_interactive_shell(runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Nebula Update" in captured.out
    assert "Update cancelled." in captured.out
    assert "Do you want to update Nebula? [y/N] " in prompts
    assert service.apply_calls == []
