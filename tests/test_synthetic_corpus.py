from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from spinham_ml.data import (
    GraphConfig,
    RecordStore,
    SpinHamDataset,
    collate_records,
    generate_synthetic_corpus,
    write_synthetic_manifest,
)
from spinham_ml.schema import Fidelity, Source, SpinHamRecord


def test_synthetic_corpus_is_tensor_reproducible_and_self_describing(
    tmp_path: Path,
) -> None:
    first = generate_synthetic_corpus()
    second = generate_synthetic_corpus()

    assert first.manifest == second.manifest
    assert len(first.records) == 8
    assert all(
        left.equivalent(right, rtol=0.0, atol=0.0)
        for left, right in zip(first.records, second.records, strict=True)
    )
    assert first.fingerprint.startswith("sha256:")
    path = write_synthetic_manifest(first, tmp_path / "manifest.json")
    assert json.loads(path.read_text(encoding="utf-8")) == first.manifest
    assert all(record.source is Source.SYNTHETIC for record in first.records)
    assert all(
        record.provenance["corpus_type"]
        == "synthetic-software-validation-only"
        for record in first.records
    )


def test_synthetic_corpus_covers_required_axes_and_tensor_constraints() -> None:
    corpus = generate_synthetic_corpus()
    records = corpus.records

    assert {record.is_periodic for record in records} == {False, True}
    assert {record.fidelity for record in records} == {Fidelity.LOW, Fidelity.HIGH}
    assert {
        record.provenance["inference_mode"] for record in records
    } == {"geometry-only", "prior-assisted"}
    assert len(
        {record.provenance["calculation_family"] for record in records}
    ) > 1
    assert any(not record.mask_zfs and not record.mask_efg for record in records)
    assert any(
        record.mask_zfs
        and record.mask_hyperfine
        and record.mask_efg
        and record.mask_strain
        for record in records
    )
    assert any(
        record.mask_hyperfine_atoms is not None
        and np.any(record.mask_hyperfine_atoms)
        and not np.all(record.mask_hyperfine_atoms)
        for record in records
    )
    targets = {
        target
        for item in corpus.manifest["records"]
        for target in item["targets"]
    }
    assert targets >= {
        "zfs_D_matrix",
        "hyperfine_elec",
        "efg_V_matrix",
        "spin_strain_M",
    }

    for record in records:
        SpinHamRecord.from_numpy_dict(record.to_numpy_dict())
        for name in ("zfs_D_matrix", "efg_V_matrix"):
            tensor = getattr(record, name)
            if tensor is not None:
                scale = max(float(np.max(np.abs(tensor))), 1.0)
                np.testing.assert_allclose(
                    tensor,
                    tensor.swapaxes(-1, -2),
                    rtol=1e-12,
                    atol=1e-12 * scale,
                )
                np.testing.assert_allclose(
                    np.trace(tensor, axis1=-2, axis2=-1),
                    0.0,
                    rtol=1e-12,
                    atol=1e-12 * scale,
                )


def test_synthetic_corpus_round_trips_through_store_and_split_manifest(
    tmp_path: Path,
) -> None:
    corpus = generate_synthetic_corpus()
    store = RecordStore(tmp_path / "synthetic-corpus.h5")

    assert set(
        store.extend(corpus.records, group_by="provenance.calculation_family")
    ) == {
        record.record_id for record in corpus.records
    }
    manifest = store.create_split_manifest(
        {
            "train": ("synthetic-family-0", "synthetic-family-1"),
            "validation": ("synthetic-family-2",),
            "test": ("synthetic-family-3",),
        },
        group_by="group_id",
    )

    assert sum(len(ids) for ids in manifest.splits.values()) == len(corpus.records)
    for original in corpus.records:
        assert store.get(original.record_id).equivalent(
            original, rtol=0.0, atol=0.0
        )


@pytest.mark.model
def test_synthetic_corpus_graphs_and_batches_without_network(
    tmp_path: Path,
) -> None:
    torch = pytest.importorskip("torch")
    corpus = generate_synthetic_corpus()
    store = RecordStore(tmp_path / "synthetic-corpus.h5")
    store.extend(corpus.records)
    dataset = SpinHamDataset(
        store,
        graph_config=GraphConfig(cutoff=3.0, max_neighbors=4),
    )

    batch = collate_records([dataset[index] for index in range(4)])

    assert batch["zfs_D_matrix"].shape == (4, 3, 3)
    assert batch["hyperfine_elec"].shape[1:] == (3, 3)
    assert batch["efg_V_matrix"].shape[1:] == (3, 3)
    assert batch["spin_strain_M"].shape == (4, 3, 3, 3, 3)
    assert batch["available_zfs_low"].dtype == torch.bool
    assert set(batch["corpus_type"]) == {"synthetic-software-validation-only"}
    assert batch["zfs_D_ss"].shape == (4, 3, 3)
    assert batch["zfs_D_ss_low"].shape == (4, 3, 3)
    assert int(batch["mask_zfs_ss"].sum()) == 2
    assert batch["available_zfs_ss_low"].dtype == torch.bool


