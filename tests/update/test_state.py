import json
import os
import time

import pytest

from nebula.update.errors import (
    PermissionCheckError,
    UpdateLockError,
    UpdateValidationError,
)
from nebula.update.state import (
    JournalRecord,
    JournalStage,
    UpdateJournal,
    UpdateLock,
    find_pending_journals,
)


def make_record(tmp_path, **overrides):
    values = {
        "operation_id": "op-1",
        "current_version": "0.1.0",
        "target_version": "0.2.0",
        "installation_path": tmp_path / "venv",
        "stage": JournalStage.PREPARED,
        "updated_at": 100.0,
    }
    values.update(overrides)
    return JournalRecord(**values)


def test_journal_create_load_and_remove(tmp_path):
    journal_path = tmp_path / "journal-1.json"
    journal = UpdateJournal.create(
        journal_path,
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=tmp_path / "venv",
        target_path=tmp_path / "venv" / "bin" / "nebula",
        backup_path=tmp_path / "venv" / ".backup",
        artifact_path=tmp_path / "staging" / "nebula.whl",
        operation_id="op-123",
        clock=lambda: 100.0,
    )

    assert journal.stage is JournalStage.PREPARED
    assert journal.is_committed is False
    assert journal_path.is_file()
    loaded = UpdateJournal.load(journal_path)
    assert loaded.record == journal.record
    assert loaded.path == journal_path
    assert loaded.record.updated_at == 100.0
    assert loaded.record.target_path == tmp_path / "venv" / "bin" / "nebula"
    assert loaded.record.backup_path == tmp_path / "venv" / ".backup"
    assert loaded.record.artifact_path == tmp_path / "staging" / "nebula.whl"

    with pytest.raises(UpdateValidationError, match="uncommitted"):
        journal.remove()
    assert journal_path.exists()

    journal.mark_committed()
    assert journal.is_committed is True
    assert UpdateJournal.load(journal_path).stage is JournalStage.COMMITTED
    journal.remove()
    assert not journal_path.exists()


def test_journal_advance_updates_paths_and_stage(tmp_path):
    ticks = iter([10.0, 20.0, 30.0, 40.0, 50.0, 60.0])
    journal = UpdateJournal.create(
        tmp_path / "journal-1.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=tmp_path / "venv",
        clock=lambda: next(ticks),
    )

    journal.advance(
        JournalStage.BACKUP_CREATED,
        backup_path=tmp_path / "backup",
    )
    journal.advance(JournalStage.PIP_STARTED)
    journal.advance(JournalStage.PIP_COMPLETED)
    journal.advance(
        JournalStage.VERIFIED,
        artifact_path=tmp_path / "artifact",
    )
    record = journal.mark_committed()

    assert record.stage is JournalStage.COMMITTED
    assert record.backup_path == tmp_path / "backup"
    assert record.artifact_path == tmp_path / "artifact"
    assert record.updated_at == 60.0


def test_journal_rejects_backwards_and_post_commit_changes(tmp_path):
    journal = UpdateJournal.create(
        tmp_path / "journal-1.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=tmp_path / "venv",
    )
    journal.advance(JournalStage.BACKUP_CREATED)

    with pytest.raises(UpdateValidationError, match="backwards"):
        journal.advance(JournalStage.PREPARED)

    journal.mark_committed()
    with pytest.raises(UpdateValidationError, match="Committed"):
        journal.advance(JournalStage.VERIFIED)


@pytest.mark.parametrize(
    "payload",
    [
        [],
        "not a dict",
        {"operation_id": "op-1"},
    ],
)
def test_journal_from_dict_rejects_basic_invalid_shapes(payload):
    with pytest.raises(UpdateValidationError):
        JournalRecord.from_dict(payload)


