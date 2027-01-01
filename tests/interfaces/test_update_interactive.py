from io import StringIO

from prompt_toolkit.history import InMemoryHistory

from nebula.commands.builtin import update as update_command
from nebula.commands.builtin.context import BuiltinContext, SessionControl
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionSettings
from nebula.interfaces.interactive import InteractiveShell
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


class FakeReader:
    def __init__(self, items):
        self.items = list(items)
        self.index = 0

    def __call__(self, prompt):
        if self.index >= len(self.items):
            raise EOFError
        item = self.items[self.index]
        self.index += 1
        if isinstance(item, BaseException):
            raise item
        return item


class FakeUpdateService:
    def __init__(self, result, *, apply_result=None):
        self.result = result
        self.apply_result = apply_result
        self.apply_calls = []

    def check(self):
        return self.result

    def apply(self, result):
        self.apply_calls.append(result)
        return self.apply_result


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


def make_result(status, *, latest=None, auto=False, message=""):
    release = make_release(latest) if latest is not None else None
    return UpdateCheckResult(
        status=status,
        current_version=SemanticVersion(0, 1, 0),
        latest_version=(
            SemanticVersion(*map(int, latest.split("."))) if latest is not None else None
        ),
        release=release,
        installation=InstallationInfo(
            kind=InstallationKind.PIP_MANAGED_VENV,
            version=SemanticVersion(0, 1, 0),
            auto_update_supported=auto,
        ),
        message=message,
    )


def run_shell(service, lines, *, confirm=None):
    registry = CommandRegistry()
    stdout = StringIO()
    stderr = StringIO()
    context = BuiltinContext(
        registry=registry,
        adapter=object(),
        update_service=service,
        write_out=stdout.write,
        confirm=confirm,
    )
    update_command.register(context)
    shell = InteractiveShell(
        registry=registry,
        settings=ExecutionSettings(preview=False),
        session_control=SessionControl(),
        read_line=FakeReader(lines),
        stdout=stdout,
        stderr=stderr,
        colors=False,
        history=InMemoryHistory(),
    )
    exit_code = shell.run()
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_interactive_help_and_prefix_update_execution():
    service = FakeUpdateService(make_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))

    exit_code, stdout, stderr = run_shell(
        service,
        ["help upd", "up?", "up", "exit"],
    )

    assert exit_code == 0
    assert "Command: update" in stdout
    assert "Nebula Update" in stdout
    assert "Nebula is already up to date." in stdout
    assert stderr == ""


def test_interactive_update_confirmation_callback_decline():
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
    confirm_calls = []

    exit_code, stdout, stderr = run_shell(
        service,
        ["up", "exit"],
        confirm=lambda prompt: confirm_calls.append(prompt) or False,
    )

    assert exit_code == 0
    assert confirm_calls == ["Do you want to update Nebula? [y/N] "]
    assert "Update cancelled." in stdout
    assert service.apply_calls == []
    assert stderr == ""


def test_interactive_update_confirmation_callback_accept():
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
    confirm_calls = []

    exit_code, stdout, stderr = run_shell(
        service,
        ["update", "exit"],
        confirm=lambda prompt: confirm_calls.append(prompt) or True,
    )

    assert exit_code == 0
    assert confirm_calls == ["Do you want to update Nebula? [y/N] "]
    assert len(service.apply_calls) == 1
    assert "Update completed successfully." in stdout
    assert "Installed version: 0.2.0" in stdout
    assert stderr == ""
