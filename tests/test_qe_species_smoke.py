from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts import qe_species_smoke as smoke
from spinham_ml.physics import load_isotopes

ROOT = Path(__file__).resolve().parents[1]
CASES = sorted((ROOT / "configs" / "qe_smoke_cases").glob("*.yaml"))


@pytest.fixture(scope="module")
def pins() -> dict:
    return smoke.load_pins()


@pytest.fixture(scope="module")
def isotopes() -> dict:
    return load_isotopes(smoke.DEFAULT_ISOTOPES)


def test_shipped_pins_and_cases_are_consistent(pins, isotopes) -> None:
    assert set(pins) >= {"C", "N", "B", "O", "Mg", "Si", "P", "H"}
    assert CASES
    for path in CASES:
        smoke.load_case(path, pins, isotopes)


def test_pin_requires_evidence_exactly_when_a_smoke_result_exists(tmp_path) -> None:
    entry = {
        "file": "C.pbe-n-kjpaw_psl.1.0.0.UPF",
        "sha256": "0" * 64,
        "status": "interchange_evidenced",
        "evidence": None,
    }
    path = tmp_path / "pins.yaml"
    path.write_text(
        yaml.safe_dump({"schema_version": 1, "species": {"C": entry}}),
        encoding="utf-8",
    )
    with pytest.raises(smoke.SmokeError, match="evidence"):
        smoke.load_pins(path)


def test_verify_pins_reports_missing_and_changed_files(tmp_path) -> None:
    pins = {
        "C": {"file": "C.pbe-n-kjpaw_psl.1.0.0.UPF", "sha256": "0" * 64},
        "N": {"file": "N.pbe-n-kjpaw_psl.1.0.0.UPF", "sha256": "0" * 64},
    }
    (tmp_path / "C.pbe-n-kjpaw_psl.1.0.0.UPF").write_text("<UPF/>", encoding="utf-8")
    problems = smoke.verify_pins(pins, tmp_path)
    assert "N: N.pbe-n-kjpaw_psl.1.0.0.UPF is missing" in problems
    assert "C: SHA-256 differs from the pin" in problems


def test_inputs_avoid_unsupported_settings_and_bind_isotopes_per_type(
    pins, isotopes
) -> None:
    case = smoke.load_case(
        ROOT / "configs" / "qe_smoke_cases" / "gp02b_mgo_n.yaml", pins, isotopes
    )
    pw = smoke.render_pw_input(case, "/pseudo/", "/out/", pins)
    hyperfine = smoke.render_gipaw_input(case, "hyperfine", "/out/", isotopes)
    efg = smoke.render_gipaw_input(case, "efg", "/out/", isotopes)

    assert "K_POINTS automatic" in pw and "gamma" not in pw.lower().split("k_points")[1]
    assert "spline_ps" not in hyperfine + efg
    assert "hfi_nuclear_g_factor(1) = -0.34218" in hyperfine
    assert "hfi_nuclear_g_factor(3) = 0.403761" in hyperfine
    assert "Q_efg(2) = -25.58" in efg


def test_case_rejects_unpinned_species_and_missing_isotope(
    tmp_path, pins, isotopes
) -> None:
    base = yaml.safe_load(CASES[0].read_text(encoding="utf-8"))

    def write(species: list[dict]) -> Path:
        path = tmp_path / "case.yaml"
        path.write_text(yaml.safe_dump({**base, "species": species}), encoding="utf-8")
        return path

    with pytest.raises(smoke.SmokeError, match="not in the pin table"):
        smoke.load_case(
            write([{"element": "Fe", "mass_number": 57, "atomic_mass_amu": 56.9}]),
            pins,
            isotopes,
        )
    with pytest.raises(smoke.SmokeError, match="isotope table"):
        smoke.load_case(
            write([{"element": "C", "mass_number": 12, "atomic_mass_amu": 12.0}]),
            pins,
            isotopes,
        )
