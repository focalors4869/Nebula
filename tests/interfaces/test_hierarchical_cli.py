from nebula.core.resolver import AMBIGUOUS_COMMAND_HINT
from nebula.interfaces.cli import run_native_invocation
from nebula.runtime import build_runtime


def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return build_runtime(cwd=tmp_path)


def test_cli_hierarchical_prefix_resolves_and_executes(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)

    exit_code = run_native_invocation(["sys", "in"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Operating System:" in captured.out
    assert "system info" in captured.out


def test_cli_hierarchical_ambiguous_prefix_is_usage_error(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)

    exit_code = run_native_invocation(["net", "i"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "Ambiguous command:" in captured.err
    assert "  network ip" in captured.err
    assert "  network interfaces" in captured.err
    assert AMBIGUOUS_COMMAND_HINT in captured.err


def test_cli_root_ambiguous_prefix_has_hint(tmp_path, monkeypatch, capsys):
    runtime = isolated_runtime(tmp_path, monkeypatch)

    exit_code = run_native_invocation(["s"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "Ambiguous command:" in captured.err
    assert AMBIGUOUS_COMMAND_HINT in captured.err
