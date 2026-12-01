from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pytest

from spinham_ml import Fidelity, Source, SpinHamRecord, make_record_id
from spinham_ml.data import (
    RecordStore,
    SplitManifest,
    StorageError,
)


def _record(index: int, *, structure_id: str | None = None) -> SpinHamRecord:
    atom_count = 2 if index % 2 == 0 else 3
    structure = structure_id or f"structure-{index // 2}"
    kwargs: dict[str, object] = {}
    if index % 2 == 0:
        kwargs.update(
            zfs_D_matrix=np.diag([1.0, -2.0, 1.0]),
            mask_zfs=True,
        )
    if index % 3 == 0:
        kwargs.update(
            hyperfine_elec=np.zeros((atom_count, 3, 3), dtype=np.float64),
            mask_hyperfine=True,
            mask_hyperfine_atoms=np.arange(atom_count) % 2 == 0,
        )
    if index % 4 == 0:
        tensor = np.diag([1.0e20, 2.0e20, -3.0e20])
        kwargs.update(
            efg_V_matrix=np.repeat(
                tensor[None, :, :], atom_count, axis=0
            ),
            mask_efg=True,
            mask_efg_atoms=np.ones(atom_count, dtype=np.bool_),
        )
    if index % 5 == 0:
        kwargs.update(
            spin_strain_M=np.zeros((3, 3, 3, 3)),
            mask_strain=True,
        )
    if index % 2:
        kwargs.update(
            zfs_D_matrix_low=np.diag([0.5, -1.0, 0.5]),
            magmoms_low=np.arange(atom_count, dtype=np.float64),
            hyperfine_elec_low=np.zeros(
                (atom_count, 3, 3), dtype=np.float64
            ),
            efg_V_matrix_low=np.zeros((atom_count, 3, 3), dtype=np.float64),
        )
    periodic = index % 2 == 0
    return SpinHamRecord(
        record_id=make_record_id(
            structure_id=structure,
            source=Source.SYNTHETIC,
            fidelity=Fidelity.HIGH if index % 2 == 0 else Fidelity.LOW,
            calculation_id=f"calculation-{index}",
        ),
        structure_id=structure,
        source=Source.SYNTHETIC,
        fidelity=Fidelity.HIGH if index % 2 == 0 else Fidelity.LOW,
        is_periodic=periodic,
        atomic_numbers=np.arange(1, atom_count + 1, dtype=np.int64),
        positions=np.arange(atom_count * 3).reshape(atom_count, 3) / 10,
        cell=np.eye(3) * (8.0 + index) if periodic else None,
        charge=index % 3 - 1,
        spin_multiplicity=1 + index % 3,
        defect_center=np.array([0.1, 0.2, 0.3]),
        provenance={
            "calculation_id": f"calculation-{index}",
            "group_id": f"family-{index // 2}",
        },
        **kwargs,  # type: ignore[arg-type]
    )


@pytest.mark.integration
def test_store_round_trip_queries_and_preserves_float64(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "records.h5")
    records = [_record(index) for index in range(10)]

    stored_ids = store.extend(records, group_by="provenance.group_id")

    assert set(stored_ids) == set(store.record_ids())
    assert len(store) == 10
    assert store.get(records[4].record_id).equivalent(records[4])
    assert store.query(fidelity=Fidelity.HIGH, is_periodic=True) == tuple(
        sorted(record.record_id for record in records if record.is_periodic)
    )
    with h5py.File(store.path, "r") as handle:
        dataset = handle["records"][records[4].record_id]["arrays"][
            "zfs_D_matrix"
        ]
        assert dataset.dtype == np.dtype("float64")


@pytest.mark.integration
def test_failed_append_does_not_modify_store(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "records.h5")
    record = _record(1)
    store.append(record)
    original = store.path.read_bytes()

    with pytest.raises(StorageError, match="already exists"):
        store.append(record)

    assert store.path.read_bytes() == original
    assert store.get(record.record_id).equivalent(record)


@pytest.mark.integration
def test_split_manifest_prevents_group_leakage_and_round_trips(
    tmp_path: Path,
) -> None:
    store = RecordStore(tmp_path / "records.h5")
    store.extend([_record(index) for index in range(10)])
    groups = sorted({f"family-{index // 2}" for index in range(10)})

    manifest = store.create_split_manifest(
        {"train": groups[:3], "validation": groups[3:4], "test": groups[4:]},
        group_by="provenance.group_id",
    )

    with pytest.raises(StorageError, match="assigned more than once"):
        store.create_split_manifest(
            {"train": groups[:3], "test": groups[:1]},
            group_by="provenance.group_id",
        )
    path = tmp_path / "splits.json"
    manifest.save(path)
    restored = SplitManifest.load(path)
    assert restored == manifest
    assert sum(map(len, restored.splits.values())) == 10
    assert {
        restored.record_groups[record_id]
        for record_id in restored.record_ids("train")
    }.isdisjoint(
        restored.record_groups[record_id]
        for record_id in restored.record_ids("test")
    )


@pytest.mark.integration
def test_store_rejects_corrupt_version_and_schema(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "records.h5")
    store.append(_record(0))

    with h5py.File(store.path, "r+") as handle:
        handle.attrs["storage_version"] += 1

    with pytest.raises(StorageError, match="unsupported storage_version"):
        store.record_ids()

