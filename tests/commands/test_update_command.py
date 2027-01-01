from io import StringIO

import pytest
from stub_adapter import StubAdapter

from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin import update as update_command
from nebula.commands.builtin.context import SessionControl
from nebula.core.completion import CompletionEngine
from nebula.core.parser import parse_command_line
from nebula.core.registry import CommandRegistry
from nebula.core.resolver import CommandResolver, ResolutionStatus
from nebula.execution.executor import ExecutionEngine, ExecutionSettings
from nebula.security.risk import RiskLevel
from nebula.update.errors import UpdateApplyError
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


class FakeUpdateService:
    def __init__(self, check_result, *, apply_result=None, apply_error=None):
        self.check_result = check_result
        self.apply_result = apply_result
        self.apply_error = apply_error
        self.check_calls = 0
        self.apply_calls = []

    def check(self):
        self.check_calls += 1
        return self.check_result

    def apply(self, check_result):
        self.apply_calls.append(check_result)
        if self.apply_error is not None:
            raise self.apply_error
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
                name=f"nebula-{version}.tar.gz",
                download_url=(
                    "https://github.com/focalors4869/Nebula/releases/download/"
                    f"v{version}/nebula-{version}.tar.gz"
                ),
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


def make_installation(
    *,
    version="0.1.0",
    kind=InstallationKind.PIP_MANAGED_VENV,
    auto=False,
    reason="",
):
    return InstallationInfo(
        kind=kind,
        version=SemanticVersion(*map(int, version.split("."))),
        auto_update_supported=auto,
        reason=reason,
    )


def make_check_result(
    status,
    *,
    current="0.1.0",
    latest=None,
    release=None,
    installation=None,
    message="",
):
    return UpdateCheckResult(
        status=status,
        current_version=SemanticVersion(*map(int, current.split("."))),
        latest_version=(
            SemanticVersion(*map(int, latest.split("."))) if latest is not None else None
        ),
        release=release,
        installation=installation,
        message=message,
    )


def build_engine(service, *, confirm=None):
    registry = CommandRegistry()
    stdout = StringIO()
    stderr = StringIO()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        update_service=service,
        write_out=stdout.write,
        confirm=confirm,
    )
    update_command.register(context)
    engine = ExecutionEngine(
        registry,
        settings=ExecutionSettings(preview=False),
        stdout=stdout,
        stderr=stderr,
    )
    return engine, stdout, stderr, context


def test_update_command_metadata_is_complete():
    service = FakeUpdateService(make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))
    _, _, _, context = build_engine(service)
    command = context.registry.root_commands()[0]
    metadata = command.metadata

    assert command.name == "update"
    assert metadata.description
    assert metadata.usage == "update"
    assert metadata.arguments == ("none",)
    assert metadata.examples
    assert metadata.expected_output
    assert metadata.risk_level is RiskLevel.MODERATE
    assert metadata.supports_negation is False
    assert set(metadata.supported_os) == {"windows", "linux", "macos"}


def test_update_up_to_date_output_and_exit_code():
    service = FakeUpdateService(make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))
    engine, stdout, stderr, _ = build_engine(service)

    outcome = engine.execute_line("update")

    assert outcome.exit_code == 0
    assert "Nebula Update" in stdout.getvalue()
    assert "Current version : 0.1.0" in stdout.getvalue()
    assert "Latest version  : 0.1.0" in stdout.getvalue()
    assert "Status          : Up to date" in stdout.getvalue()
    assert "Nebula is already up to date." in stdout.getvalue()
    assert stderr.getvalue() == ""
    assert service.apply_calls == []


def test_update_prefix_executes_update_command():
    service = FakeUpdateService(make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))
    engine, stdout, _, _ = build_engine(service)

    outcome = engine.execute_line("up")

    assert outcome.exit_code == 0
    assert service.check_calls == 1
    assert "Nebula Update" in stdout.getvalue()


@pytest.mark.parametrize("token", ["u", "up", "upd", "upda", "update", "UPDA"])
def test_update_prefix_resolution_in_full_registry(token):
    registry = CommandRegistry()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        update_service=FakeUpdateService(
            make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0")
        ),
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    resolver = CommandResolver(registry)

    result = resolver.resolve(parse_command_line(token))

    assert result.status is ResolutionStatus.RESOLVED
    assert result.path == ("update",)


def test_update_completion_exposes_update_for_abbreviated_prefix():
    registry = CommandRegistry()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        update_service=FakeUpdateService(
            make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0")
        ),
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    completions = CompletionEngine(registry).get_completions("up", 2)

    assert tuple(candidate.text for candidate in completions) == ("update",)


