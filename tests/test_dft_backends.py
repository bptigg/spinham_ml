from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from spinham_ml.data import (
    DefectRecipe,
    enumerate_defect_structures,
    generate_voigt_strains,
    nearby_dopant_recipe,
)
from spinham_ml.dft_backends import (
    DFTBackendRegistry,
    DFTConfigError,
    DFTParseError,
    ORCABackend,
    StructureData,
    VASPBackend,
)
from spinham_ml.dft_backends.orca import carve_cluster
from spinham_ml.schema import Fidelity


def _structure() -> StructureData:
    return StructureData(
        structure_id="diamond-vacancy",
        atomic_numbers=np.array([6], dtype=np.int64),
        positions=np.zeros((1, 3)),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=0,
        spin_multiplicity=3,
        defect_center=np.zeros(3),
    )


@pytest.mark.unit
def test_backend_registry_rejects_duplicates_and_unknown_names() -> None:
    registry = DFTBackendRegistry()
    backend = VASPBackend()
    registry.register("vasp", backend)

    assert registry.names() == ("vasp",)
    with pytest.raises(DFTConfigError, match="already registered"):
        registry.register("vasp", backend)
    with pytest.raises(DFTConfigError, match="unknown DFT backend"):
        registry.get("orca")


@pytest.mark.unit
def test_vasp_prepare_honors_presets_user_overrides_and_tensor_tags(
    tmp_path: Path,
) -> None:
    backend = VASPBackend({Fidelity.HIGH: {"ENCUT": 600, "MY_CUSTOM_TAG": "preserved"}})

    output = backend.prepare_calculation(
        _structure(),
        charge=0,
        spin_multiplicity=3,
        fidelity=Fidelity.HIGH,
        compute_tensors=("hyperfine", "efg"),
        work_dir=tmp_path,
    )
    incar = (output / "INCAR").read_text()
    poscar = (output / "POSCAR").read_text()

    assert "ENCUT = 600" in incar
    assert "MY_CUSTOM_TAG = preserved" in incar
    assert "NUPDOWN = 2" in incar
    assert "LHYPERFINE = .TRUE." in incar
    assert "LCOREINT = .TRUE." in incar
    assert "LEFG = .TRUE." in incar
    assert "LDMATRIX" not in incar
    assert "C\n" in poscar
    manifest = json.loads(
        (output / "spinham_ml_calculation.json").read_text(encoding="utf-8")
    )
    assert manifest["production_status"] == "non-production scaffolding"
    assert "NON-PRODUCTION" in incar
    with pytest.raises(DFTConfigError, match="unsupported VASP tensor"):
        backend.prepare_calculation(
            _structure(), 0, 3, Fidelity.HIGH, ("zfs",), tmp_path / "bad"
        )
    singlet = StructureData(
        structure_id="singlet",
        atomic_numbers=np.array([6]),
        positions=np.zeros((1, 3)),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
    )
    with pytest.raises(DFTConfigError, match="multiplicity > 1"):
        backend.prepare_calculation(
            singlet, 0, 1, Fidelity.HIGH, ("hyperfine",), tmp_path / "singlet"
        )
    assert not (tmp_path / "singlet").exists()
    charged = StructureData(
        structure_id="charged",
        atomic_numbers=np.array([6]),
        positions=np.zeros((1, 3)),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=-1,
        spin_multiplicity=2,
        defect_center=np.zeros(3),
    )
    with pytest.raises(DFTConfigError, match="explicit NELECT"):
        backend.prepare_calculation(
            charged, -1, 2, Fidelity.HIGH, (), tmp_path / "charged"
        )
    assert not (tmp_path / "charged").exists()


@pytest.mark.unit
def test_vasp_fixture_parser_normalizes_hyperfine_and_efg(tmp_path: Path) -> None:
    fixture = Path(__file__).parent / "fixtures" / "vasp_OUTCAR.txt"
    shutil.copyfile(fixture, tmp_path / "OUTCAR")
    structure = _structure()

    record = VASPBackend().parse_outputs(tmp_path, Fidelity.HIGH, structure)

    assert record.mask_hyperfine
    assert record.mask_hyperfine_atoms.tolist() == [True]
    assert record.mask_efg
    assert record.hyperfine_elec is not None
    assert record.efg_V_matrix is not None
    assert record.hyperfine_elec[0, 0, 0] == pytest.approx(3.5 / (10.705 / 7.622593285))
    np.testing.assert_allclose(record.efg_V_matrix[0], np.diag([0.1, 0.2, -0.3]) * 1e20)


