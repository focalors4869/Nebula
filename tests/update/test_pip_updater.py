import base64
import hashlib
import json
import os
import shutil
import subprocess
import venv
import zipfile
from collections import namedtuple
from pathlib import Path

import pytest

from nebula.execution.process import ProcessCancelledError, ProcessExecutionError, ProcessResult
from nebula.update import pip_updater
from nebula.update.errors import (
    PermissionCheckError,
    UpdateApplyError,
    UpdateRollbackError,
    UpdateValidationError,
)
from nebula.update.pip_updater import (
    BACKUP_MANIFEST_FILENAME,
    InstalledPackageInfo,
    PipBackup,
    PipVenvUpdater,
    build_pip_install_args,
    build_sanitized_pip_environment,
    discover_installed_package,
    validate_wheel_artifact,
)
from nebula.update.state import JournalStage, UpdateJournal
from nebula.update.versioning import SemanticVersion

DEFAULT_REQUIRES = ("PyYAML>=6.0", "prompt-toolkit>=3.0")
DEFAULT_ENTRY_POINTS_TEXT = "[console_scripts]\nnebula = nebula.main:main\n"
DEFAULT_ENTRY_POINTS = {"console_scripts": {"nebula": "nebula.main:main"}}

FakeEnvironment = namedtuple(
    "FakeEnvironment",
    ["prefix", "site_packages", "scripts_path", "python_executable", "info"],
)


def _record_line(name, content):
    digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(content)}"


def build_wheel(
    directory,
    version="0.2.0",
    *,
    filename=None,
    metadata_name="nebula",
    metadata_version=None,
    metadata_requires_python=">=3.11",
    metadata_requires=DEFAULT_REQUIRES,
    entry_points_text=DEFAULT_ENTRY_POINTS_TEXT,
    package_version=None,
    omit_metadata=False,
    extra_files=None,
):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    wheel_name = filename or f"nebula-{version}-py3-none-any.whl"
    wheel_path = directory / wheel_name
    dist_info = f"nebula-{version}.dist-info"
    package_version = package_version or version
    metadata_lines = [
        "Metadata-Version: 2.1",
        f"Name: {metadata_name}",
        f"Version: {metadata_version or version}",
    ]
    if metadata_requires_python is not None:
        metadata_lines.append(f"Requires-Python: {metadata_requires_python}")
    metadata_lines.extend(f"Requires-Dist: {item}" for item in metadata_requires)
    metadata = ("\n".join(metadata_lines) + "\n").encode("utf-8")
    files = {
        "nebula/__init__.py": f'__version__ = "{package_version}"\n'.encode(),
        "nebula/main.py": (
            b"from nebula import __version__\n\n"
            b"def main():\n"
            b'    print(f"Nebula {__version__}")\n'
            b"    return 0\n"
        ),
        "nebula/__main__.py": (
            b"import sys\n"
            b"from nebula.main import main\n"
            b'if __name__ == "__main__":\n'
            b"    sys.exit(main())\n"
        ),
        f"{dist_info}/WHEEL": (
            b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        ),
    }
    if not omit_metadata:
        files[f"{dist_info}/METADATA"] = metadata
    if entry_points_text is not None:
        files[f"{dist_info}/entry_points.txt"] = entry_points_text.encode("utf-8")
    if extra_files:
        files.update(
            {
                name: content.encode("utf-8") if isinstance(content, str) else content
                for name, content in extra_files.items()
            }
        )
    record_lines = [_record_line(name, content) for name, content in files.items()]
    record_lines.append(f"{dist_info}/RECORD,,")
    files[f"{dist_info}/RECORD"] = ("\n".join(record_lines) + "\n").encode("utf-8")
    with zipfile.ZipFile(wheel_path, "w") as archive:
        for name, content in files.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o644 << 16
            archive.writestr(info, content)
    return wheel_path


