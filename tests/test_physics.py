from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from spinham_ml.physics import (
    MHZ_TO_RAD_PER_NS,
    IsotopeProperties,
    PhysicsValidationError,
    ZFSContributions,
    combine_zfs_tensors,
    contract_spin_strain,
    efg_to_isotope_scalars,
    efg_to_molspin_tensor,
    efg_to_scalars,
    engineering_voigt_to_strain,
    hyperfine_to_molspin_tensor,
    load_isotopes,
    lookup_isotope,
    mhz_to_rad_per_ns,
    orca_efg_au_to_v_m2,
    orca_zfs_cm1_to_mhz,
    quadrupole_scalar_mhz,
    rank4_to_voigt,
    scale_hyperfine_by_g,
    scale_hyperfine_for_isotope,
    strain_to_engineering_voigt,
    symmetrize_traceless,
    tensor_to_voigt,
    transform_cartesian_zfs,
    vasp_efg_to_v_m2,
    vasp_hyperfine_to_mhz,
    vasp_ngyromag_to_g_n,
    voigt_to_rank4,
    voigt_to_tensor,
    zfs_to_molspin_tensor,
    zfs_to_scalars,
)


@pytest.mark.unit
def test_symmetrize_traceless_projects_batched_tensors() -> None:
    tensors = np.array(
        [
            [[2.0, 3.0, 0.0], [1.0, 5.0, 0.0], [0.0, 0.0, 8.0]],
            np.eye(3),
        ]
    )

    projected = symmetrize_traceless(tensors)

    np.testing.assert_allclose(projected, projected.swapaxes(-1, -2))
    np.testing.assert_allclose(np.trace(projected, axis1=-2, axis2=-1), 0.0)
    np.testing.assert_allclose(projected[0, 0, 1], 2.0)
    np.testing.assert_allclose(projected[1], np.zeros((3, 3)))


