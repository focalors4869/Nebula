"""Update locking and recovery journal primitives."""

from __future__ import annotations

import ctypes
import json
import math
import os
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from nebula.update.errors import (
    PermissionCheckError,
    UpdateError,
    UpdateLockError,
    UpdateValidationError,
    VersionError,
)
from nebula.update.versioning import parse_version

JOURNAL_FILENAME_PREFIX = "journal-"
JOURNAL_FILENAME_SUFFIX = ".json"
DEFAULT_STALE_LOCK_SECONDS = 3600.0


class JournalStage(StrEnum):
    """Ordered stages of an update recovery journal."""

    PREPARED = "prepared"
    BACKUP_CREATED = "backup_created"
    PIP_STARTED = "pip_started"
    PIP_COMPLETED = "pip_completed"
    VERIFIED = "verified"
    COMMITTED = "committed"


_STAGE_ORDER = {
    JournalStage.PREPARED: 0,
    JournalStage.BACKUP_CREATED: 1,
    JournalStage.PIP_STARTED: 2,
    JournalStage.PIP_COMPLETED: 3,
    JournalStage.VERIFIED: 4,
    JournalStage.COMMITTED: 5,
}

_JOURNAL_REQUIRED_FIELDS = frozenset(
    {
        "operation_id",
        "current_version",
        "target_version",
        "installation_path",
        "stage",
        "updated_at",
    }
)
_JOURNAL_OPTIONAL_FIELDS = frozenset({"backup_path", "target_path", "artifact_path"})
_JOURNAL_ALLOWED_FIELDS = _JOURNAL_REQUIRED_FIELDS | _JOURNAL_OPTIONAL_FIELDS