def build_raw_wheel(path, entries):
    path = Path(path)
    with zipfile.ZipFile(path, "w") as archive:
        for name, content, mode in entries:
            info = zipfile.ZipInfo(name)
            if mode is not None:
                info.external_attr = mode << 16
            archive.writestr(info, content)
    return path


def create_fake_environment(
    tmp_path,
    *,
    version="0.1.0",
    requires=DEFAULT_REQUIRES,
    entry_points=None,
    installer="pip",
    editable=False,
    local_source=False,
):
    root = tmp_path / "venv"
    site_packages = root / "lib" / "site-packages"
    scripts_path = root / "bin"
    python_executable = root / "bin" / "python"
    package_dir = site_packages / "nebula"
    dist_info = site_packages / f"nebula-{version}.dist-info"
    package_dir.mkdir(parents=True)
    dist_info.mkdir()
    scripts_path.mkdir(parents=True)
    python_executable.write_text("fake-python", encoding="utf-8")
    (package_dir / "__init__.py").write_text(
        f'__version__ = "{version}"\n',
        encoding="utf-8",
    )
    (package_dir / "main.py").write_text("# old main\n", encoding="utf-8")
    (dist_info / "METADATA").write_text(
        f"Name: nebula\nVersion: {version}\n",
        encoding="utf-8",
    )
    (dist_info / "RECORD").write_text("record\n", encoding="utf-8")
    if entry_points is not None:
        (dist_info / "entry_points.txt").write_text(
            entry_points,
            encoding="utf-8",
        )
    script = scripts_path / "nebula"
    script.write_text("old-script", encoding="utf-8")
    files = (
        package_dir / "__init__.py",
        package_dir / "main.py",
        dist_info / "METADATA",
        dist_info / "RECORD",
        *((dist_info / "entry_points.txt",) if entry_points is not None else ()),
    )
    info = InstalledPackageInfo(
        version=version,
        files=tuple(files),
        scripts=(script,),
        requires=tuple(requires),
        entry_points=(entry_points if isinstance(entry_points, dict) else DEFAULT_ENTRY_POINTS),
        installer=installer,
        editable=editable,
        local_source=local_source,
    )
    return FakeEnvironment(
        prefix=root,
        site_packages=site_packages,
        scripts_path=scripts_path,
        python_executable=python_executable,
        info=info,
    )


class RecordingPipRunner:
    def __init__(self, *, action=None, result=None, error=None):
        self.action = action
        self.result = result if result is not None else ProcessResult(returncode=0)
        self.error = error
        self.calls = []

    def __call__(self, args, *, timeout, env):
        call = {"args": list(args), "timeout": timeout, "env": dict(env)}
        self.calls.append(call)
        if self.error is not None:
            raise self.error
        if self.action is not None:
            self.action(call)
        return self.result


def version_verifier_for(site_packages):
    package_init = Path(site_packages) / "nebula" / "__init__.py"

    def verify(expected):
        if not package_init.is_file():
            return False
        return f'__version__ = "{expected}"' in package_init.read_text(encoding="utf-8")

    return verify


def make_updater(environment, *, runner, verifier=None, **overrides):
    return PipVenvUpdater(
        python_executable=environment.python_executable,
        prefix=environment.prefix,
        site_packages=environment.site_packages,
        scripts_path=environment.scripts_path,
        package_info=environment.info,
        pip_runner=runner,
        version_verifier=verifier or version_verifier_for(environment.site_packages),
        **overrides,
    )


def simulate_pip_install(env, version, *, content_version=None, fail=False):
    def action(call):
        package_dir = env.site_packages / "nebula"
        if package_dir.exists():
            shutil.rmtree(package_dir)
        package_dir.mkdir(parents=True)
        package_content = content_version or version
        (package_dir / "__init__.py").write_text(
            f'__version__ = "{package_content}"\n',
            encoding="utf-8",
        )
        (package_dir / "main.py").write_text("# new main\n", encoding="utf-8")
        for entry in env.site_packages.glob("nebula-*.dist-info"):
            shutil.rmtree(entry)
        dist_info = env.site_packages / f"nebula-{version}.dist-info"
        dist_info.mkdir()
        (dist_info / "METADATA").write_text(
            f"Name: nebula\nVersion: {version}\n",
            encoding="utf-8",
        )
        script = env.scripts_path / "nebula"
        script.write_text("new-script", encoding="utf-8")

    return action


