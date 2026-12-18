"""Deterministic curriculum training and fault-tolerant checkpoints."""

from __future__ import annotations

import os
import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any

try:
    import torch
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError(
        "training.trainer requires the optional 'ml' dependencies"
    ) from exc

from spinham_ml.compatibility import require_exact_version
from spinham_ml.data.storage import REFERENCE_VALIDATION_CORPUS_TYPE
from spinham_ml.schema import SCHEMA_VERSION
from spinham_ml.training.losses import MultiTaskLoss, TargetScales
from spinham_ml.training.metrics import compute_physical_metrics

CHECKPOINT_VERSION = 1


class TrainingError(RuntimeError):
    """Raised for invalid trainer or checkpoint state."""


class CurriculumStage(str, Enum):
    """Phase-1 curriculum stages defined by the implementation plan."""

    STAGE_1A = "1A"
    STAGE_1B = "1B"
    STAGE_1C = "1C"


@dataclass(frozen=True)
class TrainingConfig:
    """Serializable trainer and curriculum policy."""

    stage: CurriculumStage = CurriculumStage.STAGE_1A
    seed: int = 0
    learning_rate: float = 3e-4
    weight_decay: float = 0.0
    max_epochs: int = 1
    gradient_clip_norm: float | None = 1.0
    device: str = "auto"
    amp: str = "auto"
    checkpoint_every: int = 1
    modality_dropout: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", CurriculumStage(self.stage))
        if not 0 <= self.seed < 2**63:
            raise TrainingError("seed must be a non-negative 63-bit integer")
        if self.learning_rate <= 0.0 or self.weight_decay < 0.0:
            raise TrainingError("optimizer rates must be non-negative")
        if self.max_epochs < 1 or self.checkpoint_every < 1:
            raise TrainingError("epoch and checkpoint counts must be positive")
        if (
            self.gradient_clip_norm is not None
            and self.gradient_clip_norm <= 0.0
        ):
            raise TrainingError("gradient clip norm must be positive")
        if self.device not in {"auto", "cpu", "cuda"}:
            raise TrainingError("device must be 'auto', 'cpu', or 'cuda'")
        if self.amp not in {"off", "on", "auto"}:
            raise TrainingError("amp must be 'off', 'on', or 'auto'")
        if (
            self.modality_dropout is not None
            and not 0.0 <= self.modality_dropout <= 1.0
        ):
            raise TrainingError("modality_dropout must be in [0, 1]")

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["stage"] = self.stage.value
        return value


