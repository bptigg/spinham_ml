"""Offline-only, restart-safe active-learning job lifecycle.

The providers used by this module are explicitly synthetic. No code in this
module submits a real calculation, interprets uncertainty, or authorizes
production training.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Protocol, TypedDict

import numpy as np

from spinham_ml.data.storage import RecordStore, StorageError, _validate_record
from spinham_ml.dft_backends.base import StructureData
from spinham_ml.schema import Fidelity, Source, SpinHamRecord

_TARGET_MASKS = {
    "zfs_D_matrix": "mask_zfs",
    "hyperfine_elec": "mask_hyperfine",
    "efg_V_matrix": "mask_efg",
    "spin_strain_M": "mask_strain",
}
_JOB_STORE_VERSION = 2
_FAKE_PROVIDER = "synthetic-fake"
_MIGRATED_FINGERPRINT = "migrated-v1-unavailable"
_MAX_INSPECT_LIMIT = 1000
_COLUMNS = {
    "job_id",
    "target",
    "structure",
    "state",
    "attempt",
    "external_id",
    "record",
    "error",
    "reason",
    "retry_at",
    "retry_policy",
    "decision_fingerprint",
    "executor_fingerprint",
    "parser_fingerprint",
    "target_fingerprint",
    "config_fingerprint",
    "policy_fingerprint",
    "provider",
}


class _StructureMapping(TypedDict):
    structure_id: str
    atomic_numbers: list[int]
    positions: list[list[float]]
    cell: list[list[float]] | None
    is_periodic: bool
    charge: int
    spin_multiplicity: int
    defect_center: list[float]
    provenance: dict[str, str]


class ActiveLearningError(ValueError):
    """An invalid offline request or job transition."""


class JobState(str, Enum):
    PLANNED = "planned"
    SUBMITTED = "submitted"
    COMPLETED = "completed"
    VALIDATED = "validated"
    APPEND_PENDING = "append_pending"
    APPENDED = "appended"
    TRAINED = "trained"
    FAILED = "failed"
    TERMINAL_FAILED = "terminal_failed"
    DUPLICATE = "duplicate"


@dataclass(frozen=True)
class RetryPolicy:
    """Finite failure policy. Backoff doubles up to ``max_backoff_seconds``."""

    max_retries: int = 2
    base_backoff_seconds: float = 30.0
    max_backoff_seconds: float = 300.0

    def __post_init__(self) -> None:
        if (
            not isinstance(self.max_retries, int)
            or isinstance(self.max_retries, bool)
            or self.max_retries < 0
        ):
            raise ValueError("max_retries must be a non-negative integer")
        if (
            not isinstance(self.base_backoff_seconds, (int, float))
            or isinstance(self.base_backoff_seconds, bool)
            or self.base_backoff_seconds < 0
        ):
            raise ValueError("base_backoff_seconds must be non-negative")
        if (
            not isinstance(self.max_backoff_seconds, (int, float))
            or isinstance(self.max_backoff_seconds, bool)
            or self.max_backoff_seconds < self.base_backoff_seconds
        ):
            raise ValueError(
                "max_backoff_seconds must be at least base_backoff_seconds"
            )

    def delay(self, attempt: int) -> float:
        return min(
            float(self.max_backoff_seconds),
            float(self.base_backoff_seconds) * (2**attempt),
        )


@dataclass(frozen=True)
class OfflineJob:
    job_id: str
    target: str
    structure: StructureData
    state: JobState
    attempt: int
    external_id: str | None
    record_id: str | None
    error: str | None
    reason: str = ""
    retry_at: float | None = None
    decision_fingerprint: str | None = None
    executor_fingerprint: str | None = None
    parser_fingerprint: str | None = None
    target_fingerprint: str | None = None
    config_fingerprint: str | None = None
    policy_fingerprint: str | None = None
    provider: str = _FAKE_PROVIDER


class SimulatedDecision(Protocol):
    """A test decision, not a calibrated uncertainty provider."""

    def select(self, structure: StructureData, target: str) -> bool: ...


class SimulatedExecutor(Protocol):
    """Idempotent submit, parse, and training operations for a synthetic fake."""

    def submit(self, job: OfflineJob) -> str: ...

    def parse(self, job: OfflineJob) -> SpinHamRecord: ...

    def fine_tune(self, job: OfflineJob, record: SpinHamRecord) -> None: ...


class ActiveLearningOrchestrator:
    """Persist an explicitly synthetic lifecycle in a local SQLite store.

    The concurrent-writer policy is strict: a SQLite ``BEGIN IMMEDIATE``
    transaction is held across every state transition and provider side effect.
    A second writer receives an explicit conflict error. Provider operations
    must therefore be idempotent by job ID and attempt.
    """

    def __init__(
        self,
        path: str | Path,
        records: RecordStore,
        *,
        config: Mapping[str, object] | None = None,
        retry_policy: RetryPolicy | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path)
        self.records = records
        self.retry_policy = retry_policy or RetryPolicy()
        self.config_fingerprint = _fingerprint(
            {} if config is None else dict(config)
        )
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._initialize_store()
        except sqlite3.DatabaseError as exc:
            raise ActiveLearningError(
                f"corrupt job store {self.path}: {exc}"
            ) from exc

    def plan(
        self,
        structure: StructureData,
        target: str,
        decision: SimulatedDecision,
    ) -> OfflineJob | None:
        """Create at most one job for an exact ordered geometry and target."""
        if target not in _TARGET_MASKS:
            raise ActiveLearningError(f"unsupported target {target!r}")
        candidate = _structure_dict(structure)
        _geometry_record(candidate)
        selected = decision.select(_structure_from_dict(candidate), target)
        if not isinstance(selected, bool):
            raise ActiveLearningError("simulated decision must return a bool")
        if not selected:
            return None
        key = _geometry_key(candidate, target)
        decision_fp = _component_fingerprint(decision)
        policy_fp = _fingerprint(asdict(self.retry_policy))
        target_fp = _fingerprint(target)
        with self._connect(write=True) as db:
            db.execute(
                """INSERT OR IGNORE INTO jobs (
                    job_id, target, structure, state, attempt, reason,
                    retry_policy, decision_fingerprint, target_fingerprint,
                    config_fingerprint, policy_fingerprint, provider
                ) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    key,
                    target,
                    _json(candidate),
                    JobState.PLANNED.value,
                    "synthetic decision selected calculation",
                    _json(asdict(self.retry_policy)),
                    decision_fp,
                    target_fp,
                    self.config_fingerprint,
                    policy_fp,
                    _FAKE_PROVIDER,
                ),
            )
            job = self._get_job(db, key)
            if (
                job.decision_fingerprint != decision_fp
                or job.target_fingerprint != target_fp
                or job.config_fingerprint != self.config_fingerprint
                or job.policy_fingerprint != policy_fp
                or job.provider != _FAKE_PROVIDER
            ):
                raise ActiveLearningError(
                    "job deduplication conflicts with persisted "
                    "decision/config/target/policy fingerprints"
                )
            return job

    def get(self, job_id: str) -> OfflineJob:
        with self._connect() as db:
            return self._get_job(db, job_id)

    def inspect(
        self,
        job_id: str | None = None,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return a bounded, JSON-safe view for operators."""
        limit = _bounded_limit(limit)
        with self._connect() as db:
            if job_id is not None:
                rows = [self._get_row(db, job_id)]
            else:
                rows = list(
                    db.execute(
                        "SELECT * FROM jobs ORDER BY rowid DESC LIMIT ?", (limit,)
                    )
                )
        result: list[dict[str, Any]] = []
        for row in rows:
            try:
                result.append(_inspection_row(row))
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                result.append(
                    {
                        "job_id": str(row["job_id"]),
                        "state": "corrupt",
                        "reason": f"corrupt job row: {exc}",
                    }
                )
        return result

    def submit(self, job_id: str, executor: SimulatedExecutor) -> OfflineJob:
        executor_fp = _component_fingerprint(executor)
        with self._connect(write=True) as db:
            job = self._get_job(db, job_id)
            _require_available_fingerprints(job)
            if job.state is JobState.SUBMITTED:
                _require_fingerprint(job, "executor", executor_fp)
                return job
            if job.state is not JobState.PLANNED:
                raise ActiveLearningError(
                    f"expected planned job, got {job.state.value}"
                )
            external_id = executor.submit(job)
            if not isinstance(external_id, str) or not external_id.strip():
                raise ActiveLearningError(
                    "simulated executor returned an invalid job ID"
                )
            self._transition(
                db,
                job,
                JobState.SUBMITTED,
                "synthetic fake provider accepted attempt",
                external_id=external_id,
                executor_fingerprint=executor_fp,
            )
            return self._get_job(db, job_id)

    def complete(
        self,
        job_id: str,
        *,
        attempt: int,
        external_id: str,
        successful: bool,
        error: str = "",
    ) -> OfflineJob:
        """Record a synthetic completion and enforce the persisted retry policy."""
        with self._connect(write=True) as db:
            job = self._expect(db, job_id, JobState.SUBMITTED)
            if (
                not isinstance(attempt, int)
                or isinstance(attempt, bool)
                or attempt != job.attempt
                or external_id != job.external_id
            ):
                raise ActiveLearningError(
                    "completion does not match the current attempt"
                )
            if not isinstance(successful, bool):
                raise ActiveLearningError("successful must be a bool")
            if successful:
                if error:
                    raise ActiveLearningError(
                        "a successful job cannot have an error"
                    )
                self._transition(
                    db,
                    job,
                    JobState.COMPLETED,
                    "synthetic fake provider reported success",
                )
            else:
                if not isinstance(error, str) or not error.strip():
                    raise ActiveLearningError("failed jobs require an error")
                policy = self._policy(db, job)
                terminal = attempt >= policy.max_retries
                retry_at = (
                    None
                    if terminal
                    else self.clock() + policy.delay(attempt)
                )
                reason = (
                    f"terminal failure: retry limit reached ({attempt}/"
                    f"{policy.max_retries})"
                    if terminal
                    else f"retryable failure; cooldown before retry: {error}"
                )
                self._transition(
                    db,
                    job,
                    JobState.TERMINAL_FAILED
                    if terminal
                    else JobState.FAILED,
                    reason,
                    error=error,
                    retry_at=retry_at,
                )
            return self._get_job(db, job_id)

    def retry(self, job_id: str) -> OfflineJob:
        with self._connect(write=True) as db:
            job = self._get_job(db, job_id)
            _require_available_fingerprints(job)
            if job.state is JobState.TERMINAL_FAILED:
                raise ActiveLearningError("retry limit is exhausted")
            if job.state is not JobState.FAILED:
                raise ActiveLearningError(
                    f"expected failed job, got {job.state.value}"
                )
            if job.retry_at is None:
                raise ActiveLearningError("failed job has no cooldown deadline")
            if self.clock() < job.retry_at:
                raise ActiveLearningError("retry cooldown has not elapsed")
            self._transition(
                db,
                job,
                JobState.PLANNED,
                "retry approved after cooldown",
                attempt=job.attempt + 1,
                external_id=None,
                error=None,
                retry_at=None,
            )
            return self._get_job(db, job_id)

    def parse(self, job_id: str, executor: SimulatedExecutor) -> OfflineJob:
        executor_fp = _component_fingerprint(executor)
        parser_fp = _component_method_fingerprint(executor, "parse")
        with self._connect(write=True) as db:
            job = self._get_job(db, job_id)
            _require_available_fingerprints(job)
            if job.state is JobState.VALIDATED:
                _require_fingerprint(job, "executor", executor_fp)
                _require_fingerprint(job, "parser", parser_fp)
                return job
            if job.state is not JobState.COMPLETED:
                raise ActiveLearningError(
                    f"expected completed job, got {job.state.value}"
                )
            _require_fingerprint(job, "executor", executor_fp)
            parsed = executor.parse(job)
            if not isinstance(parsed, SpinHamRecord):
                raise ActiveLearningError("parser must return a SpinHamRecord")
            record = SpinHamRecord.from_numpy_dict(parsed.to_numpy_dict())
            if record.provenance.get("job_id") != job.job_id:
                raise ActiveLearningError(
                    "record provenance job_id does not match the completed job"
                )
            if record.provenance.get("attempt") != str(job.attempt):
                raise ActiveLearningError(
                    "record provenance attempt does not match the completed job"
                )
            record.provenance = {
                **record.provenance,
                "provider": _FAKE_PROVIDER,
                "provider_class": type(executor).__module__
                + "."
                + type(executor).__qualname__,
                "job_id": job.job_id,
                "attempt": str(job.attempt),
                "executor_fingerprint": executor_fp,
                "parser_fingerprint": parser_fp,
                "target_fingerprint": job.target_fingerprint or "",
                "config_fingerprint": job.config_fingerprint or "",
                "policy_fingerprint": job.policy_fingerprint or "",
                "decision_fingerprint": job.decision_fingerprint or "",
            }
            try:
                _validate_record(record)
            except StorageError as exc:
                raise ActiveLearningError(f"record cannot be stored: {exc}") from exc
            _validate_result(job, record)
            self._transition(
                db,
                job,
                JobState.VALIDATED,
                "synthetic result passed target and geometry validation",
                record=_json(_record_dict(record)),
                parser_fingerprint=parser_fp,
            )
            return self._get_job(db, job_id)

    def append(self, job_id: str) -> OfflineJob:
        with self._connect(write=True) as db:
            job = self._get_job(db, job_id)
            if job.state in {
                JobState.APPENDED,
                JobState.TRAINED,
                JobState.DUPLICATE,
            }:
                return job
            if job.state not in {JobState.VALIDATED, JobState.APPEND_PENDING}:
                raise ActiveLearningError(
                    f"cannot append a job in state {job.state.value}"
                )
            record = self._record_from_db(db, job_id)
            if job.state is JobState.VALIDATED:
                existing = self._existing_record(record.record_id)
                if existing is not None:
                    if not existing.equivalent(record, rtol=0.0, atol=0.0):
                        raise ActiveLearningError(
                            "record_id already exists with different contents"
                        )
                    self._transition(
                        db,
                        job,
                        JobState.DUPLICATE,
                        "equivalent record already present; append deduplicated",
                    )
                    return self._get_job(db, job_id)
                self._transition(
                    db,
                    job,
                    JobState.APPEND_PENDING,
                    "durable append intent recorded",
                )
                db.commit()
                self._begin_write(db)
                job = self._get_job(db, job_id)
            existing = self._existing_record(record.record_id)
            if existing is not None:
                if not existing.equivalent(record, rtol=0.0, atol=0.0):
                    raise ActiveLearningError(
                        "pending append conflicts with stored record"
                    )
            else:
                self.records.append(record)
            self._transition(
                db,
                job,
                JobState.APPENDED,
                "validated synthetic record durably present",
            )
            return self._get_job(db, job_id)

    def fine_tune(self, job_id: str, executor: SimulatedExecutor) -> OfflineJob:
        executor_fp = _component_fingerprint(executor)
        with self._connect(write=True) as db:
            job = self._get_job(db, job_id)
            _require_available_fingerprints(job)
            if job.state is JobState.TRAINED:
                _require_fingerprint(job, "executor", executor_fp)
                return job
            if job.state is not JobState.APPENDED:
                raise ActiveLearningError(
                    f"expected appended job, got {job.state.value}"
                )
            _require_fingerprint(job, "executor", executor_fp)
            record = self._record_from_db(db, job_id)
            stored = self._existing_record(record.record_id)
            if stored is None or not stored.equivalent(
                record, rtol=0.0, atol=0.0
            ):
                raise ActiveLearningError(
                    "stored record conflicts with validated result"
                )
            executor.fine_tune(job, record)
            self._transition(
                db,
                job,
                JobState.TRAINED,
                "idempotent synthetic fine-tune operation completed",
            )
            return self._get_job(db, job_id)

    def mark_external_unknown(self, job_id: str, reason: str) -> OfflineJob:
        """Record operator-visible uncertainty without inventing external state."""
        if not isinstance(reason, str) or not reason.strip():
            raise ActiveLearningError("unknown-state reason must be non-empty")
        with self._connect(write=True) as db:
            job = self._expect(db, job_id, JobState.SUBMITTED)
            self._set_reason(
                db,
                job,
                f"external state unknown: {reason}",
            )
            return self._get_job(db, job_id)

    def recover(
        self, *, limit: int = 100
    ) -> list[dict[str, str]]:
        """Boundedly repair append interruptions and report unrecoverable rows."""
        limit = _bounded_limit(limit)
        report: list[dict[str, str]] = []
        with self._connect(write=True) as db:
            rows = list(
                db.execute(
                    """SELECT * FROM jobs
                       WHERE state IN (?, ?, ?, ?)
                       ORDER BY rowid LIMIT ?""",
                    (
                        JobState.APPEND_PENDING.value,
                        JobState.APPENDED.value,
                        JobState.TRAINED.value,
                        JobState.SUBMITTED.value,
                        limit,
                    ),
                )
            )
            for row in rows:
                try:
                    job = _job_from_row(row)
                except (
                    json.JSONDecodeError,
                    KeyError,
                    TypeError,
                    ValueError,
                ) as exc:
                    report.append(
                        {
                            "job_id": str(row["job_id"]),
                            "action": "corrupt",
                            "detail": f"corrupt job row: {exc}",
                        }
                    )
                    continue
                if job.state is JobState.SUBMITTED:
                    report.append(
                        {
                            "job_id": job.job_id,
                            "action": "inspect",
                            "detail": "external state is unknown",
                        }
                    )
                    continue
                try:
                    record = self._record_from_db(db, job.job_id)
                    stored = self._existing_record(record.record_id)
                    if stored is None:
                        if job.state is JobState.APPEND_PENDING:
                            self._transition(
                                db,
                                job,
                                JobState.VALIDATED,
                                "recovery found no append side effect",
                            )
                            action = "reopened-for-append"
                        else:
                            action = "corrupt-missing-record"
                    elif not stored.equivalent(record, rtol=0.0, atol=0.0):
                        action = "corrupt-record-conflict"
                    elif job.state is JobState.APPEND_PENDING:
                        self._transition(
                            db,
                            job,
                            JobState.APPENDED,
                            "recovery verified interrupted append side effect",
                        )
                        action = "completed-append"
                    else:
                        action = "verified"
                except (ActiveLearningError, StorageError, ValueError) as exc:
                    action = f"corrupt:{exc}"
                report.append(
                    {
                        "job_id": job.job_id,
                        "action": action,
                        "detail": job.reason,
                    }
                )
        return report

    @contextmanager
    def _connect(
        self, *, write: bool = False
    ) -> Generator[sqlite3.Connection, None, None]:
        db = sqlite3.connect(self.path, timeout=0.0, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            if write:
                self._begin_write(db)
            yield db
            if write:
                db.commit()
        except Exception:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _begin_write(db: sqlite3.Connection) -> None:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower():
                raise ActiveLearningError(
                    "job store is busy; concurrent writers are forbidden"
                ) from exc
            raise

    def _initialize_store(self) -> None:
        with self._connect(write=True) as db:
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version not in (0, 1, _JOB_STORE_VERSION):
                raise ActiveLearningError(
                    f"unsupported job store version {version}; expected "
                    f"{_JOB_STORE_VERSION} or migratable version 1. "
                    "Restore a compatible job-store backup or export jobs "
                    "through a supported migration."
                )
            existing = db.execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type = 'table' AND name = 'jobs'"
            ).fetchone()
            if version == 0 and existing:
                raise ActiveLearningError(
                    "unversioned job store cannot be opened"
                )
            if version == 1 and not existing:
                raise ActiveLearningError(
                    "version 1 job store is missing the jobs table"
                )
            if version == _JOB_STORE_VERSION:
                required = {"jobs", "job_transitions"}
                tables = {
                    str(row["name"])
                    for row in db.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                missing = sorted(required - tables)
                if missing:
                    raise ActiveLearningError(
                        "version 2 job store is missing required tables: "
                        f"{missing}"
                    )
            if version in (0, _JOB_STORE_VERSION):
                db.execute(
                    """CREATE TABLE IF NOT EXISTS jobs (
                        job_id TEXT PRIMARY KEY, target TEXT NOT NULL,
                        structure TEXT NOT NULL, state TEXT NOT NULL,
                        attempt INTEGER NOT NULL, external_id TEXT,
                        record TEXT, error TEXT, reason TEXT NOT NULL DEFAULT '',
                        retry_at REAL, retry_policy TEXT NOT NULL DEFAULT '{}',
                        decision_fingerprint TEXT,
                        executor_fingerprint TEXT,
                        parser_fingerprint TEXT,
                        target_fingerprint TEXT,
                        config_fingerprint TEXT,
                        policy_fingerprint TEXT,
                        provider TEXT NOT NULL DEFAULT 'synthetic-fake'
                    )"""
                )
            if version == 1:
                self._migrate_v1(db)
            if version != _JOB_STORE_VERSION:
                db.execute(f"PRAGMA user_version = {_JOB_STORE_VERSION}")
            columns = {
                row["name"] for row in db.execute("PRAGMA table_info(jobs)")
            }
            if columns != _COLUMNS:
                missing = sorted(_COLUMNS - columns)
                extra = sorted(columns - _COLUMNS)
                raise ActiveLearningError(
                    f"corrupt job store schema; missing={missing}, extra={extra}"
                )
            db.execute(
                """CREATE TABLE IF NOT EXISTS job_transitions (
                    sequence INTEGER PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    attempt INTEGER NOT NULL,
                    from_state TEXT NOT NULL,
                    to_state TEXT NOT NULL,
                    reason TEXT NOT NULL
                )"""
            )

    @staticmethod
    def _migrate_v1(db: sqlite3.Connection) -> None:
        additions = {
            "reason": "TEXT NOT NULL DEFAULT ''",
            "retry_at": "REAL",
            "retry_policy": "TEXT NOT NULL DEFAULT '{}'",
            "decision_fingerprint": "TEXT",
            "executor_fingerprint": "TEXT",
            "parser_fingerprint": "TEXT",
            "target_fingerprint": "TEXT",
            "config_fingerprint": "TEXT",
            "policy_fingerprint": "TEXT",
            "provider": "TEXT NOT NULL DEFAULT 'synthetic-fake'",
        }
        for name, declaration in additions.items():
            db.execute(f"ALTER TABLE jobs ADD COLUMN {name} {declaration}")
        db.execute(
            """UPDATE jobs SET
                   reason = CASE WHEN error IS NULL
                       THEN 'migrated from job store version 1'
                       ELSE error END,
                   retry_policy = ?,
                   provider = 'synthetic-fake',
                   decision_fingerprint =
                       COALESCE(decision_fingerprint, ?),
                   executor_fingerprint =
                       COALESCE(executor_fingerprint, ?),
                   parser_fingerprint =
                       COALESCE(parser_fingerprint, ?),
                   target_fingerprint =
                       COALESCE(target_fingerprint, ?),
                   config_fingerprint =
                       COALESCE(config_fingerprint, ?),
                   policy_fingerprint =
                       COALESCE(policy_fingerprint, ?)
               WHERE reason = ''""",
            (
                _json(asdict(RetryPolicy())),
                *([_MIGRATED_FINGERPRINT] * 6),
            ),
        )

    def _get_row(self, db: sqlite3.Connection, job_id: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        if row is None:
            raise ActiveLearningError(f"unknown job {job_id!r}")
        return row

    def _get_job(self, db: sqlite3.Connection, job_id: str) -> OfflineJob:
        try:
            return _job_from_row(self._get_row(db, job_id))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ActiveLearningError(
                f"corrupt job store row for {job_id!r}: {exc}"
            ) from exc

    def _expect(
        self, db: sqlite3.Connection, job_id: str, state: JobState
    ) -> OfflineJob:
        job = self._get_job(db, job_id)
        if job.state is not state:
            raise ActiveLearningError(
                f"expected {state.value} job, got {job.state.value}"
            )
        return job

    def _record_from_db(
        self, db: sqlite3.Connection, job_id: str
    ) -> SpinHamRecord:
        row = self._get_row(db, job_id)
        if row["record"] is None:
            raise ActiveLearningError("job has no validated record")
        try:
            return SpinHamRecord.from_numpy_dict(json.loads(row["record"]))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ActiveLearningError(
                f"job has corrupt validated record: {exc}"
            ) from exc

    def _existing_record(self, record_id: str) -> SpinHamRecord | None:
        if not self.records.path.exists():
            return None
        try:
            return self.records.get(record_id)
        except KeyError:
            return None

    def _policy(
        self, db: sqlite3.Connection, job: OfflineJob
    ) -> RetryPolicy:
        row = self._get_row(db, job.job_id)
        try:
            value = json.loads(row["retry_policy"])
            return RetryPolicy(**value)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ActiveLearningError("corrupt persisted retry policy") from exc

    def _transition(
        self,
        db: sqlite3.Connection,
        job: OfflineJob,
        state: JobState,
        reason: str,
        **updates: object,
    ) -> None:
        fields = {"state": state.value, "reason": reason, **updates}
        assignments = ", ".join(f"{key} = ?" for key in fields)
        changed = db.execute(
            f"UPDATE jobs SET {assignments} WHERE job_id = ? AND state = ? "
            "AND attempt = ?",
            (*fields.values(), job.job_id, job.state.value, job.attempt),
        ).rowcount
        if changed != 1:
            raise ActiveLearningError("job changed during transition")
        db.execute(
            """INSERT INTO job_transitions (
                   job_id, timestamp, attempt, from_state, to_state, reason
               ) VALUES (?, ?, ?, ?, ?, ?)""",
            (
                job.job_id,
                self.clock(),
                job.attempt,
                job.state.value,
                state.value,
                reason,
            ),
        )

    def _set_reason(
        self, db: sqlite3.Connection, job: OfflineJob, reason: str
    ) -> None:
        changed = db.execute(
            "UPDATE jobs SET reason = ? "
            "WHERE job_id = ? AND state = ? AND attempt = ?",
            (reason, job.job_id, job.state.value, job.attempt),
        ).rowcount
        if changed != 1:
            raise ActiveLearningError("job changed while recording reason")


def _bounded_limit(limit: int) -> int:
    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or not 1 <= limit <= _MAX_INSPECT_LIMIT
    ):
        raise ActiveLearningError(
            f"limit must be between 1 and {_MAX_INSPECT_LIMIT}"
        )
    return limit


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _fingerprint(value: object) -> str:
    return hashlib.sha256(_json(_fingerprint_value(value)).encode()).hexdigest()


def _fingerprint_value(value: object) -> object:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {
            str(key): _fingerprint_value(item)
            for key, item in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_fingerprint_value(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def _component_fingerprint(component: object) -> str:
    explicit = getattr(component, "fingerprint", None)
    if callable(explicit):
        explicit = explicit()
    if explicit is not None and not isinstance(explicit, str):
        explicit = _fingerprint(explicit)
    state = getattr(component, "__dict__", {})
    payload = {
        "component": f"{type(component).__module__}.{type(component).__qualname__}",
        "fingerprint": explicit,
        "configuration": {
            key: value
            for key, value in state.items()
            if not isinstance(value, (set, list))
            and not key.startswith("_runtime")
            and key
            not in {
                "submissions",
                "parsed_jobs",
                "trainings",
                "result",
                "raise_after_training",
            }
        },
    }
    return _fingerprint(payload)


def _component_method_fingerprint(component: object, method: str) -> str:
    value = getattr(component, "parse_fingerprint", None)
    if callable(value):
        value = value()
    if value is None:
        function = getattr(type(component), method)
        try:
            value = function.__code__.co_code.hex()
        except AttributeError:
            value = f"{type(component).__module__}.{type(component).__qualname__}"
    return _fingerprint({"method": method, "implementation": value})


def _require_fingerprint(
    job: OfflineJob, kind: str, actual: str
) -> None:
    expected = getattr(job, f"{kind}_fingerprint")
    if expected != actual:
        raise ActiveLearningError(
            f"{kind} fingerprint does not match the persisted job"
        )


def _require_available_fingerprints(job: OfflineJob) -> None:
    fingerprints = (
        job.decision_fingerprint,
        job.executor_fingerprint,
        job.parser_fingerprint,
        job.target_fingerprint,
        job.config_fingerprint,
        job.policy_fingerprint,
    )
    if _MIGRATED_FINGERPRINT in fingerprints:
        raise ActiveLearningError(
            "migrated v1 fingerprints are unavailable; job cannot be resumed"
        )


def _structure_dict(structure: StructureData) -> _StructureMapping:
    return {
        "structure_id": structure.structure_id,
        "atomic_numbers": structure.atomic_numbers.tolist(),
        "positions": structure.positions.tolist(),
        "cell": None if structure.cell is None else structure.cell.tolist(),
        "is_periodic": structure.is_periodic,
        "charge": structure.charge,
        "spin_multiplicity": structure.spin_multiplicity,
        "defect_center": structure.defect_center.tolist(),
        "provenance": dict(structure.provenance),
    }


def _structure_from_dict(value: _StructureMapping) -> StructureData:
    return StructureData(
        structure_id=value["structure_id"],
        atomic_numbers=np.asarray(value["atomic_numbers"], dtype=np.int64),
        positions=np.asarray(value["positions"], dtype=np.float64),
        cell=None
        if value["cell"] is None
        else np.asarray(value["cell"], dtype=np.float64),
        is_periodic=value["is_periodic"],
        charge=value["charge"],
        spin_multiplicity=value["spin_multiplicity"],
        defect_center=np.asarray(value["defect_center"], dtype=np.float64),
        provenance=dict(value["provenance"]),
    )


def _geometry_record(value: _StructureMapping) -> SpinHamRecord:
    structure = _structure_from_dict(value)
    return SpinHamRecord(
        record_id="candidate",
        source=Source.SYNTHETIC,
        fidelity=Fidelity.HIGH,
        structure_id=structure.structure_id,
        atomic_numbers=structure.atomic_numbers,
        positions=structure.positions,
        cell=structure.cell,
        is_periodic=structure.is_periodic,
        charge=structure.charge,
        spin_multiplicity=structure.spin_multiplicity,
        defect_center=structure.defect_center,
        provenance=structure.provenance,
    )


def _geometry_key(structure: _StructureMapping, target: str) -> str:
    geometry = {
        key: value
        for key, value in structure.items()
        if key not in {"structure_id", "provenance"}
    }
    payload = _json({"geometry": _normalize_zero(geometry), "target": target})
    return hashlib.sha256(payload.encode()).hexdigest()


def _normalize_zero(value: object) -> object:
    if isinstance(value, float) and value == 0:
        return 0.0
    if isinstance(value, list):
        return [_normalize_zero(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalize_zero(item) for key, item in value.items()}
    return value


def _record_dict(record: SpinHamRecord) -> dict[str, object]:
    return {
        key: value.tolist() if isinstance(value, np.ndarray) else value
        for key, value in record.to_numpy_dict().items()
    }


def _job_from_row(row: sqlite3.Row) -> OfflineJob:
    record = None if row["record"] is None else json.loads(row["record"])
    return OfflineJob(
        job_id=row["job_id"],
        target=row["target"],
        structure=_structure_from_dict(json.loads(row["structure"])),
        state=JobState(row["state"]),
        attempt=row["attempt"],
        external_id=row["external_id"],
        record_id=None if record is None else record["record_id"],
        error=row["error"],
        reason=row["reason"] or "",
        retry_at=row["retry_at"],
        decision_fingerprint=row["decision_fingerprint"],
        executor_fingerprint=row["executor_fingerprint"],
        parser_fingerprint=row["parser_fingerprint"],
        target_fingerprint=row["target_fingerprint"],
        config_fingerprint=row["config_fingerprint"],
        policy_fingerprint=row["policy_fingerprint"],
        provider=row["provider"],
    )


def _inspection_row(row: sqlite3.Row) -> dict[str, Any]:
    job = _job_from_row(row)
    result = {
        "job_id": job.job_id,
        "target": job.target,
        "state": job.state.value,
        "attempt": job.attempt,
        "external_id": job.external_id,
        "record_id": job.record_id,
        "error": job.error,
        "reason": job.reason,
        "retry_at": job.retry_at,
        "provider": job.provider,
        "fingerprints": {
            "decision": job.decision_fingerprint,
            "executor": job.executor_fingerprint,
            "parser": job.parser_fingerprint,
            "target": job.target_fingerprint,
            "config": job.config_fingerprint,
            "policy": job.policy_fingerprint,
        },
    }
    return result


def _validate_result(job: OfflineJob, record: SpinHamRecord) -> None:
    if job.provider != _FAKE_PROVIDER:
        raise ActiveLearningError(
            "only the visibly synthetic fake provider is accepted"
        )
    if record.source is not Source.SYNTHETIC or record.fidelity is not Fidelity.HIGH:
        raise ActiveLearningError(
            "offline results must be synthetic high-fidelity records"
        )
    if record.provenance.get("provider") != _FAKE_PROVIDER:
        raise ActiveLearningError(
            "record provenance must identify the synthetic fake provider"
        )
    if record.provenance.get("job_id") != job.job_id:
        raise ActiveLearningError(
            "record provenance job_id does not match the completed job"
        )
    if record.provenance.get("attempt") != str(job.attempt):
        raise ActiveLearningError(
            "record provenance attempt does not match the completed job"
        )
    if not getattr(record, _TARGET_MASKS[job.target]):
        raise ActiveLearningError("record does not contain the requested target")
    structure = _structure_dict(job.structure)
    if record.structure_id != job.structure.structure_id:
        raise ActiveLearningError("record structure_id does not match the candidate")
    geometry = _geometry_record(structure)
    for field in (
        "atomic_numbers",
        "positions",
        "cell",
        "is_periodic",
        "charge",
        "spin_multiplicity",
        "defect_center",
    ):
        if not np.array_equal(getattr(record, field), getattr(geometry, field)):
            raise ActiveLearningError(f"record {field} does not match the candidate")