@pytest.mark.model
def test_synthetic_corpus_drives_offline_training_inference_and_export(
    tmp_path: Path,
) -> None:
    torch = pytest.importorskip("torch")
    from spinham_ml.export.molspin_adapter import write_molspin_input
    from spinham_ml.inference.calibration import (
        CalibrationSample,
        NormConformalCalibration,
    )
    from spinham_ml.inference.predictor import (
        InferencePredictor,
        save_prediction_artifact,
    )
    from spinham_ml.physics import load_isotopes
    from spinham_ml.training import (
        CurriculumStage,
        MultiTaskLoss,
        SpinHamTrainer,
        TargetScales,
        TrainingConfig,
    )

    class _CorpusModel(torch.nn.Module):
        def __init__(self, offset: float = 1.0) -> None:
            super().__init__()
            self.zfs = torch.nn.Parameter(
                torch.diag(torch.tensor([2.0, -1.0, -1.0], dtype=torch.float64))
                * offset
            )

        def forward(
            self, batch: dict[str, Any], *, geometry_only: bool = False
        ) -> dict[str, torch.Tensor]:
            count = int(batch["atomic_numbers"].shape[0])
            records = int(batch["record_id"].__len__())
            atoms = int(batch["mask_hyperfine_atoms"].shape[0])
            assert count == atoms
            constrained = (self.zfs + self.zfs.T) / 2.0
            constrained = constrained - torch.eye(
                3, dtype=constrained.dtype, device=constrained.device
            ) * torch.trace(constrained) / 3.0
            zfs = constrained.unsqueeze(0).repeat(records, 1, 1)
            hyperfine = (
                torch.eye(3, dtype=torch.float64)
                .unsqueeze(0)
                .repeat(atoms, 1, 1)
            )
            efg = torch.diag(
                torch.tensor([1.0e20, -0.5e20, -0.5e20], dtype=torch.float64)
            ).unsqueeze(0).repeat(atoms, 1, 1)
            return {
                "zfs_D_matrix": zfs,
                "zfs_D_ss": 0.5 * zfs,
                "hyperfine_elec": hyperfine,
                "efg_V_matrix": efg,
                "spin_strain_M": torch.zeros(
                    records, 3, 3, 3, 3, dtype=torch.float64
                ),
                "prior_keep": torch.ones(records, dtype=torch.bool),
            }

    corpus = generate_synthetic_corpus()
    store = RecordStore(tmp_path / "corpus.h5")
    store.extend(corpus.records)
    dataset = SpinHamDataset(
        store,
        graph_config=GraphConfig(cutoff=3.0, max_neighbors=4),
    )
    batches = [collate_records([dataset[index] for index in range(4)])]
    scales = TargetScales.fit(batches, tasks=("zfs_D_matrix",))
    config = TrainingConfig(
        stage=CurriculumStage.STAGE_1A,
        seed=23,
        learning_rate=0.05,
        max_epochs=1,
        device="cpu",
        amp="off",
    )
    trainer = SpinHamTrainer(
        _CorpusModel(),
        MultiTaskLoss(scales, tasks=("zfs_D_matrix",)),
        config,
    )
    trainer.fit(batches, epochs=1)
    checkpoint = trainer.save_checkpoint(tmp_path / "model.pt")
    restored = SpinHamTrainer(
        _CorpusModel(),
        MultiTaskLoss(None, tasks=("zfs_D_matrix",)),
        config,
    )
    restored.resume(checkpoint)
    assert restored.global_step == 1

    second = _CorpusModel()
    second.load_state_dict(restored.model.state_dict())
    isotope_path = (
        Path(__file__).parents[1] / "spinham_ml" / "resources" / "isotopes.yaml"
    )
    predictor = InferencePredictor(
        (restored.model, second),
        checkpoint_metadata=(
            {"member": 0, "synthetic_corpus": corpus.fingerprint},
            {"member": 1, "synthetic_corpus": corpus.fingerprint},
        ),
        graph_config=GraphConfig(cutoff=3.0),
        isotopes=load_isotopes(isotope_path),
        isotope_config_path=isotope_path,
        device="cpu",
        geometry_only=True,
    )
    prediction = predictor.predict(
        corpus.records[0], isotope_mass_numbers=[13, 14, 12]
    )
    prediction_path = save_prediction_artifact(
        prediction, tmp_path / "prediction.json"
    )
    export_path = write_molspin_input(prediction, tmp_path / "prediction.msd")
    assert json.loads(prediction_path.read_text())["uncertainty"]["calibrated"] is False
    assert export_path.read_text(encoding="utf-8").startswith("// Generated")

    samples = []
    for record in corpus.records[::2]:
        members = np.stack(
            [member["zfs_D_matrix"][0] for member in prediction["members"]]
        )
        samples.append(
            CalibrationSample(
                members=members,
                target=record.zfs_D_matrix
                if record.zfs_D_matrix is not None
                else np.zeros((3, 3)),
                stratum="synthetic",
                family_id=record.provenance["calculation_family"],
            )
        )
    assert NormConformalCalibration.fit(
        samples,
        task="zfs_D_matrix",
        mode="geometry_only",
        unit="MHz",
        reduction="frobenius",
        corpus_id="synthetic-software-validation",
        corpus_fingerprint=corpus.fingerprint,
        policy_fingerprint="sha256:offline-test-policy",
        model_fingerprint="sha256:offline-test-models",
        alpha=0.25,
        spread_floor=1e-6,
        minimum_samples=4,
    ).sample_counts == {"synthetic": 4}
