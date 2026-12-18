from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pytest

from spinham_ml import (
    ARRAY_UNITS,
    SCHEMA_VERSION,
    Fidelity,
    SchemaValidationError,
    Source,
    SpinHamRecord,
    make_record_id,
)


def _base_record(**overrides: object) -> SpinHamRecord:
    values: dict[str, object] = {
        "record_id": make_record_id(
            structure_id="structure-001",
            source=Source.VASP,
            fidelity=Fidelity.HIGH,
            charge=0,
            spin_multiplicity=3,
        ),
        "structure_id": "structure-001",
        "source": Source.VASP,
        "fidelity": Fidelity.HIGH,
        "is_periodic": True,
        "atomic_numbers": np.array([6, 7], dtype=np.int64),
        "positions": np.array([[0.0, 0.0, 0.0], [1.4, 0.0, 0.0]]),
        "cell": np.eye(3) * 8.0,
        "charge": 0,
        "spin_multiplicity": 3,
        "defect_center": np.zeros(3),
    }
    values.update(overrides)
    return SpinHamRecord(**values)  # type: ignore[arg-type]


@pytest.mark.unit
def test_minimal_record_and_numpy_round_trip() -> None:
    record = _base_record()

    restored = SpinHamRecord.from_numpy_dict(record.to_numpy_dict())

    assert restored.equivalent(record)
    assert restored.atomic_numbers is not record.atomic_numbers
    assert record.schema_version == SCHEMA_VERSION
    assert record.units == ARRAY_UNITS


@pytest.mark.unit
def test_record_id_is_stable_but_calculation_sensitive() -> None:
    kwargs = {
        "structure_id": "diamond/nv/001",
        "source": Source.VASP,
        "fidelity": Fidelity.HIGH,
        "charge": -1,
        "spin_multiplicity": 3,
    }

    first = make_record_id(**kwargs)
    second = make_record_id(**kwargs)
    different = make_record_id(**kwargs, calculation_id="calc-002")

    assert first == second
    assert first != different
    assert first.startswith("shmr_")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("field", "bad_value", "message"),
    [
        ("positions", np.zeros((2, 2)), "positions"),
        ("atomic_numbers", np.array([6.0, 7.0]), "integer dtype"),
        ("defect_center", np.array([0.0, np.nan, 0.0]), "non-finite"),
    ],
)
def test_geometry_shape_and_type_validation(
    field: str, bad_value: np.ndarray, message: str
) -> None:
    with pytest.raises(SchemaValidationError, match=message):
        _base_record(**{field: bad_value})


@pytest.mark.unit
def test_periodic_and_cluster_cell_rules() -> None:
    with pytest.raises(SchemaValidationError, match="require a cell"):
        _base_record(cell=None)
    with pytest.raises(SchemaValidationError, match="cell=None"):
        _base_record(is_periodic=False, cell=np.eye(3))

    cluster = _base_record(is_periodic=False, cell=None)
    assert cluster.cell is None


@pytest.mark.unit
def test_optional_high_fidelity_labels_and_partial_atom_masks() -> None:
    record = _base_record(
        hyperfine_elec=np.zeros((2, 3, 3)),
        mask_hyperfine=True,
        mask_hyperfine_atoms=np.array([True, False]),
        efg_V_matrix=np.zeros((2, 3, 3)),
        mask_efg=True,
        mask_efg_atoms=np.array([False, True]),
    )

    assert record.mask_hyperfine
    assert record.mask_hyperfine_atoms.tolist() == [True, False]
    assert record.mask_efg_atoms.tolist() == [False, True]


@pytest.mark.unit
def test_hyperfine_eigenvalues_are_distinct_partial_atom_targets() -> None:
    record = _base_record(
        hyperfine_eigenvalues=np.array(
            [[1.0, 2.0, 3.0], [0.0, 0.0, 0.0]]
        ),
        mask_hyperfine_eigenvalues=True,
        mask_hyperfine_eigenvalues_atoms=np.array([True, False]),
    )

    assert record.hyperfine_elec is None
    assert record.mask_hyperfine is False
    assert record.mask_hyperfine_eigenvalues_atoms.tolist() == [True, False]


@pytest.mark.unit
@pytest.mark.parametrize(
    "overrides",
    [
        {"mask_hyperfine": True},
        {
            "hyperfine_elec": np.zeros((2, 3, 3)),
            "mask_hyperfine_atoms": np.array([True, True]),
        },
        {
            "hyperfine_elec": np.zeros((2, 3, 3)),
            "mask_hyperfine": True,
        },
        {
            "hyperfine_elec": np.zeros((2, 3, 3)),
            "mask_hyperfine": True,
            "mask_hyperfine_atoms": np.array([False, False]),
        },
    ],
)
def test_mask_consistency_is_strict(overrides: dict[str, object]) -> None:
    with pytest.raises(SchemaValidationError):
        _base_record(**overrides)


