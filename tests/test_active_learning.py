from __future__ import annotations

import json
import signal
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pytest

from spinham_ml.cli import main
from spinham_ml.data import RecordStore
from spinham_ml.dft_backends import StructureData
from spinham_ml.inference.active_learning import (
    ActiveLearningError,
    ActiveLearningOrchestrator,
    JobState,
    OfflineJob,
    RetryPolicy,
)
from spinham_ml.schema import Fidelity, Source, SpinHamRecord


@dataclass(frozen=True)
class _StructureVariant:
    name: str
    build: Callable[[StructureData], StructureData]
    deduplicates: bool


def _structure() -> StructureData:
    return StructureData(
        structure_id="candidate",
        atomic_numbers=np.array([6, 7]),
        positions=np.array([[0.0, 0.0, 0.0], [1.5, 0.0, 0.0]]),
        cell=None,
        is_periodic=False,
        charge=0,
        spin_multiplicity=3,
        defect_center=np.zeros(3),
    )


def _result(structure: StructureData, *, labeled: bool = True) -> SpinHamRecord:
    return SpinHamRecord(
        record_id="calculated",
        structure_id=structure.structure_id,
        source=Source.SYNTHETIC,
        fidelity=Fidelity.HIGH,
        atomic_numbers=structure.atomic_numbers,
        positions=structure.positions,
        cell=structure.cell,
        is_periodic=structure.is_periodic,
        charge=structure.charge,
        spin_multiplicity=structure.spin_multiplicity,
        defect_center=structure.defect_center,
        zfs_D_matrix=np.diag([1.0, -0.5, -0.5]) if labeled else None,
        mask_zfs=labeled,
    )


class _Decision:
    def __init__(self, value: float, threshold: float) -> None:
        self.value = value
        self.threshold = threshold

    def select(self, structure: StructureData, target: str) -> bool:
        return self.value > self.threshold


class _Executor:
    def __init__(self, result: SpinHamRecord) -> None:
        self.result = result
        self.parsed_jobs: set[tuple[str, int]] = set()
        self.submissions: set[tuple[str, int]] = set()
        self.trainings: set[tuple[str, int]] = set()
        self.raise_after_training = False

    def submit(self, job: OfflineJob) -> str:
        self.submissions.add((job.job_id, job.attempt))
        return f"mock-{job.attempt}"

    def parse(self, job: OfflineJob) -> SpinHamRecord:
        self.parsed_jobs.add((job.job_id, job.attempt))
        record = SpinHamRecord.from_numpy_dict(self.result.to_numpy_dict())
        record.provenance = {
            **record.provenance,
            "job_id": job.job_id,
            "attempt": str(job.attempt),
        }
        return record

    def fine_tune(self, job: OfflineJob, record: SpinHamRecord) -> None:
        self.trainings.add((job.job_id, job.attempt))
        if self.raise_after_training:
            self.raise_after_training = False
            raise RuntimeError("simulated crash")


def _orchestrator(tmp_path: Path) -> ActiveLearningOrchestrator:
    return ActiveLearningOrchestrator(
        tmp_path / "jobs.sqlite",
        RecordStore(tmp_path / "records.h5"),
        retry_policy=RetryPolicy(base_backoff_seconds=0, max_backoff_seconds=0),
    )


def _planned(orchestrator: ActiveLearningOrchestrator) -> OfflineJob:
    job = orchestrator.plan(_structure(), "zfs_D_matrix", _Decision(2.0, 1.0))
    assert job is not None
    return job


def _completed(
    orchestrator: ActiveLearningOrchestrator, executor: _Executor
) -> OfflineJob:
    job = orchestrator.submit(_planned(orchestrator).job_id, executor)
    assert job.external_id is not None
    return orchestrator.complete(
        job.job_id, attempt=job.attempt, external_id=job.external_id, successful=True
    )