@pytest.mark.unit
def test_zfs_contribution_frame_and_cartesian_combination_guards() -> None:
    d_ss = np.diag([2.0, -1.0, -1.0])
    d_so = np.diag([-0.5, 0.25, 0.25])
    angle = 0.37
    rotation = np.array(
        [
            [np.cos(angle), -np.sin(angle), 0.0],
            [np.sin(angle), np.cos(angle), 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    source = d_ss.copy()
    transformed = transform_cartesian_zfs(d_ss, rotation)
    np.testing.assert_allclose(
        transform_cartesian_zfs(transformed, rotation.T),
        d_ss,
        atol=1e-12,
    )
    np.testing.assert_allclose(d_ss, source)
    np.testing.assert_allclose(
        combine_zfs_tensors(d_ss, d_so),
        d_ss + d_so,
    )
    assert np.trace(transformed) == pytest.approx(0.0)
    np.testing.assert_allclose(transformed, transformed.T)

    with pytest.raises(PhysicsValidationError, match="determinant"):
        transform_cartesian_zfs(d_ss, np.diag([-1.0, 1.0, 1.0]))
    with pytest.raises(PhysicsValidationError, match="orthogonal"):
        transform_cartesian_zfs(d_ss, np.diag([2.0, 1.0, 1.0]))
    with pytest.raises(PhysicsValidationError, match="Cartesian tensors"):
        combine_zfs_tensors(2.0, 1.0)

    contributions = ZFSContributions(
        d_ss=d_ss,
        frame="source",
        provenance="fixture",
    )
    with pytest.raises(PhysicsValidationError, match="D_SS-only"):
        contributions.require_total()
    total = combine_zfs_tensors(d_ss, d_so)
    complete = ZFSContributions(
        d_ss=d_ss,
        d_so=d_so,
        total=total,
        frame="source",
        provenance="fixture",
    )
    np.testing.assert_allclose(complete.require_total(), total)
    traceless = np.diag([-1.0, 0.0, 1.0])
    assert zfs_to_scalars(traceless)[0] == pytest.approx(
        1.5 * traceless[2, 2]
    )


@pytest.mark.unit
def test_zfs_scalars_have_deterministic_axes_and_are_rotation_invariant() -> None:
    tensor = np.diag([-1.0, 0.0, 1.0])
    d_scalar, e_scalar = zfs_to_scalars(tensor)
    assert (d_scalar, e_scalar) == pytest.approx((1.5, 0.5))

    x_angle, y_angle, z_angle = 0.37, -0.21, 0.62
    rotation_x = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, np.cos(x_angle), -np.sin(x_angle)],
            [0.0, np.sin(x_angle), np.cos(x_angle)],
        ]
    )
    rotation_y = np.array(
        [
            [np.cos(y_angle), 0.0, np.sin(y_angle)],
            [0.0, 1.0, 0.0],
            [-np.sin(y_angle), 0.0, np.cos(y_angle)],
        ]
    )
    rotation_z = np.array(
        [
            [np.cos(z_angle), -np.sin(z_angle), 0.0],
            [np.sin(z_angle), np.cos(z_angle), 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    rotation = rotation_z @ rotation_y @ rotation_x
    rotated = rotation @ tensor @ rotation.T
    assert zfs_to_scalars(rotated) == pytest.approx((d_scalar, e_scalar))


@pytest.mark.unit
def test_zfs_degenerate_and_near_degenerate_axis_policy() -> None:
    assert zfs_to_scalars(np.diag([2.0, -1.0, -1.0])) == pytest.approx((3.0, 0.0))
    assert zfs_to_scalars(np.diag([-1.0, 0.0, 1.0 - 1e-10])) == pytest.approx(
        (1.5, 0.5)
    )


@pytest.mark.unit
def test_efg_scalars_use_magnitude_order_and_sign_consistently() -> None:
    result = efg_to_scalars(np.diag([1.0, 2.0, -3.0]), 20.0)

    assert (result.vxx, result.vyy, result.vzz) == pytest.approx((1.0, 2.0, -3.0))
    assert result.eta == pytest.approx(1.0 / 3.0)
    assert result.quadrupole_scalar_mhz < 0.0


@pytest.mark.unit
def test_quadrupole_scalar_uses_exact_si_constants_and_millibarns() -> None:
    actual = quadrupole_scalar_mhz(1.25e21, 20.44)
    expected = (
        Decimal("1.602176634e-19")
        * Decimal("20.44")
        * Decimal("1e-31")
        * Decimal("1.25e21")
        / Decimal("6.62607015e-34")
        / Decimal("1e6")
    )
    assert actual == pytest.approx(float(expected), rel=1e-15)


@pytest.mark.unit
def test_zero_efg_has_undefined_asymmetry_but_zero_quadrupole_scalar() -> None:
    result = efg_to_scalars(np.zeros((3, 3)), 20.0)

    assert result.eta is None
    assert result.quadrupole_scalar_mhz == 0.0


@pytest.mark.unit
def test_hyperfine_scaling_preserves_negative_nuclear_g_factor() -> None:
    electronic = np.arange(18, dtype=np.float64).reshape(2, 3, 3)

    physical = scale_hyperfine_by_g(electronic, -0.5)

    np.testing.assert_allclose(physical, -0.5 * electronic)


@pytest.mark.unit
def test_repository_isotope_table_is_validated_and_complete() -> None:
    isotopes = load_isotopes(Path(__file__).parents[1] / "configs" / "isotopes.yaml")

    assert len(isotopes) == 18
    nitrogen = lookup_isotope(isotopes, "N", 14)
    boron = lookup_isotope(isotopes, "B", 11)
    germanium = lookup_isotope(isotopes, "Ge", 73)
    assert nitrogen.quadrupole_moment_mb == pytest.approx(20.44)
    assert boron.magnetic_moment_mu_n == pytest.approx(2.6886489)
    assert germanium.nuclear_g_factor == pytest.approx(-0.1954373)
    assert len(nitrogen.references) == 3
    assert lookup_isotope(isotopes, "Zn", 67).quadrupole_moment_mb == pytest.approx(
        122.0
    )
    assert "indc-nds-0833" in lookup_isotope(isotopes, "Zn", 67).references[0]
    expected = [
        ("H", 1, 0.5, 2.7928473446, 5.5856946893, 0.0),
        ("H", 2, 1.0, 0.8574382338, 0.8574382338, 2.860),
        ("B", 10, 3.0, 1.80064478, 0.60021493, 84.59),
        ("B", 11, 1.5, 2.6886489, 1.7924326, 40.59),
        ("C", 13, 0.5, 0.7024118, 1.4048236, 0.0),
        ("N", 14, 1.0, 0.40376100, 0.40376100, 20.44),
        ("N", 15, 0.5, -0.28318884, -0.56637768, 0.0),
        ("O", 17, 2.5, -1.89379, -0.757516, -25.58),
        ("F", 19, 0.5, 2.628868, 5.257736, 0.0),
        ("Mg", 25, 2.5, -0.85545, -0.34218, 199.4),
        ("Al", 27, 2.5, 3.6415069, 1.4566028, 146.6),
        ("Si", 29, 0.5, -0.55529, -1.11058, 0.0),
        ("P", 31, 0.5, 1.13160, 2.26320, 0.0),
        ("Zn", 67, 2.5, 0.8752049, 0.3500820, 122.0),
        ("Ge", 73, 4.5, -0.8794677, -0.1954373, -196.0),
        ("Sn", 117, 0.5, -1.00104, -2.00208, 0.0),
        ("Sn", 119, 0.5, -1.04728, -2.09456, 0.0),
        ("Pb", 207, 0.5, 0.592583, 1.185166, 0.0),
    ]
    for symbol, mass, spin, mu_n, g_n, q_mb in expected:
        isotope = lookup_isotope(isotopes, symbol, mass)
        assert isotope.nuclear_spin == spin
        assert isotope.magnetic_moment_mu_n == pytest.approx(mu_n)
        assert isotope.nuclear_g_factor == pytest.approx(g_n)
        assert isotope.quadrupole_moment_mb == pytest.approx(q_mb)


@pytest.mark.unit
def test_large_rotated_efg_accepts_roundoff_in_trace() -> None:
    tensor = np.diag([1.0e21, 2.0e21, -3.0e21])
    rotation, _ = np.linalg.qr(
        np.array(
            [
                [1.0, 2.0, -1.0],
                [-3.0, 1.0, 2.0],
                [2.0, -1.0, 1.0],
            ]
        )
    )
    rotated = rotation @ tensor @ rotation.T

    result = efg_to_scalars(rotated, 20.44)
    converted = efg_to_molspin_tensor(rotated, 20.44, 1.0)

    assert result.vzz == pytest.approx(-3.0e21)
    np.testing.assert_allclose(converted, converted.T)


@pytest.mark.unit
def test_molspin_zfs_and_hyperfine_tensors_use_rad_per_ns() -> None:
    zfs = np.diag([1.0, -2.0, 1.0])
    hyperfine = np.array([[1.0, 2.0, 0.0], [2.0, 3.0, 0.0], [0.0, 0.0, 4.0]])

    assert mhz_to_rad_per_ns(1.0) == pytest.approx(2.0 * np.pi * 1e-3)
    np.testing.assert_allclose(zfs_to_molspin_tensor(zfs), MHZ_TO_RAD_PER_NS * zfs)
    np.testing.assert_allclose(
        hyperfine_to_molspin_tensor(hyperfine),
        MHZ_TO_RAD_PER_NS * hyperfine,
    )


def _spin_operators(spin: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    dimension = int(2.0 * spin + 1.0)
    iz = np.diag(np.arange(spin, -spin - 1.0, -1.0))
    raising = np.zeros((dimension, dimension), dtype=complex)
    for row in range(dimension - 1):
        m = spin - row - 1.0
        raising[row, row + 1] = np.sqrt(spin * (spin + 1.0) - m * (m + 1.0))
    ix = 0.5 * (raising + raising.T.conj())
    iy = (raising - raising.T.conj()) / (2.0j)
    return ix, iy, iz


@pytest.mark.unit
@pytest.mark.parametrize(("spin", "q_mb"), [(1.0, 20.44), (1.5, 40.59)])
def test_molspin_quadrupole_tensor_matches_scalar_hamiltonian(
    spin: float, q_mb: float
) -> None:
    vzz = 3.0e22
    eta = 0.25
    efg = np.diag([-vzz * (1.0 - eta) / 2.0, -vzz * (1.0 + eta) / 2.0, vzz])
    tensor = efg_to_molspin_tensor(efg, q_mb, spin)
    ix, iy, iz = _spin_operators(spin)
    operators = (ix, iy, iz)
    h_tensor = sum(
        operators[row] @ (tensor[row, column] * operators[column])
        for row in range(3)
        for column in range(3)
    )
    identity = ix * 0.0 + np.eye(ix.shape[0])
    scalar = (
        MHZ_TO_RAD_PER_NS
        * quadrupole_scalar_mhz(vzz, q_mb)
        / (4.0 * spin * (2.0 * spin - 1.0))
    )
    h_scalar = scalar * (
        3.0 * iz @ iz - spin * (spin + 1.0) * identity + eta * (ix @ ix - iy @ iy)
    )

    np.testing.assert_allclose(h_tensor, h_scalar, rtol=1e-13, atol=1e-13)
    with pytest.raises(PhysicsValidationError, match="requires nuclear_spin"):
        efg_to_molspin_tensor(efg, q_mb, 0.5)


@pytest.mark.unit
def test_isotope_yaml_lookup_and_isotope_specific_conversions(
    tmp_path: Path,
) -> None:
    config = tmp_path / "isotopes.yaml"
    config.write_text(
        """\
schema_version: 1
status: partial
sources: {quadrupole: fixture-q, magnetic_dipole: fixture-mu}
isotopes:
  - Z: 6
    symbol: C
    mass_number: 13
    spin: 0.5
    mu_N: 0.7
    g_n: 1.4
    Q_mb: 0.0
    reference: fixture
  - Z: 7
    symbol: N
    mass_number: 14
    spin: 1
    mu_N: 0.4
    g_n: 0.4
    Q_mb: 20.0
    reference: fixture
""",
        encoding="utf-8",
    )

    isotopes = load_isotopes(config)
    carbon = lookup_isotope(isotopes, "C", 13)
    nitrogen = lookup_isotope(isotopes, "N", 14)

    np.testing.assert_allclose(
        scale_hyperfine_for_isotope(np.ones((3, 3)), carbon), 1.4
    )
    nitrogen_result = efg_to_isotope_scalars(np.diag([1.0, 2.0, -3.0]), nitrogen)
    assert nitrogen_result.eta == pytest.approx(1 / 3)
    with pytest.raises(PhysicsValidationError, match="unknown"):
        lookup_isotope(isotopes, "C", 12)
    assert efg_to_isotope_scalars(np.zeros((3, 3)), carbon).quadrupole_scalar_mhz == 0


@pytest.mark.unit
def test_isotope_loader_rejects_pending_or_invalid_data(tmp_path: Path) -> None:
    path = tmp_path / "isotopes.yaml"
    path.write_text(
        "schema_version: 1\nstatus: pending_tier_h_validation\nisotopes: []\n",
        encoding="utf-8",
    )
    with pytest.raises(PhysicsValidationError, match="pending Tier H"):
        load_isotopes(path)

    with pytest.raises(PhysicsValidationError, match="half-integer"):
        IsotopeProperties(
            symbol="C",
            atomic_number=6,
            mass_number=13,
            nuclear_spin=0.3,
            magnetic_moment_mu_n=0.3,
            nuclear_g_factor=1.0,
            quadrupole_moment_mb=0.0,
            references=("fixture",),
        )
    with pytest.raises(PhysicsValidationError, match="positive integer"):
        IsotopeProperties(
            symbol="C",
            atomic_number=6,
            mass_number=12,
            nuclear_spin=0.0,
            magnetic_moment_mu_n=0.0,
            nuclear_g_factor=0.0,
            quadrupole_moment_mb=0.0,
            references=("fixture",),
        )
    with pytest.raises(PhysicsValidationError, match="does not match"):
        IsotopeProperties(
            symbol="C",
            atomic_number=7,
            mass_number=13,
            nuclear_spin=0.5,
            magnetic_moment_mu_n=0.5,
            nuclear_g_factor=1.0,
            quadrupole_moment_mb=0.0,
            references=("fixture",),
        )
    with pytest.raises(PhysicsValidationError, match="requires nuclear_spin"):
        IsotopeProperties(
            symbol="C",
            atomic_number=6,
            mass_number=13,
            nuclear_spin=0.5,
            magnetic_moment_mu_n=0.5,
            nuclear_g_factor=1.0,
            quadrupole_moment_mb=1.0,
            references=("fixture",),
        )

    path.write_text(
        """\
schema_version: 1
status: validated
sources: {quadrupole: fixture-q, magnetic_dipole: fixture-mu}
isotopes:
  - Z: 6
    symbol: C
    mass_number: 13
    spin: 0.5
    mu_N: 0.7
    g_n: 1.5
    Q_mb: 0.0
    reference: fixture
""",
        encoding="utf-8",
    )
    with pytest.raises(PhysicsValidationError, match="inconsistent"):
        load_isotopes(path)


@pytest.mark.unit
def test_vasp_golden_fixture_conversion() -> None:
    text = (Path(__file__).parent / "fixtures" / "vasp_OUTCAR.txt").read_text()
    lines = text.splitlines()
    ngyromag_line = next(line for line in lines if "NGYROMAG" in line)
    ngyromag = float(ngyromag_line.split("=")[1].split()[0])
    contact_start = lines.index("Fermi contact table") + 2
    contact = np.asarray(lines[contact_start].split()[1:], dtype=float)
    a_1c, a_tot = contact[-2:]
    dip_start = lines.index("Hyperfine dipolar table") + 2
    xx, yy, zz, xy, xz, yz = np.asarray(lines[dip_start].split()[1:], dtype=float)
    dipolar = np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]])
    efg_start = (
        next(index for index, line in enumerate(lines) if line.startswith("EFG tensor"))
        + 2
    )
    xx, yy, zz, xy, xz, yz = np.asarray(lines[efg_start].split()[1:], dtype=float)
    efg = np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]])

    np.testing.assert_allclose(
        vasp_hyperfine_to_mhz(a_tot, a_1c, dipolar),
        np.diag([3.5, 2.25, 1.75]),
    )
    assert vasp_ngyromag_to_g_n(ngyromag) == pytest.approx(10.705 / 7.622593285)
    np.testing.assert_allclose(vasp_efg_to_v_m2(efg), efg * 1e20)