def test_build_sanitized_pip_environment_removes_dangerous_variables():
    env = build_sanitized_pip_environment(
        {
            "PIP_TARGET": "/tmp/other",
            "pip_index_url": "https://example.invalid",
            "PYTHONPATH": "/tmp/src",
            "PYTHONHOME": "/tmp/home",
            "PYTHONSTARTUP": "startup.py",
            "PYTHONUSERBASE": "/tmp/user",
            "KEEP_ME": "yes",
            "PATH": "/usr/bin",
        }
    )

    assert "PIP_TARGET" not in env
    assert "pip_index_url" not in env
    assert "PYTHONPATH" not in env
    assert "PYTHONHOME" not in env
    assert "PYTHONSTARTUP" not in env
    assert "PYTHONUSERBASE" not in env
    assert env["KEEP_ME"] == "yes"
    assert env["PATH"] == "/usr/bin"
    assert env["PYTHONNOUSERSITE"] == "1"


def test_build_pip_install_args_uses_isolated_local_wheel():
    args = build_pip_install_args(Path("/venv/bin/python"), Path("/tmp/nebula.whl"))

    assert args == [
        str(Path("/venv/bin/python")),
        "-m",
        "pip",
        "--isolated",
        "install",
        "--no-input",
        "--no-index",
        "--disable-pip-version-check",
        "--no-cache-dir",
        "--no-deps",
        "--upgrade",
        str(Path("/tmp/nebula.whl")),
    ]
    for forbidden in ("--user", "--target", "--prefix", "--root"):
        assert forbidden not in args


def test_validate_wheel_artifact_accepts_valid_wheel(tmp_path):
    wheel = build_wheel(tmp_path)

    assert (
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )
        is None
    )


def test_validate_wheel_artifact_normalizes_requirement_spacing(tmp_path):
    wheel = build_wheel(
        tmp_path,
        metadata_requires=("PyYAML >= 6.0", "prompt-toolkit>=3.0"),
    )

    assert (
        validate_wheel_artifact(
            wheel,
            target_version=SemanticVersion(0, 2, 0),
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )
        is None
    )


@pytest.mark.parametrize(
    ("python_version", "expected_ok"),
    [
        ((3, 11, 0), True),
        ((3, 14, 6), True),
        ((3, 10, 9), False),
        ((4, 0, 0), True),
    ],
)
def test_validate_wheel_requires_python(tmp_path, python_version, expected_ok):
    wheel = build_wheel(tmp_path)

    if expected_ok:
        assert (
            validate_wheel_artifact(
                wheel,
                target_version="0.2.0",
                installed_requires=DEFAULT_REQUIRES,
                installed_entry_points=DEFAULT_ENTRY_POINTS,
                python_version=python_version,
            )
            is None
        )
    else:
        with pytest.raises(UpdateValidationError, match="not compatible"):
            validate_wheel_artifact(
                wheel,
                target_version="0.2.0",
                installed_requires=DEFAULT_REQUIRES,
                installed_entry_points=DEFAULT_ENTRY_POINTS,
                python_version=python_version,
            )


