from nebula.core.native_commands import windows_native_catalog
from nebula.core.resolver import AMBIGUOUS_COMMAND_HINT
from nebula.interfaces.cli import run_native_invocation
from nebula.runtime import build_runtime


def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return build_runtime(cwd=tmp_path)


def test_cli_framework_prefix_resolves_and_executes(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    target = tmp_path / "made"

    exit_code = run_native_invocation(["mk", str(target)], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert target.is_dir()
    assert "Directory created:" in captured.out


def test_cli_native_abbreviation_resolves_contextual_option(
    tmp_path,
    monkeypatch,
    capsys,
):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    recorded = []

    def fake_run_process(args, timeout=None):
        from nebula.execution.process import ProcessResult

        recorded.append((list(args), timeout))
        return ProcessResult(returncode=0, stdout="ip-output\n")

    monkeypatch.setattr(
        "nebula.execution.executor.native_catalog_for_platform",
        lambda platform=None: windows_native_catalog(),
    )
    monkeypatch.setattr("nebula.execution.executor.run_process", fake_run_process)

    exit_code = run_native_invocation(["ip", "/a"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert recorded == [(["ipconfig", "/all"], 30.0)]
    assert "ip-output" in captured.out


def test_cli_native_ambiguous_prefix_is_usage_error(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)
    recorded = []

    def fake_run_process(args, timeout=None):
        recorded.append(args)
        raise AssertionError("ambiguous native command must not execute")

    monkeypatch.setattr(
        "nebula.execution.executor.native_catalog_for_platform",
        lambda platform=None: windows_native_catalog(),
    )
    monkeypatch.setattr("nebula.execution.executor.run_process", fake_run_process)

    exit_code = run_native_invocation(["t"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert recorded == []
    assert "Ambiguous command:" in captured.err
    assert "  tasklist" in captured.err
    assert "  tracert" in captured.err
    assert AMBIGUOUS_COMMAND_HINT in captured.err
