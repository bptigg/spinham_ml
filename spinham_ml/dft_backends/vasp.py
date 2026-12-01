"""VASP input preparation and fixture-tested output normalization."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from spinham_ml.dft_backends.base import (
    BaseDFTBackend,
    DFTConfigError,
    DFTParseError,
    StructureData,
    make_output_record,
    validate_fidelity,
    write_json_atomic,
)
from spinham_ml.physics import (
    vasp_efg_to_v_m2,
    vasp_hyperfine_to_mhz,
    vasp_ngyromag_to_g_n,
)
from spinham_ml.schema import Fidelity, Source, SpinHamRecord

_DEFAULT_SETTINGS: dict[Fidelity, dict[str, object]] = {
    Fidelity.LOW: {
        "ALGO": "Fast",
        "EDIFF": 1e-5,
        "ENCUT": 400,
        "ISMEAR": 0,
        "SIGMA": 0.05,
        "LREAL": "Auto",
        "PREC": "Normal",
    },
    Fidelity.HIGH: {
        "ALGO": "Normal",
        "EDIFF": 1e-6,
        "ENCUT": 520,
        "ISMEAR": 0,
        "SIGMA": 0.02,
        "LREAL": False,
        "PREC": "Accurate",
    },
}
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"
_NGYROMAG_PATTERN = re.compile(
    rf"ion\s+(\d+).*?NGYROMAG\s*=\s*({_NUMBER})", re.IGNORECASE
)


class VASPBackend(BaseDFTBackend):
    """Write VASP geometry/settings and parse approved tensor fixture blocks."""

    source = Source.VASP

    def __init__(
        self,
        settings: Mapping[Fidelity | str, Mapping[str, object]] | None = None,
    ) -> None:
        self._settings = {
            fidelity: dict(values) for fidelity, values in _DEFAULT_SETTINGS.items()
        }
        if settings is not None:
            for fidelity_value, values in settings.items():
                fidelity = validate_fidelity(fidelity_value)
                if not isinstance(values, Mapping):
                    raise DFTConfigError("VASP fidelity settings must be mappings")
                self._settings[fidelity].update(values)

    def prepare_calculation(
        self,
        structure: StructureData,
        charge: int,
        spin_multiplicity: int,
        fidelity: Fidelity | str,
        compute_tensors: tuple[str, ...],
        work_dir: str | Path,
    ) -> Path:
        fidelity_value = validate_fidelity(fidelity)
        if not structure.is_periodic or structure.cell is None:
            raise DFTConfigError("VASP requires a periodic structure and cell")
        if (
            charge != structure.charge
            or spin_multiplicity != structure.spin_multiplicity
        ):
            raise DFTConfigError(
                "requested charge and spin must match the StructureData contract"
            )
        targets = _validate_tensor_targets(compute_tensors)
        settings = dict(self._settings[fidelity_value])
        if charge != 0 and "NELECT" not in settings:
            raise DFTConfigError(
                "charged VASP preparation requires an explicit NELECT setting"
            )
        if "hyperfine" in targets and spin_multiplicity == 1:
            raise DFTConfigError(
                "VASP hyperfine extraction requires spin_multiplicity > 1"
            )
        settings.update(
            {
                "ISPIN": 2 if spin_multiplicity > 1 else 1,
                "NUPDOWN": spin_multiplicity - 1,
                "SYSTEM": structure.structure_id,
            }
        )
        if "hyperfine" in targets:
            settings["LHYPERFINE"] = True
            settings["LCOREINT"] = True
        if "efg" in targets:
            settings["LEFG"] = True

        symbols, counts = structure.element_counts()
        source_indices = [
            index
            for symbol in symbols
            for index, number in enumerate(structure.atomic_numbers)
            if _element_symbol(int(number)) == symbol
        ]
        sorted_positions = structure.positions[source_indices]
        inverse_cell = np.linalg.inv(structure.cell)
        fractional = sorted_positions @ inverse_cell
        output = Path(work_dir)
        output.mkdir(parents=True, exist_ok=True)
        with (output / "POSCAR").open("w", encoding="utf-8") as handle:
            handle.write(f"{structure.structure_id}\n1.0\n")
            for vector in structure.cell:
                handle.write(
                    "  " + "  ".join(f"{value:.12f}" for value in vector) + "\n"
                )
            handle.write(" ".join(symbols) + "\n")
            handle.write(" ".join(str(count) for count in counts) + "\n")
            handle.write("Direct\n")
            for position in fractional:
                handle.write(
                    "  " + "  ".join(f"{value:.12f}" for value in position) + "\n"
                )

        _write_incar(output / "INCAR", settings)
        (output / "KPOINTS").write_text(
            "Automatic\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8"
        )
        write_json_atomic(
            output / "spinham_ml_calculation.json",
            {
                "charge": charge,
                "fidelity": fidelity_value.value,
                "source_indices": source_indices,
                "spin_multiplicity": spin_multiplicity,
                "targets": sorted(targets),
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
        output_path = root / "OUTCAR"
        text = _read_parse_file(output_path)
        source_indices = _source_indices(root, expected_structure)
        atom_count = expected_structure.atomic_numbers.size

        hyperfine = np.zeros((atom_count, 3, 3), dtype=np.float64)
        hyperfine_atoms = np.zeros(atom_count, dtype=np.bool_)
        requested = _requested_targets(root, text, "LHYPERFINE", "LEFG")
        if "hyperfine" in requested:
            ngyromag = {
                int(match.group(1)): float(match.group(2))
                for match in _NGYROMAG_PATTERN.finditer(text)
            }
            contact_rows = _table_rows(
                output_path, text, "Fermi contact table", component_count=5
            )
            dipolar_rows = _table_rows(
                output_path, text, "Hyperfine dipolar table", component_count=6
            )
            if not contact_rows or not dipolar_rows:
                raise DFTParseError(
                    f"{output_path}: missing or malformed LHYPERFINE "
                    "contact/dipolar tables"
                )
            contact_by_atom = dict(contact_rows)
            for atom, dipolar_components in dipolar_rows:
                if atom < 0 or atom >= len(source_indices):
                    raise DFTParseError(
                        f"{output_path}: hyperfine ion {atom + 1} is out of range"
                    )
                if atom + 1 not in ngyromag or atom not in contact_by_atom:
                    raise DFTParseError(
                        f"{output_path}: hyperfine ion {atom + 1} lacks "
                        "NGYROMAG or contact data"
                    )
                g_n = vasp_ngyromag_to_g_n(ngyromag[atom + 1])
                if g_n == 0.0:
                    raise DFTParseError(
                        f"{output_path}: ion {atom + 1} has zero NGYROMAG"
                    )
                dipolar = _symmetric_from_components(dipolar_components)
                contact = contact_by_atom[atom]
                physical = vasp_hyperfine_to_mhz(contact[-1], contact[-2], dipolar)
                target = source_indices[atom]
                hyperfine[target] = physical / g_n
                hyperfine_atoms[target] = True
            if not np.any(hyperfine_atoms):
                raise DFTParseError(
                    f"{output_path}: requested hyperfine output has no source labels"
                )

        efg = np.zeros((atom_count, 3, 3), dtype=np.float64)
        efg_atoms = np.zeros(atom_count, dtype=np.bool_)
        if "efg" in requested:
            efg_rows = _table_rows(
                output_path, text, "EFG tensor table", component_count=6
            )
            if not efg_rows:
                raise DFTParseError(
                    f"{output_path}: missing or malformed LEFG six-component table"
                )
            for atom, components in efg_rows:
                if atom < 0 or atom >= len(source_indices):
                    raise DFTParseError(
                        f"{output_path}: EFG ion {atom + 1} is out of range"
                    )
                matrix = vasp_efg_to_v_m2(_symmetric_from_components(components))
                target = source_indices[atom]
                efg[target] = matrix
                efg_atoms[target] = True
            if not np.any(efg_atoms):
                raise DFTParseError(
                    f"{output_path}: requested EFG output has no source labels"
                )

        return make_output_record(
            structure=expected_structure,
            source=self.source,
            fidelity=fidelity_value,
            hyperfine_elec=hyperfine if np.any(hyperfine_atoms) else None,
            hyperfine_atoms=hyperfine_atoms if np.any(hyperfine_atoms) else None,
            efg_v_matrix=efg if np.any(efg_atoms) else None,
            efg_atoms=efg_atoms if np.any(efg_atoms) else None,
            provenance={"parser": "spinham_ml.vasp", "output_file": "OUTCAR"},
        )


def _element_symbol(atomic_number: int) -> str:
    from spinham_ml.dft_backends.base import ELEMENT_SYMBOLS

    try:
        return ELEMENT_SYMBOLS[atomic_number]
    except KeyError as exc:
        raise DFTConfigError(
            f"atomic number {atomic_number} is not supported by T3 templates"
        ) from exc


def _validate_tensor_targets(targets: tuple[str, ...]) -> set[str]:
    if not isinstance(targets, tuple) or not all(
        isinstance(target, str) for target in targets
    ):
        raise DFTConfigError("compute_tensors must be a tuple of strings")
    values = set(targets)
    unsupported = values - {"hyperfine", "efg"}
    if unsupported:
        raise DFTConfigError(f"unsupported VASP tensor targets: {sorted(unsupported)}")
    return values


def _write_incar(path: Path, settings: Mapping[str, object]) -> None:
    def render(value: object) -> str:
        if isinstance(value, bool):
            return ".TRUE." if value else ".FALSE."
        return str(value)

    path.write_text(
        "".join(f"{name} = {render(settings[name])}\n" for name in sorted(settings)),
        encoding="utf-8",
    )


def _read_parse_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise DFTParseError(f"{path}: required output file is missing") from exc


def _table_rows(
    path: Path, text: str, marker: str, *, component_count: int
) -> list[tuple[int, NDArray[np.float64]]]:
    lines = text.splitlines()
    start = next(
        (index for index, line in enumerate(lines) if marker.lower() in line.lower()),
        None,
    )
    if start is None:
        return []
    rows: list[tuple[int, NDArray[np.float64]]] = []
    for line in lines[start + 1 :]:
        tokens = line.split()
        if len(tokens) == component_count + 1:
            try:
                atom = int(tokens[0]) - 1
                values = np.asarray(tokens[1:], dtype=np.float64)
            except ValueError:
                continue
            if not np.all(np.isfinite(values)):
                raise DFTParseError(
                    f"{path}: {marker} ion {atom + 1} contains non-finite values"
                )
            rows.append((atom, values))
        elif rows:
            break
    if len({atom for atom, _ in rows}) != len(rows):
        raise DFTParseError(f"{marker} contains duplicate ion rows")
    return rows


def _symmetric_from_components(
    components: NDArray[np.float64],
) -> NDArray[np.float64]:
    if components.shape != (6,):
        raise DFTParseError("six-component tensor row has invalid shape")
    xx, yy, zz, xy, xz, yz = components
    return np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]], dtype=np.float64)


def _requested_targets(
    root: Path, text: str, hyperfine_marker: str, efg_marker: str
) -> set[str]:
    metadata = root / "spinham_ml_calculation.json"
    if metadata.exists():
        try:
            data = json.loads(metadata.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise TypeError
            raw = data["targets"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise DFTParseError(f"{metadata}: malformed target metadata") from exc
        if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
            raise DFTParseError(f"{metadata}: targets must be a string list")
        targets = set(raw)
        unsupported = targets - {"hyperfine", "efg"}
        if unsupported:
            raise DFTParseError(
                f"{metadata}: unsupported VASP targets: {sorted(unsupported)}"
            )
        return targets
    targets: set[str] = set()
    if hyperfine_marker in text:
        targets.add("hyperfine")
    if efg_marker in text:
        targets.add("efg")
    return targets


def _source_indices(root: Path, structure: StructureData) -> list[int]:
    metadata_path = root / "spinham_ml_calculation.json"
    if not metadata_path.exists():
        return list(range(structure.atomic_numbers.size))
    try:
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
        values = data["source_indices"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise DFTParseError(
            f"{metadata_path}: malformed backend atom-order metadata"
        ) from exc
    if not isinstance(values, list) or sorted(values) != list(
        range(structure.atomic_numbers.size)
    ):
        raise DFTParseError(f"{metadata_path}: invalid source_indices mapping")
    return [int(value) for value in values]
