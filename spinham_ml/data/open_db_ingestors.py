"""Offline-first adapters for public spin-Hamiltonian databases."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from spinham_ml.physics import WAVENUMBER_CM1_TO_MHZ
from spinham_ml.schema import (
    Fidelity,
    Source,
    SpinHamRecord,
    make_record_id,
)


class OpenDBIngestError(ValueError):
    """Raised when an external record cannot be safely normalized."""


class ADAQAdapter(Protocol):
    """Source adapter that isolates ADAQ transport and format changes."""

    name: str

    def load(self, source: str | Path) -> Iterable[Mapping[str, Any]]:
        """Yield source records without canonical-schema assumptions."""


@dataclass(frozen=True)
class RawOpenDBRecord:
    """Source-neutral intermediate representation before schema validation."""

    source: Source
    source_record_id: str
    structure_id: str
    atomic_numbers: Any
    positions: Any
    cell: Any
    is_periodic: bool
    charge: int
    spin_multiplicity: int
    defect_center: Any
    method: str
    fidelity: Fidelity
    label_limitations: str
    raw_uri: str
    source_adapter: str
    hyperfine_convention: str | None = None
    zfs_D_matrix: Any = None
    hyperfine_elec: Any = None
    hyperfine_eigenvalues: Any = None
    efg_V_matrix: Any = None
    zfs_unit: str = "MHz"
    hyperfine_unit: str = "MHz"
    efg_unit: str = "V / m^2"


class ADAQJsonDirectoryAdapter:
    """Load cached ADAQ JSON records from one file or a directory."""

    name = "adaq-json-directory-v1"

    def load(self, source: str | Path) -> Iterable[Mapping[str, Any]]:
        root = Path(source)
        paths = (
            [root]
            if root.is_file()
            else sorted(path for path in root.glob("*.json") if path.is_file())
        )
        if not paths:
            raise OpenDBIngestError(f"no ADAQ JSON files found under {root}")
        for path in paths:
            records = _load_json_records(path)
            for index, record in enumerate(records):
                value = dict(record)
                value.setdefault("_raw_uri", f"{path}#{index}")
                yield value


DEFAULT_ADAQ_ADAPTER = ADAQJsonDirectoryAdapter()


def ingest_qpod(path: str | Path) -> tuple[SpinHamRecord, ...]:
    """Ingest an ASE/QPOD SQLite database without requiring ASE."""
    database = Path(path)
    if not database.is_file():
        raise OpenDBIngestError(f"QPOD database does not exist: {database}")
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        tables = {
            str(row["name"])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        table = "systems" if "systems" in tables else None
        if table is None:
            raise OpenDBIngestError(
                f"{database} does not contain an ASE 'systems' table"
            )
        rows = connection.execute(
            f'SELECT * FROM "{table}" ORDER BY "id"'
        ).fetchall()

    raw_records = [
        _mapping_to_raw(
            Source.QPOD,
            _decode_qpod_row(row),
            method="GPAW/PBE",
            limitations=(
                "hyperfine labels are principal eigenvalues only; "
                "full tensors and eigenvector orientation are unavailable"
            ),
            raw_uri=f"{database}#systems/{row['id']}",
            source_adapter="ase-sqlite-v1",
            default_structure_id=f"qpod-{row['id']}",
            source_id_keys=("source_id", "unique_id", "id"),
        )
        for row in rows
    ]
    return normalize_open_db_records(raw_records)


def ingest_adaq(
    source: str | Path,
    *,
    adapter: ADAQAdapter = DEFAULT_ADAQ_ADAPTER,
) -> tuple[SpinHamRecord, ...]:
    """Ingest ADAQ records through an explicitly swappable source adapter."""
    raw_records = []
    for index, mapping in enumerate(adapter.load(source)):
        raw_records.append(
            _mapping_to_raw(
                Source.ADAQ,
                mapping,
                method="VASP/PBE",
                limitations=(
                    "low-fidelity PBE labels; source target coverage varies by "
                    "calculation"
                ),
                raw_uri=str(mapping.get("_raw_uri", f"{adapter.name}#{index}")),
                source_adapter=adapter.name,
                default_structure_id=f"adaq-{index}",
            )
        )
    return normalize_open_db_records(raw_records)


def ingest_jarvis_efg(source: str | Path) -> tuple[SpinHamRecord, ...]:
    """Ingest cached JARVIS-EFG JSON with explicit unit metadata."""
    path = Path(source)
    mappings = list(_load_json_records(path))
    raw_records = [
        _mapping_to_raw(
            Source.JARVIS_EFG,
            mapping,
            method="VASP/PBE",
            limitations=(
                "bulk EFG labels only; no defect-specific ZFS, hyperfine, or "
                "spin-strain labels"
            ),
            raw_uri=f"{path}#{index}",
            source_adapter="jarvis-efg-json-v1",
            default_structure_id=f"jarvis-efg-{index}",
        )
        for index, mapping in enumerate(mappings)
    ]
    return normalize_open_db_records(raw_records)


def ingest_materials_project(source: str | Path) -> tuple[SpinHamRecord, ...]:
    """Report that Materials Project normalization is intentionally deferred."""
    del source
    raise NotImplementedError(
        "Materials Project ingestion is deferred; use an explicit offline "
        "fixture and reviewed EFG/elasticity label mapping before enabling it"
    )


def normalize_open_db_records(
    records: Iterable[RawOpenDBRecord],
) -> tuple[SpinHamRecord, ...]:
    """Normalize and deduplicate parsed records in deterministic order."""
    normalized = [
        normalize_open_db_record(record) for record in records
    ]
    ids: dict[str, str] = {}
    for record in normalized:
        previous = ids.get(record.record_id)
        if previous is not None:
            raise OpenDBIngestError(
                f"duplicate record_id for raw sources {previous!r} and "
                f"{record.provenance.get('source_record_id')!r}"
            )
        ids[record.record_id] = record.provenance.get(
            "source_record_id", record.structure_id
        )
    return tuple(sorted(normalized, key=lambda record: record.record_id))


def normalize_open_db_record(raw: RawOpenDBRecord) -> SpinHamRecord:
    """Convert a source-intermediate record to the canonical schema."""
    try:
        source = Source(raw.source)
        fidelity = Fidelity(raw.fidelity)
    except (TypeError, ValueError) as exc:
        raise OpenDBIngestError(
            f"{raw.source_record_id}: invalid source or fidelity: {exc}"
        ) from exc
    atomic_numbers = np.asarray(raw.atomic_numbers)
    if atomic_numbers.ndim != 1:
        raise OpenDBIngestError(
            f"{raw.source_record_id}: atomic_numbers must be one-dimensional"
        )
    atom_count = atomic_numbers.size
    hyperfine, hyperfine_mask = _atom_label(
        raw.hyperfine_elec,
        atom_count,
        shape=(3, 3),
        name="hyperfine_elec",
        source_id=raw.source_record_id,
        factor=_hyperfine_factor(raw.hyperfine_unit),
    )
    if (
        hyperfine is not None
        and raw.hyperfine_convention != "nuclear_decoupled"
    ):
        raise OpenDBIngestError(
            f"{raw.source_record_id}: full hyperfine tensors require "
            "'hyperfine_convention=nuclear_decoupled'"
        )
    hyperfine_eigenvalues, hyperfine_eigenvalues_mask = _atom_label(
        raw.hyperfine_eigenvalues,
        atom_count,
        shape=(3,),
        name="hyperfine_eigenvalues",
        source_id=raw.source_record_id,
        factor=_hyperfine_factor(raw.hyperfine_unit),
    )
    efg, efg_mask = _atom_label(
        raw.efg_V_matrix,
        atom_count,
        shape=(3, 3),
        name="efg_V_matrix",
        source_id=raw.source_record_id,
        factor=_efg_factor(raw.efg_unit),
    )
    zfs = _optional_array(raw.zfs_D_matrix, "zfs_D_matrix", (3, 3))
    if zfs is not None:
        zfs = zfs * _zfs_factor(raw.zfs_unit)

    provenance = {
        "source_record_id": raw.source_record_id,
        "calculation_id": raw.source_record_id,
        "method": raw.method,
        "fidelity_basis": fidelity.value,
        "label_limitations": raw.label_limitations,
        "raw_uri": raw.raw_uri,
        "source_adapter": raw.source_adapter,
        "hyperfine_convention": raw.hyperfine_convention or "not_applicable",
        "zfs_unit": raw.zfs_unit,
        "hyperfine_unit": raw.hyperfine_unit,
        "efg_unit": raw.efg_unit,
    }
    record_id = make_record_id(
        structure_id=raw.structure_id,
        source=source,
        fidelity=fidelity,
        charge=raw.charge,
        spin_multiplicity=raw.spin_multiplicity,
        calculation_id=raw.source_record_id,
    )
    try:
        return SpinHamRecord(
            record_id=record_id,
            structure_id=raw.structure_id,
            source=source,
            fidelity=fidelity,
            is_periodic=raw.is_periodic,
            atomic_numbers=atomic_numbers,
            positions=raw.positions,
            cell=raw.cell,
            charge=raw.charge,
            spin_multiplicity=raw.spin_multiplicity,
            defect_center=raw.defect_center,
            zfs_D_matrix=zfs,
            hyperfine_elec=hyperfine,
            hyperfine_eigenvalues=hyperfine_eigenvalues,
            efg_V_matrix=efg,
            mask_zfs=zfs is not None,
            mask_hyperfine=hyperfine is not None,
            mask_hyperfine_eigenvalues=hyperfine_eigenvalues is not None,
            mask_efg=efg is not None,
            mask_hyperfine_atoms=hyperfine_mask,
            mask_hyperfine_eigenvalues_atoms=hyperfine_eigenvalues_mask,
            mask_efg_atoms=efg_mask,
            provenance=provenance,
        )
    except (TypeError, ValueError) as exc:
        raise OpenDBIngestError(
            f"{raw.source_record_id}: invalid canonical record: {exc}"
        ) from exc


def _mapping_to_raw(
    source: Source,
    mapping: Mapping[str, Any],
    *,
    method: str,
    limitations: str,
    raw_uri: str,
    source_adapter: str,
    default_structure_id: str,
    source_id_keys: Sequence[str] = ("source_id", "record_id", "id"),
) -> RawOpenDBRecord:
    source_id_value = _first(mapping, *source_id_keys)
    source_id = str(
        default_structure_id
        if source_id_value is None
        else source_id_value
    )
    structure_id = str(
        _first(mapping, "structure_id", "material_id", "jid")
        or default_structure_id
    )
    atoms = mapping.get("atoms")
    if not isinstance(atoms, Mapping):
        atoms = mapping
    atomic_numbers = _required(
        atoms, "atomic_numbers", "numbers", source_id=source_id
    )
    positions = _required(atoms, "positions", source_id=source_id)
    cell = _first(atoms, "cell", "lattice")
    pbc = _first(atoms, "pbc")
    if pbc is None:
        is_periodic = cell is not None
    else:
        decoded = np.asarray(pbc)
        is_periodic = bool(decoded.item() if decoded.ndim == 0 else np.any(decoded))
    if not is_periodic:
        cell = None
    defect_center = _first(mapping, "defect_center", "defect_position")
    try:
        fidelity = Fidelity(str(mapping.get("fidelity", "low")))
    except ValueError as exc:
        raise OpenDBIngestError(
            f"{source_id}: unsupported fidelity {mapping.get('fidelity')!r}"
        ) from exc
    labels = mapping.get("labels")
    if not isinstance(labels, Mapping):
        labels = mapping
    zfs = _first(labels, "zfs_D_matrix", "D_tensor", "zfs")
    hyperfine = _first(labels, "hyperfine_elec", "hyperfine_tensors")
    hyperfine_eigenvalues = _first(
        labels,
        "hyperfine_eigenvalues",
        "hyperfine_principal_values",
        "hyperfine",
    )
    efg = _first(labels, "efg_V_matrix", "efg", "efg_tensors")
    hyperfine_convention = mapping.get("hyperfine_convention")
    if (
        (hyperfine is not None or hyperfine_eigenvalues is not None)
        and not isinstance(hyperfine_convention, str)
    ):
        raise OpenDBIngestError(
            f"{source_id}: hyperfine labels require explicit "
            "'hyperfine_convention'"
        )
    return RawOpenDBRecord(
        source=source,
        source_record_id=source_id,
        structure_id=structure_id,
        atomic_numbers=atomic_numbers,
        positions=positions,
        cell=cell,
        is_periodic=is_periodic,
        charge=int(mapping.get("charge", 0)),
        spin_multiplicity=int(mapping.get("spin_multiplicity", 1)),
        defect_center=defect_center,
        method=str(mapping.get("method", method)),
        fidelity=fidelity,
        label_limitations=str(
            mapping.get("label_limitations", limitations)
        ),
        raw_uri=raw_uri,
        source_adapter=source_adapter,
        hyperfine_convention=(
            str(hyperfine_convention)
            if hyperfine_convention is not None
            else None
        ),
        zfs_D_matrix=zfs,
        hyperfine_elec=hyperfine,
        hyperfine_eigenvalues=hyperfine_eigenvalues,
        efg_V_matrix=efg,
        zfs_unit=_required_label_unit(
            mapping, zfs, "zfs_unit", "MHz", source_id
        ),
        hyperfine_unit=_required_label_unit(
            mapping,
            hyperfine if hyperfine is not None else hyperfine_eigenvalues,
            "hyperfine_unit",
            "MHz",
            source_id,
        ),
        efg_unit=_required_label_unit(
            mapping, efg, "efg_unit", "V / m^2", source_id
        ),
    )


def _decode_qpod_row(row: sqlite3.Row) -> dict[str, Any]:
    mapping: dict[str, Any] = {}
    for key in row.keys():
        value = row[key]
        if isinstance(value, (bytes, bytearray, memoryview)):
            mapping[key] = _decode_blob(key, bytes(value))
        elif isinstance(value, str) and value[:1] in {"{", "["}:
            try:
                mapping[key] = json.loads(value)
            except json.JSONDecodeError:
                mapping[key] = value
        else:
            mapping[key] = value
    for field in ("data", "key_value_pairs"):
        nested = mapping.pop(field, None)
        if isinstance(nested, Mapping):
            mapping.update(nested)
    return mapping


def _decode_blob(name: str, value: bytes) -> Any:
    stripped = value.lstrip()
    if stripped[:1] in {b"{", b"["}:
        return json.loads(stripped.decode("utf-8"))
    if name in {"numbers", "atomic_numbers"} and len(value) % 8 == 0:
        return np.frombuffer(value, dtype=np.int64).copy()
    if len(value) % 8 == 0:
        array = np.frombuffer(value, dtype=np.float64).copy()
        if name == "positions":
            return array.reshape((-1, 3))
        if name == "cell":
            return array.reshape((3, 3))
        return array
    return list(value)


def _load_json_records(path: Path) -> list[Mapping[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise OpenDBIngestError(f"could not load {path}: {exc}") from exc
    if isinstance(value, Mapping):
        records = value.get("records", [value])
    else:
        records = value
    if not isinstance(records, list) or not all(
        isinstance(record, Mapping) for record in records
    ):
        raise OpenDBIngestError(
            f"{path} must contain a mapping, or a list of mappings"
        )
    return list(records)


def _atom_label(
    value: Any,
    atom_count: int,
    *,
    shape: tuple[int, ...],
    name: str,
    source_id: str,
    factor: float,
) -> tuple[npt.NDArray[np.float64] | None, npt.NDArray[np.bool_] | None]:
    if value is None:
        return None, None
    dense = np.zeros((atom_count, *shape), dtype=np.float64)
    mask = np.zeros(atom_count, dtype=np.bool_)
    direct: npt.NDArray[np.float64] | None = None
    if not isinstance(value, Mapping):
        try:
            direct = np.asarray(value, dtype=np.float64)
        except (TypeError, ValueError):
            pass
    if (
        direct is not None
        and direct.dtype.kind != "O"
        and direct.shape == shape
        and atom_count == 1
    ):
        value = [value]
    entries: Iterable[tuple[Any, Any]]
    if isinstance(value, Mapping):
        entries = value.items()
    else:
        entries = enumerate(value)
    for raw_index, item in entries:
        index = int(raw_index)
        if index < 0 or index >= atom_count:
            raise OpenDBIngestError(
                f"{source_id}: {name} atom index {index} is out of range"
            )
        if item is None:
            continue
        converted = np.asarray(item, dtype=np.float64)
        if converted.shape != shape:
            raise OpenDBIngestError(
                f"{source_id}: {name}[{index}] must have shape {shape}, "
                f"got {converted.shape}"
            )
        if not np.all(np.isfinite(converted)):
            raise OpenDBIngestError(
                f"{source_id}: {name}[{index}] contains non-finite values"
            )
        dense[index] = converted * factor
        mask[index] = True
    if not np.any(mask):
        return None, None
    return dense, mask


def _optional_array(
    value: Any, name: str, shape: tuple[int, ...]
) -> npt.NDArray[np.float64] | None:
    if value is None:
        return None
    array = np.asarray(value, dtype=np.float64)
    if array.shape != shape:
        raise OpenDBIngestError(
            f"{name} must have shape {shape}, got {array.shape}"
        )
    if not np.all(np.isfinite(array)):
        raise OpenDBIngestError(f"{name} contains non-finite values")
    return array


def _first(mapping: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def _required(
    mapping: Mapping[str, Any], *keys: str, source_id: str
) -> Any:
    value = _first(mapping, *keys)
    if value is None:
        raise OpenDBIngestError(
            f"{source_id}: missing required source field "
            f"{'/'.join(keys)}"
        )
    return value


def _required_label_unit(
    mapping: Mapping[str, Any],
    label: Any,
    key: str,
    default: str,
    source_id: str,
) -> str:
    if label is not None and key not in mapping:
        raise OpenDBIngestError(
            f"{source_id}: labeled target requires explicit {key!r}"
        )
    return str(mapping.get(key, default))


def _zfs_factor(unit: str) -> float:
    normalized = unit.strip().lower().replace(" ", "")
    factors = {
        "mhz": 1.0,
        "ghz": 1.0e3,
        "cm-1": float(WAVENUMBER_CM1_TO_MHZ),
        "cm^-1": float(WAVENUMBER_CM1_TO_MHZ),
    }
    try:
        return factors[normalized]
    except KeyError as exc:
        raise OpenDBIngestError(f"unsupported ZFS unit {unit!r}") from exc


def _hyperfine_factor(unit: str) -> float:
    normalized = unit.strip().lower().replace(" ", "")
    if normalized == "mhz":
        return 1.0
    if normalized == "ghz":
        return 1.0e3
    raise OpenDBIngestError(f"unsupported hyperfine unit {unit!r}")


def _efg_factor(unit: str) -> float:
    normalized = unit.strip().lower().replace(" ", "").replace("*", "")
    factors = {
        "v/m^2": 1.0,
        "v/m2": 1.0,
        "v/angstrom^2": 1.0e20,
        "v/å^2": 1.0e20,
    }
    try:
        return factors[normalized]
    except KeyError as exc:
        raise OpenDBIngestError(f"unsupported EFG unit {unit!r}") from exc