@pytest.mark.unit
def test_vasp_parser_identifies_missing_and_malformed_files(tmp_path: Path) -> None:
    backend = VASPBackend()
    with pytest.raises(DFTParseError, match=r"OUTCAR.*required output"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, _structure())

    (tmp_path / "OUTCAR").write_text("LHYPERFINE\nbroken block\n")
    with pytest.raises(DFTParseError, match=r"OUTCAR.*LHYPERFINE"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, _structure())

    fixture = (Path(__file__).parent / "fixtures" / "vasp_OUTCAR.txt").read_text()
    (tmp_path / "OUTCAR").write_text(
        fixture.replace("1.000000  -0.250000", "nan       -0.250000")
    )
    with pytest.raises(DFTParseError, match="non-finite"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, _structure())

    (tmp_path / "OUTCAR").write_text(fixture)
    (tmp_path / "spinham_ml_calculation.json").write_text(
        '{"targets": ["zfs"], "source_indices": [0]}'
    )
    with pytest.raises(DFTParseError, match="unsupported VASP targets"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, _structure())


@pytest.mark.unit
def test_orca_prepare_and_fixture_parse(tmp_path: Path) -> None:
    backend = ORCABackend(keywords={Fidelity.HIGH: "UKS TEST-METHOD"})
    output = backend.prepare_calculation(
        _structure(),
        charge=0,
        spin_multiplicity=3,
        fidelity=Fidelity.HIGH,
        compute_tensors=("efg",),
        work_dir=tmp_path,
    )
    input_text = (output / "orca.inp").read_text()

    assert input_text.startswith("! UKS TEST-METHOD")
    assert "Nuclei = all { q }" in input_text
    manifest = json.loads(
        (output / "spinham_ml_calculation.json").read_text(encoding="utf-8")
    )
    assert manifest["production_status"] == "non-production scaffolding"

    shutil.copyfile(
        Path(__file__).parent / "fixtures" / "orca.out", tmp_path / "orca.out"
    )
    record = backend.parse_outputs(tmp_path, Fidelity.HIGH, _structure())
    assert record.mask_efg
    assert record.efg_V_matrix is not None
    np.testing.assert_allclose(
        record.efg_V_matrix[0],
        np.diag([0.01, 0.02, -0.03]) * 9.7173624292e21,
    )
    with pytest.raises(DFTConfigError, match="unsupported ORCA tensor"):
        backend.prepare_calculation(
            _structure(), 0, 3, Fidelity.HIGH, ("hyperfine",), tmp_path / "bad"
        )


