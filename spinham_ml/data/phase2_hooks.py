"""Provider contracts for label-free Phase 2 structure generation."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from spinham_ml.data.supercell_doper import (
    DefectComplexRecipe,
    DefectRecipe,
    enumerate_defect_structures,
)
from spinham_ml.dft_backends.base import StructureData


class DeNovoComplexGenerator(Protocol):
    """Generate candidate geometries without generating training labels."""

    def generate(self, structure: StructureData) -> Iterable[StructureData]:
        """Return candidate structures from a supplied seed."""
        ...


class AIMDRattler(Protocol):
    """Provide thermal geometries with their simulation provenance."""

    def generate(self, structure: StructureData) -> Iterable[StructureData]:
        """Return snapshots; an implementation owns its sampling parameters."""
        ...


@dataclass(frozen=True)
class RecipeComplexGenerator:
    """Offline candidate generator for explicitly supplied defect recipes.

    This adapter only enumerates existing substitution/vacancy recipes; it
    does not discover interstitials or novel hosts.
    """

    recipes: tuple[DefectRecipe | DefectComplexRecipe, ...]
    charge_states: tuple[int, ...]
    spin_multiplicities: tuple[int, ...]

    def generate(self, structure: StructureData) -> tuple[StructureData, ...]:
        return enumerate_defect_structures(
            structure,
            self.recipes,
            charge_states=self.charge_states,
            spin_multiplicities=self.spin_multiplicities,
        )
