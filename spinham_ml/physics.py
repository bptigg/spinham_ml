"""Physics conversions for canonical spin-Hamiltonian tensors."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
import yaml

# Exact SI constants from NIST CODATA 2022; 1 mb is exactly 1e-31 m^2.
ELEMENTARY_CHARGE_C = 1.602176634e-19
PLANCK_CONSTANT_J_S = 6.62607015e-34
MILLIBARN_M2 = 1e-31
MHZ_TO_RAD_PER_NS = 2.0 * np.pi * 1e-3
NUCLEAR_MAGNETON_OVER_H_MHZ_PER_T = 7.622593285
V_PER_ANGSTROM2_TO_V_PER_M2 = 1e20
# CODATA 2018 Bohr radius in angstrom, the value Quantum ESPRESSO 7.x uses.
BOHR_TO_ANGSTROM = 0.529177210903
WAVENUMBER_CM1_TO_MHZ = 29979.2458
ORCA_EFG_AU_TO_V_PER_M2 = 9.7173624292e21
# Atomic-unit EFG to V/m^2 (alias of the ORCA constant, not a new literal).
EFG_AU_TO_V_PER_M2 = ORCA_EFG_AU_TO_V_PER_M2
VOIGT_PAIRS = ((0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1))
_ELEMENT_SYMBOLS = (
    "",
    "H",
    "He",
    "Li",
    "Be",
    "B",
    "C",
    "N",
    "O",
    "F",
    "Ne",
    "Na",
    "Mg",
    "Al",
    "Si",
    "P",
    "S",
    "Cl",
    "Ar",
    "K",
    "Ca",
    "Sc",
    "Ti",
    "V",
    "Cr",
    "Mn",
    "Fe",
    "Co",
    "Ni",
    "Cu",
    "Zn",
    "Ga",
    "Ge",
    "As",
    "Se",
    "Br",
    "Kr",
    "Rb",
    "Sr",
    "Y",
    "Zr",
    "Nb",
    "Mo",
    "Tc",
    "Ru",
    "Rh",
    "Pd",
    "Ag",
    "Cd",
    "In",
    "Sn",
    "Sb",
    "Te",
    "I",
    "Xe",
    "Cs",
    "Ba",
    "La",
    "Ce",
    "Pr",
    "Nd",
    "Pm",
    "Sm",
    "Eu",
    "Gd",
    "Tb",
    "Dy",
    "Ho",
    "Er",
    "Tm",
    "Yb",
    "Lu",
    "Hf",
    "Ta",
    "W",
    "Re",
    "Os",
    "Ir",
    "Pt",
    "Au",
    "Hg",
    "Tl",
    "Pb",
    "Bi",
    "Po",
    "At",
    "Rn",
    "Fr",
    "Ra",
    "Ac",
    "Th",
    "Pa",
    "U",
    "Np",
    "Pu",
    "Am",
    "Cm",
    "Bk",
    "Cf",
    "Es",
    "Fm",
    "Md",
    "No",
    "Lr",
    "Rf",
    "Db",
    "Sg",
    "Bh",
    "Hs",
    "Mt",
    "Ds",
    "Rg",
    "Cn",
    "Nh",
    "Fl",
    "Mc",
    "Lv",
    "Ts",
    "Og",
)

_RTOL = 1e-7
_ATOL = 1e-8


class PhysicsValidationError(ValueError):
    """Raised when a tensor or physical quantity violates its contract."""


@dataclass(frozen=True)
class IsotopeProperties:
    """Nuclear properties with explicit source references."""

    symbol: str
    atomic_number: int
    mass_number: int
    nuclear_spin: float
    magnetic_moment_mu_n: float
    nuclear_g_factor: float
    quadrupole_moment_mb: float
    references: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise PhysicsValidationError("isotope symbol must be non-empty")
        for name, value, minimum in (
            ("atomic_number", self.atomic_number, 1),
            ("mass_number", self.mass_number, 1),
        ):
            if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
                raise PhysicsValidationError(f"{name} must be an integer >= {minimum}")
        if self.atomic_number >= len(_ELEMENT_SYMBOLS):
            raise PhysicsValidationError("atomic_number must be in the range 1..118")
        if _ELEMENT_SYMBOLS[self.atomic_number] != self.symbol:
            raise PhysicsValidationError(
                f"symbol {self.symbol!r} does not match atomic_number "
                f"{self.atomic_number}"
            )
        if self.mass_number < self.atomic_number:
            raise PhysicsValidationError(
                "mass_number cannot be less than atomic_number"
            )
        spin = _real_scalar("nuclear_spin", self.nuclear_spin)
        if spin <= 0 or not np.isclose(2.0 * spin, round(2.0 * spin)):
            raise PhysicsValidationError(
                "nuclear_spin must be a positive integer or half-integer"
            )
        object.__setattr__(self, "nuclear_spin", spin)
        for name in (
            "magnetic_moment_mu_n",
            "nuclear_g_factor",
            "quadrupole_moment_mb",
        ):
            value = getattr(self, name)
            object.__setattr__(self, name, _real_scalar(name, value))
        expected_g = self.magnetic_moment_mu_n / spin
        if not np.isclose(self.nuclear_g_factor, expected_g, rtol=3e-7, atol=1e-12):
            raise PhysicsValidationError(
                "nuclear_g_factor is inconsistent with mu_N / nuclear_spin"
            )
        if spin < 1.0 and self.quadrupole_moment_mb != 0.0:
            raise PhysicsValidationError(
                "nonzero quadrupole moment requires nuclear_spin >= 1"
            )
        if not isinstance(self.references, (list, tuple)):
            raise PhysicsValidationError(
                "isotope references must be a sequence of source strings"
            )
        references = tuple(self.references)
        if not references or any(
            not isinstance(reference, str) or not reference.strip()
            for reference in references
        ):
            raise PhysicsValidationError(
                "isotope references must contain non-empty source strings"
            )
        object.__setattr__(self, "references", references)


@dataclass(frozen=True)
class EFGScalars:
    """Principal EFG components and scalar quadrupole quantities."""

    vxx: float
    vyy: float
    vzz: float
    eta: float | None
    quadrupole_scalar_mhz: float


def load_isotopes(path: str | Path) -> dict[tuple[str, int], IsotopeProperties]:
    """Load a cited isotope table from YAML, rejecting pending/empty tables."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise PhysicsValidationError("isotope config must contain a mapping")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise PhysicsValidationError("unsupported isotope config schema_version")
    status = data.get("status")
    if status == "pending_tier_h_validation":
        raise PhysicsValidationError("isotope config is pending Tier H validation")
    if not isinstance(status, str) or status not in {"partial", "validated"}:
        raise PhysicsValidationError(
            "isotope config status must be partial or validated"
        )
    references = data.get("sources")
    if not isinstance(references, Mapping) or not all(
        isinstance(value, str) and value.strip() for value in references.values()
    ):
        raise PhysicsValidationError("isotope config must define string sources")
    rows = data.get("isotopes")
    if not isinstance(rows, list) or not rows:
        raise PhysicsValidationError("isotope config must contain at least one entry")

    isotopes: dict[tuple[str, int], IsotopeProperties] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise PhysicsValidationError(f"isotope entry {index} must be a mapping")
        reference = row.get("reference")
        if not isinstance(reference, str) or not reference.strip():
            raise PhysicsValidationError(
                f"isotope entry {index} reference must be a non-empty string"
            )
        try:
            isotope = IsotopeProperties(
                symbol=row["symbol"],
                atomic_number=row["Z"],
                mass_number=row["mass_number"],
                nuclear_spin=row["spin"],
                magnetic_moment_mu_n=row["mu_N"],
                nuclear_g_factor=row["g_n"],
                quadrupole_moment_mb=row["Q_mb"],
                references=(
                    reference,
                    str(references.get("quadrupole", "")),
                    str(references.get("magnetic_dipole", "")),
                ),
            )
        except KeyError as exc:
            raise PhysicsValidationError(
                f"isotope entry {index} is missing {exc.args[0]}"
            ) from exc
        key = (isotope.symbol, isotope.mass_number)
        if key in isotopes:
            raise PhysicsValidationError(f"duplicate isotope entry {key}")
        isotopes[key] = isotope
    return isotopes


