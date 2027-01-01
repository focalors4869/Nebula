from pathlib import Path

from stub_adapter import build_builtin_engine

from nebula.security.validator import DANGEROUS_WARNING


def test_file_list(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("file list")

    assert result.exit_code == 0
    output = stdout.getvalue()
    assert "Directory:" in output
    assert "DIR  subdir" in output
    assert "FILE alpha.txt" in output
    assert stderr.getvalue() == ""


def test_file_list_errors_for_missing_or_non_directory(tmp_path):
    (tmp_path / "file.txt").write_text("a", encoding="utf-8")
    engine, _, stderr, _, _ = build_builtin_engine()

    missing = engine.execute_line(f"file list {tmp_path / 'missing'}")
    not_dir = engine.execute_line(f"file list {tmp_path / 'file.txt'}")
    too_many = engine.execute_line("file list a b")

    assert missing.exit_code != 0
    assert "Path does not exist" in stderr.getvalue()
    assert not_dir.exit_code != 0
    assert "Not a directory" in stderr.getvalue()
    assert too_many.exit_code == 2
    assert "Usage: file list [path]" in stderr.getvalue()


def test_file_cd_changes_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subdir = tmp_path / "subdir"
    subdir.mkdir()
    file_path = tmp_path / "file.txt"
    file_path.write_text("a", encoding="utf-8")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    result = engine.execute_line("file cd subdir")
    assert result.exit_code == 0
    assert Path.cwd() == subdir.resolve()
    assert "Changed directory to:" in stdout.getvalue()

    missing = engine.execute_line(f"file cd {tmp_path / 'missing'}")
    not_dir = engine.execute_line(f"file cd {tmp_path / 'file.txt'}")
    assert missing.exit_code != 0
    assert not_dir.exit_code != 0
    assert "Not a directory" in stderr.getvalue()


def test_mkdir_and_no_mkdir_safety(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    decision = {"allow": False}
    warnings = []
    engine, stdout, stderr, _, _ = build_builtin_engine(
        confirm=lambda warning: warnings.append(warning) or decision["allow"]
    )

    created = engine.execute_line("mkdir cli")
    assert created.exit_code == 0
    assert (tmp_path / "cli").is_dir()
    assert "Directory created: cli" in stdout.getvalue()

    duplicate = engine.execute_line("mkdir cli")
    assert duplicate.exit_code != 0
    assert "already exists" in stderr.getvalue()

    nested = engine.execute_line("file mkdir missing_parent/child")
    assert nested.exit_code != 0
    assert not (tmp_path / "missing_parent").exists()

    declined = engine.execute_line("no mkdir cli")
    assert declined.declined is True
    assert (tmp_path / "cli").is_dir()
    assert warnings == [DANGEROUS_WARNING]

    decision["allow"] = True
    removed = engine.execute_line("no mkdir cli")
    assert removed.exit_code == 0
    assert not (tmp_path / "cli").exists()
    assert "Directory removed: cli" in stdout.getvalue()


def test_no_mkdir_refuses_non_empty_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "file.txt").write_text("important", encoding="utf-8")
    engine, _, stderr, _, _ = build_builtin_engine(confirm=lambda warning: True)

    result = engine.execute_line("no mkdir data")

    assert result.exit_code != 0
    assert "Directory is not empty; refusing to remove" in stderr.getvalue()
    assert (folder / "file.txt").exists()


def test_no_mkdir_refuses_current_working_directory(tmp_path, monkeypatch):
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    engine, _, stderr, _, _ = build_builtin_engine(confirm=lambda warning: True)

    result = engine.execute_line("no mkdir .")

    assert result.exit_code != 0
    assert "Refusing to remove current working directory" in stderr.getvalue()
    assert workdir.exists()


def test_file_copy_and_overwrite_protection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("content", encoding="utf-8")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    copied = engine.execute_line("file copy source.txt copy.txt")
    assert copied.exit_code == 0
    assert (tmp_path / "copy.txt").read_text(encoding="utf-8") == "content"
    assert "Copied:" in stdout.getvalue()

    overwrite = engine.execute_line("file copy source.txt copy.txt")
    assert overwrite.exit_code != 0
    assert "Destination already exists" in stderr.getvalue()
    assert (tmp_path / "copy.txt").read_text(encoding="utf-8") == "content"


def test_file_copy_into_directory_and_directory_copy(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("content", encoding="utf-8")
    destination_dir = tmp_path / "dest"
    destination_dir.mkdir()
    source_dir = tmp_path / "src_dir"
    source_dir.mkdir()
    (source_dir / "inner.txt").write_text("inner", encoding="utf-8")
    engine, _, _, _, _ = build_builtin_engine()

    into_dir = engine.execute_line("file copy source.txt dest")
    dir_copy = engine.execute_line("file copy src_dir copied_dir")

    assert into_dir.exit_code == 0
    assert (destination_dir / "source.txt").read_text(encoding="utf-8") == "content"
    assert dir_copy.exit_code == 0
    assert (tmp_path / "copied_dir" / "inner.txt").read_text(encoding="utf-8") == "inner"


def test_file_move_and_overwrite_protection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.txt"
    source.write_text("move-me", encoding="utf-8")
    existing = tmp_path / "existing.txt"
    existing.write_text("keep-me", encoding="utf-8")
    engine, stdout, stderr, _, _ = build_builtin_engine()

    overwrite = engine.execute_line("file move source.txt existing.txt")
    assert overwrite.exit_code != 0
    assert "Destination already exists" in stderr.getvalue()
    assert source.exists()
    assert existing.read_text(encoding="utf-8") == "keep-me"

    moved = engine.execute_line("file move source.txt moved.txt")
    assert moved.exit_code == 0
    assert not source.exists()
    assert (tmp_path / "moved.txt").read_text(encoding="utf-8") == "move-me"
    assert "Moved:" in stdout.getvalue()


def test_file_delete_requires_confirmation_and_refuses_directories(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "temporary.log"
    target.write_text("data", encoding="utf-8")
    folder = tmp_path / "folder"
    folder.mkdir()
    decision = {"allow": False}
    engine, _, stderr, _, _ = build_builtin_engine(confirm=lambda warning: decision["allow"])

    declined = engine.execute_line("file delete temporary.log")
    assert declined.declined is True
    assert target.exists()

    decision["allow"] = True
    deleted = engine.execute_line("file delete temporary.log")
    assert deleted.exit_code == 0
    assert not target.exists()

    refused = engine.execute_line("file delete folder")
    assert refused.exit_code != 0
    assert "Refusing to delete directory" in stderr.getvalue()
    assert folder.exists()

    missing = engine.execute_line("file delete missing.txt")
    assert missing.exit_code != 0
    assert "Path does not exist" in stderr.getvalue()


def test_file_commands_handle_paths_with_spaces(tmp_path, monkeypatch):
    workdir = tmp_path / "work dir"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    engine, stdout, stderr, _, _ = build_builtin_engine(confirm=lambda warning: True)

    created = engine.execute_line('mkdir "my folder"')
    assert created.exit_code == 0
    assert (workdir / "my folder").is_dir()

    source = workdir / "my folder" / "note file.txt"
    source.write_text("content", encoding="utf-8")
    listed = engine.execute_line('file list "my folder"')
    assert listed.exit_code == 0
    assert "note file.txt" in stdout.getvalue()

    copied = engine.execute_line('file copy "my folder/note file.txt" "copy file.txt"')
    assert copied.exit_code == 0
    assert (workdir / "copy file.txt").read_text(encoding="utf-8") == "content"

    deleted = engine.execute_line('file delete "copy file.txt"')
    assert deleted.exit_code == 0
    assert not (workdir / "copy file.txt").exists()
    assert stderr.getvalue() == "" or "Refusing" not in stderr.getvalue()