def test_validate_wheel_requires_python_compatible_operator(tmp_path):
    wheel = build_wheel(tmp_path, metadata_requires_python="~=3.11,<4.0")

    assert (
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
            python_version=(3, 14, 0),
        )
        is None
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"metadata_version": "0.3.0"},
        {"metadata_name": "not-nebula"},
        {"omit_metadata": True},
        {"metadata_requires_python": None},
        {"metadata_requires_python": ">=99.0"},
        {"metadata_requires_python": "not-a-specifier"},
        {"metadata_requires": ("PyYAML>=6.0",)},
        {"metadata_requires": ("PyYAML>=6.0", "prompt-toolkit>=3.0", "extra>=1")},
        {"entry_points_text": None},
        {"entry_points_text": "[console_scripts]\nother = other.main:main\n"},
        {"entry_points_text": "[console_scripts]\nnebula = other.main:main\n"},
        {"filename": "nebula-0.2.0-py3-none-any.whl.bad"},
    ],
)
def test_validate_wheel_artifact_rejects_invalid_metadata(tmp_path, kwargs):
    wheel = build_wheel(tmp_path, **kwargs)

    with pytest.raises(UpdateValidationError):
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )


def test_validate_wheel_artifact_rejects_invalid_archive_and_limits(tmp_path):
    wheel = build_wheel(tmp_path)
    with pytest.raises(UpdateValidationError):
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
            max_entries=1,
        )
    with pytest.raises(UpdateValidationError):
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
            max_uncompressed_bytes=1,
        )

    not_zip = tmp_path / "nebula-0.2.0-py3-none-any.whl"
    not_zip.write_bytes(b"not a zip")
    with pytest.raises(UpdateValidationError):
        validate_wheel_artifact(
            not_zip,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )


@pytest.mark.parametrize(
    "unsafe_name",
    ["../evil.py", "/absolute.py", "C:/evil.py", "outside.py"],
)
def test_validate_wheel_artifact_rejects_unsafe_or_unexpected_paths(tmp_path, unsafe_name):
    dist_info = "nebula-0.2.0.dist-info"
    entries = [
        (
            f"{dist_info}/METADATA",
            b"Name: nebula\nVersion: 0.2.0\nRequires-Python: >=3.11\n"
            b"Requires-Dist: PyYAML>=6.0\nRequires-Dist: prompt-toolkit>=3.0\n",
            0o644,
        ),
        (
            f"{dist_info}/entry_points.txt",
            DEFAULT_ENTRY_POINTS_TEXT.encode(),
            0o644,
        ),
        (unsafe_name, b"evil", 0o644),
    ]
    wheel = build_raw_wheel(
        tmp_path / "nebula-0.2.0-py3-none-any.whl",
        entries,
    )

    with pytest.raises(UpdateValidationError):
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )


def test_validate_wheel_artifact_rejects_symlink_and_duplicate_entries(tmp_path):
    dist_info = "nebula-0.2.0.dist-info"
    entries = [
        (
            f"{dist_info}/METADATA",
            b"Name: nebula\nVersion: 0.2.0\nRequires-Python: >=3.11\n"
            b"Requires-Dist: PyYAML>=6.0\nRequires-Dist: prompt-toolkit>=3.0\n",
            0o644,
        ),
        (
            f"{dist_info}/entry_points.txt",
            DEFAULT_ENTRY_POINTS_TEXT.encode(),
            0o644,
        ),
        ("nebula/link.py", b"target", 0o120777),
    ]
    wheel = build_raw_wheel(
        tmp_path / "nebula-0.2.0-py3-none-any.whl",
        entries,
    )
    with pytest.raises(UpdateValidationError, match="symlink"):
        validate_wheel_artifact(
            wheel,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )
    duplicate = build_wheel(
        tmp_path,
        extra_files={"nebula/__init__.py": "# duplicate\n"},
    )
    # ZipFile.writestr with same name produces a duplicate entry.
    with pytest.warns(UserWarning, match="Duplicate name"):
        with zipfile.ZipFile(duplicate, "a") as archive:
            archive.writestr("nebula/__init__.py", b"# duplicate again\n")
    with pytest.raises(UpdateValidationError, match="duplicate"):
        validate_wheel_artifact(
            duplicate,
            target_version="0.2.0",
            installed_requires=DEFAULT_REQUIRES,
            installed_entry_points=DEFAULT_ENTRY_POINTS,
        )