def lookup_isotope(
    isotopes: Mapping[tuple[str, int], IsotopeProperties],
    symbol: str,
    mass_number: int,
) -> IsotopeProperties:
    """Return one isotope by element symbol and mass number."""
    key = (symbol, mass_number)
    try:
        return isotopes[key]
    except KeyError as exc:
        raise PhysicsValidationError(
            f"isotope {symbol}-{mass_number} is unknown"
        ) from exc


def element_symbol(atomic_number: int) -> str:
    """Return the element symbol for an exact atomic-number value."""
    if (
        isinstance(atomic_number, (bool, np.bool_))
        or not isinstance(atomic_number, int)
        or not 1 <= atomic_number < len(_ELEMENT_SYMBOLS)
    ):
        raise PhysicsValidationError("atomic_number must be an integer in 1..118")
    return _ELEMENT_SYMBOLS[atomic_number]


def scale_hyperfine_for_isotope(
    electronic_hyperfine: npt.ArrayLike, isotope: IsotopeProperties
) -> npt.NDArray[np.float64]:
    """Recover a physical hyperfine tensor from an isotope's nuclear g factor."""
    return scale_hyperfine_by_g(electronic_hyperfine, isotope.nuclear_g_factor)


def efg_to_isotope_scalars(
    tensor: npt.ArrayLike, isotope: IsotopeProperties
) -> EFGScalars:
    """Return EFG scalars for an isotope with a known quadrupole moment."""
    return efg_to_scalars(tensor, isotope.quadrupole_moment_mb)