@dataclass(frozen=True)
class JournalRecord:
    """Serializable state of an in-progress update operation."""

    operation_id: str
    current_version: str
    target_version: str
    installation_path: Path
    stage: JournalStage = JournalStage.PREPARED
    backup_path: Path | None = None
    target_path: Path | None = None
    artifact_path: Path | None = None
    updated_at: float = 0.0

    def __post_init__(self) -> None:
        if (
            not isinstance(self.operation_id, str)
            or not self.operation_id.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in self.operation_id)
        ):
            raise UpdateValidationError("Journal operation_id is invalid.")
        for field_name, value in (
            ("current_version", self.current_version),
            ("target_version", self.target_version),
        ):
            try:
                parse_version(value)
            except VersionError as exc:
                raise UpdateValidationError(f"Journal {field_name} is invalid: {exc}") from exc
        if not isinstance(self.stage, JournalStage):
            raise UpdateValidationError("Journal stage is invalid.")
        _validate_absolute_path(self.installation_path, "installation_path")
        for field_name, value in (
            ("backup_path", self.backup_path),
            ("target_path", self.target_path),
            ("artifact_path", self.artifact_path),
        ):
            if value is not None:
                _validate_absolute_path(value, field_name)
        if (
            isinstance(self.updated_at, bool)
            or not isinstance(self.updated_at, (int, float))
            or not math.isfinite(self.updated_at)
            or self.updated_at < 0
        ):
            raise UpdateValidationError("Journal updated_at is invalid.")

    @property
    def is_committed(self) -> bool:
        return self.stage is JournalStage.COMMITTED

    def to_dict(self) -> dict[str, object]:
        return {
            "operation_id": self.operation_id,
            "current_version": self.current_version,
            "target_version": self.target_version,
            "installation_path": str(self.installation_path),
            "stage": self.stage.value,
            "backup_path": str(self.backup_path) if self.backup_path is not None else None,
            "target_path": str(self.target_path) if self.target_path is not None else None,
            "artifact_path": str(self.artifact_path) if self.artifact_path is not None else None,
            "updated_at": float(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: object) -> JournalRecord:
        if not isinstance(data, dict):
            raise UpdateValidationError("Journal record must be a JSON object.")
        unknown = set(data) - _JOURNAL_ALLOWED_FIELDS
        if unknown:
            raise UpdateValidationError(
                "Journal contains unknown field(s): " + ", ".join(sorted(unknown))
            )
        missing = _JOURNAL_REQUIRED_FIELDS - set(data)
        if missing:
            raise UpdateValidationError(
                "Journal is missing field(s): " + ", ".join(sorted(missing))
            )
        stage_raw = data["stage"]
        if not isinstance(stage_raw, str):
            raise UpdateValidationError("Journal stage must be a string.")
        try:
            stage = JournalStage(stage_raw)
        except ValueError as exc:
            raise UpdateValidationError(f"Unknown journal stage: {stage_raw!r}") from exc
        installation_path = _parse_path(data["installation_path"], "installation_path")
        return cls(
            operation_id=_require_string(data["operation_id"], "operation_id"),
            current_version=_require_string(data["current_version"], "current_version"),
            target_version=_require_string(data["target_version"], "target_version"),
            installation_path=installation_path,
            stage=stage,
            backup_path=_parse_optional_path(data.get("backup_path"), "backup_path"),
            target_path=_parse_optional_path(data.get("target_path"), "target_path"),
            artifact_path=_parse_optional_path(data.get("artifact_path"), "artifact_path"),
            updated_at=_parse_timestamp(data["updated_at"]),
        )


class UpdateJournal:
    """Atomic persistence for an update recovery journal."""

    def __init__(
        self,
        path: Path | str,
        record: JournalRecord,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._path = Path(path)
        if not isinstance(record, JournalRecord):
            raise UpdateValidationError("Journal record is invalid.")
        self._record = record
        self._clock = clock

    @property
    def path(self) -> Path:
        return self._path

    @property
    def record(self) -> JournalRecord:
        return self._record

    @property
    def stage(self) -> JournalStage:
        return self._record.stage

    @property
    def is_committed(self) -> bool:
        return self._record.is_committed

    @classmethod
    def create(
        cls,
        path: Path | str,
        *,
        current_version: str,
        target_version: str,
        installation_path: Path | str,
        target_path: Path | str | None = None,
        backup_path: Path | str | None = None,
        artifact_path: Path | str | None = None,
        operation_id: str | None = None,
        clock: Callable[[], float] = time.time,
    ) -> UpdateJournal:
        record = JournalRecord(
            operation_id=operation_id or uuid.uuid4().hex,
            current_version=current_version,
            target_version=target_version,
            installation_path=Path(installation_path),
            stage=JournalStage.PREPARED,
            target_path=Path(target_path) if target_path is not None else None,
            backup_path=Path(backup_path) if backup_path is not None else None,
            artifact_path=Path(artifact_path) if artifact_path is not None else None,
            updated_at=float(clock()),
        )
        journal = cls(path, record, clock=clock)
        journal._write()
        return journal

    @classmethod
    def load(
        cls,
        path: Path | str,
        *,
        clock: Callable[[], float] = time.time,
    ) -> UpdateJournal:
        journal_path = Path(path)
        try:
            raw = journal_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UpdateValidationError(f"Unable to read update journal: {exc}") from exc
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise UpdateValidationError(f"Update journal contains invalid JSON: {exc}") from exc
        record = JournalRecord.from_dict(payload)
        return cls(journal_path, record, clock=clock)

    def advance(
        self,
        stage: JournalStage,
        *,
        backup_path: Path | str | None = None,
        target_path: Path | str | None = None,
        artifact_path: Path | str | None = None,
    ) -> JournalRecord:
        if not isinstance(stage, JournalStage):
            raise UpdateValidationError("Journal stage is invalid.")
        if self._record.is_committed:
            raise UpdateValidationError("Committed journal cannot be changed.")
        if _STAGE_ORDER[stage] < _STAGE_ORDER[self._record.stage]:
            raise UpdateValidationError(
                f"Cannot move journal backwards from {self._record.stage.value} to {stage.value}."
            )
        updated = replace(
            self._record,
            stage=stage,
            backup_path=(
                Path(backup_path) if backup_path is not None else self._record.backup_path
            ),
            target_path=(
                Path(target_path) if target_path is not None else self._record.target_path
            ),
            artifact_path=(
                Path(artifact_path) if artifact_path is not None else self._record.artifact_path
            ),
            updated_at=float(self._clock()),
        )
        self._write_record(updated)
        self._record = updated
        return updated

    def mark_committed(self) -> JournalRecord:
        return self.advance(JournalStage.COMMITTED)

    def remove(self) -> None:
        if not self._record.is_committed:
            raise UpdateValidationError("Cannot remove an uncommitted update journal.")
        try:
            self._path.unlink()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise UpdateError(f"Unable to remove update journal: {exc}") from exc

    def discard(self) -> None:
        """Remove a journal after a failed/no-op operation has been cleaned up."""
        try:
            self._path.unlink()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise UpdateError(f"Unable to remove update journal: {exc}") from exc

    def _write(self) -> None:
        self._write_record(self._record)

    def _write_record(self, record: JournalRecord) -> None:
        _atomic_write_json(self._path, record.to_dict())


def find_pending_journals(directory: Path | str) -> tuple[UpdateJournal, ...]:
    """Return uncommitted update journals found in ``directory``."""
    base = Path(directory)
    if not base.is_dir():
        return ()
    pending: list[UpdateJournal] = []
    pattern = f"{JOURNAL_FILENAME_PREFIX}*{JOURNAL_FILENAME_SUFFIX}"
    for path in sorted(base.glob(pattern)):
        try:
            journal = UpdateJournal.load(path)
        except UpdateValidationError as exc:
            raise UpdateValidationError(f"{path}: {exc}") from exc
        if not journal.is_committed:
            pending.append(journal)
    return tuple(pending)


class UpdateLock:
    """Atomic update lock with PID and age based stale-lock recovery."""

    def __init__(
        self,
        path: Path | str,
        *,
        stale_after: float = DEFAULT_STALE_LOCK_SECONDS,
        clock: Callable[[], float] = time.time,
        pid: int | None = None,
        process_checker: Callable[[int], bool] | None = None,
    ) -> None:
        if (
            isinstance(stale_after, bool)
            or not isinstance(stale_after, (int, float))
            or not math.isfinite(stale_after)
            or stale_after < 0
        ):
            raise ValueError("stale_after must be a finite non-negative number")
        lock_pid = os.getpid() if pid is None else pid
        if isinstance(lock_pid, bool) or not isinstance(lock_pid, int) or lock_pid <= 0:
            raise ValueError("pid must be a positive integer")
        self._path = Path(path)
        self._stale_after = float(stale_after)
        self._clock = clock
        self._pid = lock_pid
        self._process_checker = (
            process_checker if process_checker is not None else _process_is_running
        )
        self._token = uuid.uuid4().hex
        self._acquired = False

    @property
    def path(self) -> Path:
        return self._path

    @property
    def acquired(self) -> bool:
        return self._acquired

    def acquire(self) -> None:
        if self._acquired:
            raise UpdateLockError("Update lock is already held by this object.")
        parent = self._path.parent
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise PermissionCheckError(f"Unable to prepare update lock directory: {exc}") from exc
        if not parent.is_dir():
            raise PermissionCheckError(f"Update lock parent is not a directory: {parent}")
        payload = json.dumps(
            {
                "pid": self._pid,
                "created_at": float(self._clock()),
                "token": self._token,
            },
            sort_keys=True,
        ).encode("utf-8")
        for attempt in range(2):
            try:
                fd = os.open(
                    str(self._path),
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                )
            except FileExistsError:
                if attempt == 0 and self._clear_stale_lock():
                    continue
                raise UpdateLockError("Another Nebula update is already in progress.") from None
            except PermissionError as exc:
                raise PermissionCheckError(f"Unable to create update lock: {exc}") from exc
            except OSError as exc:
                raise UpdateLockError(f"Unable to acquire update lock: {exc}") from exc
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                try:
                    self._path.unlink()
                except OSError:
                    pass
                raise UpdateLockError(f"Unable to write update lock: {exc}") from exc
            self._acquired = True
            return
        raise UpdateLockError("Unable to acquire update lock.")

    def release(self) -> None:
        if not self._acquired:
            return
        self._acquired = False
        try:
            raw = self._path.read_text(encoding="utf-8")
            payload = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict) or payload.get("token") != self._token:
            return
        try:
            self._path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass

    def __enter__(self) -> UpdateLock:
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.release()
        return False

    def _clear_stale_lock(self) -> bool:
        try:
            stat = self._path.stat()
        except FileNotFoundError:
            return True
        except OSError as exc:
            raise UpdateLockError(f"Unable to inspect update lock: {exc}") from exc
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("lock payload is not an object")
            lock_pid = payload.get("pid")
            created_at = payload.get("created_at")
            token = payload.get("token")
            if (
                isinstance(lock_pid, bool)
                or not isinstance(lock_pid, int)
                or lock_pid <= 0
                or isinstance(created_at, bool)
                or not isinstance(created_at, (int, float))
                or not math.isfinite(created_at)
                or created_at < 0
                or not isinstance(token, str)
                or not token
            ):
                raise ValueError("lock payload fields are invalid")
            age = self._clock() - float(created_at)
            if self._process_checker(lock_pid) and age <= self._stale_after:
                raise UpdateLockError(
                    f"Another Nebula update is already in progress (pid {lock_pid})."
                )
        except UpdateLockError:
            raise
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            age = self._clock() - stat.st_mtime
            if age <= self._stale_after:
                raise UpdateLockError("Existing update lock is invalid and not stale.") from None
        quarantine = self._path.with_name(
            f".{self._path.name}.stale-{self._token}-{uuid.uuid4().hex}"
        )
        try:
            os.replace(self._path, quarantine)
        except FileNotFoundError:
            return True
        except OSError as exc:
            raise UpdateLockError(f"Unable to recover stale update lock: {exc}") from exc
        try:
            quarantine.unlink()
        except OSError:
            pass
        return True


def _process_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        process_query_limited_information = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(
            process_query_limited_information,
            False,
            int(pid),
        )
        if handle:
            kernel32.CloseHandle(handle)
            return True
        return int(kernel32.GetLastError()) == 5
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _atomic_write_json(path: Path, payload: dict[str, object]) -> None:
    parent = path.parent
    if not parent.is_dir():
        raise UpdateValidationError(f"Journal directory does not exist: {parent}")
    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=".journal-",
            suffix=".tmp",
            dir=str(parent),
        )
    except OSError as exc:
        raise UpdateError(f"Unable to create temporary journal file: {exc}") from exc
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except OSError as exc:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise UpdateError(f"Unable to write update journal: {exc}") from exc


