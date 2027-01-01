import os
from pathlib import Path

from stub_adapter import build_builtin_engine

from nebula.security.validator import DANGEROUS_WARNING


def test_top_level_cd_changes_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subdir = tmp_path / "subdir"
    subdir.mkdir()
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("cd subdir")

    assert result.exit_code == 0
    assert Path.cwd() == subdir.resolve()
    assert "Changed directory to:" in stdout.getvalue()


def test_export_sets_environment_variable_without_echoing_value(monkeypatch):
    monkeypatch.setenv("NEBULA_TEST_VAR", "initial")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("export NEBULA_TEST_VAR=changed-value")

    assert result.exit_code == 0
    assert os.environ["NEBULA_TEST_VAR"] == "changed-value"
    assert "Environment variable set: NEBULA_TEST_VAR\n" in stdout.getvalue()
    assert "Environment variable set: NEBULA_TEST_VAR=changed-value" not in stdout.getvalue()
    assert stderr.getvalue() == ""


def test_export_masks_sensitive_assignment_in_resolved_line(monkeypatch):
    monkeypatch.setenv("NEBULA_SECRET_PASSWORD", "initial")
    engine, stdout, _, _, _ = build_builtin_engine(resolved_command_prefix="NEBULA> ")

    result = engine.execute_line("exp NEBULA_SECRET_PASSWORD=topsecret")

    assert result.exit_code == 0
    assert os.environ["NEBULA_SECRET_PASSWORD"] == "topsecret"
    output = stdout.getvalue()
    assert "NEBULA> export NEBULA_SECRET_PASSWORD=***" in output
    assert "topsecret" not in output


def test_set_sets_environment_variable(monkeypatch):
    monkeypatch.setenv("NEBULA_SET_VAR", "initial")
    engine, stdout, _, _, _ = build_builtin_engine()

    result = engine.execute_line("set NEBULA_SET_VAR=value1")

    assert result.exit_code == 0
    assert os.environ["NEBULA_SET_VAR"] == "value1"
    assert "Environment variable set: NEBULA_SET_VAR" in stdout.getvalue()


def test_environment_commands_validate_arguments():
    engine, _, stderr, _, _ = build_builtin_engine()

    invalid_name = engine.execute_line("export 1BAD=value")
    missing_value = engine.execute_line("export ONLYNAME")
    missing_arg = engine.execute_line("set")

    assert invalid_name.exit_code != 0
    assert "Invalid environment variable name" in stderr.getvalue()
    assert missing_value.exit_code != 0
    assert "expected NAME=VALUE" in stderr.getvalue()
    assert missing_arg.exit_code != 0
    assert "Missing required argument(s): NAME=VALUE" in stderr.getvalue()


def test_mkdir_prefix_creates_directory_and_negative_removal_requires_confirmation(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)
    decision = {"allow": False}
    warnings = []
    engine, stdout, stderr, _, _ = build_builtin_engine(
        confirm=lambda warning: warnings.append(warning) or decision["allow"]
    )

    created = engine.execute_line("mkd cli")

    assert created.exit_code == 0
    assert (tmp_path / "cli").is_dir()
    assert "Directory created: cli" in stdout.getvalue()

    duplicate = engine.execute_line("mkdir cli")
    assert duplicate.exit_code != 0
    assert "already exists" in stderr.getvalue()

    declined = engine.execute_line("no mkdir cli")
    assert declined.declined is True
    assert (tmp_path / "cli").is_dir()
    assert warnings == [DANGEROUS_WARNING]

    decision["allow"] = True
    removed = engine.execute_line("no mkdir cli")
    assert removed.exit_code == 0
    assert not (tmp_path / "cli").exists()
    assert "Directory removed: cli" in stdout.getvalue()


def test_no_mkdir_safety_checks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "file.txt").write_text("important", encoding="utf-8")
    workdir = tmp_path / "work"
    workdir.mkdir()
    engine, _, stderr, _, _ = build_builtin_engine(confirm=lambda warning: True)

    non_empty = engine.execute_line("no mkdir data")
    assert non_empty.exit_code != 0
    assert "Directory is not empty; refusing to remove" in stderr.getvalue()
    assert (folder / "file.txt").exists()

    monkeypatch.chdir(workdir)
    cwd_refusal = engine.execute_line("no mkdir .")
    assert cwd_refusal.exit_code != 0
    assert "Refusing to remove current working directory" in stderr.getvalue()
    assert workdir.exists()
