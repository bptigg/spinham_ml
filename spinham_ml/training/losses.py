"""Masked, scale-normalized losses for heterogeneous physical targets."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

try:
    import torch
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError(
        "training.losses requires the optional 'ml' dependencies"
    ) from exc

from spinham_ml.compatibility import require_exact_version


class TrainingDataError(ValueError):
    """Raised when target scaling or loss data violate the training contract."""


@dataclass(frozen=True)
class TargetSpec:
    """Describe one model target and its availability masks."""

    global_mask: str
    atom_mask: str | None = None
    prior: str | None = None
    prior_available: str | None = None
    auxiliary_convention: str | None = None


TARGET_SPECS: Mapping[str, TargetSpec] = {
    "zfs_D_matrix": TargetSpec(
        "mask_zfs", prior="zfs_D_matrix_low", prior_available="available_zfs_low"
    ),
    "zfs_D_ss": TargetSpec(
        "mask_zfs_ss",
        prior="zfs_D_ss_low",
        prior_available="available_zfs_ss_low",
    ),
    "hyperfine_elec": TargetSpec(
        "mask_hyperfine",
        atom_mask="mask_hyperfine_atoms",
        prior="hyperfine_elec_low",
        prior_available="available_hyperfine_low",
    ),
    "hyperfine_eigenvalues": TargetSpec(
        "mask_hyperfine_eigenvalues",
        atom_mask="mask_hyperfine_eigenvalues_atoms",
        auxiliary_convention="nuclear_decoupled",
    ),
    "efg_V_matrix": TargetSpec(
        "mask_efg",
        atom_mask="mask_efg_atoms",
        prior="efg_V_matrix_low",
        prior_available="available_efg_low",
    ),
    "spin_strain_M": TargetSpec("mask_strain"),
}


@dataclass(frozen=True)
class TargetScales:
    """Training-only RMS scales used to normalize physical errors."""

    values: Mapping[str, float]
    source: str = "training"
    schema_version: int = 2

    def __post_init__(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != 2:
            raise TrainingDataError(
                f"unsupported target-scale version {self.schema_version!r}; "
                "expected 2. Refit target scales and re-export the checkpoint."
            )
        normalized: dict[str, float] = {}
        for name, value in self.values.items():
            scale = float(value)
            if name not in TARGET_SPECS:
                raise TrainingDataError(f"unknown target scale {name!r}")
            if not torch.isfinite(torch.tensor(scale)) or scale <= 0.0:
                raise TrainingDataError(f"target scale {name!r} must be positive")
            normalized[name] = scale
        object.__setattr__(self, "values", normalized)
        if self.source != "training":
            raise TrainingDataError("target scales must be computed from training data")

    @classmethod
    def fit(
        cls,
        batches: Iterable[Mapping[str, Any]],
        *,
        tasks: Sequence[str] = (
            "zfs_D_matrix",
            "zfs_D_ss",
            "hyperfine_elec",
            "efg_V_matrix",
            "spin_strain_M",
        ),
        epsilon: float = 1e-12,
    ) -> TargetScales:
        """Fit per-target RMS scales using only valid training labels."""
        if epsilon <= 0.0:
            raise TrainingDataError("scale epsilon must be positive")
        unknown = set(tasks) - set(TARGET_SPECS)
        if unknown:
            raise TrainingDataError(f"unknown loss tasks: {sorted(unknown)}")
        sums = dict.fromkeys(tasks, 0.0)
        counts = dict.fromkeys(tasks, 0)
        for batch in batches:
            for task in tasks:
                target, valid = _target_and_valid_mask(batch, task)
                if not valid.any():
                    continue
                valid = torch.broadcast_to(valid, target.shape)
                selected = target.to(dtype=torch.float64)[valid]
                if not torch.isfinite(selected).all():
                    raise TrainingDataError(f"{task} contains non-finite labels")
                sums[task] += float(selected.square().sum().item())
                counts[task] += selected.numel()
        return cls(
            {
                task: max((sums[task] / counts[task]) ** 0.5, epsilon)
                for task in tasks
                if counts[task] > 0
            }
        )

    def tensor(self, task: str, *, reference: torch.Tensor) -> torch.Tensor:
        """Return one task scale on a prediction's dtype and device."""
        try:
            value = self.values[task]
        except KeyError as exc:
            raise TrainingDataError(f"missing target scale for {task!r}") from exc
        return torch.as_tensor(value, dtype=reference.dtype, device=reference.device)

    def to_dict(self) -> dict[str, Any]:
        """Return a checkpoint-safe representation."""
        return {
            "values": dict(self.values),
            "source": self.source,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> TargetScales:
        """Restore scales from a checkpoint payload."""
        if value.get("source") != "training":
            raise TrainingDataError("checkpoint target scales are not train-only")
        schema_version = value.get("schema_version")
        try:
            require_exact_version(
                "target-scale",
                schema_version,
                2,
                "Refit target scales and re-export the checkpoint.",
            )
        except ValueError as exc:
            raise TrainingDataError(str(exc)) from exc
        return cls(
            values=dict(value["values"]),
            schema_version=schema_version,
        )


@dataclass(frozen=True)
class LossResult:
    """One aggregate loss and its active per-task contributions."""

    total: torch.Tensor
    tasks: Mapping[str, torch.Tensor]
    records: Mapping[str, int]


class MultiTaskLoss(torch.nn.Module):
    """Record-balanced masked Huber loss with optional residual supervision."""

    def __init__(
        self,
        scales: TargetScales | Mapping[str, Any] | None,
        *,
        tasks: Sequence[str] = (
            "zfs_D_matrix",
            "zfs_D_ss",
            "hyperfine_elec",
            "efg_V_matrix",
            "spin_strain_M",
        ),
        weights: Mapping[str, float] | None = None,
        delta: float = 1.0,
        residual_tasks: Iterable[str] = (),
    ) -> None:
        super().__init__()
        if not tasks:
            raise TrainingDataError("at least one loss task is required")
        unknown = set(tasks) - set(TARGET_SPECS)
        if unknown:
            raise TrainingDataError(f"unknown loss tasks: {sorted(unknown)}")
        if delta <= 0.0:
            raise TrainingDataError("Huber delta must be positive")
        self.scales = (
            TargetScales.from_dict(scales)
            if isinstance(scales, Mapping)
            else scales
        )
        self.tasks = tuple(dict.fromkeys(tasks))
        if weights is None:
            weights = dict.fromkeys(self.tasks, 1.0)
        unknown_weights = set(weights) - set(self.tasks)
        if unknown_weights:
            raise TrainingDataError(
                f"weights contain inactive tasks: {sorted(unknown_weights)}"
            )
        self.weights = {
            task: float(weights.get(task, 1.0))
            for task in self.tasks
        }
        if any(
            not torch.isfinite(torch.tensor(value)) or value <= 0.0
            for value in self.weights.values()
        ):
            raise TrainingDataError("task weights must be positive and finite")
        residual = set(residual_tasks)
        unsupported = residual - {
            task
            for task, spec in TARGET_SPECS.items()
            if spec.prior is not None
        }
        if unsupported:
            raise TrainingDataError(
                f"tasks without a residual prior cannot be residual: "
                f"{sorted(unsupported)}"
            )
        self.residual_tasks = residual & set(self.tasks)
        self.delta = float(delta)

    def forward(
        self,
        predictions: Mapping[str, torch.Tensor],
        batch: Mapping[str, Any],
    ) -> torch.Tensor:
        """Return the aggregate differentiable multi-task loss."""
        return self.compute(predictions, batch).total

    def compute(
        self,
        predictions: Mapping[str, torch.Tensor],
        batch: Mapping[str, Any],
    ) -> LossResult:
        """Compute per-task and aggregate losses with valid-label isolation."""
        if self.scales is None:
            raise TrainingDataError(
                "target scales must be fitted from the training loader first"
            )
        task_losses: dict[str, torch.Tensor] = {}
        record_counts: dict[str, int] = {}
        reference = _prediction_reference(predictions)
        for task in self.tasks:
            if task not in predictions:
                if task == "hyperfine_eigenvalues":
                    raise TrainingDataError(
                        "hyperfine_eigenvalues is an auxiliary task and requires "
                        "an explicitly convention-matched prediction"
                    )
                raise TrainingDataError(f"prediction is missing task {task!r}")
            prediction = predictions[task]
            target, valid = _target_and_valid_mask(batch, task)
            prediction, target, valid = _validate_prediction_shape(
                task, prediction, target, valid
            )
            if not valid.any():
                continue
            if task in self.residual_tasks:
                prediction, target, valid = self._residual_delta(
                    task,
                    prediction,
                    target,
                    valid,
                    batch,
                    prior_keep=predictions.get("prior_keep"),
                )
                if not valid.any():
                    continue
            safe_prediction = torch.where(
                valid, prediction, torch.zeros_like(prediction)
            )
            safe_target = torch.where(
                valid, target, torch.zeros_like(target)
            )
            element_loss = torch.nn.functional.huber_loss(
                (safe_prediction - safe_target) / self.scales.tensor(
                    task, reference=prediction
                ),
                torch.zeros_like(safe_prediction),
                reduction="none",
                delta=self.delta,
            )
            task_loss, count = _record_mean(task, element_loss, valid, batch)
            task_losses[task] = task_loss
            record_counts[task] = count
        if not task_losses:
            return LossResult(reference.sum() * 0.0, {}, {})
        weighted = sum(
            task_losses[task] * self.weights[task] for task in task_losses
        )
        weight_sum = sum(self.weights[task] for task in task_losses)
        return LossResult(weighted / weight_sum, task_losses, record_counts)

    @staticmethod
    def _residual_delta(
        task: str,
        prediction: torch.Tensor,
        target: torch.Tensor,
        valid: torch.Tensor,
        batch: Mapping[str, Any],
        *,
        prior_keep: torch.Tensor | None,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        spec = TARGET_SPECS[task]
        if spec.prior is None or spec.prior_available is None:
            raise TrainingDataError(f"{task} has no compatible residual prior")
        if spec.prior not in batch or spec.prior_available not in batch:
            raise TrainingDataError(
                f"residual task {task!r} requires its low-fidelity prior"
            )
        prior = torch.as_tensor(
            batch[spec.prior],
            dtype=prediction.dtype,
            device=prediction.device,
        )
        if prior.shape != prediction.shape:
            raise TrainingDataError(
                f"residual prior {spec.prior!r} must have shape "
                f"{tuple(prediction.shape)}"
            )
        graph_batch = _graph_batch(batch, prediction)
        availability = torch.as_tensor(
            batch[spec.prior_available],
            dtype=torch.bool,
            device=prediction.device,
        ).reshape(-1)
        batch_size = _batch_size(batch, graph_batch)
        if availability.numel() != batch_size:
            raise TrainingDataError(
                f"{spec.prior_available} must have one value per record"
            )
        kept = predictions_keep(
            batch,
            batch_size,
            prediction.device,
            prior_keep=prior_keep,
        )
        prior_valid = availability & kept
        residual_valid = _expand_trailing(
            prior_valid[graph_batch] if spec.atom_mask else prior_valid,
            valid.ndim,
        )
        residual_valid = torch.broadcast_to(residual_valid, valid.shape)
        return (
            torch.where(residual_valid, prediction - prior, prediction),
            torch.where(residual_valid, target - prior, target),
            valid,
        )


def _prediction_reference(
    predictions: Mapping[str, torch.Tensor],
) -> torch.Tensor:
    for value in predictions.values():
        if isinstance(value, torch.Tensor):
            return value
    raise TrainingDataError("at least one tensor prediction is required")


def _target_and_valid_mask(
    batch: Mapping[str, Any],
    task: str,
) -> tuple[torch.Tensor, torch.Tensor]:
    spec = TARGET_SPECS[task]
    if task not in batch or spec.global_mask not in batch:
        raise TrainingDataError(
            f"batch must include target {task!r} and mask {spec.global_mask!r}"
        )
    target = torch.as_tensor(batch[task])
    graph_batch = _graph_batch(batch, target)
    global_valid = torch.as_tensor(
        batch[spec.global_mask], dtype=torch.bool, device=target.device
    ).reshape(-1)
    batch_size = _batch_size(batch, graph_batch)
    if global_valid.numel() != batch_size:
        raise TrainingDataError(
            f"{spec.global_mask} must have one value per record"
        )
    if spec.auxiliary_convention is not None:
        conventions = batch.get("hyperfine_convention")
        if conventions is None:
            raise TrainingDataError(
                "hyperfine eigenvalue training requires per-record "
                "hyperfine_convention metadata"
            )
        conventions = list(conventions) if isinstance(conventions, Sequence) else [
            conventions
        ]
        convention_valid = torch.as_tensor(
            [value == spec.auxiliary_convention for value in conventions],
            dtype=torch.bool,
            device=target.device,
        )
        if convention_valid.numel() != batch_size:
            raise TrainingDataError(
                "hyperfine_convention must have one value per record"
            )
        global_valid = global_valid & convention_valid
    if spec.atom_mask is None:
        return target, _expand_trailing(global_valid, target.ndim)
    if spec.atom_mask not in batch:
        raise TrainingDataError(f"batch is missing atom mask {spec.atom_mask!r}")
    atom_valid = torch.as_tensor(
        batch[spec.atom_mask], dtype=torch.bool, device=target.device
    ).reshape(-1)
    if atom_valid.numel() != target.shape[0]:
        raise TrainingDataError(
            f"{spec.atom_mask} must contain one value per node"
        )
    valid_nodes = atom_valid & global_valid[graph_batch]
    return target, _expand_trailing(valid_nodes, target.ndim)


def _validate_prediction_shape(
    task: str,
    prediction: torch.Tensor,
    target: torch.Tensor,
    valid: torch.Tensor,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    prediction = torch.as_tensor(prediction)
    target = torch.as_tensor(
        target, dtype=prediction.dtype, device=prediction.device
    )
    valid = torch.as_tensor(valid, dtype=torch.bool, device=prediction.device)
    if prediction.shape != target.shape:
        raise TrainingDataError(
            f"{task} prediction shape {tuple(prediction.shape)} does not match "
            f"target shape {tuple(target.shape)}"
        )
    if valid.shape != prediction.shape:
        valid = torch.broadcast_to(valid, prediction.shape)
    return prediction, target, valid


def _record_mean(
    task: str,
    element_loss: torch.Tensor,
    valid: torch.Tensor,
    batch: Mapping[str, Any],
) -> tuple[torch.Tensor, int]:
    if TARGET_SPECS[task].atom_mask is None:
        values = element_loss.flatten(start_dim=1)
        records = valid.flatten(start_dim=1).any(dim=1)
        count = int(records.sum().item())
        if count == 0:
            return element_loss.sum() * 0.0, 0
        counts = valid.flatten(start_dim=1).sum(dim=1)
        per_record = values.sum(dim=1) / counts.clamp_min(1)
        return per_record[records].mean(), count

    graph_batch = _graph_batch(batch, element_loss)
    node_values = element_loss.flatten(start_dim=1).sum(dim=1)
    node_counts = valid.flatten(start_dim=1).sum(dim=1)
    node_valid = node_counts > 0
    per_node = torch.where(
        node_valid,
        node_values / node_counts.clamp_min(1),
        torch.zeros_like(node_values),
    )
    batch_size = _batch_size(batch, graph_batch)
    per_record_sum = torch.zeros(
        batch_size, dtype=element_loss.dtype, device=element_loss.device
    ).index_add(0, graph_batch[node_valid], per_node[node_valid])
    per_record_count = torch.zeros(
        batch_size, dtype=torch.long, device=element_loss.device
    ).index_add(
        0,
        graph_batch[node_valid],
        torch.ones_like(graph_batch[node_valid]),
    )
    active = per_record_count > 0
    count = int(active.sum().item())
    if count == 0:
        return element_loss.sum() * 0.0, 0
    means = per_record_sum[active] / per_record_count[active]
    return means.mean(), count


def predictions_keep(
    batch: Mapping[str, Any],
    batch_size: int,
    device: torch.device,
    *,
    prior_keep: torch.Tensor | None = None,
) -> torch.Tensor:
    """Return model prior retention, defaulting to one for all records."""
    value = prior_keep if prior_keep is not None else batch.get("prior_keep")
    if value is None:
        return torch.ones(batch_size, dtype=torch.bool, device=device)
    value = torch.as_tensor(
        value, dtype=torch.bool, device=device
    ).reshape(-1)
    if value.numel() != batch_size:
        raise TrainingDataError("prior_keep must have one value per record")
    return value


def _graph_batch(
    batch: Mapping[str, Any],
    target: torch.Tensor,
) -> torch.Tensor:
    if "batch" in batch:
        graph_batch = torch.as_tensor(
            batch["batch"], dtype=torch.long, device=target.device
        ).reshape(-1)
        return graph_batch
    return torch.zeros(target.shape[0], dtype=torch.long, device=target.device)


def _batch_size(batch: Mapping[str, Any], graph_batch: torch.Tensor) -> int:
    if "record_id" in batch:
        records = batch["record_id"]
        return len(records) if isinstance(records, (list, tuple)) else 1
    if graph_batch.numel() == 0:
        raise TrainingDataError("cannot infer batch size without records or atoms")
    return int(graph_batch.max().item()) + 1


def _expand_trailing(mask: torch.Tensor, dimensions: int) -> torch.Tensor:
    return mask.reshape(*mask.shape, *((1,) * (dimensions - mask.ndim)))
