from __future__ import annotations

import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from spinham_ml.data import RecordStore
from spinham_ml.dft_backends import StructureData
from spinham_ml.inference.active_learning import (
    ActiveLearningError,
    ActiveLearningOrchestrator,
    JobState,
    OfflineJob,
)
from spinham_ml.schema import Fidelity, Source, SpinHamRecord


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
        tmp_path / "jobs.sqlite", RecordStore(tmp_path / "records.h5")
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
    job = _completed(orchestrator, _Executor(result))

    class _UnboundExecutor(_Executor):
        def parse(self, parsed_job: OfflineJob) -> SpinHamRecord:
            record = SpinHamRecord.from_numpy_dict(self.result.to_numpy_dict())
            if record.provenance.get("job_id") == "CURRENT":
                record.provenance["job_id"] = parsed_job.job_id
            return record

    with pytest.raises(ActiveLearningError, match=message):
        orchestrator.parse(job.job_id, _UnboundExecutor(result))
    assert orchestrator.get(job.job_id).state is JobState.COMPLETED


def test_duplicate_existing_record_never_triggers_training(tmp_path: Path):
    orchestrator = _orchestrator(tmp_path)
    result = _result(_structure())
    executor = _Executor(result)
    planned = _planned(orchestrator)
    result.provenance = {"job_id": planned.job_id, "attempt": "0"}
    orchestrator.records.append(result)
    submitted = orchestrator.submit(planned.job_id, executor)
    assert submitted.external_id is not None
    job = orchestrator.complete(
        submitted.job_id,
        attempt=submitted.attempt,
        external_id=submitted.external_id,
        successful=True,
    )
    orchestrator.parse(job.job_id, executor)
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
