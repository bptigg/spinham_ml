from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from spinham_ml.dft_backends.gipaw_parse import (
    GipawParseError,
    check_efg,
    check_hyperfine,
    parse_atomic_species,
    parse_efg_log,
    parse_hyperfine_log,
    parse_magres_efg,
)
from spinham_ml.physics import EFG_AU_TO_V_PER_M2, quadrupole_scalar_mhz

EVIDENCE = Path(__file__).parents[1] / "evidence" / "gp02-c-n-smoke"
Q_TABLE = {"N": 20.44, "C": 0.0}


@pytest.fixture()
def files(tmp_path: Path) -> dict[str, Path]:
    names = {
        "hyperfine": "gipaw-hyperfine.log",
        "efg": "gipaw-efg.log",
        "magres": "gp02_c_n_smoke.efg.magres",
        "scf": "c-n-smoke-scf.in",
    }
    result = {}
    for key, name in names.items():
        target = tmp_path / name
        target.write_text(
            (EVIDENCE / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
        result[key] = target
    return result


def _edit(path: Path, old: str, new: str, *, after: str | None = None) -> None:
    text = path.read_text(encoding="utf-8")
    start = text.index(after) if after else 0
    position = text.index(old, start)
    path.write_text(
        text[:position] + new + text[position + len(old) :], encoding="utf-8"
    )


def _run_hyperfine(
    files: dict[str, Path], name: str = "N", g_n: float = 0.403761
) -> None:
    result = parse_hyperfine_log(files["hyperfine"])
    check_hyperfine(result, parse_atomic_species(files["scf"]), name, g_n)


def _run_efg(files: dict[str, Path]) -> None:
    check_efg(parse_efg_log(files["efg"]), parse_magres_efg(files["magres"]), Q_TABLE)


def test_fixture_hyperfine_values_and_checks_pass(files: dict[str, Path]) -> None:
    result = parse_hyperfine_log(files["hyperfine"])
    assert result.labels[0] == "N" and result.labels[1:] == ("C",) * 7
    np.testing.assert_allclose(
        result.fermi[0], [28.553104, 612.412310, -0.070029, 640.895385]
    )
    assert result.t_dip.shape == (8, 3, 3)
    assert result.hfi_output_unit == "MHz"
    assert result.echo_g_n[2] == "0.4037610"  # text kept at 7 decimals
    species = parse_atomic_species(files["scf"])
    assert species == ["C", "N"]
    summary = check_hyperfine(result, species, "N", 0.403761)
    assert summary["g_n_species_index"] == "2"
    assert summary["g_n_echo_text"] == "0.4037610"


def test_fixture_efg_c5_axis_and_log_matches_magres(files: dict[str, Path]) -> None:
    log = parse_efg_log(files["efg"])
    magres = parse_magres_efg(files["magres"])
    values, vectors = np.linalg.eigh(log.efg_au[4])
    principal = vectors[:, np.argmax(np.abs(values))]
    assert abs(values[np.argmax(np.abs(values))]) == pytest.approx(0.3014, abs=2e-4)
    assert abs(principal @ np.ones(3) / np.sqrt(3)) == pytest.approx(1.0, abs=1e-5)
    assert float(np.abs(log.efg_au - magres.efg_au).max()) <= 1e-4
    assert log.printed_q_mb[0] == pytest.approx(20.44)  # millibarn, label ignored
    summary = check_efg(log, magres, Q_TABLE)
    assert float(summary["efg_log_vs_magres_max_abs_au"]) <= 1e-4


@pytest.mark.parametrize(
    ("code", "target", "old", "new", "after"),
    (
        ("E11", "hyperfine", "hfi_output_unit = 'MHz'", "hfi_output_unit = 'Hz'", None),
        ("E12", "hyperfine", "Fermi contact in MHz", "Fermi contact in Hz", None),
        ("E13", "hyperfine", "640.895385", "640.895485", None),
        (
            "E14",
            "hyperfine",
            "0.000041",
            "0.000941",
            "----- total dipolar (symmetrized) -----",
        ),
        (
            "E15",
            "hyperfine",
            "hfi_nuclear_g_factor(2) = 0.4037610",
            "hfi_nuclear_g_factor(2) = 0.4037700",
            None,
        ),
        (
            "E15",
            "hyperfine",
            "N       1      0.403761",
            "N       1      0.403800",
            "NUCLEAR G-TENSORS",
        ),
    ),
)
def test_hyperfine_refusal_codes(
    files: dict[str, Path],
    code: str,
    target: str,
    old: str,
    new: str,
    after: str | None,
) -> None:
    _edit(files[target], old, new, after=after)
    with pytest.raises(GipawParseError) as caught:
        _run_hyperfine(files)
    assert caught.value.code == code


def test_hyperfine_species_name_must_be_present_and_unique(
    files: dict[str, Path],
) -> None:
    result = parse_hyperfine_log(files["hyperfine"])
    with pytest.raises(GipawParseError) as caught:
        check_hyperfine(result, ["C", "N"], "Zz", 0.403761)
    assert caught.value.code == "E15"
    with pytest.raises(GipawParseError) as caught:
        check_hyperfine(result, ["C", "N", "N"], "N", 0.403761)
    assert caught.value.code == "E15"


def test_species_card_missing_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "scf.in"
    path.write_text("&control\n/\n", encoding="utf-8")
    with pytest.raises(GipawParseError) as caught:
        parse_atomic_species(path)
    assert caught.value.code == "E12"


@pytest.mark.parametrize(
    ("code", "target", "old", "new", "after"),
    (
        ("E11", "magres", "units efg au", "units efg Ha", None),
        ("E12", "efg", "total EFG (symmetrized)", "total EFG (sym)", None),
        ("E08", "magres", "efg C        2", "efg C        9", None),
        ("E18", "magres", "0.1507", "0.1600", "efg C        5"),
        (
            "E19",
            "efg",
            "N       1        0.000000",
            "N       1        0.000050",
            "----- total EFG (symmetrized) -----",
        ),
        ("E20", "efg", "Q=        20.4400", "Q=        20.5000", None),
        ("E20", "efg", "Cq=        -0.0000", "Cq=        -0.0500", "C       2  Q="),
    ),
)
def test_efg_refusal_codes(
    files: dict[str, Path],
    code: str,
    target: str,
    old: str,
    new: str,
    after: str | None,
) -> None:
    _edit(files[target], old, new, after=after)
    with pytest.raises(GipawParseError) as caught:
        _run_efg(files)
    assert caught.value.code == code


def _synthetic_n_files(
    tmp_path: Path, *, cq_sign: float = 1.0
) -> tuple[Path, Path, float]:
    tensor = np.diag([-0.3, -0.7, 1.0])
    q_mb = 20.44
    cq = quadrupole_scalar_mhz(1.0 * EFG_AU_TO_V_PER_M2, q_mb)
    rows = "\n".join(
        f"     N       1  {r[0]:14.6f}  {r[1]:14.6f}  {r[2]:14.6f}" for r in tensor
    )
    log = tmp_path / "synthetic-efg.log"
    log.write_text(
        "     ----- total EFG (symmetrized) -----\n"
        f"{rows}\n\n"
        "     NQR/NMR SPECTROSCOPIC PARAMETERS:\n"
        f"     N       1  Q=        {q_mb:.4f} 1e-30 m^2  "
        f"Cq=  {cq_sign * cq:12.4f} MHz  "
        "eta= 0.40000\n",
        encoding="utf-8",
    )
    flat = "  ".join(f"{value:.4f}" for value in tensor.reshape(-1))
    magres = tmp_path / "synthetic.magres"
    magres.write_text(
        f"[magres]\n  units efg au\n  efg N        1  {flat}\n[/magres]\n",
        encoding="utf-8",
    )
    return log, magres, cq


def test_synthetic_nonzero_n_efg_reproduces_cq_and_eta(tmp_path: Path) -> None:
    log, magres, cq = _synthetic_n_files(tmp_path)
    parsed = parse_efg_log(log)
    assert parsed.printed_cq_mhz[0] == pytest.approx(cq, abs=5e-5)
    check_efg(parsed, parse_magres_efg(magres), {"N": 20.44})


def test_synthetic_wrong_cq_sign_or_eta_is_refused(tmp_path: Path) -> None:
    log, magres, _ = _synthetic_n_files(tmp_path, cq_sign=-1.0)
    with pytest.raises(GipawParseError) as caught:
        check_efg(parse_efg_log(log), parse_magres_efg(magres), {"N": 20.44})
    assert caught.value.code == "E20"
    good_log, magres, _ = _synthetic_n_files(tmp_path)
    _edit(good_log, "eta= 0.40000", "eta= 0.45000")
    with pytest.raises(GipawParseError) as caught:
        check_efg(parse_efg_log(good_log), parse_magres_efg(magres), {"N": 20.44})
    assert caught.value.code == "E20"


# -- R-TM-9 negative tests ---------------------------------------------------


@pytest.mark.parametrize(
    ("name", "old", "new", "after"),
    (
        ("unit line absent (E11)", "    hfi_output_unit = 'MHz'\n", "", None),
        (
            "T_dip block missing",
            "----- total dipolar (symmetrized) -----",
            "----- total dipolar (sym) -----",
            None,
        ),
        (
            "G-TENSORS missing",
            "NUCLEAR G-TENSORS FROM INPUT",
            "NUCLEAR G-TENSORS",
            None,
        ),
        (
            "Fermi row count",
            "     C       8       -2.994314       30.534391       -0.903231"
            "       26.636847\n",
            "",
            None,
        ),
        (
            "Fermi order",
            "     C       2       -4.334074",
            "     C       9       -4.334074",
            "Fermi contact in MHz",
        ),
        (
            "Fermi header tokens",
            "core-relax      total",
            "total           core-relax",
            "Fermi contact in MHz",
        ),
        ("G-TENSORS empty", "     N       1      0.403761\n", "", "NUCLEAR G-TENSORS"),
    ),
)
def test_hyperfine_structure_refusals(
    files: dict[str, Path], name: str, old: str, new: str, after: str | None
) -> None:
    if name.startswith("G-TENSORS empty"):
        text = files["hyperfine"].read_text(encoding="utf-8")
        start = text.index("NUCLEAR G-TENSORS FROM INPUT:")
        end = text.index("\n\n", start)
        files["hyperfine"].write_text(
            text[: start + len("NUCLEAR G-TENSORS FROM INPUT:")] + text[end:],
            encoding="utf-8",
        )
    else:
        _edit(files["hyperfine"], old, new, after=after)
    with pytest.raises(GipawParseError) as caught:
        _run_hyperfine(files)
    assert caught.value.code == ("E11" if "E11" in name else "E12")


def test_hyperfine_g_n_echo_index_absent_is_e15(files: dict[str, Path]) -> None:
    _edit(files["hyperfine"], "hfi_nuclear_g_factor(2)", "hfi_nuclear_g_factor(7)")
    with pytest.raises(GipawParseError) as caught:
        _run_hyperfine(files)
    assert caught.value.code == "E15"


@pytest.mark.parametrize(
    ("old", "new"),
    (
        # 8 values instead of 9
        (
            "efg C        2       -0.0051      0.0000      0.0000      0.0000"
            "      0.0025      0.0000      0.0000      0.0000      0.0025",
            "efg C        2       -0.0051      0.0000      0.0000      0.0000"
            "      0.0025      0.0000      0.0000      0.0000",
        ),
        # non-numeric value
        ("efg C        2       -0.0051", "efg C        2       -0.0x51"),
        # no rows at all
        ("  efg ", "  efx "),
    ),
)
def test_magres_row_defects_are_e12(
    files: dict[str, Path], old: str, new: str
) -> None:
    text = files["magres"].read_text(encoding="utf-8").replace(old, new)
    files["magres"].write_text(text, encoding="utf-8")
    with pytest.raises(GipawParseError) as caught:
        parse_magres_efg(files["magres"])
    assert caught.value.code == "E12"


def test_efg_q_cq_eta_line_missing_is_e12(files: dict[str, Path]) -> None:
    _edit(files["efg"], "C       2  Q=", "C       2  X=")
    with pytest.raises(GipawParseError) as caught:
        parse_efg_log(files["efg"])
    assert caught.value.code == "E12"


def test_efg_antisymmetric_only_defect_is_e19(files: dict[str, Path]) -> None:
    # Break symmetry of C2 by 4.9e-5 a.u. while the trace and log-vs-magres
    # agreement stay inside their bounds.
    _edit(
        files["efg"],
        "-0.005100        0.000001        0.000000",
        "-0.005100        0.000050        0.000000",
        after="----- total EFG (symmetrized) -----",
    )
    with pytest.raises(GipawParseError) as caught:
        _run_efg(files)
    assert caught.value.code == "E19"


def test_efg_label_missing_from_q_table_is_e20(files: dict[str, Path]) -> None:
    with pytest.raises(GipawParseError) as caught:
        check_efg(
            parse_efg_log(files["efg"]), parse_magres_efg(files["magres"]), {"C": 0.0}
        )
    assert caught.value.code == "E20"


# -- contract v0.2.3 tolerances ------------------------------------------------


def test_fermi_sum_exact_tie_passes_and_just_above_fails(
    files: dict[str, Path],
) -> None:
    # 28.553104 + 612.412310 - 0.070029 = 640.895385; total 640.895387 is a
    # 2e-6 residual (an exact half-ulp tie, within float noise).
    _edit(files["hyperfine"], "640.895385", "640.895387")
    _run_hyperfine(files)
    _edit(files["hyperfine"], "640.895387", "640.895388")
    with pytest.raises(GipawParseError) as caught:
        _run_hyperfine(files)
    assert caught.value.code == "E13"


def _diag_files(
    tmp_path: Path, diag: tuple[float, float, float], printed_eta: str, cq_sign: float
) -> tuple[Path, Path]:
    vzz = max(diag, key=abs)
    cq = quadrupole_scalar_mhz(vzz * EFG_AU_TO_V_PER_M2, 20.44)
    full = []
    for r in range(3):
        values = [diag[r] if c == r else 0.0 for c in range(3)]
        full.append("     N       1  " + "  ".join(f"{v:14.6f}" for v in values))
    log = tmp_path / "diag-efg.log"
    log.write_text(
        "     ----- total EFG (symmetrized) -----\n"
        + "\n".join(full)
        + "\n\n     NQR/NMR SPECTROSCOPIC PARAMETERS:\n"
        f"     N       1  Q=        20.4400 1e-30 m^2  "
        f"Cq=  {cq_sign * cq:12.4f} MHz  eta= {printed_eta}\n",
        encoding="utf-8",
    )
    flat = "  ".join(
        f"{(diag[r] if c == r else 0.0):.4f}" for r in range(3) for c in range(3)
    )
    magres = tmp_path / "diag.magres"
    magres.write_text(
        f"[magres]\n  units efg au\n  efg N        1  {flat}\n[/magres]\n",
        encoding="utf-8",
    )
    return log, magres


def test_cq_compared_in_magnitude_near_eta_one(tmp_path: Path) -> None:
    log, magres = _diag_files(tmp_path, (0.0, -1.0, 1.0), "1.00000", -1.0)
    summary = check_efg(parse_efg_log(log), parse_magres_efg(magres), {"N": 20.44})
    assert summary["eta_checked_atoms"] == "1"


def test_eta_uses_analytic_bound_and_skip_is_counted(tmp_path: Path) -> None:
    # |Vzz| = 1e-3: new bound 5e-6 + 2.4*1.5e-6/1e-3 = 3.6e-3 accepts an eta
    # error of 3e-3 that the old 5e-6 + 2e-6/|Vzz| = 2e-3 bound refused.
    log, magres = _diag_files(tmp_path, (-0.0003, -0.0007, 0.001), "0.40300", 1.0)
    check_efg(parse_efg_log(log), parse_magres_efg(magres), {"N": 20.44})
    log, magres = _diag_files(tmp_path, (-0.0003, -0.0007, 0.001), "0.41000", 1.0)
    with pytest.raises(GipawParseError) as caught:
        check_efg(parse_efg_log(log), parse_magres_efg(magres), {"N": 20.44})
    assert caught.value.code == "E20"
    # |Vzz| < 1e-4: eta is skipped (any printed eta), and reported as skipped.
    log, magres = _diag_files(tmp_path, (-0.00003, -0.00002, 0.00005), "0.99000", 1.0)
    summary = check_efg(parse_efg_log(log), parse_magres_efg(magres), {"N": 20.44})
    assert summary["eta_skipped_atoms"] == "1"
    assert summary["eta_checked_atoms"] == "0"
    assert summary["eta_max_error"] == "not_checked"


def test_fixture_reports_skipped_eta_atoms(files: dict[str, Path]) -> None:
    summary = check_efg(
        parse_efg_log(files["efg"]), parse_magres_efg(files["magres"]), Q_TABLE
    )
    assert int(summary["eta_skipped_atoms"]) >= 1
    assert int(summary["eta_checked_atoms"]) + int(summary["eta_skipped_atoms"]) == 8


def test_check_efg_returns_projected_traceless_tensor_in_v_m2(
    tmp_path: Path,
) -> None:
    log, magres, _ = _synthetic_n_files(tmp_path)
    result = check_efg(parse_efg_log(log), parse_magres_efg(magres), {"N": 20.44})
    tensor = result.efg_v_m2[0]
    assert tensor.shape == (3, 3)
    assert abs(np.trace(tensor)) <= 1e-9 * EFG_AU_TO_V_PER_M2
    np.testing.assert_allclose(tensor, tensor.T)
    np.testing.assert_allclose(
        np.diag(tensor), np.array([-0.3, -0.7, 1.0]) * EFG_AU_TO_V_PER_M2, rtol=1e-12
    )
    assert result["eta_checked_atoms"] == "1"  # still a plain str summary


def test_fixture_efg_tensor_in_v_m2_has_one_row_per_atom(
    files: dict[str, Path],
) -> None:
    result = check_efg(
        parse_efg_log(files["efg"]), parse_magres_efg(files["magres"]), Q_TABLE
    )
    assert result.efg_v_m2.shape == (8, 3, 3)
    np.testing.assert_allclose(result.efg_v_m2[0], 0.0, atol=1e-6 * EFG_AU_TO_V_PER_M2)