def test_updater_success_runs_isolated_pip_and_commits_journal(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(action=simulate_pip_install(env, "0.2.0"))
    updater = make_updater(
        env,
        runner=runner,
        env={
            "PIP_TARGET": "/tmp/other",
            "PYTHONPATH": "/tmp/src",
            "KEEP_ME": "yes",
        },
    )
    journal = UpdateJournal.create(
        tmp_path / "journal.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=env.prefix,
    )

    result = updater.apply(
        wheel,
        target_version="0.2.0",
        backup_dir=env.prefix / "backup-1",
        journal=journal,
    )

    assert result.success is True
    assert result.installed_version == SemanticVersion(0, 2, 0)
    assert journal.stage is JournalStage.COMMITTED
    assert len(runner.calls) == 1
    call = runner.calls[0]
    assert call["args"] == build_pip_install_args(env.python_executable, wheel)
    assert call["timeout"] == 300.0
    assert call["env"]["KEEP_ME"] == "yes"
    assert call["env"]["PYTHONNOUSERSITE"] == "1"
    assert "PIP_TARGET" not in call["env"]
    assert "PYTHONPATH" not in call["env"]
    backup = PipBackup.load(env.prefix / "backup-1")
    assert backup.previous_version == "0.1.0"
    assert (env.site_packages / "nebula" / "__init__.py").read_text(
        encoding="utf-8"
    ) == '__version__ = "0.2.0"\n'
    updater.remove_backup(backup)
    assert not backup.backup_dir.exists()


def test_updater_pip_failure_restores_previous_installation(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(
        action=simulate_pip_install(env, "0.2.0"),
        result=ProcessResult(returncode=1, stderr="pip failed"),
    )
    updater = make_updater(env, runner=runner)
    journal = UpdateJournal.create(
        tmp_path / "journal.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=env.prefix,
    )

    with pytest.raises(UpdateApplyError, match="Previous version 0.1.0 was restored"):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
            journal=journal,
        )

    assert journal.stage is JournalStage.PIP_STARTED
    assert (env.site_packages / "nebula" / "__init__.py").read_text(
        encoding="utf-8"
    ) == '__version__ = "0.1.0"\n'
    assert (env.scripts_path / "nebula").read_text(encoding="utf-8") == "old-script"
    assert (env.site_packages / "nebula-0.1.0.dist-info").is_dir()
    assert not (env.site_packages / "nebula-0.2.0.dist-info").exists()
    assert (env.prefix / "backup-1").is_dir()


def test_updater_post_install_verification_failure_restores(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(
        action=simulate_pip_install(env, "0.2.0", content_version="broken"),
    )
    updater = make_updater(
        env,
        runner=runner,
        verifier=version_verifier_for(env.site_packages),
    )

    with pytest.raises(
        UpdateApplyError,
        match="Installed version verification failed",
    ) as exc_info:
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert "Previous version 0.1.0 was restored" in str(exc_info.value)
    assert (env.site_packages / "nebula" / "__init__.py").read_text(
        encoding="utf-8"
    ) == '__version__ = "0.1.0"\n'
    assert (env.scripts_path / "nebula").read_text(encoding="utf-8") == "old-script"


def test_updater_rollback_verification_failure_raises_rollback_error(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(
        action=simulate_pip_install(env, "0.2.0"),
        result=ProcessResult(returncode=1, stderr="pip failed"),
    )
    updater = make_updater(
        env,
        runner=runner,
        verifier=lambda expected: expected == "9.9.9",
    )

    with pytest.raises(UpdateRollbackError):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert (env.prefix / "backup-1").is_dir()
    assert (env.site_packages / "nebula-0.1.0.dist-info").is_dir()


def test_updater_rollback_exception_preserves_backup(tmp_path, monkeypatch):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(
        action=simulate_pip_install(env, "0.2.0"),
        result=ProcessResult(returncode=1, stderr="pip failed"),
    )
    updater = make_updater(env, runner=runner)

    def fail_restore(backup):
        raise UpdateRollbackError("restore failed")

    monkeypatch.setattr(updater, "restore_backup", fail_restore)

    with pytest.raises(UpdateRollbackError, match="restore failed"):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert (env.prefix / "backup-1").is_dir()


@pytest.mark.parametrize(
    ("error", "expected_match"),
    [
        (ProcessExecutionError("exec failed"), "Unable to run pip update"),
        (ProcessCancelledError("cancelled"), "interrupted"),
        (KeyboardInterrupt(), "interrupted"),
    ],
)
def test_updater_handles_pip_process_errors_with_rollback(tmp_path, error, expected_match):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(error=error)
    updater = make_updater(env, runner=runner)

    with pytest.raises(UpdateApplyError, match=expected_match):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert (env.site_packages / "nebula" / "__init__.py").read_text(
        encoding="utf-8"
    ) == '__version__ = "0.1.0"\n'


def test_updater_pip_timeout_rolls_back(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(
        action=simulate_pip_install(env, "0.2.0"),
        result=ProcessResult(returncode=-1, timed_out=True),
    )
    updater = make_updater(env, runner=runner)

    with pytest.raises(UpdateApplyError, match="timed out") as exc_info:
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert "Previous version 0.1.0 was restored" in str(exc_info.value)


def test_updater_rejects_non_newer_target_before_backup_or_pip(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel", version="0.1.0")
    runner = RecordingPipRunner()
    updater = make_updater(env, runner=runner)

    with pytest.raises(UpdateValidationError, match="newer"):
        updater.apply(
            wheel,
            target_version="0.1.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert runner.calls == []
    assert not (env.prefix / "backup-1").exists()


def test_updater_rejects_non_pip_editable_or_local_environment(tmp_path):
    wheel = build_wheel(tmp_path / "wheel")
    for kwargs in (
        {"installer": "uv"},
        {"editable": True},
        {"local_source": True},
    ):
        case_dir = tmp_path / f"case-{len(list(tmp_path.iterdir()))}"
        case_dir.mkdir()
        env = create_fake_environment(case_dir, **kwargs)
        runner = RecordingPipRunner()
        updater = make_updater(env, runner=runner)
        with pytest.raises(UpdateApplyError):
            updater.apply(
                wheel,
                target_version="0.2.0",
                backup_dir=env.prefix / "backup-1",
            )
        assert runner.calls == []


def test_updater_requires_writable_installation_directories(tmp_path, monkeypatch):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner()
    updater = make_updater(env, runner=runner)
    monkeypatch.setattr(pip_updater.os, "access", lambda path, mode: False)

    with pytest.raises(PermissionCheckError):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert runner.calls == []


def test_updater_rejects_interpreter_or_files_outside_prefix(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    external_python = tmp_path / "external-python"
    external_python.write_text("python", encoding="utf-8")
    updater = PipVenvUpdater(
        python_executable=external_python,
        prefix=env.prefix,
        site_packages=env.site_packages,
        scripts_path=env.scripts_path,
        package_info=env.info,
        pip_runner=RecordingPipRunner(),
    )
    with pytest.raises(UpdateApplyError):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    outside_file = tmp_path / "outside.py"
    outside_file.write_text("# outside", encoding="utf-8")
    bad_info = InstalledPackageInfo(
        version="0.1.0",
        files=(*env.info.files, outside_file),
        scripts=env.info.scripts,
        requires=env.info.requires,
        entry_points=env.info.entry_points,
    )
    eval_env = env._replace(info=bad_info)
    updater = make_updater(eval_env, runner=RecordingPipRunner())
    with pytest.raises(UpdateApplyError, match="outside"):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )


def test_backup_validation_rejects_unsafe_or_missing_files(tmp_path):
    env = create_fake_environment(tmp_path)
    updater = make_updater(env, runner=RecordingPipRunner())

    outside = tmp_path / "outside.py"
    outside.write_text("x", encoding="utf-8")
    bad_info = env.info.__class__(
        version="0.1.0",
        files=(outside,),
        scripts=(),
        requires=env.info.requires,
        entry_points=env.info.entry_points,
    )
    with pytest.raises(UpdateValidationError, match="outside"):
        updater.create_backup(env.prefix / "backup-x", package_info=bad_info)
    with pytest.raises(UpdateApplyError, match="installation prefix"):
        updater.create_backup(tmp_path / "backup-x")

    (env.prefix / "backup-existing").mkdir()
    with pytest.raises(UpdateApplyError):
        updater.create_backup(env.prefix / "backup-existing")

    missing_info = env.info.__class__(
        version="0.1.0",
        files=(env.site_packages / "missing.py",),
        scripts=(),
        requires=env.info.requires,
        entry_points=env.info.entry_points,
    )
    with pytest.raises(UpdateValidationError, match="missing"):
        updater.create_backup(env.prefix / "backup-missing", package_info=missing_info)


def test_pip_backup_load_rejects_corrupted_manifests(tmp_path):
    backup_dir = tmp_path / "backup"
    backup_dir.mkdir()

    with pytest.raises(UpdateRollbackError):
        PipBackup.load(backup_dir)

    manifest = backup_dir / BACKUP_MANIFEST_FILENAME
    manifest.write_text("{bad", encoding="utf-8")
    with pytest.raises(UpdateRollbackError):
        PipBackup.load(backup_dir)

    manifest.write_text(
        json.dumps(
            {
                "manifest_version": 1,
                "previous_version": "0.1.0",
                "prefix": str(tmp_path),
                "site_packages": str(tmp_path / "site"),
                "scripts_path": str(tmp_path / "bin"),
                "files": ["../evil"],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(UpdateRollbackError):
        PipBackup.load(backup_dir)


def _venv_paths(python_executable):
    result = subprocess.run(
        [
            str(python_executable),
            "-c",
            "import sysconfig; print(sysconfig.get_path('purelib')); "
            "print(sysconfig.get_path('scripts'))",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
        env=build_sanitized_pip_environment(),
    )
    purelib, scripts = result.stdout.splitlines()[:2]
    return Path(purelib), Path(scripts)


def test_real_pip_venv_update_integration(tmp_path):
    wheel_010 = build_wheel(tmp_path / "wheels", version="0.1.0")
    wheel_020 = build_wheel(tmp_path / "wheels", version="0.2.0")
    venv_dir = tmp_path / "venv"
    try:
        venv.EnvBuilder(with_pip=True, clear=True).create(venv_dir)
    except SystemExit:
        pytest.skip("python3-venv/ensurepip is not available in this environment")
    python_executable = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    assert python_executable.is_file()
    clean_env = build_sanitized_pip_environment()
    site_packages, scripts_path = _venv_paths(python_executable)

    subprocess.run(
        [
            str(python_executable),
            "-m",
            "pip",
            "--isolated",
            "install",
            "--no-input",
            "--no-index",
            "--no-deps",
            "--disable-pip-version-check",
            str(wheel_010),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
        env=clean_env,
    )
    package_dir = site_packages / "nebula"
    dist_info = site_packages / "nebula-0.1.0.dist-info"
    files = tuple(
        sorted(
            path for root in (package_dir, dist_info) for path in root.rglob("*") if path.is_file()
        )
    )
    scripts = tuple(
        scripts_path / name
        for name in ("nebula", "nebula.exe", "nebula-script.py", "nebula-script.pyw")
        if (scripts_path / name).exists()
    )
    info = InstalledPackageInfo(
        version="0.1.0",
        files=files,
        scripts=scripts,
        requires=DEFAULT_REQUIRES,
        entry_points=DEFAULT_ENTRY_POINTS,
        installer="pip",
    )
    updater = PipVenvUpdater(
        python_executable=python_executable,
        prefix=venv_dir,
        site_packages=site_packages,
        scripts_path=scripts_path,
        package_info=info,
        timeout=120.0,
        verify_timeout=30.0,
    )
    journal = UpdateJournal.create(
        tmp_path / "journal.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=venv_dir,
    )

    result = updater.apply(
        wheel_020,
        target_version="0.2.0",
        backup_dir=venv_dir / "backup-integration",
        journal=journal,
    )

    assert result.success is True
    assert result.installed_version == SemanticVersion(0, 2, 0)
    assert journal.stage is JournalStage.COMMITTED
    verify = subprocess.run(
        [str(python_executable), "-m", "nebula", "--version"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
        env=clean_env,
    )
    assert verify.stdout.strip() == "Nebula 0.2.0"
    metadata_check = subprocess.run(
        [
            str(python_executable),
            "-c",
            "import importlib.metadata; print(importlib.metadata.version('nebula'))",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
        env=clean_env,
    )
    assert metadata_check.stdout.strip() == "0.2.0"
    backup = PipBackup.load(venv_dir / "backup-integration")
    assert backup.previous_version == "0.1.0"
    updater.remove_backup(backup)
    assert not backup.backup_dir.exists()


def test_discover_installed_package_reads_metadata(monkeypatch, tmp_path):
    class FakeEntryPoint:
        def __init__(self, group, name, value):
            self.group = group
            self.name = name
            self.value = value

    class FakeDistribution:
        version = "0.1.0"
        requires = ["PyYAML>=6.0"]
        files = ["nebula/__init__.py"]
        entry_points = [FakeEntryPoint("console_scripts", "nebula", "nebula.main:main")]

        def read_text(self, name):
            if name == "INSTALLER":
                return "pip\n"
            if name == "direct_url.json":
                return json.dumps(
                    {
                        "url": "https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz"
                    }
                )
            return None

        def locate_file(self, entry):
            return tmp_path / "site" / entry

    monkeypatch.setattr(
        pip_updater.importlib_metadata,
        "distribution",
        lambda name: FakeDistribution(),
    )
    scripts = tmp_path / "bin"
    scripts.mkdir()
    (scripts / "nebula").write_text("script", encoding="utf-8")

    info = discover_installed_package(
        prefix=tmp_path,
        site_packages=tmp_path / "site",
        scripts_path=scripts,
    )

    assert info.version == "0.1.0"
    assert info.installer == "pip"
    assert info.editable is False
    assert info.local_source is False
    assert info.entry_points == {"console_scripts": {"nebula": "nebula.main:main"}}
    assert info.requires == ("PyYAML>=6.0",)
    assert info.files == (tmp_path / "site" / "nebula" / "__init__.py",)
    assert info.scripts == (scripts / "nebula",)


def test_updater_verifier_exception_triggers_rollback(tmp_path):
    env = create_fake_environment(tmp_path)
    wheel = build_wheel(tmp_path / "wheel")
    runner = RecordingPipRunner(action=simulate_pip_install(env, "0.2.0"))
    base_verify = version_verifier_for(env.site_packages)

    def flaky_verify(expected):
        if expected == "0.2.0":
            raise RuntimeError("verifier crashed")
        return base_verify(expected)

    updater = make_updater(env, runner=runner, verifier=flaky_verify)

    with pytest.raises(UpdateApplyError, match="Previous version 0.1.0 was restored"):
        updater.apply(
            wheel,
            target_version="0.2.0",
            backup_dir=env.prefix / "backup-1",
        )

    assert (env.site_packages / "nebula" / "__init__.py").read_text(
        encoding="utf-8"
    ) == '__version__ = "0.1.0"\n'
