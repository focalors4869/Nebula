import io
import sys

from nebula import __version__
from nebula.main import main


def test_version_long_flag(capsys):
    exit_code = main(["--version"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == f"Nebula {__version__}\n"
    assert captured.err == ""


def test_version_short_flag(capsys):
    exit_code = main(["-V"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == f"Nebula {__version__}\n"


def test_help_long_flag(capsys):
    exit_code = main(["--help"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "usage: nebula" in captured.out
    assert "--version" in captured.out
    assert "--help" in captured.out


def test_help_short_flag(capsys):
    exit_code = main(["-h"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "usage: nebula" in captured.out


def test_defaults_to_sys_argv(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["nebula", "--version"])

    exit_code = main()
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.out == f"Nebula {__version__}\n"


def test_unknown_argument_returns_usage_error(capsys):
    exit_code = main(["--unknown"])
    captured = capsys.readouterr()

    assert exit_code != 0
    assert "unrecognized arguments" in captured.err
    assert "nebula --help" in captured.err


def test_help_with_extra_argument_returns_usage_error(capsys):
    exit_code = main(["--help", "extra"])
    captured = capsys.readouterr()

    assert exit_code != 0
    assert "nebula --help" in captured.err


def test_no_arguments_runs_interactive_shell(monkeypatch):
    called = []

    def fake_shell():
        called.append(True)
        return 7

    monkeypatch.setattr("nebula.main.run_interactive_shell", fake_shell)

    exit_code = main([])

    assert exit_code == 7
    assert called == [True]


def test_native_version_query_executes_from_cli(capsys):
    exit_code = main([sys.executable, "--version"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "[Resolved]" not in captured.out
    assert "Python" in captured.out + captured.err


def test_unknown_cli_flag_is_not_treated_as_native(capsys):
    exit_code = main(["--not-a-real-option"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "[Resolved]" not in captured.out
    assert "nebula --help" in captured.err


def test_unknown_native_command_prompts_and_declines(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("n\n"))

    exit_code = main([sys.executable, "-c", "print('should not run')"])
    captured = capsys.readouterr()

    assert exit_code != 0
    assert "[Resolved]" not in captured.out
    assert "Continue? [y/N]: " in captured.out
    assert "Executing..." not in captured.out


def test_unknown_command_cli_reports_spelling_hint(capsys):
    exit_code = main(["pign", "1.1.1.1"])
    captured = capsys.readouterr()

    assert exit_code == 127
    assert captured.out == ""
    assert "Unknown command: pign" in captured.err
    assert "Please check the spelling and type the command again." in captured.err
    assert "WARNING: Unknown native command" not in captured.err


def test_unsupported_platform_error_is_reported(monkeypatch, capsys):
    from nebula.utils.platform import UnsupportedPlatformError

    def fail_adapter(*args, **kwargs):
        raise UnsupportedPlatformError("Unsupported operating system: freebsd")

    monkeypatch.setattr("nebula.runtime.create_adapter", fail_adapter)

    exit_code = main([sys.executable, "--version"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Unsupported operating system: freebsd" in captured.err
