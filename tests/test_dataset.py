from __future__ import annotations

from pathlib import Path

import h5py
import pytest

from spinham_ml.data import (
    GraphConfig,
    RecordStore,
    SpinHamDataset,
    collate_records,
)
from tests.test_storage import _record

torch = pytest.importorskip("torch")


@pytest.mark.integration
def test_ten_mixed_records_collate_with_variable_atoms(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "records.h5")
    records = [_record(index) for index in range(10)]
    store.extend(records)
    dataset = SpinHamDataset(store)
    loader = torch.utils.data.DataLoader(
        dataset,
        batch_size=4,
        shuffle=False,
        collate_fn=collate_records,
    )

    batches = list(loader)

    assert sum(batch["positions"].shape[0] for batch in batches) == 25
    for batch in batches:
        assert batch["zfs_D_matrix"].shape[1:] == (3, 3)
        assert batch["spin_strain_M"].shape[1:] == (3, 3, 3, 3)
        assert batch["hyperfine_elec"].shape[1:] == (3, 3)
        assert batch["hyperfine_eigenvalues"].shape[1:] == (3,)
        assert batch["mask_hyperfine_atoms"].dtype == torch.bool
        assert batch["mask_hyperfine_eigenvalues_atoms"].dtype == torch.bool
        assert batch["mask_hyperfine_eigenvalues"].dtype == torch.bool
        assert batch["available_hyperfine_low"].dtype == torch.bool
        assert batch["batch"].max().item() == len(batch["record_id"]) - 1


@pytest.mark.integration
def test_dataset_casts_for_models_without_changing_store(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "records.h5")
    record = _record(0)
    store.append(record)

    example = SpinHamDataset(store, dtype=torch.float32)[0]

    assert example["positions"].dtype == torch.float32
    assert store.get(record.record_id).positions.dtype == "float64"


@pytest.mark.integration
def test_dataset_cache_is_versioned_after_source_validation(
    tmp_path: Path,
) -> None:
    store = RecordStore(tmp_path / "records.h5")
    record = _record(0)
    store.append(record)
    cache_dir = tmp_path / "cache"
    dataset = SpinHamDataset(store, cache_dir=cache_dir, cache_version=7)

    dataset[0]

    cache_file = cache_dir / "7" / f"{record.record_id}.h5"
    assert cache_file.exists()
    with h5py.File(cache_file, "r") as handle:
        assert handle.attrs["cache_version"] == 7
    with h5py.File(cache_file, "r+") as handle:
        handle.attrs["cache_version"] = 8
    with pytest.raises(ValueError, match="cache metadata"):
        dataset[0]


@pytest.mark.integration
def test_pyg_dataloader_when_optional_dependency_is_available(
    tmp_path: Path,
) -> None:
    pyg_data = pytest.importorskip("torch_geometric.loader")
    store = RecordStore(tmp_path / "records.h5")
    store.extend([_record(index) for index in range(4)])
    dataset = SpinHamDataset(store)
    expected_atoms = sum(
        dataset[index].atomic_numbers.numel() for index in range(3)
    )

    batch = next(iter(pyg_data.DataLoader(dataset, batch_size=3)))

    assert batch.positions.shape == (expected_atoms, 3)
    assert batch.mask_hyperfine_atoms.shape == (expected_atoms,)
    assert batch.zfs_D_matrix.shape == (3, 3, 3)
    assert batch.spin_strain_M.shape == (3, 3, 3, 3, 3)
    assert batch.num_nodes == expected_atoms


@pytest.mark.integration
def test_graph_dataset_collates_edges_and_offsets(tmp_path: Path) -> None:
    store = RecordStore(tmp_path / "records.h5")
    records = [_record(index) for index in range(10)]
    store.extend(records)
    dataset = SpinHamDataset(
        store,
        graph_config=GraphConfig(cutoff=5.5, max_neighbors=8),
    )
    loader = torch.utils.data.DataLoader(
        dataset,
        batch_size=4,
        shuffle=False,
        collate_fn=collate_records,
    )

    first, *batches = list(loader)

    assert first["defect_offset"].shape[0] == first["positions"].shape[0]
    assert first["edge_vector"].shape[0] == first["edge_index"].shape[1]
    assert first["edge_shift"].shape == (first["edge_index"].shape[1], 3)
    assert first["edge_index"].min().item() == 0
    assert first["edge_index"].max().item() == first["positions"].shape[0] - 1
    assert all(batch["edge_index"].shape[1] >= 0 for batch in batches)

