"""Common contracts for DFT backend integration."""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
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


class BackendCapabilityStatus(str, Enum):
    """Evidence-backed status of a backend target."""

    IMPLEMENTED = "implemented"
    PREPARED_UNSUPPORTED = "prepared_unsupported"
    BLOCKED = "blocked"


class BackendEvidenceLevel(str, Enum):
    """Evidence level supporting a declared backend capability."""

    FIXTURE_CONDITIONED = "fixture_conditioned"
    PILOT_PENDING = "pilot_pending"
    PRODUCTION = "production"


@dataclass(frozen=True)
class BackendCapability:
    """Public description of one backend/target combination."""

    target: str
    status: BackendCapabilityStatus
    preparation_scope: str
    parser_scope: str
    reason: str
    retained_output_requirements: tuple[str, ...] = ()
    independent_reference_requirements: tuple[str, ...] = ()
    evidence_level: BackendEvidenceLevel | str | None = None

    def __post_init__(self) -> None:
        if not self.target.strip():
            raise DFTConfigError("capability target must be non-empty")
        if not all(
            isinstance(item, str) and item.strip()
            for item in (
                *self.retained_output_requirements,
                *self.independent_reference_requirements,
            )
        ):
            raise DFTConfigError(
                "capability evidence requirements must be non-empty strings"
            )
        try:
            object.__setattr__(
                self, "status", BackendCapabilityStatus(self.status)
            )
        except ValueError as exc:
            raise DFTConfigError(f"invalid capability status {self.status!r}") from exc
        if self.evidence_level is None:
            evidence_level = (
                BackendEvidenceLevel.FIXTURE_CONDITIONED
                if self.status is BackendCapabilityStatus.IMPLEMENTED
                else BackendEvidenceLevel.PILOT_PENDING
            )
        else:
            try:
                evidence_level = BackendEvidenceLevel(self.evidence_level)
            except ValueError as exc:
                raise DFTConfigError(
                    f"invalid capability evidence level {self.evidence_level!r}"
                ) from exc
        if evidence_level is BackendEvidenceLevel.PRODUCTION:
            raise DFTConfigError(
                "production capability requires an approved profile and evidence "
                "acceptance; none may be declared in this software release"
            )
        object.__setattr__(self, "evidence_level", evidence_level)


PARSER_FIXTURE_MANIFEST_VERSION = 1
PRODUCTION_MANIFEST_FIELDS = (
    "input_files",
    "geometry_hash",
    "charge_spin",
    "source_atom_map_and_caps",
    "executable_identity",
    "command_mpi_scheduler",
    "pseudopotentials",
    "functional_basis_relativity",
    "requested_blocks",
    "units_frame",
    "contributions",
    "calculation_status",
    "parser_version",
    "approved_profile",
)
_REQUIRED_FIXTURE_PROVENANCE = (
    "origin",
    "authorization",
    "review_status",
)


@dataclass(frozen=True)
class ParserFixtureArtifact:
    """One checksummed file referenced by a retained parser fixture manifest."""

    path: str
    sha256: str
    role: str

    def __post_init__(self) -> None:
        if not all(
            isinstance(value, str) for value in (self.path, self.sha256, self.role)
        ):
            raise DFTConfigError("fixture artifact fields must be strings")
        if not self.path.strip() or Path(self.path).is_absolute():
            raise DFTConfigError("fixture artifact path must be relative and non-empty")
        if len(self.sha256) != 64:
            raise DFTConfigError("fixture artifact sha256 must contain 64 characters")
        try:
            int(self.sha256, 16)
        except ValueError as exc:
            raise DFTConfigError("fixture artifact sha256 must be hexadecimal") from exc
        if not self.role.strip():
            raise DFTConfigError("fixture artifact role must be non-empty")

    def to_dict(self) -> dict[str, str]:
        """Return the versioned JSON representation."""
        return {"path": self.path, "sha256": self.sha256.lower(), "role": self.role}

    @classmethod
    def from_dict(cls, value: object) -> ParserFixtureArtifact:
        """Validate and construct an artifact from JSON data."""
        if not isinstance(value, Mapping):
            raise DFTConfigError("fixture artifact must be a mapping")
        try:
            raw_path = value["path"]
            raw_sha256 = value["sha256"]
            raw_role = value["role"]
            if not all(
                isinstance(item, str) for item in (raw_path, raw_sha256, raw_role)
            ):
                raise TypeError
            return cls(
                path=raw_path,
                sha256=raw_sha256,
                role=raw_role,
            )
        except KeyError as exc:
            raise DFTConfigError(
                f"fixture artifact is missing required field {exc.args[0]!r}"
            ) from exc
        except TypeError as exc:
            raise DFTConfigError("fixture artifact fields must be strings") from exc