def test_update_available_manual_only_guidance():
    release = make_release()
    installation = make_installation(
        kind=InstallationKind.PIP_MANAGED_VENV,
        reason=(
            "Automatic update is not enabled for this platform until "
            "integration testing is verified."
        ),
    )
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=installation,
            message="A new version is available.",
        )
    )
    confirm_calls = []
    engine, stdout, stderr, _ = build_engine(
        service, confirm=lambda prompt: confirm_calls.append(prompt) or True
    )

    outcome = engine.execute_line("update")

    output = stdout.getvalue()
    assert outcome.exit_code == 0
    assert "Status          : Update available" in output
    assert "Installation    : pip-managed virtual environment" in output
    assert "Update mode     : Manual only" in output
    assert "A new version is available." in output
    assert "Automatic update is not enabled for this installation in this release." in output
    assert release.html_url in output
    assert release.assets[0].download_url in output
    assert "SHA-256: " + "a" * 64 in output
    assert "Update manually:" in output
    assert "Automatic Update Supported" not in output
    assert confirm_calls == []
    assert service.apply_calls == []
    assert stderr.getvalue() == ""


@pytest.mark.parametrize(
    ("kind", "expected_guidance"),
    [
        (InstallationKind.PIP_MANAGED_VENV, "same virtual environment"),
        (InstallationKind.MACOS_PIP_VENV, "macOS"),
        (InstallationKind.WINDOWS_STANDALONE, "standalone executable"),
        (InstallationKind.LINUX_STANDALONE, "standalone executable"),
        (InstallationKind.MACOS_STANDALONE, "standalone executable"),
        (InstallationKind.EDITABLE_SOURCE, "source checkout"),
        (InstallationKind.LOCAL_SOURCE, "local source"),
        (InstallationKind.SYSTEM_PYTHON, "system Python"),
        (InstallationKind.EXTERNALLY_MANAGED, "externally managed"),
        (InstallationKind.CONDA, "conda"),
        (InstallationKind.UNKNOWN_INSTALL, "package manager for this installation"),
    ],
)
def test_manual_guidance_is_installation_specific(kind, expected_guidance):
    release = make_release()
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=make_installation(kind=kind),
            message="A new version is available.",
        )
    )
    engine, stdout, _, _ = build_engine(service)

    outcome = engine.execute_line("update")

    output = stdout.getvalue()
    assert outcome.exit_code == 0
    assert "Update mode     : Manual only" in output
    assert "Automatic Update Supported" not in output
    assert release.html_url in output
    assert expected_guidance in output


def test_update_available_automatic_declined_does_not_apply():
    release = make_release()
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=make_installation(auto=True),
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=SemanticVersion(0, 2, 0),
        ),
    )
    confirm_calls = []
    engine, stdout, stderr, _ = build_engine(
        service, confirm=lambda prompt: confirm_calls.append(prompt) or False
    )

    outcome = engine.execute_line("update")

    output = stdout.getvalue()
    assert outcome.exit_code == 0
    assert "Update mode     : Automatic" in output
    assert "Target version  : 0.2.0" in output
    assert "Release         : v0.2.0" in output
    assert "Update cancelled." in output
    assert confirm_calls == ["Do you want to update Nebula? [y/N] "]
    assert service.apply_calls == []
    assert stderr.getvalue() == ""


def test_update_available_automatic_confirmed_applies():
    release = make_release()
    installation = make_installation(auto=True)
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=installation,
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=SemanticVersion(0, 2, 0),
        ),
    )
    confirm_calls = []
    engine, stdout, stderr, _ = build_engine(
        service, confirm=lambda prompt: confirm_calls.append(prompt) or True
    )

    outcome = engine.execute_line("update")

    output = stdout.getvalue()
    assert outcome.exit_code == 0
    assert confirm_calls == ["Do you want to update Nebula? [y/N] "]
    assert len(service.apply_calls) == 1
    assert "Update completed successfully." in output
    assert "Previous version : 0.1.0" in output
    assert "Installed version: 0.2.0" in output
    assert stderr.getvalue() == ""


def test_update_apply_error_returns_failure_exit_code():
    release = make_release()
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=make_installation(auto=True),
            message="A new version is available.",
        ),
        apply_error=UpdateApplyError("pip update failed."),
    )
    engine, stdout, stderr, _ = build_engine(service, confirm=lambda prompt: True)

    outcome = engine.execute_line("update")

    assert outcome.exit_code == 1
    assert "Error: pip update failed." in stderr.getvalue()
    assert "Nebula Update" in stdout.getvalue()


