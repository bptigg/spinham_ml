"""Deterministic Voigt strain generation for spin-strain datasets."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from spinham_ml.dft_backends.base import DFTConfigError, StructureData
from spinham_ml.physics import engineering_voigt_to_strain


@dataclass(frozen=True)
class StrainedStructure:
    """One named engineering-strain realization."""

    name: str
    strain_vector: np.ndarray
    structure: StructureData


def generate_voigt_strains(
    structure: StructureData,
    amplitudes: tuple[float, ...] = (-0.01, -0.005, 0.005, 0.01),
) -> tuple[StrainedStructure, ...]:
    """Apply all six independent engineering-shear Voigt modes."""
    if not structure.is_periodic or structure.cell is None:
        raise DFTConfigError("Voigt strain generation requires a periodic structure")
    if not amplitudes or any(not np.isfinite(value) for value in amplitudes):
        raise DFTConfigError("strain amplitudes must be finite and non-empty")
    results: list[StrainedStructure] = []
    for component in range(6):
        for amplitude in amplitudes:
            vector = np.zeros(6, dtype=np.float64)
            vector[component] = float(amplitude)
            strain = engineering_voigt_to_strain(vector)
            deformation = np.eye(3) + strain
            structure_id = (
                f"{structure.structure_id}/voigt-{component + 1}/{amplitude:+g}"
            )
            strained = StructureData(
                structure_id=structure_id,
                atomic_numbers=structure.atomic_numbers,
                positions=structure.positions @ deformation.T,
                cell=structure.cell @ deformation.T,
                is_periodic=True,
                charge=structure.charge,
                spin_multiplicity=structure.spin_multiplicity,
                defect_center=structure.defect_center @ deformation.T,
                provenance={
                    **structure.provenance,
                    "strain_component": str(component + 1),
                    "strain_amplitude": repr(float(amplitude)),
                },
            )
            results.append(
                StrainedStructure(
                    name=f"voigt-{component + 1}-{amplitude:+g}",
                    strain_vector=vector,
                    structure=strained,
                )
            )
    return tuple(results)