def symmetrize_traceless(
    tensor: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Project one or more 3x3 tensors onto the symmetric-traceless subspace."""
    array = _real_array("tensor", tensor)
    if array.ndim < 2 or array.shape[-2:] != (3, 3):
        raise PhysicsValidationError("tensor must have trailing shape (3, 3)")
    symmetric = 0.5 * (array + np.swapaxes(array, -1, -2))
    trace = np.trace(symmetric, axis1=-2, axis2=-1) / 3.0
    return symmetric - trace[..., np.newaxis, np.newaxis] * np.eye(3)


@dataclass(frozen=True)
class ZFSContributions:
    """In-memory ZFS contributions; intentionally not a schema field."""

    d_ss: npt.NDArray[np.float64]
    frame: str
    provenance: str
    d_so: npt.NDArray[np.float64] | None = None
    total: npt.NDArray[np.float64] | None = None

    def __post_init__(self) -> None:
        d_ss = np.array(
            _validated_symmetric_traceless("D_SS", self.d_ss, _RTOL, _ATOL),
            copy=True,
        )
        d_so = None
        if self.d_so is not None:
            d_so = np.array(
                _validated_symmetric_traceless("D_SO", self.d_so, _RTOL, _ATOL),
                copy=True,
            )
        total = None
        if self.total is not None:
            total = np.array(
                _validated_symmetric_traceless(
                    "total ZFS", self.total, _RTOL, _ATOL
                ),
                copy=True,
            )
        if not isinstance(self.frame, str) or not self.frame.strip():
            raise PhysicsValidationError("ZFS contribution frame must be non-empty")
        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise PhysicsValidationError(
                "ZFS contribution provenance must be non-empty"
            )
        d_ss.setflags(write=False)
        if d_so is not None:
            d_so.setflags(write=False)
        if total is not None:
            total.setflags(write=False)
        object.__setattr__(self, "d_ss", d_ss)
        object.__setattr__(self, "d_so", d_so)
        object.__setattr__(self, "total", total)

    def require_total(self) -> npt.NDArray[np.float64]:
        """Return an explicitly supplied total and reject DSS-only shorthand."""
        if self.total is None:
            raise PhysicsValidationError(
                "D_SS-only contribution set must not be presented as total ZFS"
            )
        return self.total.copy()


def transform_cartesian_zfs(
    tensor: npt.ArrayLike,
    rotation: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Apply a proper frame rotation and project the result to symmetric traceless."""
    matrix = _real_array("ZFS tensor", tensor)
    if matrix.shape != (3, 3):
        raise PhysicsValidationError("ZFS tensor must have shape (3, 3)")
    frame = _real_array("rotation", rotation)
    if frame.shape != (3, 3):
        raise PhysicsValidationError("rotation must have shape (3, 3)")
    if not np.allclose(frame.T @ frame, np.eye(3), rtol=_RTOL, atol=_ATOL):
        raise PhysicsValidationError("rotation must be orthogonal")
    determinant = float(np.linalg.det(frame))
    if not np.isclose(determinant, 1.0, rtol=_RTOL, atol=_ATOL):
        raise PhysicsValidationError("rotation must be proper with determinant +1")
    transformed = frame @ matrix @ frame.T
    return symmetrize_traceless(transformed)


def combine_zfs_tensors(
    d_ss: npt.ArrayLike,
    d_so: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Add Cartesian ZFS contributions; scalar D/E inputs are rejected."""
    ss = _real_array("D_SS", d_ss)
    so = _real_array("D_SO", d_so)
    if ss.shape != (3, 3) or so.shape != (3, 3):
        raise PhysicsValidationError(
            "ZFS combination accepts only Cartesian tensors with shape (3, 3)"
        )
    return symmetrize_traceless(ss + so)


def zfs_to_scalars(
    tensor: npt.ArrayLike,
    *,
    rtol: float = _RTOL,
    atol: float = _ATOL,
) -> tuple[float, float]:
    """Return project-convention ``(D, E)`` scalars in MHz.

    The z axis uses the eigenvalue with largest absolute magnitude. Near ties
    select the largest eigenvalue, then x/y are ordered so that E is
    non-negative. This removes otherwise arbitrary axis swaps.
    """
    matrix = _validated_symmetric_traceless("ZFS tensor", tensor, rtol, atol)
    eigenvalues = np.linalg.eigvalsh(matrix)
    maximum = float(np.max(np.abs(eigenvalues)))
    candidates = np.flatnonzero(
        np.isclose(np.abs(eigenvalues), maximum, rtol=rtol, atol=atol)
    )
    z_index = max(candidates, key=lambda index: (eigenvalues[index], -index))
    remaining = [eigenvalues[index] for index in range(3) if index != z_index]
    lambda_x, lambda_y = sorted((float(value) for value in remaining), reverse=True)
    lambda_z = float(eigenvalues[z_index])
    d_scalar = lambda_z - 0.5 * (lambda_x + lambda_y)
    e_scalar = 0.5 * (lambda_x - lambda_y)
    return d_scalar, e_scalar


def efg_to_scalars(
    tensor: npt.ArrayLike,
    quadrupole_moment_mb: float,
    *,
    rtol: float = _RTOL,
    atol: float = _ATOL,
) -> EFGScalars:
    """Convert a symmetric-traceless EFG tensor to principal and Q scalars.

    Principal values follow ``|Vzz| >= |Vyy| >= |Vxx|``. x/y are ordered so
    ``eta = (Vxx - Vyy) / Vzz`` is non-negative. For a zero tensor eta is
    undefined and represented by ``None``.
    """
    matrix = _validated_symmetric_traceless("EFG tensor", tensor, rtol, atol)
    eigenvalues = np.linalg.eigvalsh(matrix)
    order = np.argsort(np.abs(eigenvalues), kind="stable")
    vxx, vyy, vzz = (float(eigenvalues[index]) for index in order)

    if vzz > 0 and vxx < vyy or vzz < 0 and vxx > vyy:
        vxx, vyy = vyy, vxx

    eta = None if vzz == 0.0 else (vxx - vyy) / vzz
    q_scalar = quadrupole_scalar_mhz(vzz, quadrupole_moment_mb)
    return EFGScalars(vxx, vyy, vzz, eta, q_scalar)


def quadrupole_scalar_mhz(vzz_v_m2: float, quadrupole_moment_mb: float) -> float:
    """Return project-defined ``e Q Vzz / h`` in MHz, with Q in millibarns."""
    vzz = _real_scalar("Vzz", vzz_v_m2)
    quadrupole_moment = _real_scalar("quadrupole_moment_mb", quadrupole_moment_mb)
    frequency_hz = (
        ELEMENTARY_CHARGE_C
        * quadrupole_moment
        * MILLIBARN_M2
        * vzz
        / PLANCK_CONSTANT_J_S
    )
    return float(frequency_hz / 1e6)


def scale_hyperfine_by_g(
    electronic_hyperfine: npt.ArrayLike, nuclear_g_factor: float
) -> npt.NDArray[np.float64]:
    """Recover physical hyperfine tensors using ``A = g_n * A_tilde``."""
    tensor = _real_array("electronic_hyperfine", electronic_hyperfine)
    if tensor.ndim < 2 or tensor.shape[-2:] != (3, 3):
        raise PhysicsValidationError(
            "electronic_hyperfine must have trailing shape (3, 3)"
        )
    g_factor = _real_scalar("nuclear_g_factor", nuclear_g_factor)
    return tensor * g_factor


def mhz_to_rad_per_ns(frequency_mhz: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Convert ordinary frequency in MHz to angular frequency in rad/ns."""
    return _real_array("frequency_mhz", frequency_mhz) * MHZ_TO_RAD_PER_NS


def zfs_to_molspin_tensor(
    zfs_mhz: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Convert a ZFS matrix in MHz to a MolSpin quadraticspin tensor."""
    tensor = _symmetric_matrix("ZFS tensor", zfs_mhz)
    return mhz_to_rad_per_ns(tensor)


def hyperfine_to_molspin_tensor(
    hyperfine_mhz: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Convert a physical hyperfine matrix in MHz to MolSpin angular units."""
    tensor = _real_array("hyperfine_mhz", hyperfine_mhz)
    if tensor.shape != (3, 3):
        raise PhysicsValidationError("hyperfine_mhz must have shape (3, 3)")
    return mhz_to_rad_per_ns(tensor)


def efg_to_molspin_tensor(
    efg_v_m2: npt.ArrayLike,
    quadrupole_moment_mb: float,
    nuclear_spin: float,
) -> npt.NDArray[np.float64]:
    """Convert EFG to a MolSpin nuclear quadraticspin tensor in rad/ns."""
    tensor = _validated_symmetric_traceless("EFG tensor", efg_v_m2, _RTOL, _ATOL)
    q_mb = _real_scalar("quadrupole_moment_mb", quadrupole_moment_mb)
    spin = _real_scalar("nuclear_spin", nuclear_spin)
    if spin < 1.0 or not np.isclose(2.0 * spin, round(2.0 * spin)):
        raise PhysicsValidationError(
            "MolSpin quadrupole coupling requires nuclear_spin >= 1"
        )
    coupling_hz = (
        ELEMENTARY_CHARGE_C
        * q_mb
        * MILLIBARN_M2
        / (2.0 * spin * (2.0 * spin - 1.0) * PLANCK_CONSTANT_J_S)
    )
    coupling_mhz = coupling_hz / 1e6
    return mhz_to_rad_per_ns(tensor * coupling_mhz)


def vasp_hyperfine_to_mhz(
    a_tot_mhz: float,
    a_1c_mhz: float,
    a_dip_mhz: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Build VASP ``A = (A_tot + A_1c) I + A_dip`` in MHz."""
    a_iso = _real_scalar("a_tot_mhz", a_tot_mhz) + _real_scalar("a_1c_mhz", a_1c_mhz)
    dipolar = _symmetric_matrix("a_dip_mhz", a_dip_mhz)
    return a_iso * np.eye(3) + dipolar


def vasp_ngyromag_to_g_n(ngyromag_mhz_per_t: float) -> float:
    """Normalize VASP NGYROMAG to signed dimensionless nuclear g_n."""
    return (
        _real_scalar("ngyromag_mhz_per_t", ngyromag_mhz_per_t)
        / NUCLEAR_MAGNETON_OVER_H_MHZ_PER_T
    )


def vasp_efg_to_v_m2(efg_v_angstrom2: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Convert VASP EFG values from V/Angstrom^2 to V/m^2."""
    return _real_array("efg_v_angstrom2", efg_v_angstrom2) * (
        V_PER_ANGSTROM2_TO_V_PER_M2
    )


def orca_zfs_cm1_to_mhz(zfs_cm1: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Convert ORCA ZFS values in cm^-1 to MHz."""
    return _real_array("zfs_cm1", zfs_cm1) * WAVENUMBER_CM1_TO_MHZ


def orca_efg_au_to_v_m2(efg_au: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Convert ORCA EFG values from atomic units to V/m^2."""
    return _real_array("efg_au", efg_au) * ORCA_EFG_AU_TO_V_PER_M2


def tensor_to_voigt(tensor: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Map a symmetric tensor to tensorial Voigt order ``xx, yy, zz, yz, xz, xy``."""
    matrix = _symmetric_matrix("tensor", tensor)
    return np.asarray([matrix[i, j] for i, j in VOIGT_PAIRS], dtype=np.float64)


def strain_to_engineering_voigt(
    strain: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Map strain to ``xx, yy, zz, 2yz, 2xz, 2xy`` engineering components."""
    matrix = _symmetric_matrix("strain", strain)
    values = tensor_to_voigt(matrix)
    values[3:] *= 2.0
    return values


def voigt_to_tensor(vector: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Expand tensorial Voigt order ``xx, yy, zz, yz, xz, xy`` to a 3x3 tensor."""
    values = _real_array("vector", vector)
    if values.shape != (6,):
        raise PhysicsValidationError("Voigt vector must have shape (6,)")
    tensor = np.zeros((3, 3), dtype=np.float64)
    for value, (i, j) in zip(values, VOIGT_PAIRS, strict=True):
        tensor[i, j] = tensor[j, i] = value
    return tensor


def engineering_voigt_to_strain(
    vector: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Expand engineering strain order ``xx, yy, zz, 2yz, 2xz, 2xy``."""
    values = _real_array("engineering strain vector", vector)
    if values.shape != (6,):
        raise PhysicsValidationError("engineering strain vector must have shape (6,)")
    tensorial = values.copy()
    tensorial[3:] *= 0.5
    return voigt_to_tensor(tensorial)


def rank4_to_voigt(
    tensor: npt.ArrayLike,
    *,
    rtol: float = _RTOL,
    atol: float = _ATOL,
) -> npt.NDArray[np.float64]:
    """Map pair-symmetric, first-pair-traceless M to a 6x6 tensorial matrix.

    No factors are applied to the coefficients. The resulting 6x6 matrix
    contracts with engineering strain components from
    :func:`strain_to_engineering_voigt`. Full tensor contraction is also
    available through :func:`contract_spin_strain`.
    """
    array = _validated_spin_strain(tensor, rtol, atol)
    return np.asarray(
        [[array[i, j, k, ell] for k, ell in VOIGT_PAIRS] for i, j in VOIGT_PAIRS],
        dtype=np.float64,
    )


def voigt_to_rank4(
    matrix: npt.ArrayLike,
    *,
    rtol: float = _RTOL,
    atol: float = _ATOL,
) -> npt.NDArray[np.float64]:
    """Expand a 6x6 tensorial matrix to pair-symmetric rank-4 M.

    The first index pair must be traceless. No pair-exchange symmetry or
    engineering-shear factors are applied to the tensor coefficients.
    """
    values = _real_array("matrix", matrix)
    if values.shape != (6, 6):
        raise PhysicsValidationError("Voigt matrix must have shape (6, 6)")
    tensor = np.zeros((3, 3, 3, 3), dtype=np.float64)
    for row, (i, j) in enumerate(VOIGT_PAIRS):
        for column, (k, ell) in enumerate(VOIGT_PAIRS):
            value = values[row, column]
            tensor[i, j, k, ell] = value
            tensor[j, i, k, ell] = value
            tensor[i, j, ell, k] = value
            tensor[j, i, ell, k] = value
    return _validated_spin_strain(tensor, rtol, atol)


def contract_spin_strain(
    spin_strain: npt.ArrayLike,
    strain: npt.ArrayLike,
    *,
    rtol: float = _RTOL,
    atol: float = _ATOL,
) -> npt.NDArray[np.float64]:
    """Contract ``delta_D_ij = M_ijkl epsilon_kl`` using full tensor shear."""
    tensor = _validated_spin_strain(spin_strain, rtol, atol)
    strain_tensor = _symmetric_matrix("strain", strain, rtol, atol)
    return np.einsum("ijkl,kl->ij", tensor, strain_tensor)


_NV_COUPLING_NAMES = ("h41", "h43", "h25", "h26", "h15", "h16")


def nv_frame_matrix() -> npt.NDArray[np.float64]:
    """Return ``R`` with columns ``e_x, e_y, e_z`` of the NV-10 frame.

    ``e_z = (1,1,1)/sqrt3``, ``e_y = (1,-1,0)/sqrt2`` and ``e_x = e_y x e_z``;
    a cubic vector is ``v_cubic = R v_nv``.
    """
    e_z = np.array([1.0, 1.0, 1.0]) / np.sqrt(3.0)
    e_y = np.array([1.0, -1.0, 0.0]) / np.sqrt(2.0)
    # Literal form of e_y x e_z (bit-identical to the original constants);
    # the cross product is only asserted, never used, to avoid 1-ulp drift.
    e_x = np.array([-1.0, -1.0, 2.0]) / np.sqrt(6.0)
    if not np.allclose(np.cross(e_y, e_z), e_x, rtol=0.0, atol=1e-15):
        raise PhysicsValidationError("NV frame e_x is not e_y x e_z")
    return np.stack((e_x, e_y, e_z), axis=1)


def spin_strain_from_nv_couplings(
    h: Mapping[str, float],
) -> npt.NDArray[np.float64]:
    """Build the cubic-frame spin-strain tensor ``M`` from the six NV couplings.

    Construction (decision D2): evaluate the NV-15 forward model on unit
    tensor-shear strains in the NV frame, rebuild the traceless ``delta D``
    (``Dzz = 2Q/3``, ``Dxx = -Q/3 - (Dyy-Dxx)/2``, ``Dyy = -Q/3 + (Dyy-Dxx)/2``),
    split each shear coefficient equally over ``(k,l)`` and ``(l,k)``, rotate all
    four indices with :func:`nv_frame_matrix`, and validate. Units are those of
    ``h`` (MHz per unit strain).

    The forward model lives in ``dft_backends.nv_spin_strain``; it is imported
    inside the function because that module imports this one for the frame.
    The import is already as narrow as Python allows (one submodule function;
    the ``dft_backends`` package ``__init__`` runs regardless and does not
    import ``physics`` at load time, so no cycle forms).
    """
    from spinham_ml.dft_backends.nv_spin_strain import d_elements_from_h

    missing = [name for name in _NV_COUPLING_NAMES if name not in h]
    if missing:
        raise PhysicsValidationError(f"missing NV couplings {missing}")
    couplings = {
        name: _real_scalar(name, h[name]) for name in _NV_COUPLING_NAMES
    }
    m_nv = np.zeros((3, 3, 3, 3), dtype=np.float64)
    for k in range(3):
        for ell in range(3):
            eps = np.zeros((3, 3), dtype=np.float64)
            eps[k, ell] = 1.0
            eps[ell, k] = 1.0
            elements = d_elements_from_h(couplings, eps)
            q = elements["Q"]
            delta = elements["DyyMinusDxx"]
            d_nv = np.array(
                [
                    [-q / 3.0 - delta / 2.0, elements["Dxy"], elements["Dxz"]],
                    [elements["Dxy"], -q / 3.0 + delta / 2.0, elements["Dyz"]],
                    [elements["Dxz"], elements["Dyz"], 2.0 * q / 3.0],
                ]
            )
            m_nv[:, :, k, ell] = d_nv if k == ell else 0.5 * d_nv
    rotation = nv_frame_matrix()
    tensor = np.einsum("ai,bj,ck,dl,ijkl->abcd", rotation, rotation, rotation,
                       rotation, m_nv)
    return _validated_spin_strain(tensor, 1e-9, 1e-8)


def nv_couplings_from_spin_strain(
    spin_strain: npt.ArrayLike,
) -> dict[str, float]:
    """Recover ``h41..h16`` from a cubic-frame ``M`` by linear projection.

    For an ``M`` in the C3v subspace the recovery is exact; otherwise it is the
    least-squares projection onto that subspace.
    """
    tensor = _validated_spin_strain(spin_strain, _RTOL, _ATOL)
    basis = np.stack(
        [
            spin_strain_from_nv_couplings(
                {other: float(other == name) for other in _NV_COUPLING_NAMES}
            ).reshape(-1)
            for name in _NV_COUPLING_NAMES
        ],
        axis=1,
    )
    solution, *_ = np.linalg.lstsq(basis, tensor.reshape(-1), rcond=None)
    return {
        name: float(value)
        for name, value in zip(_NV_COUPLING_NAMES, solution, strict=True)
    }


def _real_array(name: str, value: npt.ArrayLike) -> npt.NDArray[np.float64]:
    array = np.asarray(value)
    if array.dtype.kind not in {"f", "i", "u"}:
        raise PhysicsValidationError(f"{name} must contain real numeric values")
    result = array.astype(np.float64, copy=False)
    if not np.all(np.isfinite(result)):
        raise PhysicsValidationError(f"{name} contains non-finite values")
    return result


def _real_scalar(name: str, value: float) -> float:
    array = np.asarray(value)
    if array.shape != () or array.dtype.kind not in {"f", "i", "u"}:
        raise PhysicsValidationError(f"{name} must be a real scalar")
    result = float(array)
    if not np.isfinite(result):
        raise PhysicsValidationError(f"{name} must be finite")
    return result


def _symmetric_matrix(
    name: str,
    value: npt.ArrayLike,
    rtol: float = _RTOL,
    atol: float = _ATOL,
) -> npt.NDArray[np.float64]:
    matrix = _real_array(name, value)
    if matrix.shape != (3, 3):
        raise PhysicsValidationError(f"{name} must have shape (3, 3)")
    if not np.allclose(matrix, matrix.T, rtol=rtol, atol=atol):
        raise PhysicsValidationError(f"{name} must be symmetric")
    return matrix


def _validated_symmetric_traceless(
    name: str,
    value: npt.ArrayLike,
    rtol: float,
    atol: float,
) -> npt.NDArray[np.float64]:
    matrix = _symmetric_matrix(name, value, rtol, atol)
    scale = max(float(np.max(np.abs(matrix))), 1.0)
    if abs(float(np.trace(matrix))) > atol + rtol * scale:
        raise PhysicsValidationError(f"{name} must be traceless")
    return matrix


def _validated_spin_strain(
    value: npt.ArrayLike,
    rtol: float,
    atol: float,
) -> npt.NDArray[np.float64]:
    tensor = _real_array("spin_strain", value)
    if tensor.shape != (3, 3, 3, 3):
        raise PhysicsValidationError("spin_strain must have shape (3, 3, 3, 3)")
    if not np.allclose(tensor, tensor.swapaxes(0, 1), rtol=rtol, atol=atol):
        raise PhysicsValidationError("spin_strain must be symmetric in its first pair")
    if not np.allclose(tensor, tensor.swapaxes(2, 3), rtol=rtol, atol=atol):
        raise PhysicsValidationError("spin_strain must be symmetric in its second pair")
    trace = np.einsum("iikl->kl", tensor)
    scale = float(np.max(np.abs(tensor)))
    if not np.all(np.abs(trace) <= atol + rtol * scale):
        raise PhysicsValidationError("spin_strain must be traceless in its first pair")
    return tensor