def test_journal_from_dict_rejects_unknown_and_missing_fields(tmp_path):
    payload = make_record(tmp_path).to_dict()
    payload["extra"] = "value"
    with pytest.raises(UpdateValidationError, match="unknown"):
        JournalRecord.from_dict(payload)

    for key in (
        "operation_id",
        "current_version",
        "target_version",
        "installation_path",
        "stage",
        "updated_at",
    ):
        broken = make_record(tmp_path).to_dict()
        broken.pop(key)
        with pytest.raises(UpdateValidationError, match="missing"):
            JournalRecord.from_dict(broken)


@pytest.mark.parametrize(
    "overrides",
    [
        {"operation_id": ""},
        {"operation_id": "bad\x00id"},
        {"current_version": "bad"},
        {"target_version": "v0.2.0"},
        {"installation_path": "relative/path"},
        {"backup_path": "relative/path"},
        {"target_path": "relative/path"},
        {"artifact_path": "relative/path"},
        {"stage": "unknown"},
        {"updated_at": -1},
        {"updated_at": float("nan")},
        {"updated_at": True},
    ],
)
def test_journal_from_dict_rejects_invalid_values(tmp_path, overrides):
    payload = make_record(tmp_path).to_dict()
    for key, value in overrides.items():
        if isinstance(value, (str, int, float, bool)) and key.endswith("_path"):
            payload[key] = str(value)
        else:
            payload[key] = value
    with pytest.raises(UpdateValidationError):
        JournalRecord.from_dict(payload)


def test_journal_load_rejects_missing_or_malformed_file(tmp_path):
    with pytest.raises(UpdateValidationError):
        UpdateJournal.load(tmp_path / "missing.json")

    bad = tmp_path / "journal-bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(UpdateValidationError):
        UpdateJournal.load(bad)

    list_payload = tmp_path / "journal-list.json"
    list_payload.write_text("[]", encoding="utf-8")
    with pytest.raises(UpdateValidationError):
        UpdateJournal.load(list_payload)


def test_journal_validation_rejects_invalid_constructor_values(tmp_path):
    with pytest.raises(UpdateValidationError):
        JournalRecord(
            operation_id="op",
            current_version="0.1.0",
            target_version="0.2.0",
            installation_path=tmp_path / "venv",
            stage="prepared",
        )
    with pytest.raises(UpdateValidationError):
        JournalRecord(
            operation_id="op",
            current_version="0.1.0",
            target_version="0.2.0",
            installation_path=str(tmp_path / "venv"),
        )


def test_find_pending_journals_returns_only_uncommitted_sorted(tmp_path):
    assert find_pending_journals(tmp_path / "missing") == ()

    first = UpdateJournal.create(
        tmp_path / "journal-b.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=tmp_path / "venv",
    )
    second = UpdateJournal.create(
        tmp_path / "journal-a.json",
        current_version="0.1.0",
        target_version="0.2.0",
        installation_path=tmp_path / "venv",
    )
    second.mark_committed()
    (tmp_path / "other.json").write_text("{}", encoding="utf-8")

    pending = find_pending_journals(tmp_path)

    assert tuple(journal.path.name for journal in pending) == ("journal-b.json",)
    assert pending[0].record == first.record


def test_find_pending_journals_reports_malformed_journal(tmp_path):
    (tmp_path / "journal-broken.json").write_text("{broken", encoding="utf-8")

    with pytest.raises(UpdateValidationError, match="journal-broken.json"):
        find_pending_journals(tmp_path)


