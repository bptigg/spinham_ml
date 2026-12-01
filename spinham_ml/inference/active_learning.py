"""Offline-only active-learning job lifecycle.

The decision and execution providers supplied here are simulations. This module
does not interpret ensemble variance or authorize real calculations.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol, TypedDict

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
_JOB_STORE_VERSION = 1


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
    DUPLICATE = "duplicate"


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


class SimulatedDecision(Protocol):
    """A test decision, not a calibrated uncertainty provider."""

    def select(self, structure: StructureData, target: str) -> bool: ...


class SimulatedExecutor(Protocol):
    """All methods must be idempotent for a given job and attempt."""

    def submit(self, job: OfflineJob) -> str: ...

    def parse(self, job: OfflineJob) -> SpinHamRecord: ...

    def fine_tune(self, job: OfflineJob, record: SpinHamRecord) -> None: ...


class ActiveLearningOrchestrator:
    """Persist an explicitly simulated lifecycle in SQLite.

    Use one writer for this database and its RecordStore. External side effects
    must be idempotent across retries with the same job ID and attempt. This
    offline scaffold is not a real scheduler or calibrated acquisition policy.
    """

    def __init__(self, path: str | Path, records: RecordStore) -> None:
        self.path = Path(path)
        self.records = records
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, _JOB_STORE_VERSION):
                raise ActiveLearningError(f"unsupported job store version {version}")
            if version == 0:
                existing = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'jobs'"
                ).fetchone()
                if existing:
                    raise ActiveLearningError("unversioned job store cannot be opened")
            db.execute(
                """CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY, target TEXT NOT NULL,
                    structure TEXT NOT NULL, state TEXT NOT NULL,
                    attempt INTEGER NOT NULL, external_id TEXT,
                    record TEXT, error TEXT
                )"""
            )
            if version == 0:
                db.execute(f"PRAGMA user_version = {_JOB_STORE_VERSION}")

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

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
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO jobs "
                "(job_id, target, structure, state, attempt) VALUES (?, ?, ?, ?, 0)",
                (key, target, _json(candidate), JobState.PLANNED.value),
            )
        return self.get(key)

    def get(self, job_id: str) -> OfflineJob:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        if row is None:
            raise ActiveLearningError(f"unknown job {job_id!r}")
        return _job_from_row(row)

    def submit(self, job_id: str, executor: SimulatedExecutor) -> OfflineJob:
        job = self._expect(job_id, JobState.PLANNED)
        external_id = executor.submit(job)
        if not isinstance(external_id, str) or not external_id.strip():
            raise ActiveLearningError("simulated executor returned an invalid job ID")
        self._transition(job, JobState.SUBMITTED, external_id=external_id)
        return self.get(job_id)

    def complete(
        self,
        job_id: str,
        *,
        attempt: int,
        external_id: str,
        successful: bool,
        error: str = "",
    ) -> OfflineJob:
        """Record a simulated completion; incomplete jobs remain submitted."""
        job = self._expect(job_id, JobState.SUBMITTED)
        if (
            not isinstance(attempt, int)
            or isinstance(attempt, bool)
            or attempt != job.attempt
            or external_id != job.external_id
        ):
            raise ActiveLearningError("completion does not match the current attempt")
        if not isinstance(successful, bool):
            raise ActiveLearningError("successful must be a bool")
        if successful:
            if error:
                raise ActiveLearningError("a successful job cannot have an error")
            self._transition(job, JobState.COMPLETED)
        else:
            if not isinstance(error, str) or not error.strip():
                raise ActiveLearningError("failed jobs require an error")
            self._transition(job, JobState.FAILED, error=error)
        return self.get(job_id)

    def retry(self, job_id: str) -> OfflineJob:
        job = self._expect(job_id, JobState.FAILED)
        self._transition(
            job, JobState.PLANNED, attempt=job.attempt + 1, external_id=None, error=None
        )
        return self.get(job_id)

    def parse(self, job_id: str, executor: SimulatedExecutor) -> OfflineJob:
        job = self._expect(job_id, JobState.COMPLETED)
        parsed = executor.parse(job)
        if not isinstance(parsed, SpinHamRecord):
            raise ActiveLearningError("parser must return a SpinHamRecord")
        record = SpinHamRecord.from_numpy_dict(parsed.to_numpy_dict())
        try:
            _validate_record(record)
        except StorageError as exc:
            raise ActiveLearningError(f"record cannot be stored: {exc}") from exc
        _validate_result(job, record)
        self._transition(job, JobState.VALIDATED, record=_json(_record_dict(record)))
        return self.get(job_id)

    def append(self, job_id: str) -> OfflineJob:
        job = self.get(job_id)
        if job.state not in {JobState.VALIDATED, JobState.APPEND_PENDING}:
            raise ActiveLearningError(f"cannot append a job in state {job.state.value}")
        record = self._record(job_id)
        if job.state is JobState.VALIDATED:
            if (
                self.records.path.exists()
                and record.record_id in self.records.record_ids()
            ):
                existing = self.records.get(record.record_id)
                if not existing.equivalent(record, rtol=0.0, atol=0.0):
                    raise ActiveLearningError(
                        "record_id already exists with different contents"
                    )
                self._transition(job, JobState.DUPLICATE)
                return self.get(job_id)
            self._transition(job, JobState.APPEND_PENDING)
            job = self.get(job_id)
        if self.records.path.exists() and record.record_id in self.records.record_ids():
            existing = self.records.get(record.record_id)
            if not existing.equivalent(record, rtol=0.0, atol=0.0):
                raise ActiveLearningError("pending append conflicts with stored record")
        else:
            self.records.append(record)
        self._transition(job, JobState.APPENDED)
        return self.get(job_id)

    def fine_tune(self, job_id: str, executor: SimulatedExecutor) -> OfflineJob:
        job = self._expect(job_id, JobState.APPENDED)
        record = self._record(job_id)
        if not self.records.get(record.record_id).equivalent(
            record, rtol=0.0, atol=0.0
        ):
            raise ActiveLearningError(
                "stored record no longer matches validated result"
            )
        executor.fine_tune(job, record)
        self._transition(job, JobState.TRAINED)
        return self.get(job_id)

    def _record(self, job_id: str) -> SpinHamRecord:
        with self._connect() as db:
            row = db.execute(
                "SELECT record FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        if row is None or row["record"] is None:
            raise ActiveLearningError("job has no validated record")
        return SpinHamRecord.from_numpy_dict(json.loads(row["record"]))

    def _expect(self, job_id: str, state: JobState) -> OfflineJob:
        job = self.get(job_id)
        if job.state is not state:
            raise ActiveLearningError(
                f"expected {state.value} job, got {job.state.value}"
            )
        return job

    def _transition(self, job: OfflineJob, state: JobState, **updates: object) -> None:
        fields = {"state": state.value, **updates}
        assignments = ", ".join(f"{key} = ?" for key in fields)
        with self._connect() as db:
            changed = db.execute(
                f"UPDATE jobs SET {assignments} WHERE job_id = ? AND state = ? "
                "AND attempt = ?",
                (*fields.values(), job.job_id, job.state.value, job.attempt),
            ).rowcount
            if changed != 1:
                raise ActiveLearningError("job changed during transition")


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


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
    )


def _validate_result(job: OfflineJob, record: SpinHamRecord) -> None:
    if record.source is not Source.SYNTHETIC or record.fidelity is not Fidelity.HIGH:
        raise ActiveLearningError(
            "offline results must be synthetic high-fidelity records"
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
