from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from spinham_ml.data.graph_builder import GraphConfig  # noqa: E402
from spinham_ml.inference import (  # noqa: E402
    InferenceError,
    InferencePredictor,
    save_prediction_artifact,
)
from spinham_ml.physics import load_isotopes  # noqa: E402
from spinham_ml.schema import Fidelity, Source, SpinHamRecord  # noqa: E402


class _ConstantModel(torch.nn.Module):
    def __init__(self, offset: float) -> None:
        super().__init__()
        self.offset = torch.nn.Parameter(torch.tensor(offset))
        self.last_geometry_only: bool | None = None

    def forward(
        self, batch: dict[str, Any], *, geometry_only: bool = False
    ) -> dict[str, torch.Tensor]:
        self.last_geometry_only = geometry_only
        atoms = int(batch["atomic_numbers"].numel())
        zfs = torch.diag(
            torch.tensor([2.0, -1.0, -1.0], dtype=torch.float64)
        ).unsqueeze(0)
        zfs = zfs * self.offset.to(dtype=torch.float64)
        hyperfine = (
            torch.eye(3, dtype=torch.float64)
            .repeat(atoms, 1, 1)
            * self.offset.to(dtype=torch.float64)
        )
        efg = torch.diag(
            torch.tensor([1.0e20, -0.5e20, -0.5e20], dtype=torch.float64)
        ).repeat(atoms, 1, 1)
        efg = efg * self.offset.to(dtype=torch.float64)
        strain = torch.zeros((1, 3, 3, 3, 3), dtype=torch.float64)
        return {
            "zfs_D_matrix": zfs,
            "zfs_D_ss": 0.5 * zfs,
            "hyperfine_elec": hyperfine,
            "efg_V_matrix": efg,
            "spin_strain_M": strain,
            "prior_keep": torch.ones(1, dtype=torch.bool),
        }


def _record() -> SpinHamRecord:
    return SpinHamRecord(
        record_id="inference-record",
        structure_id="inference-structure",
        source=Source.SYNTHETIC,
        fidelity=Fidelity.HIGH,
        is_periodic=False,
        atomic_numbers=np.array([6, 7]),
        positions=np.array([[0.0, 0.0, 0.0], [1.5, 0.0, 0.0]]),
        cell=None,
        charge=0,
        spin_multiplicity=3,
        defect_center=np.zeros(3),
    )


def _predictor(*offsets: float) -> InferencePredictor:
    isotope_path = (
        Path(__file__).parents[1] / "spinham_ml" / "resources" / "isotopes.yaml"
    )
    models = [_ConstantModel(offset) for offset in offsets]
    return InferencePredictor(
        models,
        checkpoint_metadata=[{"member": index} for index in range(len(models))],
        graph_config=GraphConfig(cutoff=2.0),
        isotopes=load_isotopes(isotope_path),
        isotope_config_path=isotope_path,
        device="cpu",
        geometry_only=True,
    )


@pytest.mark.model
def test_ensemble_mean_variance_and_post_prediction_isotope_scaling() -> None:
    predictor = _predictor(1.0, 3.0)

    result = predictor.predict(
        _record(), isotope_mass_numbers=[13, 14], geometry_only=False
    )

    assert result["hyperfine_elec"][0, 0, 0] == pytest.approx(2.0)
    assert result["variance"]["hyperfine_elec"][0, 0, 0] == pytest.approx(2.0)
    assert result["hyperfine_physical"][0, 0, 0] == pytest.approx(
        2.0 * 1.4048236
    )
    assert result["hyperfine_physical_variance"][0, 0, 0] == pytest.approx(
        2.0 * 1.4048236**2
    )
    assert result["atoms"][0]["isotope"] == "C-13"
    assert result["uncertainty"]["calibrated"] is False
    assert predictor.models[0].last_geometry_only is False
    assert result["units"]["hyperfine_physical"] == "MHz"


@pytest.mark.model
def test_zero_and_unknown_isotopes_remain_explicitly_unavailable() -> None:
    result = _predictor(1.0).predict(
        _record(), isotope_mass_numbers=[0, 999]
    )

    assert result["atoms"][0]["status"] == "missing_mass_number"
    assert result["atoms"][1]["status"] == "unknown_isotope"
    assert not result["hyperfine_physical_available"].any()
    assert not result["molspin_quadrupole_available"].any()
    assert not result["uncertainty"]["available"]


@pytest.mark.model
def test_prediction_artifacts_are_reproducible_json_and_hdf5(
    tmp_path: Path,
) -> None:
    result = _predictor(1.0).predict(
        _record(), isotope_mass_numbers=[13, 14]
    )

    json_path = save_prediction_artifact(result, tmp_path / "prediction.json")
    hdf5_path = save_prediction_artifact(result, tmp_path / "prediction.h5")

    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["schema_version"] == 3
    assert saved["record_ids"] == ["inference-record"]
    with pytest.raises(InferenceError, match="suffix"):
        save_prediction_artifact(result, tmp_path / "prediction.txt")
    import h5py

    with h5py.File(hdf5_path) as handle:
        assert tuple(handle["record_ids"].asstr()[:]) == ("inference-record",)
        assert handle["schema_version"][()] == 3