def test_update_apply_failure_result_returns_exit_code():
    release = make_release()
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=make_installation(auto=True),
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=False,
            current_version=SemanticVersion(0, 1, 0),
            message="checksum mismatch",
            exit_code=1,
        ),
    )
    engine, _, stderr, _ = build_engine(service, confirm=lambda prompt: True)

    outcome = engine.execute_line("update")

    assert outcome.exit_code == 1
    assert "Error: checksum mismatch" in stderr.getvalue()


def test_update_available_manual_only_does_not_prompt_or_apply():
    release = make_release()
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=make_installation(auto=False),
            message="A new version is available.",
        )
    )
    engine, _, _, _ = build_engine(service, confirm=lambda prompt: True)

    outcome = engine.execute_line("update")

    assert outcome.exit_code == 0
    assert service.apply_calls == []


def test_update_unable_to_check_is_error_not_up_to_date():
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UNABLE_TO_CHECK,
            message="offline",
            installation=make_installation(),
        )
    )
    engine, stdout, stderr, _ = build_engine(service)

    outcome = engine.execute_line("update")

    output = stdout.getvalue()
    assert outcome.exit_code == 1
    assert "Latest version  : Unavailable" in output
    assert "Status          : Unable to check for updates" in output
    assert "Up to date" not in output
    assert "Error: Unable to check for updates: offline" in stderr.getvalue()


def test_update_no_stable_release_is_error_not_up_to_date():
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.NO_STABLE_RELEASE,
            message="No stable release is currently available.",
            installation=make_installation(),
        )
    )
    engine, stdout, stderr, _ = build_engine(service)

    outcome = engine.execute_line("update")

    output = stdout.getvalue()
    assert outcome.exit_code == 1
    assert "Status          : No stable release found" in output
    assert "Up to date" not in output
    assert "Error: No stable release is currently available." in stderr.getvalue()


def test_update_installed_newer_does_not_downgrade():
    release = make_release("0.2.0")
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.INSTALLED_NEWER,
            current="0.3.0",
            latest="0.2.0",
            release=release,
            installation=make_installation(version="0.3.0"),
            message=(
                "Installed version 0.3.0 is newer than latest stable release 0.2.0. "
                "No downgrade will be performed."
            ),
        )
    )
    engine, stdout, stderr, _ = build_engine(service)

    outcome = engine.execute_line("update")

    assert outcome.exit_code == 0
    assert "Status          : Installed version is newer" in stdout.getvalue()
    assert "No downgrade will be performed." in stdout.getvalue()
    assert service.apply_calls == []
    assert stderr.getvalue() == ""


def test_update_rejects_extra_arguments():
    service = FakeUpdateService(make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))
    engine, _, stderr, _ = build_engine(service)

    outcome = engine.execute_line("update extra")

    assert outcome.exit_code == 2
    assert "Usage: update" in stderr.getvalue()
    assert service.check_calls == 0


def test_no_update_is_unsupported_negation():
    service = FakeUpdateService(make_check_result(UpdateStatus.UP_TO_DATE, latest="0.1.0"))
    engine, _, stderr, _ = build_engine(service)

    outcome = engine.execute_line("no update")

    assert outcome.exit_code != 0
    assert "Negation is not supported" in stderr.getvalue()
    assert service.check_calls == 0


@pytest.mark.parametrize(
    ("answer", "expected_applied"),
    [
        ("y", True),
        ("Y", True),
        ("yes", True),
        (" YES ", True),
        ("", False),
        ("n", False),
        ("no", False),
        ("anything", False),
        (EOFError(), False),
        (KeyboardInterrupt(), False),
    ],
)
def test_default_confirmation_fallback_uses_interface_output(
    monkeypatch,
    answer,
    expected_applied,
):
    release = make_release()
    service = FakeUpdateService(
        make_check_result(
            UpdateStatus.UPDATE_AVAILABLE,
            latest="0.2.0",
            release=release,
            installation=make_installation(auto=True),
            message="A new version is available.",
        ),
        apply_result=UpdateResult(
            success=True,
            current_version=SemanticVersion(0, 1, 0),
            installed_version=SemanticVersion(0, 2, 0),
        ),
    )
    engine, stdout, stderr, _ = build_engine(service, confirm=None)

    def fake_input():
        if isinstance(answer, BaseException):
            raise answer
        return answer

    monkeypatch.setattr("builtins.input", fake_input)

    outcome = engine.execute_line("update")

    assert outcome.exit_code == 0
    assert "Do you want to update Nebula? [y/N] " in stdout.getvalue()
    if expected_applied:
        assert len(service.apply_calls) == 1
        assert "Update completed successfully." in stdout.getvalue()
    else:
        assert service.apply_calls == []
        assert "Update cancelled." in stdout.getvalue()
    assert stderr.getvalue() == ""