def test_offline_lifecycle_deduplicates_and_requires_validated_record(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    structure = _structure()
    executor = _Executor(_result(structure))
    assert orchestrator.plan(structure, "zfs_D_matrix", _Decision(0, 1)) is None
    job = _planned(orchestrator)
    duplicate = orchestrator.plan(
        replace(structure, structure_id="different-id"),
        "zfs_D_matrix",
        _Decision(2, 1),
    )
    assert duplicate is not None and duplicate.job_id == job.job_id
    with pytest.raises(ActiveLearningError, match="expected appended"):
        orchestrator.fine_tune(job.job_id, executor)

    submitted = orchestrator.submit(job.job_id, executor)
    assert len(executor.submissions) == 1
    with pytest.raises(ActiveLearningError, match="expected completed"):
        orchestrator.parse(job.job_id, executor)
    assert submitted.external_id is not None
    orchestrator.complete(
        job.job_id, attempt=0, external_id=submitted.external_id, successful=True
    )
    assert orchestrator.parse(job.job_id, executor).state is JobState.VALIDATED
    assert orchestrator.append(job.job_id).state is JobState.APPENDED

    restored = _orchestrator(tmp_path)
    assert restored.fine_tune(job.job_id, executor).state is JobState.TRAINED
    assert executor.trainings == {(job.job_id, 0)}
    stored = restored.records.get("calculated")
    assert stored.provenance["job_id"] == job.job_id
    assert stored.provenance["attempt"] == "0"


def test_failure_retry_rejects_stale_completion(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    executor = _Executor(_result(_structure()))
    job = orchestrator.submit(_planned(orchestrator).job_id, executor)
    assert job.external_id is not None
    failed = orchestrator.complete(
        job.job_id,
        attempt=0,
        external_id=job.external_id,
        successful=False,
        error="mock failure",
    )
    assert failed.state is JobState.FAILED
    with pytest.raises(ActiveLearningError):
        orchestrator.parse(job.job_id, executor)
    retried = orchestrator.retry(job.job_id)
    assert retried.attempt == 1
    submitted = orchestrator.submit(job.job_id, executor)
    with pytest.raises(ActiveLearningError, match="current attempt"):
        orchestrator.complete(
            job.job_id, attempt=0, external_id="mock-0", successful=True
        )
    assert orchestrator.get(job.job_id).state is JobState.SUBMITTED
    assert submitted.external_id == "mock-1"


@pytest.mark.parametrize("kind", ["missing", "geometry", "low_fidelity"])
def test_invalid_results_never_become_labels(tmp_path: Path, kind: str):
    orchestrator = _orchestrator(tmp_path)
    structure = _structure()
    record = _result(structure, labeled=kind != "missing")
    if kind == "geometry":
        record.positions[1, 0] += 0.1
    if kind == "low_fidelity":
        record.fidelity = Fidelity.LOW
    executor = _Executor(record)
    job = _completed(orchestrator, executor)
    with pytest.raises(ActiveLearningError):
        orchestrator.parse(job.job_id, executor)
    assert orchestrator.get(job.job_id).state is JobState.COMPLETED
    assert not orchestrator.records.path.exists()
    assert not executor.trainings


@pytest.mark.parametrize(
    ("provenance", "message"),
    [
        ({}, "job_id"),
        ({"job_id": "different-job"}, "job_id"),
        ({"job_id": "CURRENT"}, "attempt"),
        ({"job_id": "CURRENT", "attempt": "9"}, "attempt"),
    ],
)
def test_parser_result_must_be_bound_to_job_and_attempt(
    tmp_path: Path, provenance: dict[str, str], message: str
):
    orchestrator = _orchestrator(tmp_path)
    structure = _structure()
    result = _result(structure)
    result.provenance = provenance

    class _UnboundExecutor(_Executor):
        def parse(self, parsed_job: OfflineJob) -> SpinHamRecord:
            record = SpinHamRecord.from_numpy_dict(self.result.to_numpy_dict())
            if record.provenance.get("job_id") == "CURRENT":
                record.provenance["job_id"] = parsed_job.job_id
            return record

    executor = _UnboundExecutor(result)
    job = _completed(orchestrator, executor)
    with pytest.raises(ActiveLearningError, match=message):
        orchestrator.parse(job.job_id, executor)
    assert orchestrator.get(job.job_id).state is JobState.COMPLETED


def test_duplicate_existing_record_never_triggers_training(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    result = _result(_structure())
    executor = _Executor(result)
    planned = _planned(orchestrator)
    submitted = orchestrator.submit(planned.job_id, executor)
    assert submitted.external_id is not None
    job = orchestrator.complete(
        submitted.job_id,
        attempt=submitted.attempt,
        external_id=submitted.external_id,
        successful=True,
    )
    orchestrator.parse(job.job_id, executor)
    with sqlite3.connect(tmp_path / "jobs.sqlite") as db:
        persisted = json.loads(
            db.execute("SELECT record FROM jobs WHERE job_id = ?", (job.job_id,))
            .fetchone()[0]
        )
    orchestrator.records.append(
        SpinHamRecord.from_numpy_dict(persisted)
    )
    assert orchestrator.append(job.job_id).state is JobState.DUPLICATE
    with pytest.raises(ActiveLearningError):
        orchestrator.fine_tune(job.job_id, executor)
    assert not executor.trainings


def test_conflicting_existing_record_id_is_not_reported_as_duplicate(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    structure = _structure()
    stored = _result(structure)
    stored.zfs_D_matrix = np.diag([9.0, -4.5, -4.5])
    planned = _planned(orchestrator)
    stored.provenance = {"job_id": planned.job_id, "attempt": "0"}
    orchestrator.records.append(stored)
    executor = _Executor(_result(structure))
    submitted = orchestrator.submit(planned.job_id, executor)
    assert submitted.external_id is not None
    job = orchestrator.complete(
        submitted.job_id,
        attempt=submitted.attempt,
        external_id=submitted.external_id,
        successful=True,
    )
    orchestrator.parse(job.job_id, executor)
    with pytest.raises(ActiveLearningError, match="different contents"):
        orchestrator.append(job.job_id)
    assert orchestrator.get(job.job_id).state is JobState.VALIDATED
    assert not executor.trainings


def test_unstorable_record_id_is_rejected_before_append_intent(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    record = _result(_structure())
    record.record_id = "bad/id"
    executor = _Executor(record)
    job = _completed(orchestrator, executor)
    with pytest.raises(ActiveLearningError, match="cannot be stored"):
        orchestrator.parse(job.job_id, executor)
    assert orchestrator.get(job.job_id).state is JobState.COMPLETED


def test_resume_after_append_and_training_side_effects(tmp_path: Path, monkeypatch):
    orchestrator = _orchestrator(tmp_path)
    executor = _Executor(_result(_structure()))
    job = _completed(orchestrator, executor)
    orchestrator.parse(job.job_id, executor)
    original_append = orchestrator.records.append

    def append_then_crash(record: SpinHamRecord) -> str:
        original_append(record)
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(orchestrator.records, "append", append_then_crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        orchestrator.append(job.job_id)
    restored = _orchestrator(tmp_path)
    assert restored.get(job.job_id).state is JobState.APPEND_PENDING
    assert restored.append(job.job_id).state is JobState.APPENDED
    executor.raise_after_training = True
    with pytest.raises(RuntimeError, match="simulated crash"):
        restored.fine_tune(job.job_id, executor)
    assert (
        _orchestrator(tmp_path).fine_tune(job.job_id, executor).state
        is JobState.TRAINED
    )
    assert len(executor.trainings) == 1


@pytest.mark.parametrize(
    ("kill_after_append", "recovery_action"),
    [(False, "reopened-for-append"), (True, "completed-append")],
)
def test_append_recovers_after_hard_process_termination(
    tmp_path: Path, kill_after_append: bool, recovery_action: str
):
    if not hasattr(signal, "SIGKILL"):
        pytest.skip("SIGKILL is unavailable on this platform")
    orchestrator = _orchestrator(tmp_path)
    job = _completed(orchestrator, _Executor(_result(_structure())))
    orchestrator.parse(job.job_id, _Executor(_result(_structure())))
    child = """
import os
import signal
import sys
from pathlib import Path
from spinham_ml.data import RecordStore
from spinham_ml.inference.active_learning import ActiveLearningOrchestrator

root = Path(sys.argv[1])
store = RecordStore(root / "records.h5")
orchestrator = ActiveLearningOrchestrator(root / "jobs.sqlite", store)
original_append = store.append

def terminate(record):
    if sys.argv[2] == "after":
        original_append(record)
    os.kill(os.getpid(), signal.SIGKILL)

setattr(store, "append", terminate)
orchestrator.append(sys.argv[3])
"""
    mode = "after" if kill_after_append else "before"
    result = subprocess.run(
        [sys.executable, "-c", child, str(tmp_path), mode, job.job_id],
        check=False,
    )
    assert result.returncode == -signal.SIGKILL

    restored = _orchestrator(tmp_path)
    assert restored.get(job.job_id).state is JobState.APPEND_PENDING
    report = restored.recover()
    assert report[0]["action"] == recovery_action
    if kill_after_append:
        assert restored.get(job.job_id).state is JobState.APPENDED
    else:
        assert restored.get(job.job_id).state is JobState.VALIDATED
        assert restored.append(job.job_id).state is JobState.APPENDED


def test_resume_after_submission_side_effect(tmp_path: Path, monkeypatch):
    orchestrator = _orchestrator(tmp_path)
    executor = _Executor(_result(_structure()))
    job = _planned(orchestrator)
    original_submit = executor.submit

    def submit_then_crash(job: OfflineJob) -> str:
        original_submit(job)
        raise RuntimeError("simulated crash")

    monkeypatch.setattr(executor, "submit", submit_then_crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        orchestrator.submit(job.job_id, executor)
    monkeypatch.setattr(executor, "submit", original_submit)
    assert _orchestrator(tmp_path).submit(job.job_id, executor).external_id == "mock-0"
    assert executor.submissions == {(job.job_id, 0)}


def test_exact_geometry_identity_includes_target_charge_and_atom_order(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    structure = _structure()
    decision = _Decision(2, 1)
    original = _planned(orchestrator)
    variants = [
        (replace(structure, charge=1), original.target),
        (replace(structure, spin_multiplicity=1), original.target),
        (replace(structure, is_periodic=True, cell=np.eye(3) * 5), original.target),
        (
            replace(
                structure,
                atomic_numbers=structure.atomic_numbers[::-1],
                positions=structure.positions[::-1],
            ),
            original.target,
        ),
        (structure, "efg_V_matrix"),
    ]
    for candidate, target in variants:
        job = orchestrator.plan(candidate, target, decision)
        assert job is not None and job.job_id != original.job_id

    signed_zero = replace(structure, defect_center=np.full(3, -0.0))
    duplicate = orchestrator.plan(signed_zero, original.target, decision)
    assert duplicate is not None and duplicate.job_id == original.job_id


def test_structure_equivalence_adversarial_matrix(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    structure = _structure()
    decision = _Decision(2, 1)
    original = _planned(orchestrator)
    periodic = replace(
        structure,
        structure_id="periodic-candidate",
        positions=np.array(
            [[0.25, 0.25, 0.25], [1.5, 0.25, 0.25]], dtype=float
        ),
        cell=np.eye(3) * 5.0,
        is_periodic=True,
        defect_center=np.array([0.25, 0.25, 0.25]),
    )
    periodic_original = orchestrator.plan(periodic, original.target, decision)
    assert periodic_original is not None

    variants = (
        _StructureVariant(
            "provenance-only",
            lambda value: replace(
                value, provenance={"source_tag": "review-only"}
            ),
            True,
        ),
        _StructureVariant(
            "common-translation",
            lambda value: replace(
                value,
                positions=value.positions + np.array([1.0, -2.0, 0.5]),
                defect_center=value.defect_center + np.array([1.0, -2.0, 0.5]),
            ),
            False,
        ),
        _StructureVariant(
            "rigid-rotation",
            lambda value: replace(
                value,
                positions=value.positions @ np.array(
                    [[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]
                ),
                defect_center=value.defect_center
                @ np.array(
                    [[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]
                ),
            ),
            False,
        ),
        _StructureVariant(
            "atom-permutation",
            lambda value: replace(
                value,
                atomic_numbers=value.atomic_numbers[::-1],
                positions=value.positions[::-1],
            ),
            False,
        ),
        _StructureVariant(
            "near-coordinate-tolerance",
            lambda value: replace(
                value,
                positions=value.positions
                + np.array([[0.0, 0.0, 0.0], [1e-13, 0.0, 0.0]]),
            ),
            False,
        ),
        _StructureVariant(
            "defect-center-only",
            lambda value: replace(
                value, defect_center=value.defect_center + np.array([0.0, 0.0, 1.0])
            ),
            False,
        ),
        _StructureVariant(
            "genuinely-distinct-coordinate",
            lambda value: replace(
                value,
                positions=value.positions
                + np.array([[0.0, 0.0, 0.0], [0.5, 0.0, 0.0]]),
            ),
            False,
        ),
    )

    for variant in variants:
        job = orchestrator.plan(variant.build(structure), original.target, decision)
        assert job is not None, variant.name
        assert (job.job_id == original.job_id) is variant.deduplicates, variant.name

    periodic_variants = (
        _StructureVariant(
            "periodic-atom-rewrap",
            lambda value: replace(
                value, positions=value.positions + np.array([5.0, 0.0, 0.0])
            ),
            False,
        ),
        _StructureVariant(
            "periodic-cell-basis-change",
            lambda value: replace(
                value,
                cell=np.array(
                    [[6.0, 0.0, 0.0], [0.0, 5.0, 0.0], [0.0, 0.0, 5.0]]
                ),
            ),
            False,
        ),
        _StructureVariant(
            "near-cell-tolerance",
            lambda value: replace(
                value, cell=value.cell + np.diag([1e-13, 0.0, 0.0])
            ),
            False,
        ),
    )

    for variant in periodic_variants:
        job = orchestrator.plan(variant.build(periodic), original.target, decision)
        assert job is not None, variant.name
        assert (
            job.job_id == periodic_original.job_id
        ) is variant.deduplicates, variant.name


def test_offline_module_does_not_require_ml_dependencies():
    code = """
import sys
class BlockML:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'torch_geometric', 'e3nn'}:
            raise ImportError('ML dependency deliberately unavailable')
sys.meta_path.insert(0, BlockML())
from spinham_ml.inference.active_learning import ActiveLearningOrchestrator
assert ActiveLearningOrchestrator
"""
    subprocess.run([sys.executable, "-c", code], check=True)


def test_job_store_rejects_unknown_version(tmp_path: Path):
    database = tmp_path / "jobs.sqlite"
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(ActiveLearningError, match="unsupported job store version"):
        _orchestrator(tmp_path)


class _Clock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value


def test_retry_policy_has_cooldown_and_terminal_limit(tmp_path: Path):
    clock = _Clock()
    orchestrator = ActiveLearningOrchestrator(
        tmp_path / "jobs.sqlite",
        RecordStore(tmp_path / "records.h5"),
        retry_policy=RetryPolicy(max_retries=1, base_backoff_seconds=10),
        clock=clock,
    )
    executor = _Executor(_result(_structure()))
    job = orchestrator.submit(_planned(orchestrator).job_id, executor)
    assert job.external_id is not None
    failed = orchestrator.complete(
        job.job_id,
        attempt=0,
        external_id=job.external_id,
        successful=False,
        error="first failure",
    )
    assert failed.retry_at == 110
    with pytest.raises(ActiveLearningError, match="cooldown"):
        orchestrator.retry(job.job_id)
    clock.value = 110
    orchestrator.retry(job.job_id)
    submitted = orchestrator.submit(job.job_id, executor)
    assert submitted.attempt == 1
    assert submitted.external_id is not None
    terminal = orchestrator.complete(
        job.job_id,
        attempt=1,
        external_id=submitted.external_id,
        successful=False,
        error="second failure",
    )
    assert terminal.state is JobState.TERMINAL_FAILED
    assert terminal.retry_at is None
    assert "retry limit" in terminal.reason
    with pytest.raises(ActiveLearningError, match="exhausted"):
        orchestrator.retry(job.job_id)


def test_persisted_fingerprints_and_synthetic_provenance(tmp_path: Path):
    orchestrator = ActiveLearningOrchestrator(
        tmp_path / "jobs.sqlite",
        RecordStore(tmp_path / "records.h5"),
        config={"model": "offline-v1"},
        retry_policy=RetryPolicy(base_backoff_seconds=0, max_backoff_seconds=0),
    )
    executor = _Executor(_result(_structure()))
    job = _completed(orchestrator, executor)
    parsed = orchestrator.parse(job.job_id, executor)
    summary = orchestrator.inspect(job.job_id)[0]
    assert summary["provider"] == "synthetic-fake"
    assert summary["reason"]
    assert all(summary["fingerprints"].values())
    with sqlite3.connect(tmp_path / "jobs.sqlite") as db:
        stored = json.loads(
            db.execute("SELECT record FROM jobs WHERE job_id = ?", (job.job_id,))
            .fetchone()[0]
        )
    assert stored["provenance"]["provider"] == "synthetic-fake"
    assert stored["provenance"]["provider_class"].endswith("._Executor")
    assert parsed.state is JobState.VALIDATED


def test_job_deduplication_rejects_policy_and_decision_changes(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    job = _planned(orchestrator)
    changed = ActiveLearningOrchestrator(
        tmp_path / "jobs.sqlite",
        RecordStore(tmp_path / "records.h5"),
        config={"model": "changed"},
        retry_policy=RetryPolicy(
            base_backoff_seconds=0, max_backoff_seconds=0
        ),
    )
    with pytest.raises(ActiveLearningError, match="fingerprints"):
        changed.plan(_structure(), job.target, _Decision(2, 1))

    other_decision = _Decision(3, 1)
    with pytest.raises(ActiveLearningError, match="fingerprints"):
        orchestrator.plan(_structure(), job.target, other_decision)


def test_side_effects_are_idempotent_after_restart(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    executor = _Executor(_result(_structure()))
    planned = _planned(orchestrator)
    submitted = orchestrator.submit(planned.job_id, executor)
    restored = _orchestrator(tmp_path)
    repeated = restored.submit(planned.job_id, executor)
    assert repeated.job_id == submitted.job_id
    assert repeated.state is submitted.state
    assert repeated.external_id == submitted.external_id
    assert submitted.external_id is not None
    completed = restored.complete(
        submitted.job_id,
        attempt=0,
        external_id=submitted.external_id,
        successful=True,
    )
    validated = _orchestrator(tmp_path).parse(completed.job_id, executor)
    repeated_parse = restored.parse(completed.job_id, executor)
    assert repeated_parse.record_id == validated.record_id
    appended = restored.append(completed.job_id)
    assert _orchestrator(tmp_path).append(completed.job_id).state is appended.state
    trained = _orchestrator(tmp_path).fine_tune(completed.job_id, executor)
    assert (
        _orchestrator(tmp_path).fine_tune(completed.job_id, executor).state
        is trained.state
    )
    assert len(executor.submissions) == 1
    assert len(executor.parsed_jobs) == 1
    assert len(executor.trainings) == 1


def test_executor_and_parser_changes_are_rejected(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    original = _Executor(_result(_structure()))
    job = orchestrator.submit(_planned(orchestrator).job_id, original)
    assert job.external_id is not None
    orchestrator.complete(
        job.job_id, attempt=0, external_id=job.external_id, successful=True
    )
    changed = _Executor(_result(_structure()))
    changed.runtime = "different"
    with pytest.raises(ActiveLearningError, match="executor fingerprint"):
        orchestrator.parse(job.job_id, changed)


def test_training_conflict_prevents_fine_tune(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    executor = _Executor(_result(_structure()))
    job = _completed(orchestrator, executor)
    orchestrator.parse(job.job_id, executor)
    orchestrator.append(job.job_id)
    stored = orchestrator.records.get("calculated")
    stored.zfs_D_matrix = np.diag([8.0, -4.0, -4.0])
    orchestrator.records.append(stored, overwrite=True)
    with pytest.raises(ActiveLearningError, match="conflicts"):
        orchestrator.fine_tune(job.job_id, executor)
    assert not executor.trainings


def test_recovery_repairs_verified_append_and_reports_unknown_state(
    tmp_path: Path,
):
    orchestrator = _orchestrator(tmp_path)
    executor = _Executor(_result(_structure()))
    job = _completed(orchestrator, executor)
    orchestrator.parse(job.job_id, executor)
    orchestrator.append(job.job_id)
    with sqlite3.connect(tmp_path / "jobs.sqlite") as db:
        db.execute(
            "UPDATE jobs SET state = ? WHERE job_id = ?",
            (JobState.APPEND_PENDING.value, job.job_id),
        )
    report = _orchestrator(tmp_path).recover()
    assert report == [
        {
            "job_id": job.job_id,
            "action": "completed-append",
            "detail": "validated synthetic record durably present",
        }
    ]

    second = _planned(
        ActiveLearningOrchestrator(
            tmp_path / "other.sqlite",
            RecordStore(tmp_path / "other.h5"),
            retry_policy=RetryPolicy(
                base_backoff_seconds=0, max_backoff_seconds=0
            ),
        )
    )
    # A submitted job remains operator-visible rather than guessed.
    other = ActiveLearningOrchestrator(
        tmp_path / "other.sqlite",
        RecordStore(tmp_path / "other.h5"),
        retry_policy=RetryPolicy(
            base_backoff_seconds=0, max_backoff_seconds=0
        ),
    )
    other.submit(second.job_id, executor)
    unknown = other.mark_external_unknown(second.job_id, "provider unavailable")
    assert unknown.state is JobState.SUBMITTED
    assert other.recover()[0]["action"] == "inspect"
    assert "external state unknown" in unknown.reason


def test_job_store_rejects_corruption_and_concurrent_writer(tmp_path: Path):
    database = tmp_path / "jobs.sqlite"
    database.write_bytes(b"not a sqlite database")
    with pytest.raises(ActiveLearningError, match="corrupt job store"):
        _orchestrator(tmp_path)

    database.unlink()
    orchestrator = _orchestrator(tmp_path)
    writer = sqlite3.connect(database)
    writer.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(ActiveLearningError, match="concurrent writers"):
            orchestrator.plan(_structure(), "zfs_D_matrix", _Decision(2, 1))
    finally:
        writer.rollback()
        writer.close()


def test_corrupt_rows_are_reported_without_unbounded_recovery(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    job = _planned(orchestrator)
    with sqlite3.connect(tmp_path / "jobs.sqlite") as db:
        db.execute(
            "UPDATE jobs SET state = ?, structure = ? WHERE job_id = ?",
            (JobState.SUBMITTED.value, "{bad-json", job.job_id),
        )
    assert orchestrator.inspect()[0]["state"] == "corrupt"
    report = orchestrator.recover()
    assert report[0]["job_id"] == job.job_id
    assert report[0]["action"] == "corrupt"


def test_job_store_version_one_is_migrated_or_rejected(tmp_path: Path):
    database = tmp_path / "jobs.sqlite"
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA user_version = 1")
        db.execute(
            """CREATE TABLE jobs (
                job_id TEXT PRIMARY KEY, target TEXT NOT NULL,
                structure TEXT NOT NULL, state TEXT NOT NULL,
                attempt INTEGER NOT NULL, external_id TEXT,
                record TEXT, error TEXT
            )"""
        )
    migrated = _orchestrator(tmp_path)
    assert migrated.inspect() == []
    with sqlite3.connect(database) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        columns = {row[1] for row in db.execute("PRAGMA table_info(jobs)")}
    assert "policy_fingerprint" in columns

    broken = tmp_path / "broken.sqlite"
    with sqlite3.connect(broken) as db:
        db.execute("PRAGMA user_version = 1")
    with pytest.raises(ActiveLearningError, match="missing the jobs table"):
        ActiveLearningOrchestrator(
            broken,
            RecordStore(tmp_path / "broken.h5"),
        )

    missing_jobs = tmp_path / "missing-jobs.sqlite"
    with sqlite3.connect(missing_jobs) as db:
        db.execute("PRAGMA user_version = 2")
        db.execute("CREATE TABLE job_transitions (sequence INTEGER)")
    with pytest.raises(ActiveLearningError, match="missing required tables.*jobs"):
        ActiveLearningOrchestrator(
            missing_jobs,
            RecordStore(tmp_path / "missing-jobs.h5"),
        )

    missing_transitions = tmp_path / "missing-transitions.sqlite"
    ActiveLearningOrchestrator(
        missing_transitions,
        RecordStore(tmp_path / "missing-transitions.h5"),
    )
    with sqlite3.connect(missing_transitions) as db:
        db.execute("DROP TABLE job_transitions")
    with pytest.raises(
        ActiveLearningError, match="missing required tables.*job_transitions"
    ):
        ActiveLearningOrchestrator(
            missing_transitions,
            RecordStore(tmp_path / "missing-transitions.h5"),
        )


def test_migrated_v1_job_cannot_resume_provider_side_effects(tmp_path: Path):
    database = tmp_path / "legacy.sqlite"
    structure = _structure()
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA user_version = 1")
        db.execute(
            """CREATE TABLE jobs (
                job_id TEXT PRIMARY KEY, target TEXT NOT NULL,
                structure TEXT NOT NULL, state TEXT NOT NULL,
                attempt INTEGER NOT NULL, external_id TEXT,
                record TEXT, error TEXT
            )"""
        )
        db.execute(
            """INSERT INTO jobs (
                   job_id, target, structure, state, attempt
               ) VALUES (?, ?, ?, ?, 0)""",
            (
                "legacy-job",
                "zfs_D_matrix",
                json.dumps(
                    {
                        "structure_id": structure.structure_id,
                        "atomic_numbers": structure.atomic_numbers.tolist(),
                        "positions": structure.positions.tolist(),
                        "cell": None,
                        "is_periodic": structure.is_periodic,
                        "charge": structure.charge,
                        "spin_multiplicity": structure.spin_multiplicity,
                        "defect_center": structure.defect_center.tolist(),
                        "provenance": structure.provenance,
                    }
                ),
                JobState.PLANNED.value,
            ),
        )

    migrated = ActiveLearningOrchestrator(
        database,
        RecordStore(tmp_path / "legacy.h5"),
    )
    executor = _Executor(_result(structure))
    with pytest.raises(
        ActiveLearningError, match="migrated v1 fingerprints are unavailable"
    ):
        migrated.submit("legacy-job", executor)
    assert not executor.submissions
    assert migrated.get("legacy-job").state is JobState.PLANNED
    with sqlite3.connect(database) as db:
        fingerprints = db.execute(
            """SELECT decision_fingerprint, executor_fingerprint,
                      parser_fingerprint, target_fingerprint,
                      config_fingerprint, policy_fingerprint
               FROM jobs WHERE job_id = 'legacy-job'"""
        ).fetchone()
    assert set(fingerprints) == {"migrated-v1-unavailable"}


def test_job_store_cli_inspection_and_recovery_are_bounded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    database = tmp_path / "jobs.sqlite"
    records = tmp_path / "records.h5"
    orchestrator = ActiveLearningOrchestrator(database, RecordStore(records))
    _planned(orchestrator)
    assert (
        main(
            [
                "job-store-inspect",
                "--job-store",
                str(database),
                "--record-store",
                str(records),
                "--limit",
                "2",
            ]
        )
        == 0
    )
    output = json.loads(capsys.readouterr().out)
    assert output[0]["provider"] == "synthetic-fake"
    assert (
        main(
            [
                "job-store-recover",
                "--job-store",
                str(database),
                "--record-store",
                str(records),
                "--limit",
                "2",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == []
    with pytest.raises(ActiveLearningError, match="limit"):
        orchestrator.inspect(limit=1001)
