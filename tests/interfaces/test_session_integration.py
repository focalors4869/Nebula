import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ANSI_PATTERN = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text):
    return ANSI_PATTERN.sub("", text)


def build_env(tmp_path, extra=None):
    env = os.environ.copy()
    home = tmp_path / "home"
    appdata = tmp_path / "appdata"
    xdg = tmp_path / "xdg"
    home.mkdir(exist_ok=True)
    appdata.mkdir(exist_ok=True)
    xdg.mkdir(exist_ok=True)
    env["APPDATA"] = str(appdata)
    env["XDG_CONFIG_HOME"] = str(xdg)
    env["USERPROFILE"] = str(home)
    env["HOME"] = str(home)
    env.pop("_NEBULA_INTERNAL_SESSION_ACTIVE", None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    python_path = [str(REPO_ROOT / "src")]
    for raw in env.get("PYTHONPATH", "").split(os.pathsep):
        if raw:
            path = Path(raw)
            if not path.is_absolute():
                path = (REPO_ROOT / path).resolve()
            python_path.append(str(path))
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(python_path))
    if extra:
        env.update({key: str(value) for key, value in extra.items()})
    return env


def run_cli(argv, tmp_path, *, input_text=None, env_extra=None, cwd=None, timeout=30):
    return subprocess.run(
        [sys.executable, "-m", "nebula", *argv],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd or tmp_path),
        env=build_env(tmp_path, env_extra),
        timeout=timeout,
    )


def test_cli_enable_and_no_nebula_enable_exits_zero(tmp_path):
    result = run_cli(["enable"], tmp_path, input_text="no nebula enable\n")
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 0
    assert "NEBULA> no nebula enable" not in output
    assert "NEBULA>" in result.stdout


def test_no_nebula_enable_prefix_exits_zero(tmp_path):
    result = run_cli(["enable"], tmp_path, input_text="no nebula en\n")

    assert result.returncode == 0


def test_exit_command_exits_zero(tmp_path):
    result = run_cli(["enable"], tmp_path, input_text="exit\n")

    assert result.returncode == 0


def test_eof_exits_zero(tmp_path):
    result = run_cli(["enable"], tmp_path, input_text="")

    assert result.returncode == 0


def test_cli_prefix_en_and_exact_enable_enter_session(tmp_path):
    prefix = run_cli(["en"], tmp_path, input_text="exit\n")
    exact = run_cli(["enable"], tmp_path, input_text="exit\n")

    assert prefix.returncode == 0
    assert "NEBULA>" in prefix.stdout
    assert exact.returncode == 0
    assert "NEBULA>" in exact.stdout


def test_cli_ambiguous_e_is_rejected_without_shell_or_native(tmp_path):
    result = run_cli(["e"], tmp_path, timeout=10)
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 2
    assert "Ambiguous command:" in output
    assert "  export" in output
    assert "  enable" in output
    assert "NEBULA>" not in result.stdout


def test_cli_enable_with_extra_arguments_is_usage_error(tmp_path):
    result = run_cli(["enable", "extra"], tmp_path, timeout=10)
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 2
    assert "Usage: nebula enable" in output
    assert "NEBULA>" not in result.stdout


def test_cli_rejects_enable_when_session_marker_active(tmp_path):
    result = run_cli(
        ["enable"],
        tmp_path,
        input_text="exit\n",
        env_extra={"_NEBULA_INTERNAL_SESSION_ACTIVE": "1"},
        timeout=10,
    )
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 1
    assert "already active" in output
    assert "NEBULA>" not in result.stdout


def test_recursive_enable_is_rejected_inside_session(tmp_path):
    result = run_cli(
        ["enable"],
        tmp_path,
        input_text="nebula enable\nnebula en\nno nebula enable\n",
    )
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 0
    assert output.count("already active") == 2


def test_mutated_marker_does_not_bypass_session_state(tmp_path):
    result = run_cli(
        ["enable"],
        tmp_path,
        input_text=("export _NEBULA_INTERNAL_SESSION_ACTIVE=0\nnebula enable\nno nebula enable\n"),
    )
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 0
    assert "already active" in output
    assert "_NEBULA_INTERNAL_SESSION_ACTIVE" not in os.environ


def test_cd_does_not_change_parent_working_directory(tmp_path):
    work = tmp_path / "work"
    subdir = work / "subdir"
    subdir.mkdir(parents=True)
    parent_cwd = Path.cwd()
    cd_target = shlex.quote(str(subdir))

    result = run_cli(
        ["enable"],
        tmp_path,
        input_text=f"cd {cd_target}\nmkdir created_here\nno nebula enable\n",
        cwd=work,
    )
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 0
    assert "Directory created: created_here" in output
    assert (subdir / "created_here").is_dir()
    assert Path.cwd() == parent_cwd


def test_environment_marker_is_inherited_by_child_process(tmp_path):
    helper = tmp_path / "print_marker.py"
    helper.write_text(
        "import os\n"
        "print('MARKER=' + os.environ.get("
        "'_NEBULA_INTERNAL_SESSION_ACTIVE', '<missing>'))\n",
        encoding="utf-8",
    )
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(helper))}"

    result = run_cli(
        ["enable"],
        tmp_path,
        input_text=f"{command}\ny\nno nebula enable\n",
    )
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 0
    assert "MARKER=1" in output


def test_nested_cli_enable_child_is_rejected_by_marker(tmp_path):
    command = f"{shlex.quote(sys.executable)} -m nebula enable"

    result = run_cli(
        ["enable"],
        tmp_path,
        input_text=f"{command}\ny\nno nebula enable\n",
    )
    output = strip_ansi(result.stdout + result.stderr)

    assert result.returncode == 0
    assert "already active" in output
