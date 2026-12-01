"""Deterministic vacancy and substitution recipe enumeration."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from spinham_ml.dft_backends.base import ELEMENT_SYMBOLS, DFTConfigError, StructureData


@dataclass(frozen=True)
class DefectRecipe:
    """Immutable chemical substitution or vacancy specification."""

    site: int
    atomic_number: int | None


@dataclass(frozen=True)
class DefectComplexRecipe:
    """One deterministic multi-site defect complex."""

    operations: tuple[DefectRecipe, ...]


def enumerate_defect_structures(
    structure: StructureData,
    recipes: tuple[DefectRecipe | DefectComplexRecipe, ...],
    *,
    charge_states: tuple[int, ...],
    spin_multiplicities: tuple[int, ...],
) -> tuple[StructureData, ...]:
    """Enumerate supplied recipes and charge/spin states without randomness."""
    if not recipes:
        raise DFTConfigError("at least one defect recipe is required")
    if not charge_states or not spin_multiplicities:
        raise DFTConfigError("charge and spin state tuples must be non-empty")
    results: list[StructureData] = []
    for recipe_value in recipes:
        operations = (
            recipe_value.operations
            if isinstance(recipe_value, DefectComplexRecipe)
            else (recipe_value,)
        )
        sites = [operation.site for operation in operations]
        if len(set(sites)) != len(sites):
            raise DFTConfigError("defect complex contains duplicate sites")
        for operation in operations:
            if operation.site < 0 or operation.site >= structure.atomic_numbers.size:
                raise DFTConfigError(f"defect site {operation.site} is out of range")
            if operation.atomic_number is not None and (
                operation.atomic_number < 1 or operation.atomic_number > 118
            ):
                raise DFTConfigError("substitution atomic_number must be in 1..118")
        for charge in charge_states:
            if not isinstance(charge, int) or isinstance(charge, bool):
                raise DFTConfigError("charge states must be integers")
            for spin in spin_multiplicities:
                if not isinstance(spin, int) or isinstance(spin, bool) or spin < 1:
                    raise DFTConfigError(
                        "spin multiplicities must be positive integers"
                    )
                numbers = structure.atomic_numbers.copy()
                removed: set[int] = set()
                labels: list[str] = []
                for operation in operations:
                    if operation.atomic_number is None:
                        removed.add(operation.site)
                        labels.append("vacancy")
                    else:
                        numbers[operation.site] = operation.atomic_number
                        symbol = ELEMENT_SYMBOLS.get(
                            operation.atomic_number, str(operation.atomic_number)
                        )
                        labels.append(f"substitute-{symbol}")
                retained = np.asarray(
                    [
                        index not in removed
                        for index in range(structure.atomic_numbers.size)
                    ]
                )
                numbers = numbers[retained]
                positions = structure.positions[retained]
                if numbers.size == 0:
                    raise DFTConfigError(
                        "defect recipe would remove the complete structure"
                    )
                operation = "+".join(labels)
                results.append(
                    StructureData(
                        structure_id=(
                            f"{structure.structure_id}/{operation}/site-"
                            f"{'-'.join(str(site) for site in sites)}"
                            f"/q{charge:+d}/m{spin}"
                        ),
                        atomic_numbers=numbers,
                        positions=positions,
                        cell=structure.cell,
                        is_periodic=structure.is_periodic,
                        charge=charge,
                        spin_multiplicity=spin,
                        defect_center=structure.positions[operations[0].site],
                        provenance={
                            **structure.provenance,
                            "defect_operation": operation,
                            "defect_site": ",".join(str(site) for site in sites),
                        },
                    )
                )
    return tuple(results)


def nearby_dopant_recipe(
    structure: StructureData,
    *,
    primary: DefectRecipe,
    dopant_atomic_number: int,
    maximum_distance: float,
) -> DefectComplexRecipe:
    """Pair a primary operation with its nearest deterministic neighbor."""
    if primary.site < 0 or primary.site >= structure.atomic_numbers.size:
        raise DFTConfigError(f"defect site {primary.site} is out of range")
    if maximum_distance <= 0.0 or not np.isfinite(maximum_distance):
        raise DFTConfigError("maximum_distance must be finite and positive")
    center = structure.positions[primary.site]
    candidates: list[tuple[float, int]] = []
    inverse_cell = np.linalg.inv(structure.cell) if structure.cell is not None else None
    for index, position in enumerate(structure.positions):
        if index == primary.site:
            continue
        displacement = position - center
        if inverse_cell is not None:
            fractional = np.rint(displacement @ inverse_cell)
            displacement = min(
                (
                    displacement
                    - (fractional + np.asarray(offset) - 1.0) @ structure.cell
                    for offset in np.ndindex(3, 3, 3)
                ),
                key=lambda value: float(np.dot(value, value)),
            )
        distance = float(np.linalg.norm(displacement))
        if distance <= maximum_distance:
            candidates.append((distance, index))
    if not candidates:
        raise DFTConfigError("no nearby dopant site was found")
    _, dopant_site = min(candidates)
    return DefectComplexRecipe(
        (
            primary,
            DefectRecipe(site=dopant_site, atomic_number=dopant_atomic_number),
        )
    )