@dataclass(frozen=True)
class ParserFixtureManifest:
    """Contract for later retained-output parser-corpus evidence."""

    schema_version: int
    backend: str
    backend_version: str
    target: str
    outputs: tuple[ParserFixtureArtifact, ...]
    independent_references: tuple[ParserFixtureArtifact, ...]
    provenance: dict[str, str] = field(default_factory=dict)
    evidence_level: BackendEvidenceLevel | str = (
        BackendEvidenceLevel.FIXTURE_CONDITIONED
    )
    production: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.schema_version, int)
            or isinstance(self.schema_version, bool)
        ):
            raise DFTConfigError("fixture schema_version must be an integer")
        if not all(
            isinstance(value, str)
            for value in (self.backend, self.backend_version, self.target)
        ):
            raise DFTConfigError("fixture identity fields must be strings")
        if not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in self.provenance.items()
        ):
            raise DFTConfigError("fixture provenance keys and values must be strings")
        if self.schema_version != PARSER_FIXTURE_MANIFEST_VERSION:
            raise DFTConfigError(
                f"unsupported parser fixture schema_version {self.schema_version!r}"
            )
        if not self.backend.strip() or not self.backend_version.strip():
            raise DFTConfigError(
                "fixture backend and backend_version must be non-empty"
            )
        if not self.target.strip():
            raise DFTConfigError("fixture target must be non-empty")
        if not self.outputs:
            raise DFTConfigError("fixture manifest requires retained outputs")
        if not self.independent_references:
            raise DFTConfigError(
                "fixture manifest requires independently checked references"
            )
        missing = [
            key
            for key in _REQUIRED_FIXTURE_PROVENANCE
            if not isinstance(self.provenance.get(key), str)
            or not self.provenance[key].strip()
        ]
        if missing:
            raise DFTConfigError(
                f"fixture provenance is missing required fields: {missing}"
            )
        try:
            evidence_level = BackendEvidenceLevel(self.evidence_level)
        except ValueError as exc:
            raise DFTConfigError(
                f"invalid fixture evidence level {self.evidence_level!r}"
            ) from exc
        object.__setattr__(self, "evidence_level", evidence_level)
        if self.production is not None and not isinstance(self.production, Mapping):
            raise DFTConfigError("fixture production block must be a mapping")
        if evidence_level is BackendEvidenceLevel.PRODUCTION:
            missing_fields = [
                field for field in PRODUCTION_MANIFEST_FIELDS if field not in (
                    self.production or {}
                )
            ]
            if missing_fields:
                raise DFTConfigError(
                    "production fixture manifest is missing required fields: "
                    f"{missing_fields}"
                )
            if not str((self.production or {}).get("approved_profile") or "").strip():
                raise DFTConfigError(
                    "production fixture manifest requires an approved profile"
                )
            raise DFTConfigError(
                "production fixture evidence is not accepted in this release"
            )
        if self.production is not None:
            raise DFTConfigError(
                "production manifest block is invalid without production evidence"
            )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable manifest."""
        return {
            "schema_version": self.schema_version,
            "backend": self.backend,
            "backend_version": self.backend_version,
            "target": self.target,
            "outputs": [artifact.to_dict() for artifact in self.outputs],
            "independent_references": [
                artifact.to_dict() for artifact in self.independent_references
            ],
            "provenance": dict(self.provenance),
            "evidence_level": self.evidence_level.value,
            **({"production": dict(self.production)}
               if self.production is not None
               else {}),
        }

    @classmethod
    def from_dict(cls, value: object) -> ParserFixtureManifest:
        """Validate and construct a parser-corpus manifest."""
        if not isinstance(value, Mapping):
            raise DFTConfigError("parser fixture manifest must be a mapping")
        try:
            raw_outputs = value["outputs"]
            raw_references = value["independent_references"]
            provenance = value["provenance"]
            schema_version = value["schema_version"]
            backend = value["backend"]
            backend_version = value["backend_version"]
            target = value["target"]
            evidence_level = value.get(
                "evidence_level", BackendEvidenceLevel.FIXTURE_CONDITIONED
            )
            production = value.get("production")
            if not isinstance(raw_outputs, list) or not isinstance(
                raw_references, list
            ):
                raise TypeError
            if not isinstance(provenance, Mapping):
                raise TypeError
            if (
                not isinstance(schema_version, int)
                or isinstance(schema_version, bool)
                or not all(
                    isinstance(item, str)
                    for item in (backend, backend_version, target)
                )
                or not all(
                    isinstance(key, str) and isinstance(item, str)
                    for key, item in provenance.items()
                )
            ):
                raise TypeError
            return cls(
                schema_version=schema_version,
                backend=backend,
                backend_version=backend_version,
                target=target,
                outputs=tuple(
                    ParserFixtureArtifact.from_dict(item) for item in raw_outputs
                ),
                independent_references=tuple(
                    ParserFixtureArtifact.from_dict(item)
                    for item in raw_references
                ),
                provenance=dict(provenance),
                evidence_level=evidence_level,
                production=(
                    dict(production)
                    if isinstance(production, Mapping)
                    else production
                ),
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, DFTConfigError):
                raise
            raise DFTConfigError("malformed parser fixture manifest") from exc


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
    capabilities: tuple[BackendCapability, ...] = ()

    def capability(self, target: str) -> BackendCapability:
        """Return the declared capability for a target."""
        if not isinstance(target, str) or not target.strip():
            raise DFTConfigError("target must be a non-empty string")
        try:
            return next(
                capability
                for capability in self.capabilities
                if capability.target == target
            )
        except StopIteration as exc:
            raise DFTConfigError(
                f"{self.__class__.__name__} has no declared capability for "
                f"target {target!r}"
            ) from exc

    def require_implemented_targets(
        self,
        targets: Sequence[str],
        *,
        operation: str,
        spin_multiplicity: int | None = None,
        tr04_flags: Sequence[str] = (),
    ) -> set[str]:
        """Reject unknown or non-implemented target requests."""
        values = set(validate_tensor_targets(targets))
        if "zfs" in values and spin_multiplicity is not None:
            decision = classify_zfs_request(
                spin_multiplicity, tr04_flags=tr04_flags
            )
            if decision is ZFSRegimeDecision.NO_ZFS_TARGET:
                raise DFTConfigError("ZFS target is excluded for spin S < 1")
            if decision is ZFSRegimeDecision.REQUIRES_SO_REVIEW:
                raise DFTConfigError(
                    "ZFS target requires spin-orbit review for explicit TR-04 flags"
                )
        for target in sorted(values):
            capability = self.capability(target)
            if capability.status is not BackendCapabilityStatus.IMPLEMENTED:
                backend = self.__class__.__name__.removesuffix("Backend").upper()
                raise DFTConfigError(
                    f"unsupported {backend} tensor target {target!r} "
                    f"({capability.status.value}) for {operation}: "
                    f"{capability.reason}"
                )
        return values

    @abstractmethod
    def prepare_calculation(
        self,
        structure: StructureData,
        charge: int,
        spin_multiplicity: int,
        fidelity: Fidelity | str,
        compute_tensors: tuple[str, ...],
        work_dir: str | os.PathLike[str],
        tr04_flags: Sequence[str] = (),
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


def validate_tensor_targets(targets: object) -> tuple[str, ...]:
    """Validate a backend target sequence without assigning support."""
    if not isinstance(targets, tuple) or not all(
        isinstance(target, str) and target for target in targets
    ):
        raise DFTConfigError("compute_tensors must be a tuple of non-empty strings")
    return targets


class ZFSRegimeDecision(str, Enum):
    """Fail-closed Phase-1 routing outcome for an explicitly classified ZFS request."""

    NO_ZFS_TARGET = "no_zfs_target"
    REQUIRES_SO_REVIEW = "requires_so_review"
    ELIGIBLE_DSS_PILOT = "eligible_dss_pilot"


_TR04_CATEGORIES = frozenset(
    {
        "transition_metal",
        "rare_earth",
        "substantial_heavy_atom_spin_density",
        "orbital_degeneracy",
        "open_shell_singlet",
        "near_degenerate_states",
        "multireference",
    }
)


def classify_zfs_request(
    spin_multiplicity: int,
    *,
    tr04_flags: Sequence[str] = (),
) -> ZFSRegimeDecision:
    """Classify only the explicit spin and TR-04 inputs approved for Phase 1."""
    if (
        not isinstance(spin_multiplicity, int)
        or isinstance(spin_multiplicity, bool)
        or spin_multiplicity < 1
    ):
        raise DFTConfigError("spin_multiplicity must be a positive integer")
    if isinstance(tr04_flags, (str, bytes)) or not isinstance(
        tr04_flags, Sequence
    ):
        raise DFTConfigError("tr04_flags must be a sequence of category strings")
    flags = tuple(tr04_flags)
    if any(not isinstance(flag, str) or flag not in _TR04_CATEGORIES for flag in flags):
        raise DFTConfigError("tr04_flags contains an unknown TR-04 category")
    if spin_multiplicity < 3:
        return ZFSRegimeDecision.NO_ZFS_TARGET
    if flags:
        return ZFSRegimeDecision.REQUIRES_SO_REVIEW
    return ZFSRegimeDecision.ELIGIBLE_DSS_PILOT


def read_backend_metadata(path: Path) -> dict[str, Any]:
    """Read and validate a calculation metadata mapping."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DFTParseError(f"{path}: backend metadata is missing") from exc
    except json.JSONDecodeError as exc:
        raise DFTParseError(f"{path}: malformed backend metadata") from exc
    if not isinstance(data, dict):
        raise DFTParseError(f"{path}: malformed backend metadata")
    return data