@pytest.mark.unit
def test_orca_golden_fixture_conversion() -> None:
    text = (Path(__file__).parent / "fixtures" / "orca.out").read_text()
    d_cm1 = float(
        next(line for line in text.splitlines() if "D =" in line)
        .split("=")[1]
        .split()[0]
    )
    efg_start = text.splitlines().index("  EFG") + 1
    efg = np.asarray(
        [line.split() for line in text.splitlines()[efg_start : efg_start + 3]],
        float,
    )

    assert orca_zfs_cm1_to_mhz(d_cm1) == pytest.approx(1.25e-3 * 29979.2458)
    np.testing.assert_allclose(orca_efg_au_to_v_m2(efg), efg * 9.7173624292e21)


@pytest.mark.unit
def test_tensorial_voigt_round_trip_uses_unscaled_shear_components() -> None:
    tensor = np.array([[1.0, 2.0, 3.0], [2.0, 4.0, 5.0], [3.0, 5.0, 6.0]])

    vector = tensor_to_voigt(tensor)

    np.testing.assert_array_equal(vector, [1.0, 4.0, 6.0, 5.0, 3.0, 2.0])
    np.testing.assert_array_equal(voigt_to_tensor(vector), tensor)


@pytest.mark.unit
def test_engineering_strain_voigt_round_trip_scales_shear_only() -> None:
    strain = np.array([[0.01, 0.02, 0.03], [0.02, 0.04, 0.05], [0.03, 0.05, 0.06]])

    vector = strain_to_engineering_voigt(strain)

    np.testing.assert_array_equal(vector, [0.01, 0.04, 0.06, 0.1, 0.06, 0.04])
    np.testing.assert_allclose(engineering_voigt_to_strain(vector), strain)


