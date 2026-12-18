from __future__ import annotations

import builtins
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from spinham_ml.export.spin_dynamics import (
    SPIN_DYNAMICS_CONTRACT_VERSION,
    SpinDynamicsExportError,
    build_pycce_values,
    build_qutip_values,
    spin_dynamics_capability_report,
    write_spin_dynamics_values,
)
from spinham_ml.physics import MHZ_TO_RAD_PER_NS


def _prediction() -> dict[str, Any]:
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
        "zfs_D_matrix": np.array(
            [[[1.0, 0.2, 0.0], [0.2, -0.5, 0.0], [0.0, 0.0, -0.5]]]
        ),
        "hyperfine_physical": np.array(
            [[[2.0, 0.1, 0.0], [0.1, 3.0, 0.0], [0.0, 0.0, 4.0]]]
        ),
        "molspin_quadrupole_tensor": np.array(
            [[[0.1, 0.0, 0.0], [0.0, 0.2, 0.0], [0.0, 0.0, -0.3]]]
        )
        * MHZ_TO_RAD_PER_NS,
        "hyperfine_physical_available": np.array([True]),
        "molspin_quadrupole_available": np.array([True]),
    }


def test_value_adapters_preserve_order_and_declared_frequency_units() -> None:
    prediction = _prediction()

    pycce = build_pycce_values(prediction)
    qutip = build_qutip_values(prediction)

    assert pycce.contract_version == SPIN_DYNAMICS_CONTRACT_VERSION
    assert pycce.frequency_unit == "kHz"
    assert pycce.hamiltonian_convention == "H/h (ordinary frequency)"
    np.testing.assert_allclose(pycce.zfs, prediction["zfs_D_matrix"][0] * 1000)
    np.testing.assert_allclose(
        pycce.atoms[0].hyperfine,
        prediction["hyperfine_physical"][0] * 1000,
    )
    assert qutip.frequency_unit == "MHz"
    assert qutip.hamiltonian_convention == pycce.hamiltonian_convention
    np.testing.assert_allclose(qutip.zfs, prediction["zfs_D_matrix"][0])
    np.testing.assert_allclose(
        qutip.atoms[0].quadrupole,
        prediction["molspin_quadrupole_tensor"][0] / MHZ_TO_RAD_PER_NS,
    )
    assert pycce.tensor_order == qutip.tensor_order == "row-major xyz"
    assert pycce.atoms[0].atom_index == 0
    assert pycce.simulation_executed is False


def test_optional_dependencies_are_not_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import = builtins.__import__

    def reject_optional(
        name: str,
        globals: dict[str, Any] | None = None,
        locals: dict[str, Any] | None = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ) -> Any:
        if name in {"pycce", "qutip"} or name.startswith(("pycce.", "qutip.")):
            raise AssertionError(f"unexpected optional import: {name}")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", reject_optional)

    assert build_pycce_values(_prediction()).target == "pycce"
    assert build_qutip_values(_prediction()).target == "qutip"


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("hyperfine_physical_available", np.array([False]), "partial-data"),
        ("molspin_quadrupole_available", np.array([False]), "partial-data"),
    ],
)
def test_partial_atom_terms_fail_closed(
    field: str, value: np.ndarray, match: str
) -> None:
    prediction = _prediction()
    prediction[field] = value

    with pytest.raises(SpinDynamicsExportError, match=match):
        build_pycce_values(prediction)


def test_unresolved_isotope_and_unsupported_term_fail_closed() -> None:
    prediction = _prediction()
    prediction["atoms"][0]["status"] = "unknown_isotope"

    with pytest.raises(SpinDynamicsExportError, match="unresolved isotope"):
        build_pycce_values(prediction)

    with pytest.raises(SpinDynamicsExportError, match="unsupported Hamiltonian"):
        build_pycce_values(_prediction(), terms=("spin_strain",))

    with pytest.raises(SpinDynamicsExportError, match="tensor ordering"):
        build_pycce_values(
            _prediction(),
            terms=("zfs",),
            tensor_order="column-major xyz",
        )

    with pytest.raises(SpinDynamicsExportError, match="must be strings"):
        build_pycce_values(_prediction(), terms=(1,))  # type: ignore[arg-type]


def test_quadrupole_rejects_nuclear_spin_below_one() -> None:
    prediction = _prediction()
    prediction["atoms"][0]["nuclear_spin"] = 0.5

    with pytest.raises(SpinDynamicsExportError, match="nuclear spin >= 1"):
        build_pycce_values(prediction, terms=("quadrupole",))


