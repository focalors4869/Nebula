import hashlib
import shlex
from io import StringIO

from stub_adapter import StubAdapter, build_builtin_engine

from nebula.commands.builtin import BuiltinContext, register_builtin_commands
from nebula.commands.builtin.context import SessionControl
from nebula.configuration.manager import ConfigManager
from nebula.core.registry import CommandRegistry
from nebula.execution.executor import ExecutionEngine


def build_config_engine(tmp_path, global_text=None, project_text=None):
    registry = CommandRegistry()
    context = BuiltinContext(
        registry=registry,
        adapter=StubAdapter(),
        timeout=5.0,
        session_control=SessionControl(),
    )
    register_builtin_commands(context)
    global_path = tmp_path / "global.yaml"
    project_path = tmp_path / "project.yaml"
    if global_text is not None:
        global_path.write_text(global_text, encoding="utf-8")
    if project_text is not None:
        project_path.write_text(project_text, encoding="utf-8")
    manager = ConfigManager(
        global_path=global_path if global_text is not None else None,
        project_path=project_path if project_text is not None else None,
        registry=registry,
    )
    manager.load()
    context.config_manager = manager
    stdout = StringIO()
    stderr = StringIO()
    engine = ExecutionEngine(
        registry,
        stdout=stdout,
        stderr=stderr,
    )
    return engine, stdout, stderr, manager, global_path, project_path


def test_network_route_and_wifi_use_adapter():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    route = engine.execute_line("network route")
    wifi = engine.execute_line("network wifi")

    assert route.exit_code == 0
    assert wifi.exit_code == 0
    output = stdout.getvalue()
    assert "route-table" in output
    assert "wifi-status" in output
    assert stderr.getvalue() == ""


def test_network_resolve_localhost_and_validation():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    resolved = engine.execute_line("network resolve localhost")
    invalid = engine.execute_line("network resolve -bad")
    missing = engine.execute_line("network resolve")
    extra = engine.execute_line("network resolve localhost extra")

    assert resolved.exit_code == 0
    assert "Host: localhost" in stdout.getvalue()
    assert "Addresses:" in stdout.getvalue()
    assert invalid.exit_code != 0
    assert "must not start with '-' or '/'" in stderr.getvalue()
    assert missing.exit_code != 0
    assert "Missing required argument(s): host" in stderr.getvalue()
    assert extra.exit_code == 2
    assert "Usage: network resolve <host>" in stderr.getvalue()


def test_system_services_and_logs_use_adapter():
    engine, stdout, stderr, _, _ = build_builtin_engine()

    services = engine.execute_line("system services")
    logs = engine.execute_line("system logs")

    assert services.exit_code == 0
    assert logs.exit_code == 0
    output = stdout.getvalue()
    assert "services-info" in output
    assert "logs-info" in output
    assert stderr.getvalue() == ""


def test_system_logs_output_is_bounded_to_recent_lines():
    stub = StubAdapter()
    stub.get_system_logs = lambda: "\n".join(f"L{index:02d}" for index in range(50))
    engine, stdout, _, _, _ = build_builtin_engine(stub=stub)

    result = engine.execute_line("system logs")

    assert result.exit_code == 0
    output = stdout.getvalue()
    assert "L49" in output
    assert "L10" in output
    assert "L09" not in output
    assert "L00" not in output


def test_file_find_matches_recursively_and_reports_errors(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "sub").mkdir()
    (tmp_path / "docs" / "notes.txt").write_text("notes\n", encoding="utf-8")
    (tmp_path / "src" / "main.py").write_text("print('x')\n", encoding="utf-8")
    (tmp_path / "src" / "sub" / "util.py").write_text("pass\n", encoding="utf-8")
    engine, stdout, stderr, _, _ = build_builtin_engine()
    root = shlex.quote(str(tmp_path))

    found = engine.execute_line(f"file find '*.txt' {root}")
    py_files = engine.execute_line(f"file find '*.py' {root}")
    none = engine.execute_line(f"file find '*.md' {root}")
    not_dir_target = shlex.quote(str(tmp_path / "docs" / "notes.txt"))
    not_dir = engine.execute_line(f"file find '*.txt' {not_dir_target}")
    missing = engine.execute_line(f"file find '*.txt' {shlex.quote(str(tmp_path / 'missing'))}")
    missing_pattern = engine.execute_line("file find")

    assert found.exit_code == 0
    assert "docs/notes.txt" in stdout.getvalue()
    assert py_files.exit_code == 0
    assert "src/main.py" in stdout.getvalue()
    assert "src/sub/util.py" in stdout.getvalue()
    assert none.exit_code == 0
    assert "No matches for pattern: *.md" in stdout.getvalue()
    assert not_dir.exit_code != 0
    assert "Not a directory" in stderr.getvalue()
    assert missing.exit_code != 0
    assert "Path does not exist" in stderr.getvalue()
    assert missing_pattern.exit_code != 0
    assert "Missing required argument(s): pattern" in stderr.getvalue()