@pytest.mark.unit
def test_rank4_voigt_round_trip_preserves_pair_symmetry_and_trace() -> None:
    matrix = np.arange(36, dtype=np.float64).reshape(6, 6)
    matrix[2] = -matrix[0] - matrix[1]

    tensor = voigt_to_rank4(matrix)

    np.testing.assert_array_equal(rank4_to_voigt(tensor), matrix)
    np.testing.assert_allclose(tensor, tensor.swapaxes(0, 1))
    np.testing.assert_allclose(tensor, tensor.swapaxes(2, 3))
    np.testing.assert_allclose(np.einsum("iikl->kl", tensor), 0.0)


@pytest.mark.unit
def test_rank4_voigt_map_matches_full_engineering_strain_contraction() -> None:
    matrix = np.arange(36, dtype=np.float64).reshape(6, 6)
    matrix[2] = -matrix[0] - matrix[1]
    tensor = voigt_to_rank4(matrix)
    strain = np.array([[0.01, 0.02, 0.03], [0.02, 0.04, 0.05], [0.03, 0.05, 0.06]])

    from_voigt = rank4_to_voigt(tensor) @ strain_to_engineering_voigt(strain)
    from_tensor = tensor_to_voigt(contract_spin_strain(tensor, strain))

    np.testing.assert_allclose(from_voigt, from_tensor)


