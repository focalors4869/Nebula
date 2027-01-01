import pytest

from nebula.interfaces.cli import (
    CLIResolutionKind,
    resolve_cli_entry,
    run_native_invocation,
)
from nebula.runtime import build_runtime


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return build_runtime(cwd=tmp_path)


@pytest.mark.parametrize(
    ("token", "kind", "candidate_name", "candidate_names"),
    [
        ("e", CLIResolutionKind.AMBIGUOUS, None, ("export", "enable")),
        ("E", CLIResolutionKind.AMBIGUOUS, None, ("export", "enable")),
        ("en", CLIResolutionKind.PREFIX, "enable", ("enable",)),
        ("EN", CLIResolutionKind.PREFIX, "enable", ("enable",)),
        ("ena", CLIResolutionKind.PREFIX, "enable", ("enable",)),
        ("enable", CLIResolutionKind.EXACT, "enable", ("enable",)),
        ("ex", CLIResolutionKind.PREFIX, "export", ("export",)),
        ("export", CLIResolutionKind.EXACT, "export", ("export",)),
        ("n", CLIResolutionKind.PREFIX, "nebula", ("nebula",)),
        ("net", CLIResolutionKind.NONE, None, ()),
        ("s", CLIResolutionKind.PREFIX, "set", ("set",)),
        ("u", CLIResolutionKind.PREFIX, "update", ("update",)),
        ("up", CLIResolutionKind.PREFIX, "update", ("update",)),
        ("upd", CLIResolutionKind.PREFIX, "update", ("update",)),
        ("update", CLIResolutionKind.EXACT, "update", ("update",)),
        ("mk", CLIResolutionKind.PREFIX, "mkdir", ("mkdir",)),
        ("dev", CLIResolutionKind.NONE, None, ()),
        ("d", CLIResolutionKind.NONE, None, ()),
        ("zzz", CLIResolutionKind.NONE, None, ()),
    ],
)
def test_resolve_cli_entry_combined_candidates(
    runtime,
    token,
    kind,
    candidate_name,
    candidate_names,
):
    resolution = resolve_cli_entry(token, runtime.registry)

    assert resolution.kind is kind
    assert tuple(candidate.name for candidate in resolution.candidates) == candidate_names
    if candidate_name is None:
        assert resolution.candidate is None
    else:
        assert resolution.candidate is not None
        assert resolution.candidate.name == candidate_name


def test_ambiguous_e_does_not_execute_or_enter_session(runtime, capsys, monkeypatch):
    def fail_shell(*args, **kwargs):
        raise AssertionError("session shell must not start for ambiguous token")

    monkeypatch.setattr("nebula.interfaces.cli.run_interactive_shell", fail_shell)

    exit_code = run_native_invocation(["e"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "Ambiguous command:" in captured.err
    assert "  export" in captured.err
    assert "  enable" in captured.err
    assert captured.err == (
        "Ambiguous command:\n  export\n  enable\n\nPlease specify the command.\n"
    )


@pytest.mark.parametrize("args", [["en"], ["enable"], ["EN"]])
def test_session_prefix_delegates_to_interactive_shell(runtime, monkeypatch, args):
    called = []

    def fake_shell(*, runtime):
        called.append(runtime)
        return 7

    monkeypatch.setattr("nebula.interfaces.cli.run_interactive_shell", fake_shell)

    exit_code = run_native_invocation(args, runtime=runtime)

    assert exit_code == 7
    assert called == [runtime]


@pytest.mark.parametrize("args", [["en", "extra"], ["enable", "extra"]])
def test_session_extra_arguments_are_usage_error(runtime, capsys, monkeypatch, args):
    def fail_shell(*args, **kwargs):
        raise AssertionError("shell must not start with extra arguments")

    monkeypatch.setattr("nebula.interfaces.cli.run_interactive_shell", fail_shell)

    exit_code = run_native_invocation(args, runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "Usage: nebula enable" in captured.err


def test_cli_session_recursion_marker_guard(runtime, capsys, monkeypatch):
    monkeypatch.setenv("_NEBULA_INTERNAL_SESSION_ACTIVE", "1")

    def fail_shell(*args, **kwargs):
        raise AssertionError("nested shell must not start when marker is active")

    monkeypatch.setattr("nebula.interfaces.cli.run_interactive_shell", fail_shell)

    exit_code = run_native_invocation(["enable"], runtime=runtime)
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "already active" in captured.err
