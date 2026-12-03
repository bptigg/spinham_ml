"""Optional, value-only contracts for downstream spin-dynamics software.

This module deliberately does not import PyCCE or QuTiP.  It validates and
exports numerical coefficients; it does not construct or execute a
Hamiltonian.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from enum import Enum
from numbers import Integral, Real
from pathlib import Path
from typing import Any

import numpy as np

from spinham_ml.compatibility import (
    PREDICTION_ARTIFACT_VERSION,
    require_exact_version,
)
from spinham_ml.physics import (
    MHZ_TO_RAD_PER_NS,
    PhysicsValidationError,
    element_symbol,
)
from spinham_ml.schema import SCHEMA_VERSION

SPIN_DYNAMICS_CONTRACT_VERSION = 1
TENSOR_ORDER = "row-major xyz"
HAMILTONIAN_CONVENTION = "H/h (ordinary frequency)"


class SpinDynamicsExportError(ValueError):
    """Raised when a prediction cannot be exported without reinterpretation."""


class SpinDynamicsTarget(str, Enum):
    """Supported downstream value interfaces."""

    PYCCE = "pycce"
    QUTIP = "qutip"


@dataclass(frozen=True)
class SpinDynamicsAtom:
    """One atom-local spin-dynamics coefficient block."""

    atom_index: int
    atomic_number: int
    mass_number: int
    isotope: str
    nuclear_spin: float
    hyperfine: np.ndarray | None = None
    quadrupole: np.ndarray | None = None


@dataclass(frozen=True)
class SpinDynamicsValues:
    """Typed downstream values, explicitly not an executed simulation."""

    contract_version: int
    target: str
    record_id: str
    frequency_unit: str
    hamiltonian_convention: str
    tensor_order: str
    electron_spin: float
    terms: tuple[str, ...]
    zfs: np.ndarray | None
    atoms: tuple[SpinDynamicsAtom, ...]
    simulation_executed: bool = False

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return _json_value(asdict(self))


def build_pycce_values(
    prediction: Mapping[str, Any],
    *,
    record_id: str | None = None,
    terms: Sequence[str] = ("zfs", "hyperfine", "quadrupole"),
    tensor_order: str = TENSOR_ORDER,
) -> SpinDynamicsValues:
    """Export one record as PyCCE H/h tensors in ordinary-frequency kHz."""
    return _build_values(
        prediction,
        target=SpinDynamicsTarget.PYCCE,
        record_id=record_id,
        terms=terms,
        tensor_order=tensor_order,
    )


def build_qutip_values(
    prediction: Mapping[str, Any],
    *,
    record_id: str | None = None,
    terms: Sequence[str] = ("zfs", "hyperfine", "quadrupole"),
    tensor_order: str = TENSOR_ORDER,
) -> SpinDynamicsValues:
    """Export QuTiP H/h values in ordinary-frequency MHz."""
    return _build_values(
        prediction,
        target=SpinDynamicsTarget.QUTIP,
        record_id=record_id,
        terms=terms,
        tensor_order=tensor_order,
    )


def spin_dynamics_capability_report() -> dict[str, Any]:
    """Describe supported value export and the absent execution capability."""
    return {
        "contract_version": SPIN_DYNAMICS_CONTRACT_VERSION,
        "targets": {
            "pycce": {
                "interface": "value_export",
                "frequency_unit": "kHz",
                "hamiltonian_convention": HAMILTONIAN_CONVENTION,
                "tensor_order": TENSOR_ORDER,
                "downstream_unit_handling": (
                    "PyCCE applies 2 pi internally during propagation."
                ),
                "simulation_executed": False,
            },
            "qutip": {
                "interface": "value_export",
                "frequency_unit": "MHz",
                "hamiltonian_convention": HAMILTONIAN_CONVENTION,
                "tensor_order": TENSOR_ORDER,
                "downstream_unit_handling": (
                    "QuTiP units are caller-defined; multiply H/h by 2 pi "
                    "when the solver expects angular frequency."
                ),
                "simulation_executed": False,
            },
        },
        "optional_imports": False,
        "supported_terms": ("zfs", "hyperfine", "quadrupole"),
        "unsupported": (
            "spin-strain contraction",
            "partial atom availability",
            "unresolved isotope identity",
            "downstream simulation execution",
        ),
    }


def write_spin_dynamics_values(
    prediction: Mapping[str, Any],
    output_path: str | os.PathLike[str],
    *,
    target: SpinDynamicsTarget | str,
    record_id: str | None = None,
    terms: Sequence[str] = ("zfs", "hyperfine", "quadrupole"),
    tensor_order: str = TENSOR_ORDER,
) -> Path:
    """Atomically write one value-only spin-dynamics contract as JSON."""
    try:
        selected = SpinDynamicsTarget(target)
    except ValueError as exc:
        raise SpinDynamicsExportError(f"unsupported target {target!r}") from exc
    values = (
        build_pycce_values(
            prediction,
            record_id=record_id,
            terms=terms,
            tensor_order=tensor_order,
        )
        if selected is SpinDynamicsTarget.PYCCE
        else build_qutip_values(
            prediction,
            record_id=record_id,
            terms=terms,
            tensor_order=tensor_order,
        )
    )
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(values.as_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return path


def _build_values(
    prediction: Mapping[str, Any],
    *,
    target: SpinDynamicsTarget,
    record_id: str | None,
    terms: Sequence[str],
    tensor_order: str,
) -> SpinDynamicsValues:
    selected_terms = _validate_terms(terms)
    if tensor_order != TENSOR_ORDER:
        raise SpinDynamicsExportError(
            f"unsupported tensor ordering {tensor_order!r}; "
            f"expected {TENSOR_ORDER!r}"
        )
    _validate_prediction(prediction)
    selected_record, record_index = _select_record(prediction, record_id)
    _validate_term_fields(prediction, selected_terms)
    atoms = (
        _select_atoms(prediction, selected_record)
        if {"hyperfine", "quadrupole"} & set(selected_terms)
        else ()
    )
    electron_spin = _electron_spin(prediction, record_index)
    if electron_spin < 1.0 and "zfs" in selected_terms:
        raise SpinDynamicsExportError(
            "ZFS export requires electron spin >= 1"
        )
    if electron_spin <= 0.0 and "hyperfine" in selected_terms:
        raise SpinDynamicsExportError(
            "hyperfine export requires a positive electron spin"
        )

    frequency_scale = 1000.0 if target is SpinDynamicsTarget.PYCCE else 1.0
    zfs = (
        _tensor(
            np.asarray(prediction["zfs_D_matrix"])[record_index],
            "zfs_D_matrix",
            (3, 3),
        )
        * frequency_scale
        if "zfs" in selected_terms
        else None
    )
    output_atoms: list[SpinDynamicsAtom] = []
    if {"hyperfine", "quadrupole"} & set(selected_terms):
        if not atoms:
            raise SpinDynamicsExportError(
                "atom-local export requires resolved atoms for the selected record"
            )
        for atom in atoms:
            normalized = _validated_atom(prediction, atom)
            hyperfine = (
                _available_tensor(
                    prediction,
                    normalized,
                    field="hyperfine_physical",
                    available="hyperfine_physical_available",
                    term="hyperfine",
                )
                if "hyperfine" in selected_terms
                else None
            )
            quadrupole = (
                _available_tensor(
                    prediction,
                    normalized,
                    field="molspin_quadrupole_tensor",
                    available="molspin_quadrupole_available",
                    term="quadrupole",
                )
                / MHZ_TO_RAD_PER_NS
                if "quadrupole" in selected_terms
                else None
            )
            if (
                quadrupole is not None
                and float(normalized["nuclear_spin"]) < 1.0
            ):
                raise SpinDynamicsExportError(
                    f"quadrupole export requires nuclear spin >= 1 for "
                    f"atom {normalized['atom_index']}"
                )
            output_atoms.append(
                SpinDynamicsAtom(
                    atom_index=normalized["atom_index"],
                    atomic_number=normalized["atomic_number"],
                    mass_number=normalized["mass_number"],
                    isotope=normalized["isotope"],
                    nuclear_spin=normalized["nuclear_spin"],
                    hyperfine=(
                        None if hyperfine is None else hyperfine * frequency_scale
                    ),
                    quadrupole=(
                        None if quadrupole is None else quadrupole * frequency_scale
                    ),
                )
            )

    return SpinDynamicsValues(
        contract_version=SPIN_DYNAMICS_CONTRACT_VERSION,
        target=target.value,
        record_id=selected_record,
        frequency_unit="kHz" if target is SpinDynamicsTarget.PYCCE else "MHz",
        hamiltonian_convention=HAMILTONIAN_CONVENTION,
        tensor_order=tensor_order,
        electron_spin=electron_spin,
        terms=tuple(selected_terms),
        zfs=zfs,
        atoms=tuple(output_atoms),
    )


def _validate_prediction(prediction: Mapping[str, Any]) -> None:
    required = {"artifact_version", "schema_version", "record_ids", "electron_spins"}
    missing = required - set(prediction)
    if missing:
        raise SpinDynamicsExportError(
            f"prediction is missing export fields: {sorted(missing)}"
        )
    try:
        require_exact_version(
            "inference artifact",
            prediction["artifact_version"],
            PREDICTION_ARTIFACT_VERSION,
            "Re-run inference and export a new prediction artifact.",
        )
        require_exact_version(
            "prediction schema_version",
            prediction["schema_version"],
            SCHEMA_VERSION,
            "Migrate the record and re-run inference.",
        )
    except ValueError as exc:
        raise SpinDynamicsExportError(str(exc)) from exc


def _select_record(
    prediction: Mapping[str, Any], record_id: str | None
) -> tuple[str, int]:
    raw_record_ids = prediction["record_ids"]
    if (
        not isinstance(raw_record_ids, Sequence)
        or isinstance(raw_record_ids, (str, bytes))
        or any(not isinstance(value, str) or not value for value in raw_record_ids)
    ):
        raise SpinDynamicsExportError(
            "prediction record_ids must be non-empty strings"
        )
    record_ids = list(raw_record_ids)
    if not record_ids:
        raise SpinDynamicsExportError("prediction record_ids must be non-empty")
    if len(set(record_ids)) != len(record_ids):
        raise SpinDynamicsExportError("prediction record_ids must be unique")
    if record_id is None:
        if len(record_ids) != 1:
            raise SpinDynamicsExportError(
                "record_id is required for a batched prediction"
            )
        selected = record_ids[0]
    else:
        if not isinstance(record_id, str) or not record_id:
            raise SpinDynamicsExportError("record_id must be a non-empty string")
        selected = record_id
    try:
        return selected, record_ids.index(selected)
    except ValueError as exc:
        raise SpinDynamicsExportError(
            f"record {selected!r} is absent from the prediction"
        ) from exc


def _select_atoms(
    prediction: Mapping[str, Any], record_id: str
) -> tuple[dict[str, Any], ...]:
    raw_atoms = prediction.get("atoms")
    if not isinstance(raw_atoms, Sequence) or isinstance(raw_atoms, (str, bytes)):
        raise SpinDynamicsExportError("prediction atoms must be a sequence")
    multiple_records = len(prediction["record_ids"]) > 1
    record_ids = set(prediction["record_ids"])
    atoms = []
    for raw in raw_atoms:
        if not isinstance(raw, Mapping):
            raise SpinDynamicsExportError("each prediction atom must be a mapping")
        if "record_id" not in raw and multiple_records:
            raise SpinDynamicsExportError(
                "batched prediction atoms require an explicit record_id"
            )
        atom_record_id = raw.get("record_id", record_id)
        if not isinstance(atom_record_id, str) or not atom_record_id:
            raise SpinDynamicsExportError(
                "prediction atom record_id must be a non-empty string"
            )
        if atom_record_id not in record_ids:
            raise SpinDynamicsExportError(
                f"prediction atom record_id {atom_record_id!r} is unknown"
            )
        if atom_record_id == record_id:
            atoms.append(dict(raw))
    try:
        all_indices = [
            _exact_integer(atom["atom_index"]) for atom in raw_atoms
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(
            "each prediction atom requires an integer atom_index"
        ) from exc
    if sorted(all_indices) != list(range(len(raw_atoms))):
        raise SpinDynamicsExportError(
            "prediction atom_index values must cover every atom exactly once"
        )
    try:
        sorted_atoms = tuple(
            sorted(atoms, key=lambda atom: _exact_integer(atom["atom_index"]))
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(
            "each prediction atom requires an integer atom_index"
        ) from exc
    indices = [_exact_integer(atom["atom_index"]) for atom in sorted_atoms]
    if len(set(indices)) != len(indices):
        raise SpinDynamicsExportError(
            "prediction atom_index values must be unique"
        )
    return sorted_atoms


def _electron_spin(prediction: Mapping[str, Any], record_index: int) -> float:
    values = np.asarray(prediction["electron_spins"])
    try:
        raw_value = values[record_index]
    except (IndexError, TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(
            "electron_spins must contain one value per record"
        ) from exc
    if isinstance(raw_value, (bool, np.bool_)) or not isinstance(
        raw_value, Real
    ):
        raise SpinDynamicsExportError("electron spin must be a real number")
    value = float(raw_value)
    if (
        not np.isfinite(value)
        or value < 0
        or not np.isclose(2 * value, round(2 * value))
    ):
        raise SpinDynamicsExportError(
            "electron spin must be a finite non-negative half-integer"
        )
    return value


def _validated_atom(
    prediction: Mapping[str, Any], atom: Mapping[str, Any]
) -> dict[str, Any]:
    required = {
        "atom_index",
        "atomic_number",
        "mass_number",
        "symbol",
        "isotope",
        "nuclear_spin",
        "status",
    }
    missing = required - set(atom)
    if missing:
        raise SpinDynamicsExportError(
            f"atom {atom.get('atom_index', '?')} is missing metadata: "
            f"{sorted(missing)}"
        )
    if atom["status"] != "resolved":
        raise SpinDynamicsExportError(
            f"atom {atom['atom_index']} has unresolved isotope status "
            f"{atom['status']!r}"
        )
    try:
        index = _exact_integer(atom["atom_index"])
        atomic_number = _exact_integer(atom["atomic_number"])
        mass_number = _exact_integer(atom["mass_number"])
        symbol = atom["symbol"]
        isotope = atom["isotope"]
        if not isinstance(symbol, str) or not symbol:
            raise TypeError("symbol must be a non-empty string")
        if not isinstance(isotope, str) or not isotope:
            raise TypeError("isotope must be a non-empty string")
        raw_nuclear_spin = atom["nuclear_spin"]
        if isinstance(raw_nuclear_spin, (bool, np.bool_)) or not isinstance(
            raw_nuclear_spin, Real
        ):
            raise TypeError("nuclear spin must be a real number")
        nuclear_spin = float(raw_nuclear_spin)
    except (TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(
            f"atom {atom['atom_index']} has invalid isotope metadata"
        ) from exc
    if index < 0 or atomic_number < 1 or mass_number < atomic_number:
        raise SpinDynamicsExportError(
            f"atom {atom['atom_index']} has invalid integer metadata"
        )
    try:
        expected_symbol = element_symbol(atomic_number)
    except PhysicsValidationError as exc:
        raise SpinDynamicsExportError(
            f"atom {atom['atom_index']} has invalid atomic number"
        ) from exc
    if symbol != expected_symbol or isotope != f"{symbol}-{mass_number}":
        raise SpinDynamicsExportError(
            f"atom {atom['atom_index']} has inconsistent isotope identity"
        )
    if (
        not np.isfinite(nuclear_spin)
        or nuclear_spin <= 0
        or not np.isclose(2 * nuclear_spin, round(2 * nuclear_spin))
    ):
        raise SpinDynamicsExportError(
            f"atom {atom['atom_index']} has invalid nuclear spin"
        )
    expected_atom_count = len(prediction["atoms"])
    if index >= expected_atom_count:
        raise SpinDynamicsExportError(
            f"atom_index {index} is outside prediction atom arrays"
        )
    return {
        "atom_index": index,
        "atomic_number": atomic_number,
        "mass_number": mass_number,
        "isotope": isotope,
        "nuclear_spin": nuclear_spin,
    }


def _available_tensor(
    prediction: Mapping[str, Any],
    atom: Mapping[str, Any],
    *,
    field: str,
    available: str,
    term: str,
) -> np.ndarray:
    if field not in prediction or available not in prediction:
        raise SpinDynamicsExportError(
            f"{term} export requires prediction fields {field!r} and "
            f"{available!r}"
        )
    index = atom["atom_index"]
    try:
        availability = np.asarray(prediction[available])[index]
    except (IndexError, TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(
            f"{available} must contain one value per prediction atom"
        ) from exc
    if type(availability) is not bool and not isinstance(
        availability, np.bool_
    ):
        raise SpinDynamicsExportError(f"{available} values must be booleans")
    is_available = bool(availability)
    if not is_available:
        raise SpinDynamicsExportError(
            f"{term} is unavailable for atom {index}; partial-data export is "
            "not supported"
        )
    return _tensor(np.asarray(prediction[field])[index], field, (3, 3))


def _tensor(value: Any, name: str, shape: tuple[int, ...]) -> np.ndarray:
    try:
        result = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(f"{name} must contain real values") from exc
    if result.shape != shape or not np.isfinite(result).all():
        raise SpinDynamicsExportError(
            f"{name} must contain a finite tensor with shape {shape}"
        )
    return result.copy()


def _validate_terms(terms: Sequence[str]) -> tuple[str, ...]:
    if isinstance(terms, (str, bytes)) or not terms:
        raise SpinDynamicsExportError("terms must be a non-empty sequence")
    selected = tuple(terms)
    if any(not isinstance(term, str) for term in selected):
        raise SpinDynamicsExportError("Hamiltonian terms must be strings")
    unsupported = sorted(set(selected) - {"zfs", "hyperfine", "quadrupole"})
    if unsupported:
        raise SpinDynamicsExportError(f"unsupported Hamiltonian terms: {unsupported}")
    if len(set(selected)) != len(selected):
        raise SpinDynamicsExportError("Hamiltonian terms must be unique")
    return selected


def _validate_term_fields(
    prediction: Mapping[str, Any], terms: Sequence[str]
) -> None:
    required: dict[str, tuple[str, ...]] = {
        "zfs": ("zfs_D_matrix",),
        "hyperfine": (
            "atoms",
            "hyperfine_physical",
            "hyperfine_physical_available",
        ),
        "quadrupole": (
            "atoms",
            "molspin_quadrupole_tensor",
            "molspin_quadrupole_available",
        ),
    }
    missing = sorted(
        field for term in terms for field in required[term] if field not in prediction
    )
    if missing:
        raise SpinDynamicsExportError(
            f"prediction is missing fields required by selected terms: {missing}"
        )
    record_count = len(prediction["record_ids"])
    _require_shape(
        prediction["electron_spins"],
        "electron_spins",
        (record_count,),
    )
    if "zfs" in terms:
        _require_shape(
            prediction["zfs_D_matrix"],
            "zfs_D_matrix",
            (record_count, 3, 3),
        )
    atom_terms = {"hyperfine", "quadrupole"} & set(terms)
    if atom_terms:
        atom_count = len(prediction["atoms"])
        for term in atom_terms:
            field = required[term][1]
            availability = required[term][2]
            _require_shape(prediction[field], field, (atom_count, 3, 3))
            availability_array = _require_shape(
                prediction[availability],
                availability,
                (atom_count,),
            )
            if availability_array.dtype != np.bool_:
                raise SpinDynamicsExportError(
                    f"{availability} values must be booleans"
                )


def _require_shape(value: Any, name: str, shape: tuple[int, ...]) -> np.ndarray:
    try:
        array = np.asarray(value)
    except (TypeError, ValueError) as exc:
        raise SpinDynamicsExportError(f"{name} must be a regular array") from exc
    if array.shape != shape:
        raise SpinDynamicsExportError(
            f"{name} must have shape {shape}, got {array.shape}"
        )
    return array


def _exact_integer(value: Any) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral):
        raise TypeError("value must be an integer")
    return int(value)


def _json_value(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_value(item) for item in value]
    return value
