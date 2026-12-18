"""Offline spin-strain tooling for the NV- pilot (Tier M work-package item 8).

Pure functions only: frame rotation, ``1 + eps`` cell transform, the NV-15
``D``-matrix to ``h`` mapping and its forward model, the Appendix C ``h``/``g``/
``a1..e`` conversions, and NV-16/NV-17 slope, linearity, noise and verdict
checks evaluated as a report. No DFT, no tolerance of its own: numeric limits
are taken from the protocol YAML by the caller or from the constants below,
which restate NV-16/NV-17 verbatim.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sqrt

from spinham_ml.physics import nv_frame_matrix

Matrix = tuple[tuple[float, float, float], ...]

COUPLINGS = ("h41", "h43", "h25", "h26", "h15", "h16")
SERIES = ("xx", "yy", "zz", "xz", "yz", "xy")

# NV-frame axes in cubic coordinates (NV-10): e_z = (1,1,1)/sqrt3,
# e_y = (1,-1,0)/sqrt2, e_x = e_y x e_z = (-1,-1,2)/sqrt6.
# The vectors are defined once, in ``physics.nv_frame_matrix``.
_R = nv_frame_matrix()
E_X = tuple(float(v) for v in _R[:, 0])
E_Y = tuple(float(v) for v in _R[:, 1])
E_Z = tuple(float(v) for v in _R[:, 2])

# Table I (MHz per unit strain) and its quoted standard deviations.
PAPER_H = {
    "h43": (2300.0, 200.0),
    "h41": (-6420.0, 90.0),
    "h25": (-2600.0, 80.0),
    "h26": (-2830.0, 70.0),
    "h15": (5700.0, 200.0),
    "h16": (19660.0, 90.0),
}
# Appendix C NV-frame compliances, 1e-5 per GPa.
COMPLIANCE_1E5_PER_GPA = {
    "S11": 86.0,
    "S33": 83.0,
    "S44": 198.0,
    "S66": 186.0,
    "S12": -7.0,
    "S13": -4.0,
    "S15": 9.0,
    "S46": -17.0,
}

# NV-16 / NV-17 limits, restated from the protocol (Tier M may not alter them).
RESPONSE_MIN_MULTIPLE = 10.0
EVEN_RESIDUAL_MAX = 0.02
FIT_UNCERTAINTY_MAX = {"default": 0.03, "h43": 0.10}
PAPER_BAND = {"default": 0.10, "h43": 0.20}
REDUNDANCY_MAX = 0.05
SIZE_ASSESSED = frozenset({"h43", "h16", "h26"})


def frame_matrix() -> Matrix:
    """Columns are ``e_x, e_y, e_z`` in cubic coordinates (``v_cubic = R v_nv``)."""
    rotation = nv_frame_matrix()
    return tuple(tuple(float(v) for v in row) for row in rotation)  # type: ignore[return-value]


def _matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> Matrix:
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3))
        for i in range(3)
    )  # type: ignore[return-value]


def _transpose(a: Sequence[Sequence[float]]) -> Matrix:
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))  # type: ignore[return-value]


def strain_tensor(component: str, value: float) -> Matrix:
    """Single-component strain with tensor shear (``eps_ij = eps_ji = value``).

    Negative values are compression; shear is *not* engineering shear.
    """
    if component not in SERIES:
        raise ValueError(f"unknown strain component {component!r}")
    index = {"x": 0, "y": 1, "z": 2}
    i, j = index[component[0]], index[component[1]]
    eps = [[0.0] * 3 for _ in range(3)]
    eps[i][j] = value
    eps[j][i] = value
    return tuple(tuple(row) for row in eps)  # type: ignore[return-value]


def strain_nv_to_cubic(eps_nv: Sequence[Sequence[float]]) -> Matrix:
    """Rotate an NV-frame strain tensor to the cubic frame: ``R eps R^T``."""
    rotation = frame_matrix()
    return _matmul(_matmul(rotation, eps_nv), _transpose(rotation))


def strained_lattice(
    lattice_rows: Sequence[Sequence[float]], eps_cubic: Sequence[Sequence[float]]
) -> Matrix:
    """Transform each cell vector ``v`` (a row) to ``(1 + eps) v``."""
    transform = [
        [(1.0 if i == j else 0.0) + eps_cubic[i][j] for j in range(3)] for i in range(3)
    ]
    return tuple(
        tuple(sum(transform[i][k] * vector[k] for k in range(3)) for i in range(3))
        for vector in lattice_rows
    )  # type: ignore[return-value]


# -- NV-15 forward model and inverse ----------------------------------------


def d_elements_from_h(
    h: Mapping[str, float], eps: Sequence[Sequence[float]]
) -> dict[str, float]:
    """Forward model of the paper's ``H_eps`` (NV frame, trace dropped), in MHz.

    ``Q = D_zz - (D_xx + D_yy)/2``; ``DyyMinusDxx = D_yy - D_xx``.
    """
    exx, eyy, ezz = eps[0][0], eps[1][1], eps[2][2]
    ezx, eyz, exy = eps[2][0], eps[1][2], eps[0][1]
    half = (exx - eyy) / 2
    return {
        "Q": h["h41"] * (exx + eyy) + h["h43"] * ezz,
        "Dxz": (h["h26"] * ezx - h["h25"] * half) / 2,
        "Dyz": (h["h26"] * eyz + h["h25"] * exy) / 2,
        "DyyMinusDxx": h["h16"] * ezx - h["h15"] * half,
        "Dxy": (h["h16"] * eyz + h["h15"] * exy) / 2,
    }


# series -> (coupling, quantity, multiplier k): the binding S7 table.
SERIES_TABLE: tuple[tuple[str, str, str, float], ...] = (
    ("zz", "h43", "Q", 1.0),
    ("xx", "h41", "Q", 1.0),
    ("yy", "h41", "Q", 1.0),
    ("yz", "h26", "Dyz", 2.0),
    ("xz", "h26", "Dxz", 2.0),
    ("yz", "h16", "Dxy", 2.0),
    ("xz", "h16", "DyyMinusDxx", 1.0),
    ("xy", "h25", "Dyz", 2.0),
    ("xy", "h15", "Dxy", 2.0),
)
QUANTITY_WEIGHTS = {
    "Q": {"Dzz": 1.0, "Dxx": -0.5, "Dyy": -0.5},
    "Dyz": {"Dyz": 1.0},
    "Dxz": {"Dxz": 1.0},
    "Dxy": {"Dxy": 1.0},
    "DyyMinusDxx": {"Dyy": 1.0, "Dxx": -1.0},
}


def couplings_from_slopes(
    slopes: Mapping[tuple[str, str], float],
) -> tuple[dict[str, float], dict[str, list[float]]]:
    """Invert the series table.

    ``slopes[(series, quantity)]`` is ``dQ/d eps_series`` in MHz per strain. Returns
    ``(h, estimates)``; ``h`` averages the redundant estimates and ``estimates``
    keeps every one for the NV-16 redundancy check.
    """
    estimates: dict[str, list[float]] = {name: [] for name in COUPLINGS}
    for series, coupling, quantity, k in SERIES_TABLE:
        key = (series, quantity)
        if key in slopes:
            estimates[coupling].append(k * slopes[key])
    missing = [name for name, values in estimates.items() if not values]
    if missing:
        raise ValueError(f"no series slope for coupling(s) {missing}")
    return ({name: sum(v) / len(v) for name, v in estimates.items()}, estimates)


def redundancy_report(
    estimates: Mapping[str, Sequence[float]],
) -> dict[str, dict[str, object]]:
    """NV-16: redundant estimates must agree within 5% (``h41``, ``h26``, ``h16``)."""
    report: dict[str, dict[str, object]] = {}
    for name in ("h41", "h26", "h16"):
        values = estimates.get(name, [])
        if len(values) < 2:
            report[name] = {"outcome": "inconclusive", "reason": "single_estimate"}
            continue
        mean = sum(values) / len(values)
        if mean == 0:
            report[name] = {"outcome": "inconclusive", "reason": "zero_mean"}
            continue
        spread = (max(values) - min(values)) / abs(mean)
        report[name] = {
            "outcome": "pass" if spread <= REDUNDANCY_MAX else "fail",
            "relative_spread": spread,
        }
    return report


# -- Appendix C conversions ---------------------------------------------------


def _compliance(table: Mapping[str, float] | None) -> dict[str, float]:
    source = COMPLIANCE_1E5_PER_GPA if table is None else table
    return {name: value * 1e-5 for name, value in source.items()}


def h_to_g(
    h: Mapping[str, float], compliance: Mapping[str, float] | None = None
) -> dict[str, float]:
    """Spin-strain ``h`` (MHz/strain) to spin-stress ``g`` (MHz/GPa).

    ``g43 = 2 h41 S13 + h43 S33`` and ``g41 = h41 (S11 + S12) + h43 S13``; the
    ``yz``/``xy`` shear channel uses ``g_{.6} = (h_{.6} S44 + h_{.5} S46)/2`` and
    ``g_{.5} = (h_{.6} S46 + h_{.5} S66)/2``.

    ``S15`` is unused on purpose: in the C3v frame of the NV centre ``S46 = -2 S15``,
    so the ``xz`` channel adds no independent constant and ``S46`` carries it. Rotating
    cubic diamond constants gives ``S15 = +8.7`` and ``S46 = -17.4`` (units 1e-5/GPa),
    which obey the relation exactly; the paper's rounded ``9`` and ``-17`` differ by
    about 6 percent (``2 x 9 = 18`` against ``17``), and ``S46`` is the value that
    matches its Table II, so ``S46`` is used.
    """
    s = _compliance(compliance)
    return {
        "g43": 2 * h["h41"] * s["S13"] + h["h43"] * s["S33"],
        "g41": h["h41"] * (s["S11"] + s["S12"]) + h["h43"] * s["S13"],
        "g26": (h["h26"] * s["S44"] + h["h25"] * s["S46"]) / 2,
        "g25": (h["h26"] * s["S46"] + h["h25"] * s["S66"]) / 2,
        "g16": (h["h16"] * s["S44"] + h["h15"] * s["S46"]) / 2,
        "g15": (h["h16"] * s["S46"] + h["h15"] * s["S66"]) / 2,
    }


def g_to_h(
    g: Mapping[str, float], compliance: Mapping[str, float] | None = None
) -> dict[str, float]:
    """Inverse of :func:`h_to_g` (exact linear solve of the three 2x2 blocks)."""
    s = _compliance(compliance)

    def solve(
        a: float, b: float, c: float, d: float, u: float, v: float
    ) -> tuple[float, float]:
        det = a * d - b * c
        if det == 0:
            raise ValueError("singular compliance block")
        return ((u * d - b * v) / det, (a * v - c * u) / det)

    h41, h43 = solve(
        s["S11"] + s["S12"], s["S13"], 2 * s["S13"], s["S33"], g["g41"], g["g43"]
    )
    h26, h25 = solve(
        s["S44"] / 2, s["S46"] / 2, s["S46"] / 2, s["S66"] / 2, g["g26"], g["g25"]
    )
    h16, h15 = solve(
        s["S44"] / 2, s["S46"] / 2, s["S46"] / 2, s["S66"] / 2, g["g16"], g["g15"]
    )
    return {"h41": h41, "h43": h43, "h25": h25, "h26": h26, "h15": h15, "h16": h16}


def g_to_hybrid(g: Mapping[str, float]) -> dict[str, float]:
    """Appendix C hybrid representation ``a1..e`` (MHz/GPa) from ``g``."""
    r2 = sqrt(2)
    return {
        "a1": (2 * g["g41"] + g["g43"]) / 3,
        "a2": (-g["g41"] + g["g43"]) / 3,
        "b": (-g["g15"] + r2 * g["g16"]) / 12,
        "c": (-2 * g["g15"] - r2 * g["g16"]) / 12,
        "d": (-g["g25"] + r2 * g["g26"]) / 12,
        "e": (-2 * g["g25"] - r2 * g["g26"]) / 12,
    }


# -- NV-16 / NV-17 checks (report only) ---------------------------------------


@dataclass(frozen=True)
class SlopeFit:
    slope: float
    stderr: float
    n_points: int


def fit_slope(xs: Sequence[float], ys: Sequence[float]) -> SlopeFit:
    """Least-squares slope through all points with its standard error."""
    n = len(xs)
    if n != len(ys) or n < 3:
        raise ValueError("need at least three paired points")
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("strain values are all equal")
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=False)) / sxx
    intercept = mean_y - slope * mean_x
    rss = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys, strict=False))
    return SlopeFit(slope=slope, stderr=sqrt(rss / (n - 2) / sxx), n_points=n)


def q_noise(
    weights: Mapping[str, float],
    pair_a: Mapping[str, float],
    pair_b: Mapping[str, float],
    floor_mhz: float,
) -> float:
    """``N_Q = sum |w_ij| N_ij`` with ``N_ij = max(|A - B|, f)``; ``f`` must be > 0."""
    if not floor_mhz > 0:
        raise ValueError("printed-precision floor f must be strictly positive")
    return sum(
        abs(w) * max(abs(pair_a[name] - pair_b[name]), floor_mhz)
        for name, w in weights.items()
    )


def series_report(
    q_by_strain: Mapping[float, float],
    noise_mhz: float,
    s_values: Sequence[float] = (0.005, 0.01),
) -> dict[str, object]:
    """Responsiveness, then even-residual linearity, for one series.

    ``inconclusive`` is a distinct outcome from pass and fail.

    ``q_by_strain`` maps the strain value to ``Q`` and must hold ``0`` and ``+-s``.
    """
    if not noise_mhz > 0:
        raise ValueError("noise must be strictly positive")
    rows = []
    for s in s_values:
        try:
            plus, minus, zero = q_by_strain[s], q_by_strain[-s], q_by_strain[0.0]
        except KeyError:
            return {"outcome": "inconclusive", "reason": "missing_strain_point"}
        response = abs(plus - minus)
        if response < RESPONSE_MIN_MULTIPLE * noise_mhz:
            return {
                "outcome": "inconclusive",
                "reason": "below_noise",
                "s": s,
                "response": response,
                "noise": noise_mhz,
            }
        even = abs(plus + minus - 2 * zero)
        rows.append({"s": s, "response": response, "even_residual": even})
        if even > EVEN_RESIDUAL_MAX * response:
            return {"outcome": "fail", "reason": "nonlinear", "rows": rows}
    return {"outcome": "pass", "rows": rows}


def coupling_verdict(
    name: str,
    h_here: float,
    fit_stderr: float,
    *,
    extra_uncertainties: Sequence[float] = (),
    size_uncertainty: float | None = None,
) -> dict[str, object]:
    """NV-16 verdict for one coupling against Table I.

    ``inconclusive`` when the fit uncertainty exceeds the hard limit; a pass for
    ``h41``/``h25``/``h15`` (no size test) is written ``pass_size_not_assessed``
    with its uncertainty recorded as a lower bound.
    """
    if name not in PAPER_H:
        raise ValueError(f"unknown coupling {name!r}")
    paper, paper_sd = PAPER_H[name]
    parts = [fit_stderr, *extra_uncertainties]
    assessed = name in SIZE_ASSESSED
    if assessed:
        if size_uncertainty is None:
            return {"outcome": "inconclusive", "reason": "size_diagnostic_missing"}
        parts.append(size_uncertainty)
    uncertainty = sqrt(sum(p * p for p in parts))
    limit_key = "h43" if name == "h43" else "default"
    if h_here == 0 or fit_stderr > FIT_UNCERTAINTY_MAX[limit_key] * abs(h_here):
        return {
            "outcome": "inconclusive",
            "reason": "fit_uncertainty_above_hard_limit",
            "uncertainty": uncertainty,
        }
    sign_ok = (h_here > 0) == (paper > 0)
    deviation = abs(h_here - paper) / abs(paper)
    passed = sign_ok and deviation <= PAPER_BAND[limit_key]
    outcome = "fail"
    if passed:
        outcome = "pass" if assessed else "pass_size_not_assessed"
    return {
        "outcome": outcome,
        "h": h_here,
        "paper": paper,
        "paper_sd": paper_sd,
        "relative_deviation": deviation,
        "sign_agrees": sign_ok,
        "uncertainty": uncertainty,
        "uncertainty_is_lower_bound": not assessed,
    }


def overall_verdict(verdicts: Mapping[str, Mapping[str, object]]) -> str:
    """Six-coupling verdict; the size-not-assessed qualifier is propagated."""
    outcomes = [str(v["outcome"]) for v in verdicts.values()]
    if len(outcomes) != len(COUPLINGS) or set(verdicts) != set(COUPLINGS):
        return "inconclusive"
    if "fail" in outcomes:
        return "fail"
    if "inconclusive" in outcomes:
        return "inconclusive"
    if "pass_size_not_assessed" in outcomes:
        return "pass_size_not_assessed"
    return "pass"