def validate_backend_metadata(
    data: Mapping[str, Any],
    *,
    path: Path,
    backend: str,
    target_contracts: Mapping[str, str],
) -> tuple[str, ...]:
    """Validate optional version, backend, units, and requested-target fields."""
    version = data.get("manifest_version")
    if version is not None and version != 1:
        raise DFTParseError(
            f"{path}: unsupported calculation manifest_version {version!r}"
        )
    backend_value = data.get("backend")
    if backend_value is not None and backend_value != backend:
        raise DFTParseError(
            f"{path}: backend mismatch: expected {backend!r}, got {backend_value!r}"
        )
    raw_targets = data.get("targets")
    if not isinstance(raw_targets, list) or not all(
        isinstance(target, str) for target in raw_targets
    ):
        raise DFTParseError(f"{path}: targets must be a string list")
    targets = tuple(raw_targets)
    contracts = data.get("target_contracts")
    if contracts is not None and not isinstance(contracts, Mapping):
        raise DFTParseError(f"{path}: target_contracts must be a mapping")
    unsupported = [target for target in targets if target not in target_contracts]
    if unsupported:
        raise DFTParseError(
            f"{path}: unsupported {backend.upper()} targets: {unsupported}"
        )
    for target in targets:
        if contracts is not None and contracts.get(target) != target_contracts[target]:
            raise DFTParseError(
                f"{path}: unit/convention mismatch for target {target!r}"
            )
    return targets


