from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

torch = pytest.importorskip("torch")

from spinham_ml.training import (  # noqa: E402
    CurriculumStage,
    MultiTaskLoss,
    SpinHamTrainer,
    TargetScales,
    TrainingConfig,
    TrainingError,
)


class _OneTensorModel(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.value = torch.nn.Parameter(torch.randn(2, 3, 3))

    def forward(
        self,
        batch: dict[str, Any],
        *,
        geometry_only: bool = False,
    ) -> dict[str, torch.Tensor]:
        return {
            "zfs_D_matrix": self.value,
            "prior_keep": torch.zeros(2, dtype=torch.bool),
        }


def _training_batch() -> dict[str, Any]:
    target = torch.stack(
        (
            torch.diag(torch.tensor([2.0, -1.0, -1.0])),
            torch.diag(torch.tensor([4.0, -2.0, -2.0])),
        )
    )
    return {
        "record_id": ["a", "b"],
        "source": ["synthetic", "synthetic"],
        "host": ["diamond", "diamond"],
        "fidelity": ["high", "high"],
        "batch": torch.tensor([0, 1], dtype=torch.long),
        "atomic_numbers": torch.tensor([6, 7]),
        "mask_zfs": torch.tensor([True, True]),
        "zfs_D_matrix": target,
    }


def _trainer(seed: int = 7) -> SpinHamTrainer:
    torch.manual_seed(seed)
    batch = _training_batch()
    scales = TargetScales.fit([batch], tasks=("zfs_D_matrix",))
    return SpinHamTrainer(
        _OneTensorModel(),
        MultiTaskLoss(scales, tasks=("zfs_D_matrix",)),
        TrainingConfig(
            stage=CurriculumStage.STAGE_1A,
            seed=seed,
            learning_rate=0.2,
            max_epochs=1,
            device="cpu",
            amp="off",
        ),
    )


@pytest.mark.model
def test_identical_seed_initializes_identical_trainer_models() -> None:
    first = _trainer(seed=19)
    second = _trainer(seed=19)

    assert torch.equal(first.model.value, second.model.value)


@pytest.mark.model
def test_one_batch_can_overfit_with_trainer() -> None:
    trainer = _trainer()
    batch = _training_batch()
    initial = trainer.evaluate([batch])["all"]["zfs_D_matrix"]["rmse"]

    trainer.fit([batch], epochs=100)
    final = trainer.evaluate([batch])["all"]["zfs_D_matrix"]["rmse"]

    assert final < initial
    assert final < 0.1


@pytest.mark.model
def test_checkpoint_round_trip_and_mismatch_detection(tmp_path: Path) -> None:
    batch = _training_batch()
    trainer = _trainer()
    trainer.train_step(batch)
    path = trainer.save_checkpoint(tmp_path / "checkpoint.pt")
    expected_model = trainer.model.value.detach().clone()
    expected_step = trainer.global_step
    trainer.model.value.data.zero_()

    trainer.resume(path)

    torch.testing.assert_close(trainer.model.value, expected_model)
    assert trainer.global_step == expected_step
    incompatible = SpinHamTrainer(
        _OneTensorModel(),
        MultiTaskLoss(
            trainer.loss.scales,
            tasks=("zfs_D_matrix",),
        ),
        replace(trainer.config, seed=trainer.config.seed + 1),
    )
    with pytest.raises(TrainingError, match="configuration"):
        incompatible.resume(path)


@pytest.mark.model
@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("checkpoint_version", 1.0),
        ("checkpoint_version", True),
        ("schema_version", "3"),
    ),
)
def test_checkpoint_resume_rejects_coerced_versions(
    tmp_path: Path, field: str, value: object
) -> None:
    trainer = _trainer()
    path = trainer.save_checkpoint(tmp_path / "checkpoint.pt")
    payload = torch.load(path, weights_only=False)
    payload[field] = value
    torch.save(payload, path)

    with pytest.raises(TrainingError, match="expected"):
        trainer.resume(path)


@pytest.mark.model
def test_stage_1a_forces_geometry_only() -> None:
    trainer = _trainer()

    assert trainer.geometry_only
    trainer.config = replace(
        trainer.config, stage=CurriculumStage.STAGE_1B
    )
    assert not trainer.geometry_only


@pytest.mark.model
def test_checkpoint_scales_and_schema_are_required(tmp_path: Path) -> None:
    trainer = SpinHamTrainer(
        _OneTensorModel(),
        MultiTaskLoss(None, tasks=("zfs_D_matrix",)),
        TrainingConfig(device="cpu", amp="off"),
    )

    with pytest.raises(TrainingError, match="scales"):
        trainer.save_checkpoint(tmp_path / "missing.pt")


@pytest.mark.model
def test_trainer_refuses_reference_validation_pilot_batches() -> None:
    from spinham_ml.training import TrainingError

    trainer = _trainer()
    batch = _training_batch()
    batch["corpus_type"] = ["synthetic", "reference_validation_pilot"]
    with pytest.raises(TrainingError, match="non-held-out split"):
        trainer.train_step(batch)
    with pytest.raises(TrainingError, match="non-held-out split"):
        trainer.fit([batch], epochs=1)
    fresh = SpinHamTrainer(
        _OneTensorModel(),
        MultiTaskLoss(None, tasks=("zfs_D_matrix",)),
        TrainingConfig(
            stage=CurriculumStage.STAGE_1A,
            seed=1,
            max_epochs=1,
            device="cpu",
            amp="off",
        ),
    )
    with pytest.raises(TrainingError, match="non-held-out split"):
        fresh.fit_scales([batch])


@pytest.mark.model
def test_trainer_guard_flag_and_other_corpus_types() -> None:
    batch = _training_batch()
    batch["corpus_type"] = ["synthetic", "unspecified"]
    _trainer().train_step(batch)
    batch["corpus_type"] = ["synthetic", "reference_validation_pilot"]
    trainer = _trainer()
    trainer.allow_reference_validation = True
    trainer.train_step(batch)
