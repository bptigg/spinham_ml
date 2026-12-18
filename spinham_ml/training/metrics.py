"""Physical-unit multi-task and ensemble calibration metrics."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist
from typing import Any

try:
    import torch
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError(
        "training.metrics requires the optional 'ml' dependencies"
    ) from exc

from spinham_ml.physics import (
    ELEMENTARY_CHARGE_C,
    MILLIBARN_M2,
    PLANCK_CONSTANT_J_S,
)
from spinham_ml.training.losses import (
    TARGET_SPECS,
    TrainingDataError,
    _target_and_valid_mask,
)


@dataclass(frozen=True)
class MetricGroup:
    """Physical-error summaries for one prediction group."""

    name: str
    tasks: Mapping[str, Mapping[str, float | str]]


@dataclass(frozen=True)
class EnsembleMetrics:
    """Ensemble error, sharpness, likelihood, and calibration summaries."""

    mean: torch.Tensor
    variance: torch.Tensor
    mae: float
    rmse: float
    negative_log_likelihood: float
    coverage: float
    expected_coverage: float
    calibration_error: float
    valid_values: int


def compute_physical_metrics(
    predictions: Mapping[str, torch.Tensor],
    batch: Mapping[str, Any],
    *,
    tasks: Sequence[str] = (
        "zfs_D_matrix",
        "hyperfine_elec",
        "efg_V_matrix",
        "spin_strain_M",
    ),
    group_by: Sequence[str] = ("source", "host", "fidelity"),
    quadrupole_moment_mb: torch.Tensor | Sequence[float] | None = None,
) -> dict[str, Any]:
    """Compute unnormalized MAE/RMSE, tensor norms, and scalar metrics."""
    unknown = set(tasks) - set(TARGET_SPECS)
    if unknown:
        raise TrainingDataError(f"unknown metric tasks: {sorted(unknown)}")
    quadrupole_moment_mb = (
        batch.get("quadrupole_moment_mb")
        if quadrupole_moment_mb is None
        else quadrupole_moment_mb
    )
    all_metrics = _task_metrics(
        predictions,
        batch,
        tasks,
        selection=None,
        quadrupole_moment_mb=quadrupole_moment_mb,
    )
    groups: dict[str, list[MetricGroup]] = {}
    for field in group_by:
        labels = _metadata_labels(batch, field)
        values = []
        for label in sorted(set(labels)):
            selection = torch.as_tensor(
                [value == label for value in labels],
                dtype=torch.bool,
                device=_prediction_device(predictions),
            )
            values.append(
                MetricGroup(
                    label,
                    _task_metrics(
                        predictions,
                        batch,
                        tasks,
                        selection=selection,
                        quadrupole_moment_mb=quadrupole_moment_mb,
                    ),
                )
            )
        groups[field] = values
    return {"all": all_metrics, "groups": groups}


def compute_ensemble_metrics(
    predictions: Sequence[Mapping[str, torch.Tensor]],
    batch: Mapping[str, Any],
    *,
    task: str,
    confidence: float = 0.9,
) -> EnsembleMetrics:
    """Evaluate one ensemble against a canonical target and normal calibration."""
    if not predictions:
        raise TrainingDataError("ensemble predictions cannot be empty")
    if len(predictions) < 2:
        raise TrainingDataError("ensemble calibration requires at least two models")
    if not 0.0 < confidence < 1.0:
        raise TrainingDataError("confidence must be strictly between zero and one")
    stacks = []
    for prediction in predictions:
        if task not in prediction:
            raise TrainingDataError(f"ensemble prediction is missing {task!r}")
        stacks.append(torch.as_tensor(prediction[task]))
    if any(stack.shape != stacks[0].shape for stack in stacks):
        raise TrainingDataError("ensemble predictions must have identical shapes")
    ensemble = torch.stack(stacks, dim=0)
    mean = ensemble.mean(dim=0)
    variance = ensemble.var(dim=0, unbiased=True)
    target, valid = _target_and_valid_mask(batch, task)
    target = torch.as_tensor(target, dtype=mean.dtype, device=mean.device)
    valid = torch.as_tensor(valid, device=mean.device)
    if mean.shape != target.shape:
        raise TrainingDataError("ensemble mean shape does not match its target")
    if valid.shape != mean.shape:
        valid = torch.broadcast_to(valid, mean.shape)
    if not valid.any():
        raise TrainingDataError("ensemble has no valid labels to evaluate")
    error = (mean - target)[valid]
    variances = variance[valid]
    epsilon = torch.finfo(mean.dtype).eps
    standard_error = torch.sqrt(variances + epsilon)
    abs_error = error.abs()
    mae = float(abs_error.mean().item())
    rmse = float(error.square().mean().sqrt().item())
    log_variance = torch.log(variances + epsilon)
    nll = float(
        (
            0.5
            * (
                math.log(2.0 * math.pi)
                + log_variance
                + error.square() / (variances + epsilon)
            )
        )
        .mean()
        .item()
    )
    normal_quantile = _normal_quantile(confidence)
    coverage = float((abs_error <= normal_quantile * standard_error).float().mean())
    calibration_error = abs(coverage - confidence)
    return EnsembleMetrics(
        mean=mean,
        variance=variance,
        mae=mae,
        rmse=rmse,
        negative_log_likelihood=nll,
        coverage=coverage,
        expected_coverage=confidence,
        calibration_error=calibration_error,
        valid_values=int(valid.sum().item()),
    )


def _task_metrics(
    predictions: Mapping[str, torch.Tensor],
    batch: Mapping[str, Any],
    tasks: Sequence[str],
    *,
    selection: torch.Tensor | None,
    quadrupole_moment_mb: torch.Tensor | Sequence[float] | None,
) -> dict[str, Mapping[str, float | str]]:
    result: dict[str, Mapping[str, float | str]] = {}
    for task in tasks:
        if task not in predictions:
            if task == "hyperfine_eigenvalues":
                raise TrainingDataError(
                    "hyperfine eigenvalues require an explicit auxiliary "
                    "prediction"
                )
            raise TrainingDataError(f"prediction is missing metric task {task!r}")
        prediction = torch.as_tensor(predictions[task])
        target, valid = _target_and_valid_mask(batch, task)
        target = torch.as_tensor(
            target, dtype=prediction.dtype, device=prediction.device
        )
        valid = torch.as_tensor(valid, device=prediction.device)
        if prediction.shape != target.shape:
            raise TrainingDataError(
                f"{task} prediction and target shapes differ"
            )
        valid = _apply_record_selection(valid, batch, task, selection)
        if valid.shape != prediction.shape:
            valid = torch.broadcast_to(valid, prediction.shape)
        if not valid.any():
            continue
        error = (prediction - target)[valid]
        summary: dict[str, float | str] = {
            "mae": float(error.abs().mean().item()),
            "rmse": float(error.square().mean().sqrt().item()),
            "valid_values": int(valid.sum().item()),
        }
        frobenius = _frobenius_metrics(prediction, target, valid)
        summary.update(frobenius)
        scalars = _scalar_metrics(
            task,
            prediction,
            target,
            valid,
            quadrupole_moment_mb=quadrupole_moment_mb,
        )
        summary.update(scalars)
        result[task] = summary
    return result


def _frobenius_metrics(
    prediction: torch.Tensor,
    target: torch.Tensor,
    valid: torch.Tensor,
) -> dict[str, float | str]:
    if prediction.ndim < 3 or prediction.shape[-2:] != (3, 3):
        return {}
    component_valid = valid.flatten(start_dim=1).all(dim=1)
    if not component_valid.any():
        return {}
    error = prediction - target
    norms = torch.linalg.vector_norm(
        error.flatten(start_dim=prediction.ndim - 2), dim=-1
    )
    return {
        "frobenius_rmse": float(
            norms[component_valid].square().mean().sqrt().item()
        )
    }


def _scalar_metrics(
    task: str,
    prediction: torch.Tensor,
    target: torch.Tensor,
    valid: torch.Tensor,
    *,
    quadrupole_moment_mb: torch.Tensor | Sequence[float] | None,
) -> dict[str, float | str]:
    if task not in {"zfs_D_matrix", "zfs_D_ss", "efg_V_matrix"}:
        return {}
    complete = valid.flatten(start_dim=valid.ndim - 2).all(dim=-1)
    if not complete.any():
        return {}
    predicted_values = torch.linalg.eigvalsh(prediction[complete])
    target_values = torch.linalg.eigvalsh(target[complete])
    result: dict[str, float | str] = {}
    if task in {"zfs_D_matrix", "zfs_D_ss"}:
        predicted_d, predicted_e = _zfs_scalars(predicted_values)
        target_d, target_e = _zfs_scalars(target_values)
        d_key, e_key = ("D_SS", "E_SS") if task == "zfs_D_ss" else ("D", "E")
        result.update(_scalar_pair_metrics(d_key, predicted_d, target_d))
        result.update(_scalar_pair_metrics(e_key, predicted_e, target_e))
        return result
    if quadrupole_moment_mb is None:
        result["Q_scalar_status"] = (
            "unavailable_missing_quadrupole_moment_mb"
        )
        return result
    moments = torch.as_tensor(
        quadrupole_moment_mb, dtype=prediction.dtype, device=prediction.device
    ).reshape(-1)
    if moments.numel() != prediction.shape[0]:
        raise TrainingDataError(
            "quadrupole_moment_mb must contain one value per EFG node"
        )
    moments = moments[complete]
    prediction_vzz = _principal_vzz(predicted_values)
    target_vzz = _principal_vzz(target_values)
    factor = (
        ELEMENTARY_CHARGE_C
        * MILLIBARN_M2
        / PLANCK_CONSTANT_J_S
        / 1e6
    )
    return _scalar_pair_metrics(
        "Q_scalar",
        prediction_vzz * moments * factor,
        target_vzz * moments * factor,
    )


def _zfs_scalars(
    eigenvalues: torch.Tensor,
) -> tuple[torch.Tensor, torch.Tensor]:
    maximum = eigenvalues.abs().max(dim=-1).values
    candidates = torch.isclose(
        eigenvalues.abs(), maximum.unsqueeze(-1), rtol=1e-7, atol=1e-8
    )
    candidate_values = torch.where(
        candidates, eigenvalues, -torch.inf
    )
    z_index = candidate_values.argmax(dim=-1)
    mask = torch.arange(3, device=eigenvalues.device).unsqueeze(0) != z_index[:, None]
    remaining = eigenvalues[mask].reshape(-1, 2).sort(dim=-1, descending=True).values
    z_value = eigenvalues.gather(1, z_index.unsqueeze(-1)).squeeze(-1)
    return z_value - 0.5 * remaining.sum(-1), 0.5 * (
        remaining[:, 0] - remaining[:, 1]
    )


def _principal_vzz(eigenvalues: torch.Tensor) -> torch.Tensor:
    return eigenvalues.gather(
        1, eigenvalues.abs().argmax(dim=-1).unsqueeze(-1)
    ).squeeze(-1)


def _scalar_pair_metrics(
    name: str,
    prediction: torch.Tensor,
    target: torch.Tensor,
) -> dict[str, float]:
    error = prediction - target
    return {
        f"{name}_mae": float(error.abs().mean().item()),
        f"{name}_rmse": float(error.square().mean().sqrt().item()),
    }


def _apply_record_selection(
    valid: torch.Tensor,
    batch: Mapping[str, Any],
    task: str,
    selection: torch.Tensor | None,
) -> torch.Tensor:
    if selection is None:
        return valid
    if TARGET_SPECS[task].atom_mask is None:
        expanded = selection.reshape(*selection.shape, *(
            (1,) * (valid.ndim - selection.ndim)
        ))
        return valid & expanded
    graph = torch.as_tensor(
        batch.get("batch", torch.zeros(valid.shape[0], dtype=torch.long)),
        dtype=torch.long,
        device=valid.device,
    ).reshape(-1)
    if selection.numel() != int(graph.max().item()) + 1:
        raise TrainingDataError("metric group selection has the wrong batch size")
    return valid & selection[graph].reshape(
        *selection[graph].shape, *((1,) * (valid.ndim - 1))
    )


def _metadata_labels(batch: Mapping[str, Any], field: str) -> list[str]:
    values = batch.get(field)
    records = batch.get("record_id")
    if values is None:
        if records is not None:
            return ["unknown"] * (
                len(records) if isinstance(records, (list, tuple)) else 1
            )
        raise TrainingDataError(f"cannot group metrics by missing field {field!r}")
    return (
        [str(value) for value in values]
        if isinstance(values, (list, tuple))
        else [str(values)]
    )


def _prediction_device(
    predictions: Mapping[str, torch.Tensor],
) -> torch.device:
    for value in predictions.values():
        if isinstance(value, torch.Tensor):
            return value.device
    raise TrainingDataError("predictions must contain at least one tensor")


def _normal_quantile(confidence: float) -> float:
    probability = 0.5 + 0.5 * confidence
    return NormalDist().inv_cdf(probability)
