from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from spinham_ml.export.molspin_adapter import (
    MOLSPIN_SOURCE_COMMIT,
    MolSpinExportError,
    build_molspin_input,
    write_molspin_input,
)
from spinham_ml.physics import MHZ_TO_RAD_PER_NS


def _prediction() -> dict[str, object]:
    atom = {
        "record_id": "record-a",
        "atom_index": 0,
        "atomic_number": 7,
        "mass_number": 14,
        "symbol": "N",
        "isotope": "N-14",
        "nuclear_spin": 1.0,
        "status": "resolved",
    }
    return {
        "artifact_version": 1,
        "schema_version": 3,
        "record_ids": ["record-a"],
        "atoms": [atom],
        "electron_spins": np.array([1.0]),
        "D": np.array([17.25]),
        "E": np.array([0.75]),
        "molspin_zfs_tensor": np.array(
            [[[1.0, 0.2, 0.0], [0.2, -0.5, 0.0], [0.0, 0.0, -0.5]]]
        )
        * MHZ_TO_RAD_PER_NS,
        "molspin_hyperfine_physical": np.array(
            [[[2.0, 0.1, 0.0], [0.0, 3.0, 0.0], [0.0, 0.2, 4.0]]]
        )
        * MHZ_TO_RAD_PER_NS,
        "molspin_quadrupole_tensor": np.array(
            [[[0.1, 0.0, 0.0], [0.0, 0.2, 0.0], [0.0, 0.0, -0.3]]]
        ),
        "hyperfine_physical_available": np.array([True]),
        "molspin_quadrupole_available": np.array([True]),
    }


def test_molspin_export_uses_branch_contract_and_preserves_values() -> None:
    prediction = _prediction()

    text = build_molspin_input(prediction)

    assert MOLSPIN_SOURCE_COMMIT in text
    assert "type = hyperfine;" in text
    assert "type = quadraticspin;" in text
    assert "commonprefactor = false;" in text
    assert "isotope=N-14" in text
    assert "D=17.25 MHz, E=0.75 MHz" in text
    assert (
        format(
            float(prediction["molspin_hyperfine_physical"][0, 0, 0]),
            ".17g",
        )
        in text
    )


def test_zero_or_unknown_isotope_is_not_silently_exported() -> None:
    prediction = _prediction()
    prediction["atoms"] = [
        {
            "record_id": "record-a",
            "atom_index": 0,
            "atomic_number": 7,
            "mass_number": 0,
            "status": "missing_mass_number",
        }
    ]
    prediction["hyperfine_physical_available"] = np.array([False])
    prediction["molspin_quadrupole_available"] = np.array([False])

    text = build_molspin_input(prediction)

    assert "isotope status=missing_mass_number" in text
    assert "Interaction hyperfine_0" not in text
    assert "Interaction quadrupole_0" not in text


def test_export_write_is_atomic_and_rejects_incompatible_schema(
    tmp_path: Path,
) -> None:
    path = write_molspin_input(_prediction(), tmp_path / "values.msd")

    assert path.read_text(encoding="utf-8").startswith("// Generated")
    incompatible = _prediction()
    incompatible["schema_version"] = 999
    with pytest.raises(MolSpinExportError, match="schema_version"):
        build_molspin_input(incompatible)


@pytest.mark.parametrize("artifact_version", (None, 1.0, "1", True, 2))
def test_export_rejects_missing_or_incompatible_artifact_version(
    artifact_version: object,
) -> None:
    prediction = _prediction()
    if artifact_version is None:
        del prediction["artifact_version"]
    else:
        prediction["artifact_version"] = artifact_version

    with pytest.raises(MolSpinExportError, match="artifact_version|expected 1"):
        build_molspin_input(prediction)


def test_zfs_d_ss_is_never_exported_as_total_d() -> None:
    prediction = _prediction()
    prediction["zfs_D_ss"] = np.diag([7.0, -3.5, -3.5])[None]
    baseline = build_molspin_input(_prediction())
    assert repr(build_molspin_input(prediction)) == repr(baseline)
    assert "zfs_D_ss" not in repr(build_molspin_input(prediction))