@pytest.mark.unit
def test_spin_strain_contraction_uses_both_shear_entries() -> None:
    tensor = np.zeros((3, 3, 3, 3))
    tensor[0, 0, 0, 0] = 1.0
    tensor[1, 1, 0, 0] = -1.0
    tensor[0, 0, 1, 2] = tensor[0, 0, 2, 1] = 2.0
    tensor[1, 1, 1, 2] = tensor[1, 1, 2, 1] = -2.0
    strain = np.zeros((3, 3))
    strain[0, 0] = 0.1
    strain[1, 2] = strain[2, 1] = 0.3

    delta_d = contract_spin_strain(tensor, strain)

    np.testing.assert_allclose(delta_d, np.diag([1.3, -1.3, 0.0]))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("function", "args", "message"),
    [
        (zfs_to_scalars, (np.eye(3),), "traceless"),
        (efg_to_scalars, (np.ones((2, 2)), 1.0), "shape"),
        (tensor_to_voigt, (np.triu(np.ones((3, 3))),), "symmetric"),
        (voigt_to_tensor, (np.ones(5),), "shape"),
        (
            rank4_to_voigt,
            (np.pad(np.ones((1, 1, 1, 1)), ((0, 2),) * 4),),
            "traceless",
        ),
    ],
)
def test_physics_functions_reject_invalid_tensor_contracts(
    function: Callable[..., object], args: tuple[object, ...], message: str
) -> None:
    with pytest.raises(PhysicsValidationError, match=message):
        function(*args)


