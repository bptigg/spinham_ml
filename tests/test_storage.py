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



def test_store_round_trip_with_v3_fields_and_v2_store_refused(tmp_path: Path) -> None:
    base = _record(0)
    data = base.to_numpy_dict()
    data.update(
        zfs_D_ss=np.diag([1.0, -2.0, 1.0]),
        mask_zfs_ss=True,
        mass_numbers=np.array([12, 14]),
    )
    record = SpinHamRecord.from_numpy_dict(data)
    store = RecordStore(tmp_path / "s.h5")
    store.append(record)
    assert store.get(record.record_id).equivalent(record)
    with h5py.File(store.path, "r+") as handle:
        handle.attrs["schema_version"] = 2
    with pytest.raises(StorageError, match="migrate_record_mapping_v2_to_v3"):
        store.record_ids()


def _with_corpus_type(index: int, corpus_type: str | None) -> SpinHamRecord:
    data = _record(index).to_numpy_dict()
    if corpus_type is not None:
        data["provenance"] = {**data["provenance"], "corpus_type": corpus_type}
    return SpinHamRecord.from_numpy_dict(data)


def test_reference_validation_records_cannot_enter_training_split(
    tmp_path: Path,
) -> None:
    store = RecordStore(tmp_path / "records.h5")
    pilot = _with_corpus_type(0, "reference_validation_pilot")
    other = _with_corpus_type(2, "synthetic")
    plain = _with_corpus_type(4, None)
    store.extend([pilot, other, plain])
    pilot_group = store.get_group_id(pilot.record_id)
    rest = [store.get_group_id(r.record_id) for r in (other, plain)]

    with pytest.raises(StorageError, match="reference-validation"):
        store.create_split_manifest({"train": [pilot_group, *rest]})
    with pytest.raises(StorageError, match="reference-validation"):
        store.create_split_manifest(
            {"train": rest, "calibration": [pilot_group]}
        )
    allowed = store.create_split_manifest(
        {"train": [pilot_group, *rest]}, allow_reference_validation=True
    )
    assert pilot.record_id in allowed.splits["train"]
    held_out = store.create_split_manifest(
        {"train": rest, "validation": [pilot_group]}
    )
    assert held_out.splits["validation"] == (pilot.record_id,)
    # Other corpus types are unaffected.
    plain_manifest = store.create_split_manifest(
        {"train": rest, "test": [pilot_group]}
    )
    assert set(plain_manifest.splits["train"]) == {other.record_id, plain.record_id}


def test_store_hint_names_v2_migration_only_for_version_2(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "s.h5")
    store.append(_record(0))
    with h5py.File(store.path, "r+") as handle:
        handle.attrs["schema_version"] = 1
    with pytest.raises(StorageError) as excinfo:
        store.record_ids()
    assert "migrate_record_mapping_v2_to_v3" not in str(excinfo.value)


def test_v2_hdf5_record_file_refusal_names_migration(tmp_path: Path) -> None:
    path = tmp_path / "record.h5"
    _record(0).to_hdf5(path)
    with h5py.File(path, "r+") as handle:
        handle.attrs["schema_version"] = np.int64(2)
    with pytest.raises(Exception, match="migrate_record_mapping_v2_to_v3"):
        SpinHamRecord.from_hdf5(path)
    with h5py.File(path, "r+") as handle:
        handle.attrs["schema_version"] = np.int64(1)
    with pytest.raises(Exception) as excinfo:
        SpinHamRecord.from_hdf5(path)
    assert "migrate_record_mapping_v2_to_v3" not in str(excinfo.value)