def test_lock_context_manager_acquires_and_releases(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"

    with UpdateLock(lock_path, pid=1234) as lock:
        assert lock.acquired is True
        assert lock_path.is_file()
        payload = json.loads(lock_path.read_text(encoding="utf-8"))
        assert payload["pid"] == 1234
        assert payload["token"]

    assert lock.acquired is False
    assert not lock_path.exists()


def test_lock_releases_on_exception(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    lock = UpdateLock(lock_path)

    with pytest.raises(RuntimeError, match="boom"):
        with lock:
            assert lock_path.exists()
            raise RuntimeError("boom")

    assert lock.acquired is False
    assert not lock_path.exists()


def test_lock_rejects_concurrent_active_lock(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    first = UpdateLock(lock_path, pid=111)
    first.acquire()
    second = UpdateLock(
        lock_path,
        pid=222,
        process_checker=lambda pid: True,
    )

    with pytest.raises(UpdateLockError, match="pid 111"):
        second.acquire()

    assert first.acquired is True
    assert lock_path.exists()
    first.release()
    assert not lock_path.exists()


def test_second_acquire_same_lock_object_is_rejected(tmp_path):
    lock = UpdateLock(tmp_path / ".nebula-update.lock")
    lock.acquire()
    try:
        with pytest.raises(UpdateLockError, match="already held"):
            lock.acquire()
    finally:
        lock.release()


def test_lock_reclaims_lock_for_dead_process(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    first = UpdateLock(lock_path, pid=111)
    first.acquire()
    second = UpdateLock(
        lock_path,
        pid=222,
        process_checker=lambda pid: False,
    )

    second.acquire()

    assert second.acquired is True
    assert json.loads(lock_path.read_text(encoding="utf-8"))["pid"] == 222
    first.release()
    assert lock_path.exists()
    assert json.loads(lock_path.read_text(encoding="utf-8"))["pid"] == 222
    second.release()
    assert not lock_path.exists()


def test_lock_reclaims_expired_lock(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    first = UpdateLock(lock_path, pid=111, clock=lambda: 100.0)
    first.acquire()
    second = UpdateLock(
        lock_path,
        pid=222,
        stale_after=100,
        clock=lambda: 501.0,
        process_checker=lambda pid: True,
    )

    second.acquire()

    assert second.acquired is True
    second.release()
    first.release()
    assert not lock_path.exists()


def test_lock_rejects_invalid_non_stale_lock(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    lock_path.write_text("{broken", encoding="utf-8")

    with pytest.raises(UpdateLockError, match="invalid and not stale"):
        UpdateLock(
            lock_path,
            stale_after=100,
            clock=lambda: 100.0,
        ).acquire()


def test_lock_reclaims_stale_malformed_lock(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    lock_path.write_text("{broken", encoding="utf-8")
    old_timestamp = time.time() - 1000
    os.utime(lock_path, (old_timestamp, old_timestamp))

    lock = UpdateLock(lock_path, stale_after=100)
    lock.acquire()

    try:
        assert lock.acquired is True
        assert json.loads(lock_path.read_text(encoding="utf-8"))["pid"] == os.getpid()
    finally:
        lock.release()


def test_lock_release_does_not_remove_foreign_lock(tmp_path):
    lock_path = tmp_path / ".nebula-update.lock"
    lock = UpdateLock(lock_path, pid=111)
    lock.acquire()
    lock_path.write_text(
        json.dumps({"pid": 999, "created_at": 0.0, "token": "other"}),
        encoding="utf-8",
    )

    lock.release()

    assert lock_path.exists()
    assert json.loads(lock_path.read_text(encoding="utf-8"))["token"] == "other"
    lock_path.unlink()


def test_lock_rejects_invalid_directory(tmp_path):
    parent_file = tmp_path / "parent-file"
    parent_file.write_text("data", encoding="utf-8")
    lock = UpdateLock(parent_file / "lock")

    with pytest.raises(PermissionCheckError):
        lock.acquire()


@pytest.mark.parametrize(
    ("kwargs", "expected_exception"),
    [
        ({"stale_after": -1}, ValueError),
        ({"stale_after": True}, ValueError),
        ({"stale_after": float("nan")}, ValueError),
        ({"pid": 0}, ValueError),
        ({"pid": True}, ValueError),
    ],
)
def test_lock_validates_constructor_arguments(tmp_path, kwargs, expected_exception):
    with pytest.raises(expected_exception):
        UpdateLock(tmp_path / "lock", **kwargs)
