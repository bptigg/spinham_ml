"""ORCA cluster preparation and fixture-tested output normalization."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt

from spinham_ml.dft_backends.base import (
    ELEMENT_SYMBOLS,
    BackendCapability,
    BackendCapabilityStatus,
    BaseDFTBackend,
    DFTConfigError,
    DFTParseError,
    StructureData,
    make_output_record,
    read_backend_metadata,
    validate_atom_order,
    validate_backend_metadata,
    validate_fidelity,
    write_json_atomic,
)
from spinham_ml.physics import orca_efg_au_to_v_m2
from spinham_ml.schema import Fidelity, Source, SpinHamRecord

_COVALENT_RADII_ANGSTROM = {
    1: 0.31,
    5: 0.84,
    6: 0.76,
    7: 0.71,
    8: 0.66,
    9: 0.57,
    12: 1.41,
    13: 1.21,
    14: 1.11,
    15: 1.07,
    30: 1.22,
    32: 1.20,
    50: 1.39,
    82: 1.46,
}
_DEFAULT_KEYWORDS: dict[Fidelity, str] = {
    Fidelity.LOW: "UKS BP86 def2-SVP TightSCF",
    Fidelity.HIGH: "UKS B3LYP D3BJ def2-TZVPP TightSCF",
}
_NUCLEUS_PATTERN = re.compile(
    r"^\s*(?:Nucleus|Atom)\s+(\d+)\s*$", re.IGNORECASE | re.MULTILINE
)
_EFG_MATRIX_PATTERN = re.compile(
    r"\bEFG\b\s*\n\s*([^\n]+)\n\s*([^\n]+)\n\s*([^\n]+)",
    re.IGNORECASE,
)
_EFG_MARKER_PATTERN = re.compile(r"^\s*EFG\s*$", re.IGNORECASE | re.MULTILINE)
_TARGET_CONTRACTS = {
    "efg": "canonical-cartesian-V-per-m2",
}


@dataclass(frozen=True)
class CarvedCluster:
    """Deterministic cluster geometry and source atom mapping."""

    atomic_numbers: npt.NDArray[np.int64]
    positions: npt.NDArray[np.float64]
    source_atom_indices: tuple[int, ...]
    cap_bonds: tuple[tuple[int, int], ...]


class ORCABackend(BaseDFTBackend):
    """Write deterministic carved-cluster ORCA inputs and parse EFG outputs."""

    source = Source.ORCA
    capabilities = (
        BackendCapability(
            target="efg",
            status=BackendCapabilityStatus.IMPLEMENTED,
            preparation_scope="fixture-tested %eprnmr EFG request",
            parser_scope="fixture-tested nucleus EFG matrix normalization",
            reason="Current ORCA parser scope is implemented for the retained snippet.",
            retained_output_requirements=(
                "complete version-labelled %eprnmr output",
            ),
            independent_reference_requirements=(
                "independently checked EFG tensors",
            ),
        ),
        BackendCapability(
            target="hyperfine",
            status=BackendCapabilityStatus.PREPARED_UNSUPPORTED,
            preparation_scope="planning only; no hyperfine request is written",
            parser_scope="no accepted real-output parser",
            reason="ORCA hyperfine contribution scope requires Tier-H approval.",
            retained_output_requirements=(
                "complete approved %eprnmr hyperfine output",
            ),
            independent_reference_requirements=(
                "independently checked electronic hyperfine tensors",
            ),
        ),
        BackendCapability(
            target="zfs",
            status=BackendCapabilityStatus.PREPARED_UNSUPPORTED,
            preparation_scope="planning only; no DTensor request is written",
            parser_scope="no accepted real-output parser",
            reason="ORCA ZFS contribution and parser scope require Tier-H approval.",
            retained_output_requirements=(
                "complete approved %eprnmr DTensor output",
            ),
            independent_reference_requirements=(
                "independently checked ZFS tensor",
            ),
        ),
    )

    def __init__(
        self,
        *,
        cluster_radius: float = 9.0,
        cap_bond_scale: float = 1.2,
        cap_bond_lengths: Mapping[int, float] | None = None,
        keywords: Mapping[Fidelity | str, str] | None = None,
    ) -> None:
        self._cluster_radius = _positive_float("cluster_radius", cluster_radius)
        self._cap_bond_scale = _positive_float("cap_bond_scale", cap_bond_scale)
        self._cap_bond_lengths = {
            int(number): float(length)
            for number, length in (cap_bond_lengths or {}).items()
        }
        if any(
            length <= 0.0 or not np.isfinite(length)
            for length in self._cap_bond_lengths.values()
        ):
            raise DFTConfigError("cap bond lengths must be finite and positive")
        self._keywords = dict(_DEFAULT_KEYWORDS)
        if keywords is not None:
            for fidelity_value, value in keywords.items():
                fidelity = validate_fidelity(fidelity_value)
                if not isinstance(value, str) or not value.strip():
                    raise DFTConfigError("ORCA keywords must be non-empty strings")
                self._keywords[fidelity] = value

    def prepare_calculation(
        self,
        structure: StructureData,
        charge: int,
        spin_multiplicity: int,
        fidelity: Fidelity | str,
        compute_tensors: tuple[str, ...],
        work_dir: str | Path,
        tr04_flags: Sequence[str] = (),
    ) -> Path:
        fidelity_value = validate_fidelity(fidelity)
        if (
            charge != structure.charge
            or spin_multiplicity != structure.spin_multiplicity
        ):
            raise DFTConfigError(
                "requested charge and spin must match the StructureData contract"
            )
        targets = self.require_implemented_targets(
            compute_tensors,
            operation="calculation preparation",
            spin_multiplicity=spin_multiplicity,
            tr04_flags=tr04_flags,
        )
        cluster = carve_cluster(
            structure,
            structure.defect_center,
            self._cluster_radius,
            cap_bond_scale=self._cap_bond_scale,
            cap_bond_lengths=self._cap_bond_lengths,
        )
        output = Path(work_dir)
        output.mkdir(parents=True, exist_ok=True)
        input_lines = [
            f"! {self._keywords[fidelity_value]}",
            "# NON-PRODUCTION SCAFFOLDING: preset settings are not approved",
        ]
        input_lines.extend(
            [
                "",
                f"* xyz {charge} {spin_multiplicity}",
            ]
        )
        for number, position in zip(
            cluster.atomic_numbers, cluster.positions, strict=True
        ):
            try:
                symbol = ELEMENT_SYMBOLS[int(number)]
            except KeyError as exc:
                raise DFTConfigError(
                    f"atomic number {int(number)} is not supported by the T3 template"
                ) from exc
            input_lines.append(
                f"  {symbol:<2s} " + " ".join(f"{value: .10f}" for value in position)
            )
        input_lines.append("*")
        if targets:
            epr = ["", "%eprnmr"]
            if "efg" in targets:
                epr.append("  Nuclei = all { q }")
            epr.append("end")
            input_lines.extend(epr)
        (output / "orca.inp").write_text(
            "\n".join(input_lines) + "\n", encoding="utf-8"
        )
        write_json_atomic(
            output / "spinham_ml_calculation.json",
            {
                "cap_bonds": [list(pair) for pair in cluster.cap_bonds],
                "charge": charge,
                "backend": "orca",
                "fidelity": fidelity_value.value,
                "manifest_version": 1,
                "output_atomic_numbers": [
                    int(value) for value in cluster.atomic_numbers
                ],
                "source_atom_indices": list(cluster.source_atom_indices),
                "spin_multiplicity": spin_multiplicity,
                "target_contracts": {
                    target: _TARGET_CONTRACTS[target] for target in targets
                },
                "targets": sorted(targets),
                "evidence_level": "fixture_conditioned",
                "production_status": "non-production scaffolding",
                "provenance": {
                    "preset_status": "non-production scaffolding",
                    "scientific_status": "fixture-conditioned only",
                },
            },
        )
        return output

    def parse_outputs(
        self,
        work_dir: str | Path,
        fidelity: Fidelity | str,
        expected_structure: StructureData,
    ) -> SpinHamRecord:
        fidelity_value = validate_fidelity(fidelity)
        root = Path(work_dir)
        output_path = root / "orca.out"
        try:
            text = output_path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise DFTParseError(
                f"{output_path}: required output file is missing"
            ) from exc
        requested = _requested_targets(root)
        source_indices = _source_atom_indices(root, expected_structure)
        efg = np.zeros((expected_structure.atomic_numbers.size, 3, 3), dtype=np.float64)
        atom_mask = np.zeros(expected_structure.atomic_numbers.size, dtype=np.bool_)
        if "efg" in requested:
            sections = _nucleus_efg_sections(output_path, text)
            if not sections:
                raise DFTParseError(
                    f"{output_path}: missing or malformed %eprnmr EFG block"
                )
            seen_targets: set[int] = set()
            for output_atom, matrix in sections:
                if output_atom < 0 or output_atom >= len(source_indices):
                    raise DFTParseError(
                        f"{output_path}: EFG output nucleus "
                        f"{output_atom} is out of range"
                    )
                target_value = source_indices[output_atom]
                if target_value is None:
                    continue
                target = int(target_value)
                if target in seen_targets:
                    raise DFTParseError(
                        f"{output_path}: duplicate EFG output for source atom {target}"
                    )
                efg[target] = orca_efg_au_to_v_m2(matrix)
                atom_mask[target] = True
                seen_targets.add(target)
            if not np.any(atom_mask):
                raise DFTParseError(
                    f"{output_path}: requested EFG output has no source labels"
                )
        return make_output_record(
            structure=expected_structure,
            source=self.source,
            fidelity=fidelity_value,
            efg_v_matrix=efg if np.any(atom_mask) else None,
            efg_atoms=atom_mask if np.any(atom_mask) else None,
            provenance={"parser": "spinham_ml.orca", "output_file": "orca.out"},
        )


def carve_cluster(
    structure: StructureData,
    center: npt.ArrayLike,
    radius: float,
    *,
    cap_bond_scale: float = 1.2,
    cap_bond_lengths: Mapping[int, float] | None = None,
) -> CarvedCluster:
    """Carve a radius cluster with deterministic minimum-image H capping."""
    center_array = np.asarray(center, dtype=np.float64)
    if center_array.shape != (3,):
        raise DFTConfigError("cluster center must have shape (3,)")
    radius_value = _positive_float("cluster radius", radius)
    scale = _positive_float("cap bond scale", cap_bond_scale)
    if structure.cell is None:
        included = (
            np.linalg.norm(structure.positions - center_array, axis=1) < radius_value
        )
        source_indices = [int(index) for index in np.flatnonzero(included)]
        if not source_indices:
            raise DFTConfigError("cluster radius contains no atoms")
        return CarvedCluster(
            structure.atomic_numbers[included].copy(),
            structure.positions[included].copy(),
            tuple(source_indices),
            (),
        )

    inverse_cell = np.linalg.inv(structure.cell)
    displacement = structure.positions - center_array
    wrapped = np.asarray(
        [
            _minimum_image_vector(delta, structure.cell, inverse_cell)
            for delta in displacement
        ]
    )
    included = np.linalg.norm(wrapped, axis=1) <= radius_value
    included_indices = [int(index) for index in np.flatnonzero(included)]
    cluster_positions = center_array + wrapped[included]
    if not included_indices:
        raise DFTConfigError("cluster radius contains no atoms")

    numbers = [int(structure.atomic_numbers[index]) for index in included_indices]
    positions = [position.copy() for position in cluster_positions]
    source_mapping = included_indices.copy()
    cap_bonds: list[tuple[int, int]] = []
    included_set = set(included_indices)
    explicit_lengths = dict(cap_bond_lengths or {})
    for inside_position_index, source_index in enumerate(included_indices):
        inside_number = int(structure.atomic_numbers[source_index])
        inside_radius = _covalent_radius(inside_number)
        for outside_index, outside_number_value in enumerate(structure.atomic_numbers):
            if outside_index in included_set:
                continue
            outside_number = int(outside_number_value)
            bond = _minimum_image_vector(
                structure.positions[outside_index] - structure.positions[source_index],
                structure.cell,
                inverse_cell,
            )
            distance = float(np.linalg.norm(bond))
            cutoff = scale * (inside_radius + _covalent_radius(outside_number))
            if distance <= 0.0 or distance > cutoff:
                continue
            direction = bond / distance
            length = explicit_lengths.get(inside_number)
            if length is None:
                length = inside_radius + _COVALENT_RADII_ANGSTROM[1]
            cap_position = cluster_positions[inside_position_index] + length * direction
            if any(
                float(np.linalg.norm(cap_position - position)) < 1e-6
                for position in positions
            ):
                continue
            numbers.append(1)
            positions.append(cap_position)
            cap_bonds.append((len(numbers) - 1, inside_position_index))
            source_mapping.append(-1)

    return CarvedCluster(
        np.asarray(numbers, dtype=np.int64),
        np.asarray(positions, dtype=np.float64),
        tuple(source_mapping),
        tuple(cap_bonds),
    )


def _covalent_radius(atomic_number: int) -> float:
    try:
        return _COVALENT_RADII_ANGSTROM[atomic_number]
    except KeyError as exc:
        raise DFTConfigError(
            f"atomic number {atomic_number} lacks a configured covalent radius"
        ) from exc


def _minimum_image_vector(
    displacement: npt.NDArray[np.float64],
    cell: npt.NDArray[np.float64],
    inverse_cell: npt.NDArray[np.float64],
) -> npt.NDArray[np.float64]:
    fractional_center = np.rint(displacement @ inverse_cell)
    candidates = (
        displacement - (fractional_center + np.asarray(offset) - 1.0) @ cell
        for offset in np.ndindex(3, 3, 3)
    )
    return min(
        candidates,
        key=lambda candidate: float(np.dot(candidate, candidate)),
    )


def _positive_float(name: str, value: float) -> float:
    if (
        not isinstance(value, (float, int))
        or isinstance(value, bool)
        or not np.isfinite(value)
        or value <= 0.0
    ):
        raise DFTConfigError(f"{name} must be a finite positive number")
    return float(value)


def _matrix_rows(path: Path, *rows: str) -> npt.NDArray[np.float64]:
    try:
        matrix = np.asarray([row.split() for row in rows], dtype=np.float64)
    except ValueError as exc:
        raise DFTParseError("ORCA EFG rows contain non-numeric values") from exc
    if matrix.shape != (3, 3):
        raise DFTParseError(f"ORCA EFG matrix has invalid shape {matrix.shape}")
    if not np.all(np.isfinite(matrix)):
        raise DFTParseError(f"{path}: ORCA EFG matrix contains non-finite values")
    return matrix


def _nucleus_efg_sections(
    path: Path, text: str
) -> list[tuple[int, npt.NDArray[np.float64]]]:
    headers = list(_NUCLEUS_PATTERN.finditer(text))
    sections: list[tuple[int, npt.NDArray[np.float64]]] = []
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        section = text[header.end() : end]
        matches = list(_EFG_MATRIX_PATTERN.finditer(section))
        if _EFG_MARKER_PATTERN.search(section) and not matches:
            raise DFTParseError(
                f"{path}: nucleus {header.group(1)} has a truncated EFG block"
            )
        if len(matches) > 1:
            raise DFTParseError(
                f"{path}: nucleus {header.group(1)} contains duplicate EFG blocks"
            )
        match = matches[0] if matches else None
        if match is None:
            continue
        sections.append(
            (
                int(header.group(1)),
                _matrix_rows(path, match.group(1), match.group(2), match.group(3)),
            )
        )
    return sections


def _source_atom_indices(
    root: Path, structure: StructureData
) -> tuple[int | None, ...]:
    path = root / "spinham_ml_calculation.json"
    if not path.exists():
        return tuple(range(structure.atomic_numbers.size))
    data = read_backend_metadata(path)
    raw = data.get("source_atom_indices")
    if not isinstance(raw, list):
        raise DFTParseError(f"{path}: malformed ORCA atom-order metadata")
    values: list[int | None] = []
    for value in raw:
        if value == -1:
            values.append(None)
        elif (
            isinstance(value, int)
            and not isinstance(value, bool)
            and 0 <= value < structure.atomic_numbers.size
        ):
            values.append(value)
        else:
            raise DFTParseError(f"{path}: invalid source atom index {value!r}")
    raw_numbers = data.get("output_atomic_numbers")
    if raw_numbers is not None and (
        not isinstance(raw_numbers, list)
        or not all(
            isinstance(value, int) and not isinstance(value, bool)
            for value in raw_numbers
        )
    ):
        raise DFTParseError(f"{path}: invalid output_atomic_numbers")
    return validate_atom_order(
        expected_structure=structure,
        source_indices=values,
        output_atomic_numbers=(
            [int(value) for value in raw_numbers]
            if raw_numbers is not None
            else None
        ),
        path=path,
    )


def _requested_targets(root: Path) -> set[str]:
    path = root / "spinham_ml_calculation.json"
    if not path.exists():
        return {"efg"}
    data = read_backend_metadata(path)
    return set(
        validate_backend_metadata(
            data,
            path=path,
            backend="orca",
            target_contracts=_TARGET_CONTRACTS,
        )
    )