def _validate_absolute_path(value: object, field_name: str) -> None:
    if not isinstance(value, Path):
        raise UpdateValidationError(f"Journal {field_name} must be a Path.")
    if not str(value) or any(ord(char) < 32 or ord(char) == 127 for char in str(value)):
        raise UpdateValidationError(f"Journal {field_name} is invalid.")
    if not value.is_absolute():
        raise UpdateValidationError(f"Journal {field_name} must be an absolute path.")


def _parse_path(value: object, field_name: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise UpdateValidationError(f"Journal {field_name} must be a non-empty path string.")
    return Path(value)


def _parse_optional_path(value: object, field_name: str) -> Path | None:
    if value is None:
        return None
    return _parse_path(value, field_name)


def _require_string(value: object, field_name: str) -> str:
    if not isinstance(value, str):
        raise UpdateValidationError(f"Journal {field_name} must be a string.")
    return value


def _parse_timestamp(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise UpdateValidationError("Journal updated_at is invalid.")
    return float(value)


__all__ = [
    "DEFAULT_STALE_LOCK_SECONDS",
    "JOURNAL_FILENAME_PREFIX",
    "JOURNAL_FILENAME_SUFFIX",
    "JournalRecord",
    "JournalStage",
    "UpdateJournal",
    "UpdateLock",
    "find_pending_journals",
]