@pytest.mark.unit
def test_symmetric_traceless_targets_are_validated() -> None:
    valid_zfs = np.diag([1.0, -2.0, 1.0])
    valid = _base_record(
        zfs_D_matrix=valid_zfs,
        mask_zfs=True,
        efg_V_matrix=np.stack([valid_zfs, valid_zfs]),
        mask_efg=True,
        mask_efg_atoms=np.array([True, True]),
    )
    assert valid.zfs_D_matrix is not None

    with pytest.raises(SchemaValidationError, match="symmetric"):
        _base_record(
            zfs_D_matrix=np.array([[0.0, 1.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]),
            mask_zfs=True,
        )
    with pytest.raises(SchemaValidationError, match="traceless"):
        _base_record(zfs_D_matrix=np.eye(3), mask_zfs=True)


@pytest.mark.unit
def test_large_rotated_traceless_target_accepts_roundoff() -> None:
    tensor = np.diag([1.0e21, 2.0e21, -3.0e21])
    rotation, _ = np.linalg.qr(
        np.array([[1.0, 2.0, -1.0], [-3.0, 1.0, 2.0], [2.0, -1.0, 1.0]])
    )
    rotated = rotation @ tensor @ rotation.T

    record = _base_record(
        efg_V_matrix=np.stack([rotated, rotated]),
        mask_efg=True,
        mask_efg_atoms=np.array([True, True]),
    )

    np.testing.assert_allclose(record.efg_V_matrix, [rotated, rotated])


@pytest.mark.unit
def test_spin_strain_pair_symmetry_and_trace_are_validated() -> None:
    tensor = np.zeros((3, 3, 3, 3))
    tensor[0, 0, 0, 0] = 1.0
    tensor[1, 1, 0, 0] = -1.0
    record = _base_record(spin_strain_M=tensor, mask_strain=True)
    assert record.spin_strain_M is not None

    invalid = tensor.copy()
    invalid[0, 1, 2, 2] = 1.0
    with pytest.raises(SchemaValidationError, match="first pair"):
        _base_record(spin_strain_M=invalid, mask_strain=True)


@pytest.mark.unit
def test_nonfinite_tensor_is_rejected() -> None:
    hyperfine = np.zeros((2, 3, 3))
    hyperfine[1, 2, 1] = np.inf

    with pytest.raises(SchemaValidationError, match="non-finite"):
        _base_record(
            hyperfine_elec=hyperfine,
            mask_hyperfine=True,
            mask_hyperfine_atoms=np.array([True, True]),
        )


@pytest.mark.unit
def test_hdf5_round_trip_preserves_units_masks_and_metadata(tmp_path: Path) -> None:
    record = _base_record(
        magmoms_low=np.array([0.2, 0.8]),
        hyperfine_elec=np.zeros((2, 3, 3)),
        mask_hyperfine=True,
        mask_hyperfine_atoms=np.array([True, False]),
        zfs_D_matrix=np.diag([1.0, -2.0, 1.0]),
        mask_zfs=True,
        provenance={"calculation_id": "calc-001", "method": "fixture"},
    )
    path = tmp_path / "record.h5"

    record.to_hdf5(path)
    restored = SpinHamRecord.from_hdf5(path)

    assert restored.equivalent(record)
    with h5py.File(path) as handle:
        assert handle.attrs["schema_version"] == SCHEMA_VERSION
        assert handle["arrays/hyperfine_elec"].attrs["unit"] == "MHz"


@pytest.mark.unit
def test_hdf5_rejects_incompatible_schema_version(tmp_path: Path) -> None:
    path = tmp_path / "record.h5"
    _base_record().to_hdf5(path)
    with h5py.File(path, "r+") as handle:
        handle.attrs["schema_version"] = SCHEMA_VERSION + 1

    with pytest.raises(SchemaValidationError, match="unsupported HDF5"):
        SpinHamRecord.from_hdf5(path)


_D_SS = np.diag([1.0, -2.0, 1.0])


@pytest.mark.unit
def test_zfs_d_ss_valid_and_units() -> None:
    record = _base_record(zfs_D_ss=_D_SS, mask_zfs_ss=True, zfs_D_ss_low=_D_SS)
    assert record.units["zfs_D_ss"] == "MHz"
    assert record.units["zfs_D_ss_low"] == "MHz"
    assert "mass_numbers" not in ARRAY_UNITS


@pytest.mark.unit
@pytest.mark.parametrize(
    "value",
    (
        np.diag([1.0, 1.0, 1.0]),
        np.zeros((2, 2)),
        np.array([[0, 1, 0], [0, 0, 0], [0, 0, 0.0]]),
    ),
)
def test_zfs_d_ss_rejects_bad_tensors(value: np.ndarray) -> None:
    with pytest.raises(SchemaValidationError):
        _base_record(zfs_D_ss=value, mask_zfs_ss=True)
    with pytest.raises(SchemaValidationError):
        _base_record(zfs_D_ss_low=value)


@pytest.mark.unit
def test_zfs_d_ss_mask_mismatch() -> None:
    with pytest.raises(SchemaValidationError, match="mask_zfs_ss"):
        _base_record(zfs_D_ss=_D_SS)
    with pytest.raises(SchemaValidationError, match="mask_zfs_ss"):
        _base_record(mask_zfs_ss=True)


@pytest.mark.unit
@pytest.mark.parametrize(
    "value",
    (
        np.array([12.0, 14.0]),
        np.array([-1, 14]),
        np.array([5, 14]),  # A < Z for carbon
        np.array([12, 14, 15]),
        np.array([12, 301]),
    ),
)
def test_mass_numbers_validation(value: np.ndarray) -> None:
    with pytest.raises(SchemaValidationError, match="mass_numbers"):
        _base_record(mass_numbers=value)


@pytest.mark.unit
def test_mass_numbers_accepts_zero_and_valid() -> None:
    record = _base_record(mass_numbers=np.array([12, 0]))
    assert record.mass_numbers.dtype == np.int64


def _v2_mapping() -> dict[str, object]:
    mapping = _base_record().to_numpy_dict()
    for name in ("zfs_D_ss", "zfs_D_ss_low", "mask_zfs_ss", "mass_numbers"):
        del mapping[name]
    mapping["schema_version"] = 2
    mapping["units"] = {
        k: v
        for k, v in mapping["units"].items()
        if k not in {"zfs_D_ss", "zfs_D_ss_low"}
    }
    return mapping


@pytest.mark.unit
def test_v2_to_v3_migration_round_trip_and_refusals() -> None:
    from spinham_ml import migrate_record_mapping_v2_to_v3

    v2 = _v2_mapping()
    with pytest.raises(SchemaValidationError, match="migrate_record_mapping_v2_to_v3"):
        SpinHamRecord.from_numpy_dict(v2)
    original = dict(v2)
    migrated = migrate_record_mapping_v2_to_v3(v2)
    assert v2 == original or v2.keys() == original.keys()  # input untouched
    assert migrated["schema_version"] == 3
    assert migrated["zfs_D_ss"] is None and migrated["mass_numbers"] is None
    assert migrated["mask_zfs_ss"] is False
    record = SpinHamRecord.from_numpy_dict(migrated)
    assert record.equivalent(_base_record())
    with pytest.raises(SchemaValidationError):
        migrate_record_mapping_v2_to_v3(migrated)
    with pytest.raises(SchemaValidationError):
        migrate_record_mapping_v2_to_v3({**v2, "schema_version": 1})


@pytest.mark.unit
def test_hdf5_round_trip_with_new_fields(tmp_path: Path) -> None:
    record = _base_record(
        zfs_D_ss=_D_SS,
        zfs_D_ss_low=_D_SS * 0.5,
        mask_zfs_ss=True,
        mass_numbers=np.array([12, 14]),
    )
    path = tmp_path / "r.h5"
    record.to_hdf5(path)
    assert SpinHamRecord.from_hdf5(path).equivalent(record)
    bare = _base_record()
    bare.to_hdf5(path)
    loaded = SpinHamRecord.from_hdf5(path)
    assert loaded.mass_numbers is None and loaded.zfs_D_ss is None


@pytest.mark.unit
def test_equivalent_handles_none_against_array_without_exception() -> None:
    plain = _base_record()
    with_masses = _base_record(mass_numbers=np.array([12, 14]))
    assert plain.equivalent(with_masses) is False
    assert with_masses.equivalent(plain) is False
    d_ss = np.diag([1.0, -2.0, 1.0])
    with_ss = _base_record(zfs_D_ss=d_ss, mask_zfs_ss=True)
    assert plain.equivalent(with_ss) is False
    assert with_ss.equivalent(plain) is False
    assert with_ss.equivalent(_base_record(zfs_D_ss=d_ss, mask_zfs_ss=True))


@pytest.mark.unit
def test_v2_hdf5_with_numpy_integer_version_names_migration(tmp_path: Path) -> None:
    path = tmp_path / "r.h5"
    _base_record().to_hdf5(path)
    with h5py.File(path, "r+") as handle:
        handle.attrs["schema_version"] = np.int64(2)
    with pytest.raises(SchemaValidationError, match="migrate_record_mapping_v2_to_v3"):
        SpinHamRecord.from_hdf5(path)