# -- NV spin-strain bridge (decision D2) and EFG alias (D5) ------------------


def _nv_h_values() -> dict[str, float]:
    from spinham_ml.dft_backends.nv_spin_strain import PAPER_H

    return {name: value[0] for name, value in PAPER_H.items()}


def test_efg_au_alias_equals_orca_constant() -> None:
    from spinham_ml import physics

    assert physics.EFG_AU_TO_V_PER_M2 == physics.ORCA_EFG_AU_TO_V_PER_M2


def test_nv_frame_matrix_is_proper_orthonormal() -> None:
    from spinham_ml.physics import nv_frame_matrix

    rotation = nv_frame_matrix()
    assert np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-14)
    assert np.linalg.det(rotation) == pytest.approx(1.0, abs=1e-14)
    assert np.allclose(rotation[:, 2], np.ones(3) / np.sqrt(3))


def test_spin_strain_bridge_reproduces_nv_forward_model() -> None:
    from spinham_ml.dft_backends.nv_spin_strain import d_elements_from_h
    from spinham_ml.physics import nv_frame_matrix, spin_strain_from_nv_couplings

    h = _nv_h_values()
    rotation = nv_frame_matrix()
    tensor = spin_strain_from_nv_couplings(h)
    rng = np.random.default_rng(20261217)
    strains = [rng.normal(size=(3, 3)) * 1e-2 for _ in range(20)]
    for eps_nv in (0.5 * (a + a.T) for a in strains):
        elements = d_elements_from_h(h, eps_nv)
        q, delta = elements["Q"], elements["DyyMinusDxx"]
        d_nv = np.array(
            [
                [-q / 3 - delta / 2, elements["Dxy"], elements["Dxz"]],
                [elements["Dxy"], -q / 3 + delta / 2, elements["Dyz"]],
                [elements["Dxz"], elements["Dyz"], 2 * q / 3],
            ]
        )
        expected = rotation @ d_nv @ rotation.T
        actual = contract_spin_strain(tensor, rotation @ eps_nv @ rotation.T)
        assert np.linalg.norm(actual - expected) <= 1e-10 * np.linalg.norm(expected)