@pytest.mark.model
def test_checkpoint_model_config_and_schema_are_rejected(
    tmp_path: Path,
) -> None:
    checkpoint = {
        "checkpoint_version": 1,
        "schema_version": 999,
        "config": {"stage": "1A"},
        "model_config": {},
        "model_state": {},
        "target_scales": {"values": {}, "source": "training", "schema_version": 2},
        "loss": {"tasks": ()},
    }
    path = tmp_path / "checkpoint.pt"
    torch.save(checkpoint, path)

    with pytest.raises(InferenceError, match="schema_version"):
        InferencePredictor.from_checkpoints(path, device="cpu")


@pytest.mark.model
def test_real_checkpoint_bundle_loads_model_scales_and_geometry_defaults(
    tmp_path: Path,
) -> None:
    pytest.importorskip("e3nn")
    from spinham_ml.models import PredictorModelConfig, SpinHamPredictor

    model_config = PredictorModelConfig(
        hidden_channels=2,
        num_layers=1,
        l_max=2,
        radial_basis_count=3,
        embedding_dim=4,
        modality_dropout=0.0,
    )
    model = SpinHamPredictor(model_config).double()
    payload = {
        "checkpoint_version": 1,
        "schema_version": 3,
        "config": {"stage": "1A"},
        "model_config": model_config.__dict__,
        "model_state": model.state_dict(),
        "target_scales": {
            "values": {
                "zfs_D_matrix": 1.0,
                "hyperfine_elec": 1.0,
                "efg_V_matrix": 1.0,
            },
            "source": "training",
            "schema_version": 2,
        },
        "loss": {
            "tasks": (
                "zfs_D_matrix",
                "hyperfine_elec",
                "efg_V_matrix",
                "spin_strain_M",
            )
        },
    }
    path = tmp_path / "real.pt"
    torch.save(payload, path)

    predictor = InferencePredictor.from_checkpoints(path, device="cpu")
    result = predictor.predict(_record(), geometry_only=None)

    assert result["geometry_only"] is True
    assert result["zfs_D_matrix"].shape == (1, 3, 3)
    assert result["hyperfine_elec"].shape == (2, 3, 3)


@pytest.mark.model
def test_zfs_d_ss_is_a_prediction_task_with_variance_and_units() -> None:
    result = _predictor(1.0, 2.0).predict(_record(), isotope_mass_numbers=[13, 14])
    assert result["zfs_D_ss"].shape == (1, 3, 3)
    assert result["variance"]["zfs_D_ss"].shape == (1, 3, 3)
    assert result["units"]["variance"]["zfs_D_ss"] == "(MHz)^2"
    # D/E scalar moments stay total-D only.
    assert "D_ss" not in result


def _gated_predictor(tasks: tuple[str, ...]) -> InferencePredictor:
    isotope_path = (
        Path(__file__).parents[1] / "spinham_ml" / "resources" / "isotopes.yaml"
    )
    return InferencePredictor(
        [_ConstantModel(1.0), _ConstantModel(2.0)],
        checkpoint_metadata=[{"loss": {"tasks": tasks}}] * 2,
        graph_config=GraphConfig(cutoff=2.0),
        isotopes=load_isotopes(isotope_path),
        isotope_config_path=isotope_path,
        device="cpu",
        geometry_only=True,
    )


@pytest.mark.model
def test_untrained_zfs_d_ss_is_withheld_and_listed_unavailable() -> None:
    legacy = ("zfs_D_matrix", "hyperfine_elec", "efg_V_matrix", "spin_strain_M")
    result = _gated_predictor(legacy).predict(_record(), isotope_mass_numbers=[13, 14])
    assert "zfs_D_ss" not in result
    assert "zfs_D_ss" not in result["variance"]
    assert "zfs_D_ss" not in result["units"]["variance"]
    assert result["unavailable_tasks"] == ["zfs_D_ss"]
    assert "zfs_D_ss" not in result["members"][0]
    assert result["zfs_D_matrix"].shape == (1, 3, 3)


@pytest.mark.model
def test_trained_zfs_d_ss_is_output() -> None:
    tasks = (
        "zfs_D_matrix",
        "zfs_D_ss",
        "hyperfine_elec",
        "efg_V_matrix",
        "spin_strain_M",
    )
    result = _gated_predictor(tasks).predict(_record(), isotope_mass_numbers=[13, 14])
    assert result["zfs_D_ss"].shape == (1, 3, 3)
    assert result["unavailable_tasks"] == []
