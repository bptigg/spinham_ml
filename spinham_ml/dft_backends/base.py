"""Common contracts for DFT backend integration."""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from spinham_ml.schema import (
    Fidelity,
    Source,
    SpinHamRecord,
    make_record_id,
)

ELEMENT_SYMBOLS = {
    1: "H",
    5: "B",
    6: "C",
    7: "N",
    8: "O",
    9: "F",
    12: "Mg",
    13: "Al",
    14: "Si",
    15: "P",
    30: "Zn",
    32: "Ge",
    50: "Sn",
    82: "Pb",
}


class DFTBackendError(ValueError):
    """Base exception for deterministic backend failures."""


class DFTConfigError(DFTBackendError):
    """Raised when a backend configuration or structure is invalid."""


class DFTParseError(DFTBackendError):
    """Raised when a required output block cannot be parsed."""


@dataclass(frozen=True)
class StructureData:
    """Backend-neutral structure and calculation identity."""

    structure_id: str
    atomic_numbers: npt.NDArray[np.int64]
    positions: npt.NDArray[np.float64]
    cell: npt.NDArray[np.float64] | None
    is_periodic: bool
    charge: int
    spin_multiplicity: int
    defect_center: npt.NDArray[np.float64]
    provenance: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        atomic_numbers = np.asarray(self.atomic_numbers)
        positions = np.asarray(self.positions)
        defect_center = np.asarray(self.defect_center)
        if atomic_numbers.dtype.kind not in {"i", "u"} or atomic_numbers.ndim != 1:
            raise DFTConfigError(
                "atomic_numbers must be a one-dimensional integer array"
            )
        if atomic_numbers.size == 0:
            raise DFTConfigError("structure must contain at least one atom")
        if positions.shape != (atomic_numbers.size, 3):
            raise DFTConfigError("positions must have shape (N, 3)")
        if defect_center.shape != (3,):
            raise DFTConfigError("defect_center must have shape (3,)")
        if not np.all(np.isfinite(positions)) or not np.all(np.isfinite(defect_center)):
            raise DFTConfigError("structure coordinates must be finite")
        if self.is_periodic:
            if self.cell is None:
                raise DFTConfigError("periodic structures require a cell")
            cell = np.asarray(self.cell)
            if cell.shape != (3, 3) or not np.all(np.isfinite(cell)):
                raise DFTConfigError("cell must be a finite (3, 3) array")
            if abs(float(np.linalg.det(cell))) <= 1e-12:
                raise DFTConfigError("cell must be nonsingular")
            object.__setattr__(self, "cell", cell.astype(np.float64, copy=True))
        elif self.cell is not None:
            raise DFTConfigError("non-periodic structures must use cell=None")
        if not isinstance(self.charge, int) or isinstance(self.charge, bool):
            raise DFTConfigError("charge must be an integer")
        if (
            not isinstance(self.spin_multiplicity, int)
            or isinstance(self.spin_multiplicity, bool)
            or self.spin_multiplicity < 1
        ):
            raise DFTConfigError("spin_multiplicity must be positive")
        if not isinstance(self.structure_id, str) or not self.structure_id.strip():
            raise DFTConfigError("structure_id must be non-empty")
        object.__setattr__(
            self, "atomic_numbers", atomic_numbers.astype(np.int64, copy=True)
        )
        object.__setattr__(self, "positions", positions.astype(np.float64, copy=True))
        object.__setattr__(
            self, "defect_center", defect_center.astype(np.float64, copy=True)
        )

    @classmethod
    def from_record(cls, record: SpinHamRecord) -> StructureData:
        """Extract backend-neutral geometry from a canonical record."""
        return cls(
            structure_id=record.structure_id,
            atomic_numbers=record.atomic_numbers,
            positions=record.positions,
            cell=record.cell,
            is_periodic=record.is_periodic,
            charge=record.charge,
            spin_multiplicity=record.spin_multiplicity,
            defect_center=record.defect_center,
            provenance=dict(record.provenance),
        )

    def element_counts(self) -> tuple[list[str], list[int]]:
        """Return stable POSCAR species symbols and counts."""
        symbols: list[str] = []
        counts: list[int] = []
        for number in self.atomic_numbers:
            try:
                symbol = ELEMENT_SYMBOLS[int(number)]
            except KeyError as exc:
                raise DFTConfigError(
                    f"atomic number {int(number)} is not supported by T3 templates"
                ) from exc
            if symbol not in symbols:
                symbols.append(symbol)
                counts.append(0)
            counts[symbols.index(symbol)] += 1
        return symbols, counts


def validate_fidelity(fidelity: Fidelity | str) -> Fidelity:
    """Normalize and validate a backend fidelity."""
    try:
        return Fidelity(fidelity)
    except (TypeError, ValueError) as exc:
        raise DFTConfigError(f"invalid fidelity {fidelity!r}") from exc


def make_output_record(
    *,
    structure: StructureData,
    source: Source,
    fidelity: Fidelity,
    hyperfine_elec: npt.NDArray[np.float64] | None = None,
    hyperfine_atoms: npt.NDArray[np.bool_] | None = None,
    efg_v_matrix: npt.NDArray[np.float64] | None = None,
    efg_atoms: npt.NDArray[np.bool_] | None = None,
    provenance: dict[str, str] | None = None,
) -> SpinHamRecord:
    """Build a high-fidelity record from parser results."""
    combined_provenance = dict(structure.provenance)
    combined_provenance.update(provenance or {})
    return SpinHamRecord(
        record_id=make_record_id(
            structure_id=structure.structure_id,
            source=source,
            fidelity=fidelity,
            charge=structure.charge,
            spin_multiplicity=structure.spin_multiplicity,
        ),
        structure_id=structure.structure_id,
        source=source,
        fidelity=fidelity,
        is_periodic=structure.is_periodic,
        atomic_numbers=structure.atomic_numbers,
        positions=structure.positions,
        cell=structure.cell,
        charge=structure.charge,
        spin_multiplicity=structure.spin_multiplicity,
        defect_center=structure.defect_center,
        hyperfine_elec=hyperfine_elec,
        efg_V_matrix=efg_v_matrix,
        mask_hyperfine=hyperfine_elec is not None,
        mask_efg=efg_v_matrix is not None,
        mask_hyperfine_atoms=hyperfine_atoms,
        mask_efg_atoms=efg_atoms,
        provenance=combined_provenance,
    )


class BaseDFTBackend(ABC):
    """Backend contract shared by periodic VASP and carved-cluster ORCA."""

    source: Source

    @abstractmethod
    def prepare_calculation(
        self,
        structure: StructureData,
        charge: int,
        spin_multiplicity: int,
        fidelity: Fidelity | str,
        compute_tensors: tuple[str, ...],
        work_dir: str | os.PathLike[str],
    ) -> Path:
        """Write one deterministic calculation directory."""

    @abstractmethod
    def parse_outputs(
        self,
        work_dir: str | os.PathLike[str],
        fidelity: Fidelity | str,
        expected_structure: StructureData,
    ) -> SpinHamRecord:
        """Parse and normalize backend output into a canonical record."""


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    """Write a small mapping atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)