def validate_atom_order(
    *,
    expected_structure: StructureData,
    source_indices: Sequence[int | None],
    output_atomic_numbers: Sequence[int] | None,
    path: Path,
) -> tuple[int | None, ...]:
    """Validate output-to-source atom mapping and optional species order."""
    atom_count = expected_structure.atomic_numbers.size
    unique_sources = {index for index in source_indices if index is not None}
    if not source_indices or len(unique_sources) != sum(
        index is not None for index in source_indices
    ):
        raise DFTParseError(f"{path}: source atom mapping must contain unique atoms")
    result: tuple[int | None, ...] = tuple(source_indices)
    for source_index in result:
        if source_index is not None and not 0 <= source_index < atom_count:
            raise DFTParseError(f"{path}: invalid source atom index {source_index!r}")
    if output_atomic_numbers is not None:
        if len(output_atomic_numbers) != len(result):
            raise DFTParseError(
                f"{path}: output atomic-number count does not match atom mapping"
            )
        for output_number, source_index in zip(
            output_atomic_numbers, result, strict=True
        ):
            if source_index is not None and int(output_number) != int(
                expected_structure.atomic_numbers[source_index]
            ):
                raise DFTParseError(
                    f"{path}: species-order mismatch at output atom "
                    f"{result.index(source_index) + 1}"
                )
    return result
