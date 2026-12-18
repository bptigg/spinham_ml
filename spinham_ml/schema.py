"""Versioned canonical records for spin-Hamiltonian training data."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from enum import Enum
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import numpy.typing as npt

from spinham_ml.compatibility import require_exact_version

SCHEMA_VERSION = 3


class Source(str, Enum):
    """Supported provenance classes for canonical records."""

    VASP = "vasp"
    ORCA = "orca"
    QE = "qe"
    QPOD = "qpod"
    ADAQ = "adaq"
    JARVIS_EFG = "jarvis_efg"
    MATERIALS_PROJECT = "materials_project"
    QUANTUM_DEFECTS = "quantum_defects"
    SYNTHETIC = "synthetic"


class Fidelity(str, Enum):
    """Calculation fidelity labels used for multi-fidelity learning."""

    LOW = "low"
    HIGH = "high"


class SchemaValidationError(ValueError):
    """Raised when a record violates the canonical schema."""


ARRAY_UNITS: Mapping[str, str] = {
    "positions": "angstrom",
    "cell": "angstrom",
    "defect_center": "angstrom",
    "magmoms_low": "bohr_magneton",
    "zfs_D_matrix": "MHz",
    "zfs_D_matrix_low": "MHz",
    "zfs_D_ss": "MHz",
    "zfs_D_ss_low": "MHz",
    "hyperfine_elec": "MHz",
    "hyperfine_eigenvalues": "MHz",
    "hyperfine_elec_low": "MHz",
    "efg_V_matrix": "V / m^2",
    "efg_V_matrix_low": "V / m^2",
    "spin_strain_M": "MHz / strain",
}

_FLOAT_FIELDS = frozenset(ARRAY_UNITS)
_MAX_MASS_NUMBER = 300
_V3_NEW_FIELDS = ("zfs_D_ss", "zfs_D_ss_low", "mask_zfs_ss", "mass_numbers")
_ATOM_MASK_FIELDS = {
    "mask_hyperfine_atoms",
    "mask_hyperfine_eigenvalues_atoms",
    "mask_efg_atoms",
}


def make_record_id(
    *,
    structure_id: str,
    source: Source | str,
    fidelity: Fidelity | str,
    charge: int = 0,
    spin_multiplicity: int = 1,
    calculation_id: str | None = None,
) -> str:
    """Return a deterministic identifier for a structure/calculation tuple."""
    try:
        source_value = Source(source).value
        fidelity_value = Fidelity(fidelity).value
    except ValueError as exc:
        raise SchemaValidationError(str(exc)) from exc

    identity = {
        "calculation_id": calculation_id,
        "charge": charge,
        "fidelity": fidelity_value,
        "source": source_value,
        "spin_multiplicity": spin_multiplicity,
        "structure_id": structure_id,
    }
    payload = json.dumps(identity, sort_keys=True, separators=(",", ":"))
    return f"shmr_{hashlib.sha256(payload.encode()).hexdigest()[:24]}"


def _migration_hint(actual: Any, noun: str) -> str:
    if (
        isinstance(actual, (int, np.integer))
        and not isinstance(actual, (bool, np.bool_))
        and int(actual) == 2
    ):
        return (
            f"This {noun} is schema version 2; apply "
            "spinham_ml.schema.migrate_record_mapping_v2_to_v3 explicitly, "
            "then re-export it. Migration is never applied silently."
        )
    return f"Run an explicit schema migration, then re-export the {noun}."


def migrate_record_mapping_v2_to_v3(mapping: Mapping[str, Any]) -> dict[str, Any]:
    """Return a schema-v3 mapping from a schema-v2 record mapping (pure).

    The new fields ``zfs_D_ss``, ``zfs_D_ss_low``, ``mask_zfs_ss`` and
    ``mass_numbers`` are set to ``None``/``None``/``False``/``None``. Any
    input that is not exactly at schema version 2 is refused.
    """
    version = mapping.get("schema_version")
    if type(version) is not int and not isinstance(version, np.integer):
        raise SchemaValidationError(
            f"migration requires schema_version 2, got {version!r}"
        )
    if int(version) != 2:
        raise SchemaValidationError(
            f"migration requires schema_version 2, got {version!r}"
        )
    present = [name for name in _V3_NEW_FIELDS if name in mapping]
    if present:
        raise SchemaValidationError(
            f"schema v2 mapping must not contain v3 fields: {present}"
        )
    result = dict(mapping)
    result["schema_version"] = 3
    result["zfs_D_ss"] = None
    result["zfs_D_ss_low"] = None
    result["mask_zfs_ss"] = False
    result["mass_numbers"] = None
    units = dict(result.get("units", {}))
    units["zfs_D_ss"] = "MHz"
    units["zfs_D_ss_low"] = "MHz"
    result["units"] = units
    return result


@dataclass(eq=False)
class SpinHamRecord:
    """Canonical, validated representation of one calculated structure."""

    record_id: str
    structure_id: str
    source: Source
    fidelity: Fidelity
    is_periodic: bool
    atomic_numbers: npt.NDArray[np.int64]
    positions: npt.NDArray[np.float64]
    cell: npt.NDArray[np.float64] | None
    charge: int
    spin_multiplicity: int
    defect_center: npt.NDArray[np.float64] | None
    magmoms_low: npt.NDArray[np.float64] | None = None
    zfs_D_matrix: npt.NDArray[np.float64] | None = None
    hyperfine_elec: npt.NDArray[np.float64] | None = None
    hyperfine_eigenvalues: npt.NDArray[np.float64] | None = None
    efg_V_matrix: npt.NDArray[np.float64] | None = None
    spin_strain_M: npt.NDArray[np.float64] | None = None
    # Low-fidelity prior for the TOTAL zero-field splitting D (decision D1b).
    zfs_D_matrix_low: npt.NDArray[np.float64] | None = None
    hyperfine_elec_low: npt.NDArray[np.float64] | None = None
    efg_V_matrix_low: npt.NDArray[np.float64] | None = None
    mask_zfs: bool = False
    mask_hyperfine: bool = False
    mask_hyperfine_eigenvalues: bool = False
    mask_efg: bool = False
    mask_strain: bool = False
    mask_hyperfine_atoms: npt.NDArray[np.bool_] | None = None
    mask_hyperfine_eigenvalues_atoms: npt.NDArray[np.bool_] | None = None
    mask_efg_atoms: npt.NDArray[np.bool_] | None = None
    provenance: Mapping[str, str] = field(default_factory=dict)
    units: Mapping[str, str] = field(default_factory=lambda: dict(ARRAY_UNITS))
    # Schema v3 additions (decisions D1, D3). ``zfs_D_ss`` is the spin-spin
    # part of D only; it is never the total zero-field splitting.
    zfs_D_ss: npt.NDArray[np.float64] | None = None
    zfs_D_ss_low: npt.NDArray[np.float64] | None = None
    mask_zfs_ss: bool = False
    mass_numbers: npt.NDArray[np.int64] | None = None
    schema_version: int = field(default=SCHEMA_VERSION, init=False)

    def __post_init__(self) -> None:
        self._validate_scalar_metadata()
        self._normalize_arrays()
        self._validate_geometry()
        self._validate_targets()
        self._validate_masks()
        self._validate_units()

    def _validate_scalar_metadata(self) -> None:
        try:
            require_exact_version(
                "record schema",
                self.schema_version,
                SCHEMA_VERSION,
                "Re-export the record with this spinham_ml release.",
            )
        except ValueError as exc:
            raise SchemaValidationError(str(exc)) from exc
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise SchemaValidationError("record_id must be a non-empty string")
        if not isinstance(self.structure_id, str) or not self.structure_id.strip():
            raise SchemaValidationError("structure_id must be a non-empty string")
        try:
            self.source = Source(self.source)
        except (TypeError, ValueError) as exc:
            raise SchemaValidationError(f"invalid source {self.source!r}") from exc
        try:
            self.fidelity = Fidelity(self.fidelity)
        except (TypeError, ValueError) as exc:
            raise SchemaValidationError(f"invalid fidelity {self.fidelity!r}") from exc
        if not isinstance(self.is_periodic, bool):
            raise SchemaValidationError("is_periodic must be a bool")
        if not isinstance(self.charge, int) or isinstance(self.charge, bool):
            raise SchemaValidationError("charge must be an integer")
        if (
            not isinstance(self.spin_multiplicity, int)
            or isinstance(self.spin_multiplicity, bool)
            or self.spin_multiplicity < 1
        ):
            raise SchemaValidationError("spin_multiplicity must be a positive integer")
        if not isinstance(self.provenance, Mapping):
            raise SchemaValidationError("provenance must be a mapping of strings")
        normalized_provenance = {}
        for key, value in self.provenance.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise SchemaValidationError(
                    "provenance keys and values must be strings"
                )
            normalized_provenance[key] = value
        self.provenance = normalized_provenance

    def _normalize_arrays(self) -> None:
        atomic_numbers = np.asarray(self.atomic_numbers)
        if atomic_numbers.dtype.kind not in {"i", "u"}:
            raise SchemaValidationError("atomic_numbers must have an integer dtype")
        self.atomic_numbers = atomic_numbers.astype(np.int64, copy=True)

        for name in _FLOAT_FIELDS:
            value = getattr(self, name)
            if value is not None:
                array = np.asarray(value)
                if array.dtype.kind not in {"f", "i", "u"}:
                    raise SchemaValidationError(
                        f"{name} must contain real numeric values"
                    )
                setattr(self, name, array.astype(np.float64, copy=True))

        if self.mass_numbers is not None:
            mass_numbers = np.asarray(self.mass_numbers)
            if mass_numbers.dtype.kind not in {"i", "u"}:
                raise SchemaValidationError("mass_numbers must have an integer dtype")
            self.mass_numbers = mass_numbers.astype(np.int64, copy=True)

        for name in _ATOM_MASK_FIELDS:
            value = getattr(self, name)
            if value is not None:
                array = np.asarray(value)
                if array.dtype.kind != "b":
                    raise SchemaValidationError(f"{name} must have a bool dtype")
                setattr(self, name, array.astype(np.bool_, copy=True))

    def _validate_geometry(self) -> None:
        if self.atomic_numbers.ndim != 1 or self.atomic_numbers.size == 0:
            raise SchemaValidationError("atomic_numbers must have shape (N,), N > 0")
        atom_count = self.atomic_numbers.size
        if np.any(self.atomic_numbers < 1) or np.any(self.atomic_numbers > 118):
            raise SchemaValidationError("atomic_numbers must be valid 1..118 values")
        self._require_shape_and_finite("positions", self.positions, (atom_count, 3))
        if self.defect_center is not None:
            self._require_shape_and_finite(
                "defect_center", self.defect_center, (3,)
            )
        if self.mass_numbers is not None:
            if self.mass_numbers.shape != (atom_count,):
                raise SchemaValidationError(
                    f"mass_numbers must have shape ({atom_count},), "
                    f"got {self.mass_numbers.shape}"
                )
            lower = np.where(self.mass_numbers == 0, 0, self.atomic_numbers)
            if np.any(self.mass_numbers < 0) or np.any(
                self.mass_numbers > _MAX_MASS_NUMBER
            ):
                raise SchemaValidationError(
                    f"mass_numbers entries must be 0 or in Z..{_MAX_MASS_NUMBER}"
                )
            if np.any(self.mass_numbers < lower):
                raise SchemaValidationError(
                    "mass_numbers entries must be 0 or at least atomic_numbers"
                )
        if self.magmoms_low is not None:
            self._require_shape_and_finite(
                "magmoms_low", self.magmoms_low, (atom_count,)
            )

        if self.is_periodic:
            if self.cell is None:
                raise SchemaValidationError("periodic records require a cell")
            self._require_shape_and_finite("cell", self.cell, (3, 3))
            if abs(float(np.linalg.det(self.cell))) <= 1e-12:
                raise SchemaValidationError("periodic cell must be nonsingular")
        elif self.cell is not None:
            raise SchemaValidationError("cluster records must use cell=None")

    def _validate_targets(self) -> None:
        atom_count = self.atomic_numbers.size
        shapes = {
            "zfs_D_matrix": (3, 3),
            "zfs_D_matrix_low": (3, 3),
            "zfs_D_ss": (3, 3),
            "zfs_D_ss_low": (3, 3),
            "hyperfine_elec": (atom_count, 3, 3),
            "hyperfine_eigenvalues": (atom_count, 3),
            "hyperfine_elec_low": (atom_count, 3, 3),
            "efg_V_matrix": (atom_count, 3, 3),
            "efg_V_matrix_low": (atom_count, 3, 3),
            "spin_strain_M": (3, 3, 3, 3),
        }
        for name, shape in shapes.items():
            value = getattr(self, name)
            if value is not None:
                self._require_shape_and_finite(name, value, shape)

        for name in ("zfs_D_matrix", "zfs_D_matrix_low", "zfs_D_ss", "zfs_D_ss_low"):
            value = getattr(self, name)
            if value is not None:
                self._validate_symmetric_traceless(name, value)

        for name in ("efg_V_matrix", "efg_V_matrix_low"):
            value = getattr(self, name)
            if value is not None:
                self._validate_symmetric_traceless(name, value)

        if self.spin_strain_M is not None:
            self._validate_spin_strain(self.spin_strain_M)

    def _validate_masks(self) -> None:
        mask_target_pairs = (
            ("mask_zfs", "zfs_D_matrix"),
            ("mask_zfs_ss", "zfs_D_ss"),
            ("mask_hyperfine", "hyperfine_elec"),
            (
                "mask_hyperfine_eigenvalues",
                "hyperfine_eigenvalues",
            ),
            ("mask_efg", "efg_V_matrix"),
            ("mask_strain", "spin_strain_M"),
        )
        for mask_name, target_name in mask_target_pairs:
            mask = getattr(self, mask_name)
            target = getattr(self, target_name)
            if not isinstance(mask, bool):
                raise SchemaValidationError(f"{mask_name} must be a bool")
            if mask != (target is not None):
                raise SchemaValidationError(
                    f"{mask_name} must agree with presence of {target_name}"
                )

        atom_count = self.atomic_numbers.size
        for target_name, mask_name in (
            ("hyperfine_elec", "mask_hyperfine_atoms"),
            (
                "hyperfine_eigenvalues",
                "mask_hyperfine_eigenvalues_atoms",
            ),
            ("efg_V_matrix", "mask_efg_atoms"),
        ):
            target = getattr(self, target_name)
            atom_mask = getattr(self, mask_name)
            if target is None:
                if atom_mask is not None:
                    raise SchemaValidationError(
                        f"{mask_name} must be None when {target_name} is absent"
                    )
                continue
            if atom_mask is None:
                raise SchemaValidationError(
                    f"{mask_name} is required when {target_name} is present"
                )
            if atom_mask.shape != (atom_count,):
                raise SchemaValidationError(
                    f"{mask_name} must have shape ({atom_count},)"
                )
            if not np.any(atom_mask):
                raise SchemaValidationError(
                    f"{mask_name} must mark at least one available atom"
                )

    def _validate_units(self) -> None:
        if not isinstance(self.units, Mapping):
            raise SchemaValidationError("units must be a mapping")
        units = dict(self.units)
        if units != dict(ARRAY_UNITS):
            raise SchemaValidationError(
                f"units must exactly match ARRAY_UNITS in schema version "
                f"{SCHEMA_VERSION}"
            )
        self.units = units

    @staticmethod
    def _require_shape_and_finite(
        name: str, value: npt.NDArray[np.generic], shape: tuple[int, ...]
    ) -> None:
        if value.shape != shape:
            raise SchemaValidationError(
                f"{name} must have shape {shape}, got {value.shape}"
            )
        if not np.all(np.isfinite(value)):
            raise SchemaValidationError(f"{name} contains non-finite values")

    @staticmethod
    def _validate_symmetric_traceless(
        name: str,
        value: npt.NDArray[np.float64],
        *,
        rtol: float = 1e-7,
        atol: float = 1e-8,
    ) -> None:
        transposed = np.swapaxes(value, -1, -2)
        if not np.allclose(value, transposed, rtol=rtol, atol=atol):
            raise SchemaValidationError(f"{name} must be symmetric")
        traces = np.trace(value, axis1=-2, axis2=-1)
        scales = np.max(np.abs(value), axis=(-2, -1))
        tolerances = atol + rtol * np.maximum(scales, 1.0)
        if not np.all(np.abs(traces) <= tolerances):
            raise SchemaValidationError(f"{name} must be traceless")

    @staticmethod
    def _validate_spin_strain(
        value: npt.NDArray[np.float64],
        *,
        rtol: float = 1e-7,
        atol: float = 1e-8,
    ) -> None:
        if not np.allclose(value, value.swapaxes(0, 1), rtol=rtol, atol=atol):
            raise SchemaValidationError(
                "spin_strain_M must be symmetric in the first pair"
            )
        if not np.allclose(value, value.swapaxes(2, 3), rtol=rtol, atol=atol):
            raise SchemaValidationError(
                "spin_strain_M must be symmetric in the second pair"
            )
        trace = np.einsum("iikl->kl", value)
        tolerance = atol + rtol * max(float(np.max(np.abs(value))), 1.0)
        if not np.all(np.abs(trace) <= tolerance):
            raise SchemaValidationError(
                "spin_strain_M must be traceless over the first pair"
            )

    def to_numpy_dict(self) -> dict[str, Any]:
        """Return a deep-copy mapping suitable for NumPy-based storage."""
        result: dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, np.ndarray):
                result[item.name] = value.copy()
            elif isinstance(value, Enum):
                result[item.name] = value.value
            elif isinstance(value, Mapping):
                result[item.name] = dict(value)
            else:
                result[item.name] = value
        return result

    @classmethod
    def from_numpy_dict(cls, value: Mapping[str, Any]) -> SpinHamRecord:
        """Validate and construct a record from :meth:`to_numpy_dict` output."""
        expected = {item.name for item in fields(cls) if item.init}
        unexpected = set(value) - expected - {"schema_version"}
        if unexpected:
            raise SchemaValidationError(
                f"unexpected record fields: {sorted(unexpected)}"
            )
        try:
            require_exact_version(
                "record schema",
                value.get("schema_version"),
                SCHEMA_VERSION,
                _migration_hint(value.get("schema_version"), "record"),
            )
        except ValueError as exc:
            raise SchemaValidationError(str(exc)) from exc
        try:
            return cls(**{key: item for key, item in value.items() if key in expected})
        except TypeError as exc:
            raise SchemaValidationError(f"invalid record mapping: {exc}") from exc

    def equivalent(
        self,
        other: object,
        *,
        rtol: float = 1e-12,
        atol: float = 1e-12,
    ) -> bool:
        """Compare records, using tolerant equality for NumPy arrays."""
        if not isinstance(other, SpinHamRecord):
            return False
        if type(self) is not type(other):
            return False
        for item in fields(self):
            left = getattr(self, item.name)
            right = getattr(other, item.name)
            if isinstance(left, np.ndarray):
                if not isinstance(right, np.ndarray):
                    return False
                if not np.array_equal(left, right) and not np.allclose(
                    left, right, rtol=rtol, atol=atol
                ):
                    return False
            elif isinstance(right, np.ndarray):
                return False
            elif left != right:
                return False
        return True

    def to_hdf5(self, path: str | os.PathLike[str]) -> None:
        """Write the complete record atomically to an HDF5 file."""
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_name = tempfile.mkstemp(
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".tmp",
        )
        os.close(file_descriptor)
        temporary = Path(temporary_name)
        try:
            with h5py.File(temporary, "w") as handle:
                handle.attrs["schema_version"] = self.schema_version
                handle.attrs["record_id"] = self.record_id
                handle.attrs["structure_id"] = self.structure_id
                handle.attrs["source"] = self.source.value
                handle.attrs["fidelity"] = self.fidelity.value
                handle.attrs["is_periodic"] = self.is_periodic
                handle.attrs["charge"] = self.charge
                handle.attrs["spin_multiplicity"] = self.spin_multiplicity
                handle.attrs["provenance"] = json.dumps(self.provenance, sort_keys=True)
                handle.attrs["units"] = json.dumps(self.units, sort_keys=True)

                arrays = handle.create_group("arrays")
                for item in fields(self):
                    value = getattr(self, item.name)
                    if isinstance(value, np.ndarray):
                        dataset = arrays.create_dataset(
                            item.name, data=value, compression="gzip"
                        )
                        if item.name in self.units:
                            dataset.attrs["unit"] = self.units[item.name]
                    elif value is None and item.name in _FLOAT_FIELDS:
                        arrays[item.name] = h5py.Empty("f8")
                    elif value is None and item.name == "mass_numbers":
                        arrays[item.name] = h5py.Empty("i8")

                for mask_name in (
                    "mask_zfs",
                    "mask_hyperfine",
                    "mask_hyperfine_eigenvalues",
                    "mask_efg",
                    "mask_strain",
                    "mask_zfs_ss",
                ):
                    handle.attrs[mask_name] = getattr(self, mask_name)
            os.replace(temporary, output)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    @classmethod
    def from_hdf5(cls, path: str | os.PathLike[str]) -> SpinHamRecord:
        """Read and validate a complete record from HDF5."""
        with h5py.File(path, "r") as handle:
            try:
                stored_version = handle.attrs["schema_version"]
            except KeyError as exc:
                raise SchemaValidationError(
                    "HDF5 file is missing schema_version"
                ) from exc
            try:
                require_exact_version(
                    "HDF5 record schema",
                    stored_version,
                    SCHEMA_VERSION,
                    _migration_hint(stored_version, "file"),
                )
            except ValueError as exc:
                raise SchemaValidationError(str(exc)) from exc

            required_attrs = {
                "record_id",
                "structure_id",
                "source",
                "fidelity",
                "is_periodic",
                "charge",
                "spin_multiplicity",
                "provenance",
                "units",
                "mask_zfs",
                "mask_hyperfine",
                "mask_hyperfine_eigenvalues",
                "mask_efg",
                "mask_strain",
                "mask_zfs_ss",
            }
            missing = required_attrs - set(handle.attrs)
            if missing:
                raise SchemaValidationError(
                    f"HDF5 file is missing attributes: {sorted(missing)}"
                )
            if "arrays" not in handle:
                raise SchemaValidationError("HDF5 file is missing arrays group")

            data: dict[str, Any] = {
                "schema_version": stored_version,
                "record_id": str(handle.attrs["record_id"]),
                "structure_id": str(handle.attrs["structure_id"]),
                "source": str(handle.attrs["source"]),
                "fidelity": str(handle.attrs["fidelity"]),
                "is_periodic": bool(handle.attrs["is_periodic"]),
                "charge": int(handle.attrs["charge"]),
                "spin_multiplicity": int(handle.attrs["spin_multiplicity"]),
                "provenance": json.loads(str(handle.attrs["provenance"])),
                "units": json.loads(str(handle.attrs["units"])),
            }
            for mask_name in (
                "mask_zfs",
                "mask_hyperfine",
                "mask_hyperfine_eigenvalues",
                "mask_efg",
                "mask_strain",
                "mask_zfs_ss",
            ):
                data[mask_name] = bool(handle.attrs[mask_name])

            for name in {
                "atomic_numbers",
                "positions",
                "defect_center",
                *_FLOAT_FIELDS,
                *_ATOM_MASK_FIELDS,
                "mass_numbers",
            }:
                if name not in handle["arrays"]:
                    if name in {
                        "atomic_numbers",
                        "positions",
                        "defect_center",
                    }:
                        raise SchemaValidationError(
                            f"HDF5 file is missing {name} array"
                        )
                    data[name] = None
                    continue
                dataset = handle["arrays"][name]
                if isinstance(dataset, h5py.Dataset):
                    space = dataset.id.get_space()
                    if space.get_simple_extent_type() == h5py.h5s.NULL:
                        data[name] = None
                    else:
                        data[name] = dataset[...]
                        if name in data["units"]:
                            if dataset.attrs.get("unit") != data["units"][name]:
                                raise SchemaValidationError(
                                    f"unit metadata mismatch for {name}"
                                )
                else:
                    raise SchemaValidationError(f"HDF5 field {name} is not a dataset")

        return cls.from_numpy_dict(data)
