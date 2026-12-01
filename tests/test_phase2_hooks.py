import numpy as np
import pytest

from spinham_ml.data import DefectRecipe, RecipeComplexGenerator
from spinham_ml.dft_backends import DFTConfigError, StructureData


def _seed() -> StructureData:
    return StructureData(
        structure_id="seed",
        atomic_numbers=np.array([6, 6]),
        positions=np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]),
        cell=None,
        is_periodic=False,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
    )


def test_recipe_generator_enumerates_label_free_candidates():
    seed = _seed()
    generator = RecipeComplexGenerator(
        recipes=(DefectRecipe(site=0, atomic_number=7),),
        charge_states=(0, -1),
        spin_multiplicities=(2,),
    )

    candidates = generator.generate(seed)

    assert len(candidates) == 2
    assert [candidate.charge for candidate in candidates] == [0, -1]
    assert all(candidate.spin_multiplicity == 2 for candidate in candidates)
    assert all(candidate.atomic_numbers.tolist() == [7, 6] for candidate in candidates)
    assert candidates[0].provenance["defect_site"] == "0"
    assert seed.atomic_numbers.tolist() == [6, 6]


def test_recipe_generator_propagates_invalid_recipe():
    generator = RecipeComplexGenerator(
        recipes=(DefectRecipe(site=2, atomic_number=7),),
        charge_states=(0,),
        spin_multiplicities=(2,),
    )
    with pytest.raises(DFTConfigError, match="out of range"):
        generator.generate(_seed())