class SpinHamTrainer:
    """Train one model without hiding masks, conventions, or checkpoint state."""

    def __init__(
        self,
        model: torch.nn.Module,
        loss: MultiTaskLoss,
        config: TrainingConfig | Mapping[str, Any],
        *,
        optimizer: torch.optim.Optimizer | None = None,
        allow_reference_validation: bool = False,
    ) -> None:
        self.allow_reference_validation = bool(allow_reference_validation)
        self.config = (
            TrainingConfig(**dict(config))
            if isinstance(config, Mapping)
            else config
        )
        self.model = model
        self.loss = loss
        self.device = _select_device(self.config.device)
        self.model.to(self.device)
        if self.config.modality_dropout is not None:
            fusion = getattr(model, "fusion", None)
            if fusion is None or not hasattr(fusion, "modality_dropout"):
                raise TrainingError(
                    "modality_dropout override requires a model with "
                    "MultiFidelityFusion"
                )
            fusion.modality_dropout = self.config.modality_dropout
        self.optimizer = optimizer or torch.optim.AdamW(
            self.model.parameters(),
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay,
        )
        self.epoch = 0
        self.global_step = 0
        self.amp_enabled = _amp_enabled(self.config.amp, self.device)
        self.scaler = torch.amp.GradScaler(
            "cuda", enabled=self.amp_enabled
        )
        self._sync_prior_scales()
        seed_everything(
            self.config.seed, include_cuda=self.device.type == "cuda"
        )

    @property
    def geometry_only(self) -> bool:
        return self.config.stage is CurriculumStage.STAGE_1A

    def fit_scales(self, training_batches: Iterable[Mapping[str, Any]]) -> None:
        """Fit missing scales from a caller-provided training-only iterable."""
        if self.loss.scales is not None:
            raise TrainingError(
                "target scales already exist; load or replace them explicitly"
            )
        training_batches = [
            self._guard_reference_validation(batch) for batch in training_batches
        ]
        self.loss.scales = TargetScales.fit(
            training_batches, tasks=self.loss.tasks
        )
        self._sync_prior_scales()

    def _guard_reference_validation(
        self, batch: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        """Refuse NV- reference-validation records in any training batch."""
        if self.allow_reference_validation:
            return batch
        values = batch.get("corpus_type")
        if values is None:
            return batch
        if isinstance(values, str):
            values = [values]
        flagged = [
            index
            for index, value in enumerate(values)
            if str(value) == REFERENCE_VALIDATION_CORPUS_TYPE
        ]
        if flagged:
            raise TrainingError(
                f"batch positions {flagged} hold reference_validation_pilot "
                "records, which cannot be trained on in a non-held-out split; "
                "pass allow_reference_validation=True to override"
            )
        return batch

    def train_step(
        self,
        batch: Mapping[str, Any],
    ) -> tuple[float, Mapping[str, float], Mapping[str, int]]:
        """Run one clipped optimizer step and return detached loss summaries."""
        if self.loss.scales is None:
            raise TrainingError(
                "target scales are required; fit_scales on training data first"
            )
        self._guard_reference_validation(batch)
        moved = _move_batch(batch, self.device)
        self.model.train()
        self.optimizer.zero_grad(set_to_none=True)
        with torch.autocast(
            device_type=self.device.type,
            dtype=torch.float16 if self.device.type == "cuda" else torch.bfloat16,
            enabled=self.amp_enabled,
        ):
            predictions = self.model(moved, geometry_only=self.geometry_only)
            result = self.loss.compute(
                {**predictions, "prior_keep": predictions["prior_keep"]},
                moved,
            )
        if result.total.requires_grad:
            self.scaler.scale(result.total).backward()
            self.scaler.unscale_(self.optimizer)
            if self.config.gradient_clip_norm is not None:
                torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(), self.config.gradient_clip_norm
                )
            self.scaler.step(self.optimizer)
            self.scaler.update()
        self.global_step += 1
        return (
            float(result.total.detach().item()),
            {
                name: float(value.detach().item())
                for name, value in result.tasks.items()
            },
            dict(result.records),
        )

    def fit(
        self,
        training_batches: Iterable[Mapping[str, Any]],
        *,
        validation_batches: Iterable[Mapping[str, Any]] | None = None,
        epochs: int | None = None,
        checkpoint_dir: str | os.PathLike[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Train on reusable iterables, optionally evaluating each epoch."""
        epoch_count = epochs or self.config.max_epochs
        if epoch_count < 1:
            raise TrainingError("epochs must be positive")
        if self.loss.scales is None:
            raise TrainingError(
                "target scales are required before fit; call fit_scales on "
                "training data"
            )
        history: list[dict[str, Any]] = []
        for _ in range(epoch_count):
            self.epoch += 1
            task_sums: dict[str, float] = {}
            total = 0.0
            steps = 0
            for batch in training_batches:
                batch_total, task_values, _ = self.train_step(batch)
                total += batch_total
                steps += 1
                for task, value in task_values.items():
                    task_sums[task] = task_sums.get(task, 0.0) + value
            if steps == 0:
                raise TrainingError("training iterable produced no batches")
            epoch_result: dict[str, Any] = {
                "epoch": self.epoch,
                "loss": total / steps,
                "task_losses": {
                    task: value / steps for task, value in task_sums.items()
                },
            }
            if validation_batches is not None:
                epoch_result["validation"] = self.evaluate(validation_batches)
            history.append(epoch_result)
            if (
                checkpoint_dir is not None
                and self.epoch % self.config.checkpoint_every == 0
            ):
                self.save_checkpoint(
                    Path(checkpoint_dir) / f"epoch-{self.epoch:04d}.pt"
                )
        return history

    @torch.no_grad()
    def evaluate(
        self,
        batches: Iterable[Mapping[str, Any]],
    ) -> dict[str, Any]:
        """Return aggregate physical-unit validation metrics."""
        self.model.eval()
        collected_predictions: list[dict[str, torch.Tensor]] = []
        collected_batches: list[Mapping[str, Any]] = []
        for batch in batches:
            moved = _move_batch(batch, self.device)
            collected_predictions.append(
                self.model(moved, geometry_only=self.geometry_only)
            )
            collected_batches.append(moved)
        if not collected_predictions:
            raise TrainingError("validation iterable produced no batches")
        combined = _concatenate_predictions(collected_predictions)
        combined_batch = _concatenate_batches(collected_batches)
        return compute_physical_metrics(
            combined, combined_batch, tasks=self.loss.tasks
        )

    def save_checkpoint(self, path: str | os.PathLike[str]) -> Path:
        """Atomically persist model, optimizer, scales, configuration, and RNG."""
        if self.loss.scales is None:
            raise TrainingError("cannot checkpoint before training scales are fitted")
        checkpoint_path = Path(path)
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "checkpoint_version": CHECKPOINT_VERSION,
            "schema_version": SCHEMA_VERSION,
            "config": self.config.to_dict(),
            "model_config": _model_config(self.model),
            "model_state": self.model.state_dict(),
            "optimizer_state": self.optimizer.state_dict(),
            "scaler_state": self.scaler.state_dict(),
            "target_scales": self.loss.scales.to_dict(),
            "loss": {
                "tasks": self.loss.tasks,
                "weights": self.loss.weights,
                "delta": self.loss.delta,
                "residual_tasks": sorted(self.loss.residual_tasks),
            },
            "epoch": self.epoch,
            "global_step": self.global_step,
            "rng": _rng_state(self.device),
        }
        temporary = checkpoint_path.with_name(
            f".{checkpoint_path.name}.{os.getpid()}.tmp"
        )
        try:
            torch.save(payload, temporary)
            os.replace(temporary, checkpoint_path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return checkpoint_path

    def resume(self, path: str | os.PathLike[str]) -> None:
        """Strictly restore a compatible checkpoint and random state."""
        payload = torch.load(
            path, map_location=self.device, weights_only=False
        )
        try:
            require_exact_version(
                "checkpoint",
                payload.get("checkpoint_version"),
                CHECKPOINT_VERSION,
                "Re-export the checkpoint from a compatible training run.",
            )
            require_exact_version(
                "checkpoint schema",
                payload.get("schema_version"),
                SCHEMA_VERSION,
                "Migrate the training data and retrain or re-export "
                "the checkpoint.",
            )
        except ValueError as exc:
            raise TrainingError(str(exc)) from exc
        saved_config = payload.get("config", {})
        expected = self.config.to_dict()
        if saved_config != expected:
            raise TrainingError("checkpoint training configuration does not match")
        if payload.get("model_config") != _model_config(self.model):
            raise TrainingError("checkpoint model configuration does not match")
        saved_loss = payload.get("loss", {})
        expected_loss = {
            "tasks": self.loss.tasks,
            "weights": self.loss.weights,
            "delta": self.loss.delta,
            "residual_tasks": sorted(self.loss.residual_tasks),
        }
        if saved_loss != expected_loss:
            raise TrainingError("checkpoint loss configuration does not match")
        self.model.load_state_dict(payload["model_state"])
        self.optimizer.load_state_dict(payload["optimizer_state"])
        self.scaler.load_state_dict(payload["scaler_state"])
        self.loss.scales = TargetScales.from_dict(payload["target_scales"])
        self._sync_prior_scales()
        self.epoch = int(payload["epoch"])
        self.global_step = int(payload["global_step"])
        _restore_rng(payload["rng"], self.device)

    def _sync_prior_scales(self) -> None:
        if self.loss.scales is None:
            return
        setter = getattr(self.model, "set_target_scales", None)
        if setter is not None:
            setter(self.loss.scales.values)


def train_checkpoint_ensemble(
    model_factory: Callable[[], torch.nn.Module],
    loss_factory: Callable[[], MultiTaskLoss],
    *,
    train_batches: Sequence[Mapping[str, Any]],
    validation_batches: Sequence[Mapping[str, Any]] | None = None,
    config: TrainingConfig | Mapping[str, Any],
    seeds: Sequence[int] = (0, 1, 2, 3),
    checkpoint_dir: str | os.PathLike[str],
) -> tuple[Path, ...]:
    """Train four independent same-convention seeds by default."""
    base = (
        TrainingConfig(**dict(config))
        if isinstance(config, Mapping)
        else config
    )
    if not seeds:
        raise TrainingError("ensemble seeds cannot be empty")
    if len(set(seeds)) != len(seeds):
        raise TrainingError("ensemble seeds must be distinct")
    if base.stage is not CurriculumStage.STAGE_1C:
        raise TrainingError("checkpoint ensembles require curriculum stage 1C")
    checkpoint_root = Path(checkpoint_dir)
    paths = []
    for seed in seeds:
        run_config = TrainingConfig(
            **{**base.to_dict(), "seed": seed, "stage": base.stage.value}
        )
        seed_everything(
            seed,
            include_cuda=(
                base.device == "cuda"
                or (base.device == "auto" and torch.cuda.is_available())
            ),
        )
        model = model_factory()
        trainer = SpinHamTrainer(
            model,
            loss_factory(),
            run_config,
        )
        trainer.fit_scales(train_batches)
        run_dir = checkpoint_root / f"seed-{seed}"
        trainer.fit(
            train_batches,
            validation_batches=validation_batches,
            checkpoint_dir=run_dir,
        )
        paths.append(trainer.save_checkpoint(run_dir / "final.pt"))
    return tuple(paths)


def seed_everything(seed: int, *, include_cuda: bool = False) -> None:
    """Set Python and Torch RNGs for deterministic initialization and batches."""
    if not 0 <= seed < 2**63:
        raise TrainingError("seed must be a non-negative 63-bit integer")
    random.seed(seed)
    torch.manual_seed(seed)
    if include_cuda and torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _select_device(policy: str) -> torch.device:
    if policy == "cuda":
        if not torch.cuda.is_available():
            raise TrainingError("CUDA was requested but is unavailable")
        return torch.device("cuda")
    if policy == "auto" and torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def _amp_enabled(policy: str, device: torch.device) -> bool:
    if policy == "on" and device.type != "cuda":
        raise TrainingError("AMP requires a CUDA device in this trainer")
    return device.type == "cuda" and policy in {"auto", "on"}


def _move_batch(batch: Mapping[str, Any], device: torch.device) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in batch.items():
        result[key] = (
            value.to(device) if isinstance(value, torch.Tensor) else value
        )
    return result


def _concatenate_predictions(
    predictions: Sequence[Mapping[str, torch.Tensor]],
) -> dict[str, torch.Tensor]:
    keys = set(predictions[0])
    if any(set(value) != keys for value in predictions[1:]):
        raise TrainingError("validation predictions expose inconsistent tasks")
    result: dict[str, torch.Tensor] = {}
    for key in keys:
        first = predictions[0][key]
        if not isinstance(first, torch.Tensor):
            continue
        values = [prediction[key] for prediction in predictions]
        result[key] = torch.cat(values, dim=0)
    return result


def _concatenate_batches(
    batches: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    keys = set(batches[0])
    if any(set(value) != keys for value in batches[1:]):
        raise TrainingError("validation batches expose inconsistent fields")
    result: dict[str, Any] = {}
    metadata = {
        "record_id",
        "source",
        "fidelity",
        "group_id",
        "host",
        "hyperfine_convention",
        "corpus_type",
    }
    node_fields = {
        "atomic_numbers",
        "positions",
        "defect_offset",
        "defect_distance",
        "magmoms_low",
        "hyperfine_elec",
        "hyperfine_eigenvalues",
        "hyperfine_elec_low",
        "efg_V_matrix",
        "efg_V_matrix_low",
        "quadrupole_moment_mb",
        "mask_hyperfine_atoms",
        "mask_hyperfine_eigenvalues_atoms",
        "mask_efg_atoms",
    }
    global_fields = keys - metadata - node_fields - {
        "edge_index",
        "edge_vector",
        "edge_distance",
        "edge_shift",
        "batch",
        "num_nodes",
    }
    atom_offsets = []
    batch_offsets = []
    atom_total = 0
    record_total = 0
    for batch in batches:
        atom_offsets.append(atom_total)
        batch_offsets.append(record_total)
        atom_total += int(batch["atomic_numbers"].shape[0])
        records = batch.get("record_id")
        record_total += len(records) if isinstance(records, (list, tuple)) else 1
    for key in keys:
        values = [batch[key] for batch in batches]
        if key in metadata:
            result[key] = [
                item
                for value in values
                for item in (
                    value if isinstance(value, (list, tuple)) else [value]
                )
            ]
        elif key in node_fields or key in {
            "edge_vector",
            "edge_distance",
            "edge_shift",
        }:
            result[key] = torch.cat(values, dim=0)
        elif key == "edge_index":
            result[key] = torch.cat(
                [
                    value + atom_offset
                    for value, atom_offset in zip(
                        values, atom_offsets, strict=True
                    )
                ],
                dim=1,
            )
        elif key == "batch":
            result[key] = torch.cat(
                [
                    value + batch_offset
                    for value, batch_offset in zip(
                        values, batch_offsets, strict=True
                    )
                ],
                dim=0,
            )
        elif key == "num_nodes":
            result[key] = sum(int(value) for value in values)
        elif key in global_fields:
            if not all(isinstance(value, torch.Tensor) for value in values):
                result[key] = list(values)
            else:
                result[key] = torch.cat(values, dim=0)
        else:
            raise TrainingError(f"cannot concatenate validation field {key!r}")
    return result


def _rng_state(device: torch.device) -> dict[str, Any]:
    state: dict[str, Any] = {
        "python": random.getstate(),
        "torch": torch.random.get_rng_state(),
    }
    if device.type == "cuda" and torch.cuda.is_available():
        state["cuda"] = torch.cuda.get_rng_state_all()
    return state


def _restore_rng(state: Mapping[str, Any], device: torch.device) -> None:
    random.setstate(state["python"])
    torch.random.set_rng_state(state["torch"].cpu())
    if device.type == "cuda" and "cuda" in state:
        torch.cuda.set_rng_state_all(state["cuda"])


def _model_config(model: torch.nn.Module) -> dict[str, Any] | None:
    config = getattr(model, "config", None)
    if config is None:
        return None
    if is_dataclass(config):
        return asdict(config)
    if isinstance(config, Mapping):
        return dict(config)
    return None
