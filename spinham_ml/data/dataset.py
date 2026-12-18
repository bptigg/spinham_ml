"""Dataset conversion and collation for canonical spin-Hamiltonian records."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from spinham_ml.compatibility import require_exact_version
from spinham_ml.data.graph_builder import GraphConfig, build_graph
from spinham_ml.data.storage import RecordStore, SplitManifest
from spinham_ml.schema import SpinHamRecord

CACHE_VERSION = 1
_NODE_FIELDS = frozenset(
    {
        "atomic_numbers",
        "positions",
        "magmoms_low",
        "hyperfine_elec",
        "hyperfine_eigenvalues",
        "hyperfine_elec_low",
        "efg_V_matrix",
        "efg_V_matrix_low",
        "mask_hyperfine_atoms",
        "mask_hyperfine_eigenvalues_atoms",
        "mask_efg_atoms",
        "defect_offset",
        "defect_distance",
    }
)
_EDGE_FIELDS = frozenset(
    {
        "edge_index",
        "edge_shift",
        "edge_vector",
        "edge_distance",
    }
)
_METADATA_FIELDS = frozenset(
    {
        "record_id",
        "structure_id",
        "source",
        "fidelity",
        "group_id",
        "host",
        "hyperfine_convention",
        "corpus_type",
    }
)
_ATOM_MASK_FIELDS = frozenset(
    {
        "mask_hyperfine_atoms",
        "mask_hyperfine_eigenvalues_atoms",
        "mask_efg_atoms",
    }
)
_GLOBAL_FIELDS = frozenset(
    {
        "cell",
        "defect_center",
        "zfs_D_matrix",
        "zfs_D_matrix_low",
        "zfs_D_ss",
        "zfs_D_ss_low",
        "spin_strain_M",
        "is_periodic",
        "charge",
        "spin_multiplicity",
        "mask_zfs",
        "mask_zfs_ss",
        "mask_hyperfine",
        "mask_hyperfine_eigenvalues",
        "mask_efg",
        "mask_strain",
        "available_cell",
        "available_defect_center",
        "available_magmoms_low",
        "available_zfs_low",
        "available_zfs_ss_low",
        "available_hyperfine_low",
        "available_efg_low",
    }
)


class DatasetError(ValueError):
    """Raised for invalid dataset, cache, or collation operations."""


def _record_digest(record: SpinHamRecord) -> str:
    digest = hashlib.sha256()
    for key, value in sorted(record.to_numpy_dict().items()):
        digest.update(key.encode())
        if isinstance(value, np.ndarray):
            digest.update(value.dtype.str.encode())
            digest.update(json.dumps(value.shape).encode())
            digest.update(value.tobytes())
        else:
            digest.update(
                json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
            )
    return digest.hexdigest()


def _require_torch() -> Any:
    try:
        import torch
    except ImportError as exc:
        raise DatasetError(
            "SpinHamDataset requires the optional 'ml' dependencies"
        ) from exc
    return torch


def _tensor_shapes(record: SpinHamRecord) -> Mapping[str, tuple[int, ...]]:
    atoms = record.atomic_numbers.size
    return {
        "cell": (3, 3),
        "magmoms_low": (atoms,),
        "zfs_D_matrix": (3, 3),
        "zfs_D_matrix_low": (3, 3),
        "zfs_D_ss": (3, 3),
        "zfs_D_ss_low": (3, 3),
        "hyperfine_elec": (atoms, 3, 3),
        "hyperfine_eigenvalues": (atoms, 3),
        "hyperfine_elec_low": (atoms, 3, 3),
        "efg_V_matrix": (atoms, 3, 3),
        "efg_V_matrix_low": (atoms, 3, 3),
        "spin_strain_M": (3, 3, 3, 3),
        "mask_hyperfine_atoms": (atoms,),
        "mask_hyperfine_eigenvalues_atoms": (atoms,),
        "mask_efg_atoms": (atoms,),
    }


def record_to_tensors(
    record: SpinHamRecord,
    *,
    dtype: Any | None = None,
    group_id: str | None = None,
    graph_config: GraphConfig | None = None,
) -> dict[str, Any]:
    """Convert a validated record to dense masked tensors."""
    validated = SpinHamRecord.from_numpy_dict(record.to_numpy_dict())
    torch = _require_torch()
    float_dtype = dtype or torch.float64
    shapes = _tensor_shapes(validated)
    values: dict[str, Any] = {
        "record_id": validated.record_id,
        "structure_id": validated.structure_id,
        "source": validated.source.value,
        "fidelity": validated.fidelity.value,
        "group_id": group_id
        or validated.provenance.get("group_id", validated.structure_id),
        "host": validated.provenance.get("host", "unknown"),
        "hyperfine_convention": validated.provenance.get(
            "hyperfine_convention", "not_applicable"
        ),
        "corpus_type": validated.provenance.get("corpus_type", "unspecified"),
        "atomic_numbers": torch.as_tensor(
            validated.atomic_numbers, dtype=torch.long
        ),
        "positions": torch.as_tensor(validated.positions, dtype=float_dtype),
        "defect_center": torch.as_tensor(
            (
                np.zeros(3, dtype=np.float64)
                if validated.defect_center is None
                else validated.defect_center
            ),
            dtype=float_dtype,
        ),
        "charge": torch.tensor(validated.charge, dtype=torch.long),
        "spin_multiplicity": torch.tensor(
            validated.spin_multiplicity, dtype=torch.long
        ),
        "is_periodic": torch.tensor(validated.is_periodic, dtype=torch.bool),
        "mask_zfs": torch.tensor(validated.mask_zfs, dtype=torch.bool),
        "mask_zfs_ss": torch.tensor(validated.mask_zfs_ss, dtype=torch.bool),
        "mask_hyperfine": torch.tensor(
            validated.mask_hyperfine, dtype=torch.bool
        ),
        "mask_hyperfine_eigenvalues": torch.tensor(
            validated.mask_hyperfine_eigenvalues, dtype=torch.bool
        ),
        "mask_efg": torch.tensor(validated.mask_efg, dtype=torch.bool),
        "mask_strain": torch.tensor(validated.mask_strain, dtype=torch.bool),
        "available_cell": torch.tensor(
            validated.cell is not None, dtype=torch.bool
        ),
        "available_defect_center": torch.tensor(
            validated.defect_center is not None, dtype=torch.bool
        ),
        "available_magmoms_low": torch.tensor(
            validated.magmoms_low is not None, dtype=torch.bool
        ),
        "available_zfs_low": torch.tensor(
            validated.zfs_D_matrix_low is not None, dtype=torch.bool
        ),
        "available_zfs_ss_low": torch.tensor(
            validated.zfs_D_ss_low is not None, dtype=torch.bool
        ),
        "available_hyperfine_low": torch.tensor(
            validated.hyperfine_elec_low is not None, dtype=torch.bool
        ),
        "available_efg_low": torch.tensor(
            validated.efg_V_matrix_low is not None, dtype=torch.bool
        ),
    }
    for name, shape in shapes.items():
        value = getattr(validated, name)
        if value is None:
            if name in _ATOM_MASK_FIELDS:
                value = np.zeros(shape, dtype=np.bool_)
                tensor_dtype = torch.bool
            else:
                value = np.zeros(shape, dtype=np.float64)
                tensor_dtype = float_dtype
        elif value.dtype.kind == "b":
            tensor_dtype = torch.bool
        else:
            tensor_dtype = float_dtype
        values[name] = torch.as_tensor(value, dtype=tensor_dtype)
    if graph_config is not None:
        graph = build_graph(validated, config=graph_config)
        values.update(
            {
                "edge_index": torch.as_tensor(
                    graph.edge_index, dtype=torch.long
                ),
                "edge_shift": torch.as_tensor(
                    graph.edge_shift, dtype=torch.long
                ),
                "edge_vector": torch.as_tensor(
                    graph.edge_vector, dtype=float_dtype
                ),
                "edge_distance": torch.as_tensor(
                    graph.edge_distance, dtype=float_dtype
                ),
                "defect_offset": torch.as_tensor(
                    graph.defect_offset, dtype=float_dtype
                ),
                "defect_distance": torch.as_tensor(
                    graph.defect_distance, dtype=float_dtype
                ),
            }
        )
    return values


def _make_pyg_data(values: Mapping[str, Any]) -> Any | None:
    try:
        from torch_geometric.data import Data
    except ImportError:
        return None

    class SpinHamData(Data):
        def __cat_dim__(self, key: str, value: Any, *args: Any, **kwargs: Any) -> Any:
            if key in _GLOBAL_FIELDS:
                return None
            return super().__cat_dim__(key, value, *args, **kwargs)

        def __inc__(self, key: str, value: Any, *args: Any, **kwargs: Any) -> Any:
            return super().__inc__(key, value, *args, **kwargs)

    return SpinHamData(
        **values,
        num_nodes=int(values["atomic_numbers"].shape[0]),
    )


class SpinHamDataset:
    """Map-style dataset backed by a :class:`RecordStore` or records."""

    def __init__(
        self,
        source: RecordStore | Sequence[SpinHamRecord],
        *,
        split: str | None = None,
        manifest: SplitManifest | None = None,
        cache_dir: str | os.PathLike[str] | None = None,
        cache_version: int = CACHE_VERSION,
        dtype: Any | None = None,
        graph_config: GraphConfig | None = None,
    ) -> None:
        self.source = source
        self.split = split
        self.manifest = manifest
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.cache_version = cache_version
        self.dtype = dtype or _require_torch().float64
        self.graph_config = graph_config
        if isinstance(source, RecordStore):
            available = set(source.record_ids())
            if split is None:
                self.record_ids = tuple(sorted(available))
            else:
                if manifest is None:
                    raise DatasetError("a split requires a SplitManifest")
                self.record_ids = manifest.record_ids(split)
            unknown = set(self.record_ids) - available
            if unknown:
                raise DatasetError(
                    f"manifest refers to records absent from the store: "
                    f"{sorted(unknown)}"
                )
        else:
            if split is not None or manifest is not None:
                raise DatasetError("in-memory records do not accept split manifests")
            records = [
                SpinHamRecord.from_numpy_dict(record.to_numpy_dict())
                for record in source
            ]
            self._records = {record.record_id: record for record in records}
            if len(self._records) != len(records):
                raise DatasetError(
                    "in-memory records contain duplicate record_id values"
                )
            self.record_ids = tuple(record.record_id for record in records)

    def __len__(self) -> int:
        return len(self.record_ids)

    def __getitem__(self, index: int) -> Any:
        record_id = self.record_ids[index]
        record = self._load_record(record_id)
        group_id = (
            self.source.get_group_id(record_id)
            if isinstance(self.source, RecordStore)
            else None
        )
        values = record_to_tensors(
            record,
            dtype=self.dtype,
            group_id=group_id,
            graph_config=self.graph_config,
        )
        pyg_data = _make_pyg_data(values)
        return values if pyg_data is None else pyg_data

    def get(self, index: int) -> Any:
        """PyG-compatible alias for :meth:`__getitem__`."""
        return self[index]

    def _load_record(self, record_id: str) -> SpinHamRecord:
        if isinstance(self.source, RecordStore):
            record = self.source.get(record_id)
        else:
            record = self._records[record_id]
        validated = SpinHamRecord.from_numpy_dict(record.to_numpy_dict())
        if self.cache_dir is None:
            return validated
        cache_file = self.cache_dir / str(self.cache_version) / f"{record_id}.h5"
        source_digest = _record_digest(validated)
        if cache_file.exists():
            if not self._cache_matches(cache_file, record_id, source_digest):
                raise DatasetError(
                    f"cache metadata is incompatible: {cache_file}"
                )
            cached = SpinHamRecord.from_hdf5(cache_file)
            if cached.record_id != record_id:
                raise DatasetError(f"cache record mismatch: {cache_file}")
            return cached

        cache_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_file.with_suffix(f".{os.getpid()}.tmp")
        try:
            validated.to_hdf5(temporary)
            with self._open_hdf5(temporary) as handle:
                handle.attrs["cache_version"] = self.cache_version
                handle.attrs["source_digest"] = source_digest
            os.replace(temporary, cache_file)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return validated

    def _cache_matches(
        self, path: Path, record_id: str, source_digest: str
    ) -> bool:
        with self._open_hdf5(path, "r") as handle:
            cache_version = handle.attrs.get("cache_version")
            try:
                require_exact_version(
                    "cache",
                    cache_version,
                    self.cache_version,
                    "Delete this incompatible cache and regenerate it "
                    "with this release.",
                )
            except ValueError as exc:
                raise DatasetError(f"cache metadata is incompatible: {exc}") from exc
            return (
                str(handle.attrs.get("record_id")) == record_id
                and str(handle.attrs.get("source_digest")) == source_digest
            )

    @staticmethod
    def _open_hdf5(path: Path, mode: str = "r+"):
        import h5py

        return h5py.File(path, mode)


def collate_records(examples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Collate dense record mappings without shape loss across atom counts."""
    if not examples:
        raise DatasetError("cannot collate an empty sequence")
    torch = _require_torch()
    first_keys = set(examples[0].keys())
    if any(set(example.keys()) != first_keys for example in examples):
        raise DatasetError("all dataset examples must expose the same fields")

    batch: dict[str, Any] = {}
    lengths = [
        int(example["atomic_numbers"].shape[0]) for example in examples
    ]
    for key in sorted(first_keys):
        values = [example[key] for example in examples]
        if key == "num_nodes":
            batch[key] = sum(int(value) for value in values)
        elif key in _METADATA_FIELDS:
            batch[key] = list(values)
        elif key in _NODE_FIELDS:
            batch[key] = torch.cat(values, dim=0)
        elif key == "edge_index":
            offsets = torch.tensor(
                [0, *np.cumsum(lengths[:-1]).tolist()], dtype=torch.long
            )
            batch[key] = torch.cat(
                [value + offset for value, offset in zip(values, offsets, strict=True)],
                dim=1,
            )
        elif key in _EDGE_FIELDS:
            batch[key] = torch.cat(values, dim=0)
        elif key in _GLOBAL_FIELDS:
            batch[key] = torch.stack(values, dim=0)
        else:
            raise DatasetError(f"unknown dataset field {key!r}")
    batch["batch"] = torch.repeat_interleave(
        torch.arange(len(examples), dtype=torch.long),
        torch.tensor(lengths, dtype=torch.long),
    )
    return batch