@pytest.mark.unit
def test_orca_parser_scopes_nucleus_blocks_and_rejects_empty_labels(
    tmp_path: Path,
) -> None:
    backend = ORCABackend()
    structure = StructureData(
        structure_id="orca-pair",
        atomic_numbers=np.array([6, 7], dtype=np.int64),
        positions=np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]),
        cell=None,
        is_periodic=False,
        charge=0,
        spin_multiplicity=2,
        defect_center=np.zeros(3),
    )
    (tmp_path / "spinham_ml_calculation.json").write_text(
        '{"targets": ["efg"], "source_atom_indices": [0, 1]}'
    )
    (tmp_path / "orca.out").write_text(
        """\
Nucleus 0
  no EFG block
Nucleus 1
  EFG
    1.0 0.0 0.0
    0.0 2.0 0.0
    0.0 0.0 -3.0
"""
    )

    record = backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    assert record.mask_efg_atoms is not None
    assert record.mask_efg_atoms.tolist() == [False, True]

    (tmp_path / "spinham_ml_calculation.json").write_text(
        '{"targets": ["efg"], "source_atom_indices": [-1, -1]}'
    )
    with pytest.raises(DFTParseError, match="no source labels"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    (tmp_path / "spinham_ml_calculation.json").write_text(
        '{"targets": ["unknown"], "source_atom_indices": [0, 1]}'
    )
    with pytest.raises(DFTParseError, match="unsupported ORCA targets"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    for malformed in ("[]", '{"targets": ["efg"], "source_atom_indices": null}'):
        (tmp_path / "spinham_ml_calculation.json").write_text(malformed)
        with pytest.raises(DFTParseError, match="metadata"):
            backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)


@pytest.mark.unit
def test_orca_cluster_carving_preserves_images_and_caps_severed_bonds() -> None:
    structure = StructureData(
        structure_id="diamond-chain",
        atomic_numbers=np.array([6, 6, 6], dtype=np.int64),
        positions=np.array([[0.0, 0.0, 0.0], [1.4, 0.0, 0.0], [8.6, 0.0, 0.0]]),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
    )

    first = carve_cluster(structure, structure.defect_center, 0.5)
    second = carve_cluster(structure, structure.defect_center, 0.5)

    assert first.atomic_numbers.tolist() == [6, 1, 1]
    assert first.source_atom_indices == (0, -1, -1)
    assert first.cap_bonds == ((1, 0), (2, 0))
    assert len({tuple(np.round(position, 8)) for position in first.positions}) == 3
    np.testing.assert_allclose(first.positions, second.positions)
    np.testing.assert_allclose(first.positions[1], [1.07, 0.0, 0.0])
    np.testing.assert_allclose(first.positions[2], [-1.07, 0.0, 0.0])

    nonperiodic = StructureData(
        structure_id="isolated",
        atomic_numbers=np.array([6]),
        positions=np.zeros((1, 3)),
        cell=None,
        is_periodic=False,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
    )
    with pytest.raises(DFTConfigError, match="contains no atoms"):
        carve_cluster(nonperiodic, np.array([10.0, 0.0, 0.0]), 1.0)


@pytest.mark.unit
def test_orca_cluster_carving_uses_nearest_image_in_skewed_cell() -> None:
    structure = StructureData(
        structure_id="skewed",
        atomic_numbers=np.array([6, 6], dtype=np.int64),
        positions=np.array(
            [
                [0.0, 0.0, 0.0],
                [-0.6273514218517444, -0.7894489342362646, 0.3311441530489976],
            ]
        ),
        cell=np.array(
            [
                [1.0, 0.0, 0.0],
                [1.5668442817806287, 1.0, 0.0],
                [0.34065175956363225, -0.11476133927267451, 1.0],
            ]
        ),
        is_periodic=True,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
    )

    cluster = carve_cluster(structure, structure.defect_center, 0.5)

    assert cluster.source_atom_indices[:2] == (0, 1)


@pytest.mark.unit
def test_defect_and_strain_generation_are_deterministic() -> None:
    structure = _structure()
    dopable = StructureData(
        structure_id="diamond-pair",
        atomic_numbers=np.array([6, 6], dtype=np.int64),
        positions=np.array([[0.0, 0.0, 0.0], [1.4, 0.0, 0.0]]),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
    )
    defects = enumerate_defect_structures(
        dopable,
        (
            DefectRecipe(site=0, atomic_number=7),
            DefectRecipe(site=0, atomic_number=None),
        ),
        charge_states=(-1, 0),
        spin_multiplicities=(2, 3),
    )
    strains = generate_voigt_strains(structure, amplitudes=(-0.01, 0.01))

    assert len(defects) == 8
    assert defects[0].atomic_numbers.tolist() == [7, 6]
    assert defects[4].atomic_numbers.tolist() == [6]
    assert len(strains) == 12
    assert len({entry.name for entry in strains}) == 12
    np.testing.assert_allclose(strains[0].strain_vector, [-0.01, 0, 0, 0, 0, 0])
    with pytest.raises(DFTConfigError, match="out of range"):
        enumerate_defect_structures(
            structure,
            (DefectRecipe(site=1, atomic_number=None),),
            charge_states=(0,),
            spin_multiplicities=(1,),
        )

    complex_recipe = nearby_dopant_recipe(
        dopable,
        primary=DefectRecipe(site=0, atomic_number=None),
        dopant_atomic_number=7,
        maximum_distance=2.0,
    )
    complexes = enumerate_defect_structures(
        dopable,
        (complex_recipe,),
        charge_states=(-1,),
        spin_multiplicities=(2,),
    )
    assert complexes[0].atomic_numbers.tolist() == [7]