def test_spin_strain_bridge_c3v_invariance_rank_and_recovery() -> None:
    from spinham_ml.physics import (
        nv_couplings_from_spin_strain,
        nv_frame_matrix,
        spin_strain_from_nv_couplings,
    )

    h = _nv_h_values()
    rotation = nv_frame_matrix()
    tensor = spin_strain_from_nv_couplings(h)
    m_nv = np.einsum("ia,jb,kc,ld,ijkl->abcd", rotation, rotation, rotation,
                     rotation, tensor)
    c, s = np.cos(2 * np.pi / 3), np.sin(2 * np.pi / 3)
    c3 = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
    mirror = np.diag([1.0, -1.0, 1.0])
    for op in (c3, mirror):
        rotated = np.einsum("ai,bj,ck,dl,ijkl->abcd", op, op, op, op, m_nv)
        assert np.allclose(rotated, m_nv, atol=1e-8 * np.abs(m_nv).max())

    names = ("h41", "h43", "h25", "h26", "h15", "h16")
    basis = np.stack(
        [
            spin_strain_from_nv_couplings(
                {other: float(other == name) for other in names}
            ).reshape(-1)
            for name in names
        ],
        axis=1,
    )
    assert np.linalg.matrix_rank(basis) == 6  # general space is 30-dimensional

    recovered = nv_couplings_from_spin_strain(tensor)
    for name in names:
        assert recovered[name] == pytest.approx(h[name], rel=1e-9)
    voigt = rank4_to_voigt(tensor)
    assert np.allclose(voigt_to_rank4(voigt), tensor, atol=1e-8)


def _spin1_operators() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r = 1 / np.sqrt(2)
    sx = r * np.array([[0, 1, 0], [1, 0, 1], [0, 1, 0]], dtype=complex)
    sy = r * np.array([[0, -1j, 0], [1j, 0, -1j], [0, 1j, 0]])
    sz = np.diag([1.0, 0.0, -1.0]).astype(complex)
    return sx, sy, sz


def _paper_h_eps(h: dict[str, float], eps: np.ndarray) -> np.ndarray:
    """Paper H_eps in the NV frame from spin-1 matrices (no Q/Delta rebuild)."""
    sx, sy, sz = _spin1_operators()

    def anti(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return a @ b + b @ a

    exx, eyy, ezz = eps[0, 0], eps[1, 1], eps[2, 2]
    exy, eyz, ezx = eps[0, 1], eps[1, 2], eps[2, 0]
    half = (exx - eyy) / 2
    return (
        (h["h43"] * ezz + h["h41"] * (exx + eyy)) * (sz @ sz - 2 / 3 * np.eye(3))
        + 0.5 * (h["h26"] * ezx - h["h25"] * half) * anti(sx, sz)
        + 0.5 * (h["h26"] * eyz + h["h25"] * exy) * anti(sy, sz)
        + 0.5 * (h["h16"] * eyz + h["h15"] * exy) * anti(sx, sy)
        + 0.5 * (h["h16"] * ezx - h["h15"] * half) * (sy @ sy - sx @ sx)
    )


def test_spin_strain_bridge_matches_paper_hamiltonian_with_spin1_matrices() -> None:
    from spinham_ml.physics import nv_frame_matrix, spin_strain_from_nv_couplings

    h = _nv_h_values()
    rotation = nv_frame_matrix()
    tensor = spin_strain_from_nv_couplings(h)
    sx, sy, sz = _spin1_operators()
    spin = (sx, sy, sz)
    rng = np.random.default_rng(1217)
    for _ in range(20):
        raw = rng.normal(size=(3, 3)) * 1e-2
        eps_cubic = 0.5 * (raw + raw.T)
        eps_nv = rotation.T @ eps_cubic @ rotation
        d_nv = rotation.T @ contract_spin_strain(tensor, eps_cubic) @ rotation
        h_bridge = sum(
            d_nv[i, j] * spin[i] @ spin[j] for i in range(3) for j in range(3)
        )
        h_paper = _paper_h_eps(h, eps_nv)
        assert np.linalg.norm(h_bridge - h_paper) <= 1e-10 * np.linalg.norm(h_paper)


def test_nv_frame_ex_is_bit_identical_to_original_constants() -> None:
    from math import sqrt

    from spinham_ml.dft_backends import nv_spin_strain as nss

    assert nss.E_X == (-1 / sqrt(6), -1 / sqrt(6), 2 / sqrt(6))
    assert nss.E_Y == (1 / sqrt(2), -1 / sqrt(2), 0.0)
    assert nss.E_Z == (1 / sqrt(3), 1 / sqrt(3), 1 / sqrt(3))