def test_file_hash_algorithms_and_errors(tmp_path):
    target = tmp_path / "hello.txt"
    target.write_text("hello", encoding="utf-8")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    sha256_result = engine.execute_line(f"file hash {shlex.quote(str(target))}")
    md5_result = engine.execute_line(f"file hash {shlex.quote(str(target))} md5")
    invalid_algorithm = engine.execute_line(f"file hash {shlex.quote(str(target))} nope")
    directory = engine.execute_line(f"file hash {shlex.quote(str(tmp_path))}")
    missing = engine.execute_line(f"file hash {shlex.quote(str(tmp_path / 'missing'))}")
    missing_arg = engine.execute_line("file hash")

    assert sha256_result.exit_code == 0
    assert "Algorithm: sha256" in stdout.getvalue()
    assert hashlib.sha256(b"hello").hexdigest() in stdout.getvalue()
    assert "Size: 5 bytes" in stdout.getvalue()
    assert md5_result.exit_code == 0
    assert "Algorithm: md5" in stdout.getvalue()
    assert hashlib.md5(b"hello").hexdigest() in stdout.getvalue()
    assert invalid_algorithm.exit_code != 0
    assert "Unsupported hash algorithm: nope" in stderr.getvalue()
    assert directory.exit_code != 0
    assert "Not a file" in stderr.getvalue()
    assert missing.exit_code != 0
    assert "Path does not exist" in stderr.getvalue()
    assert missing_arg.exit_code != 0
    assert "Missing required argument(s): path" in stderr.getvalue()


def test_file_tree_displays_nested_entries(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "sub").mkdir()
    (tmp_path / "docs" / "readme.md").write_text("readme\n", encoding="utf-8")
    (tmp_path / "src" / "main.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "src" / "sub" / "util.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "root.txt").write_text("root\n", encoding="utf-8")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line(f"file tree {shlex.quote(str(tmp_path))}")
    not_dir = engine.execute_line(f"file tree {shlex.quote(str(tmp_path / 'root.txt'))}")

    assert result.exit_code == 0
    output = stdout.getvalue()
    assert "docs/" in output
    assert "readme.md" in output
    assert "src/" in output
    assert "sub/" in output
    assert "util.py" in output
    assert "root.txt" in output
    assert "├──" in output or "└──" in output
    assert not_dir.exit_code != 0
    assert "Not a directory" in stderr.getvalue()


def test_config_show_and_validate(tmp_path):
    engine, stdout, stderr, manager, global_path, project_path = build_config_engine(
        tmp_path,
        global_text=(
            "settings:\n"
            "  timeout: 45\n"
            "  colors: false\n"
            "  unknown_native_policy: deny\n"
            "plugins:\n"
            "  enabled:\n"
            "    - demo\n"
            "aliases:\n"
            "  ip: network ip\n"
        ),
        project_text=("settings:\n  timeout: 12\n  preview: false\n"),
    )

    shown = engine.execute_line("config show")
    validated = engine.execute_line("config validate")

    assert shown.exit_code == 0
    output = stdout.getvalue()
    assert "Configuration:" in output
    assert str(global_path) in output
    assert str(project_path) in output
    assert "timeout: 12" in output
    assert "colors: false" in output
    assert "preview: false" in output
    assert "unknown_native_policy: deny" in output
    assert "demo" in output
    assert "ip = network ip" in output
    assert validated.exit_code == 0
    assert "Configuration is valid." in output
    assert "Aliases: 1" in output
    assert stderr.getvalue() == ""

    project_path.write_text("settings:\n  timeout: -1\n", encoding="utf-8")
    invalid = engine.execute_line("config validate")
    assert invalid.exit_code != 0
    assert "Configuration invalid" in stderr.getvalue()
    assert "timeout" in stderr.getvalue()
    assert manager.config.settings.timeout == 12.0

    project_path.write_text("aliases:\n  bad: nebu enable\n", encoding="utf-8")
    bad_alias = engine.execute_line("config validate")
    assert bad_alias.exit_code != 0
    assert "Invalid alias configuration" in stderr.getvalue()
    assert "reserved command" in stderr.getvalue()


def test_config_commands_require_config_manager():
    engine, _, stderr, _, _ = build_builtin_engine()

    show = engine.execute_line("config show")
    validate = engine.execute_line("config validate")

    assert show.exit_code != 0
    assert validate.exit_code != 0
    assert "Configuration manager is not initialized." in stderr.getvalue()