@pytest.mark.parametrize("builder", [build_pycce_values, build_qutip_values])
def test_zfs_rejects_electron_spin_below_one(builder: Any) -> None:
    prediction = _prediction()
    prediction["electron_spins"] = np.array([0.5])

    with pytest.raises(SpinDynamicsExportError, match="electron spin >= 1"):
        builder(prediction, terms=("zfs",))


def test_batch_requires_record_id_and_rejects_duplicate_atom_indices() -> None:
    prediction = _prediction()
    prediction["record_ids"].append("record-b")
    prediction["electron_spins"] = np.array([1.0, 1.0])
    prediction["zfs_D_matrix"] = np.concatenate(
        (prediction["zfs_D_matrix"], prediction["zfs_D_matrix"]), axis=0
    )

    with pytest.raises(SpinDynamicsExportError, match="record_id"):
        build_pycce_values(prediction, terms=("zfs",))

    prediction["atoms"].append(dict(prediction["atoms"][0]))
    for field in (
        "hyperfine_physical",
        "molspin_quadrupole_tensor",
        "hyperfine_physical_available",
        "molspin_quadrupole_available",
    ):
        prediction[field] = np.concatenate(
            (prediction[field], prediction[field]), axis=0
        )
    with pytest.raises(
        SpinDynamicsExportError, match="cover every atom exactly once"
    ):
        build_pycce_values(
            prediction,
            record_id="record-a",
            terms=("hyperfine",),
        )

    batch = _prediction()
    batch["record_ids"].append("record-b")
    batch["electron_spins"] = np.array([1.0, 1.0])
    batch["zfs_D_matrix"] = np.concatenate(
        (batch["zfs_D_matrix"], batch["zfs_D_matrix"]), axis=0
    )
    batch["atoms"][0].pop("record_id")
    with pytest.raises(SpinDynamicsExportError, match="explicit record_id"):
        build_pycce_values(batch, record_id="record-a")


def test_atom_arrays_cannot_contain_unrepresented_available_interactions() -> None:
    prediction = _prediction()
    prediction["hyperfine_physical"] = np.concatenate(
        (prediction["hyperfine_physical"], prediction["hyperfine_physical"]),
        axis=0,
    )
    prediction["hyperfine_physical_available"] = np.array([True, True])

    with pytest.raises(
        SpinDynamicsExportError, match="hyperfine_physical.*shape"
    ):
        build_qutip_values(prediction, terms=("hyperfine",))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("symbol", 7),
        ("isotope", 14),
        ("symbol", "C"),
        ("isotope", "N-15"),
    ],
)
def test_isotope_identity_must_be_exact_and_consistent(
    field: str, value: Any
) -> None:
    prediction = _prediction()
    prediction["atoms"][0][field] = value

    with pytest.raises(
        SpinDynamicsExportError, match="isotope metadata|isotope identity"
    ):
        build_qutip_values(prediction)


def test_electron_couplings_require_positive_spin() -> None:
    prediction = _prediction()
    prediction["electron_spins"] = np.array([0.0])

    with pytest.raises(SpinDynamicsExportError, match="positive electron spin"):
        build_qutip_values(prediction, terms=("hyperfine",))


def test_write_contract_is_atomic_json_and_reports_no_execution(
    tmp_path: Path,
) -> None:
    path = write_spin_dynamics_values(
        _prediction(),
        tmp_path / "pycce.json",
        target="pycce",
        terms=("zfs",),
    )

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["contract_version"] == SPIN_DYNAMICS_CONTRACT_VERSION
    assert payload["simulation_executed"] is False
    assert payload["atoms"] == []
    report = spin_dynamics_capability_report()
    assert report["optional_imports"] is False
    assert report["targets"]["pycce"]["simulation_executed"] is False
    assert (
        report["targets"]["qutip"]["hamiltonian_convention"]
        == "H/h (ordinary frequency)"
    )
    assert "downstream simulation execution" in report["unsupported"]


def test_zfs_d_ss_is_never_exported_as_total_d() -> None:
    prediction = _prediction()
    marker = np.array([[[7.0, 0.0, 0.0], [0.0, -3.5, 0.0], [0.0, 0.0, -3.5]]])
    prediction["zfs_D_ss"] = marker
    for values in (build_pycce_values(prediction), build_qutip_values(prediction)):
        text = repr(values)
        assert "7.0" not in text
        assert "zfs_D_ss" not in text
    only_ss = _prediction()
    del only_ss["zfs_D_matrix"]
    only_ss["zfs_D_ss"] = marker
    with pytest.raises(SpinDynamicsExportError):
        build_pycce_values(only_ss)
