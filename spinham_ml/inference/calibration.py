"""Explicit, policy-parameterized ensemble norm calibration.

This module is offline calibration plumbing. It does not choose scientific
policy values and is not connected to active-learning job submission.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Literal

import numpy as np
import numpy.typing as npt

from spinham_ml.compatibility import version_error
from spinham_ml.schema import SCHEMA_VERSION

CALIBRATION_ARTIFACT_VERSION = 2
Reduction = Literal["frobenius", "max_valid_atom"]


class CalibrationError(ValueError):
    """Invalid calibration data, policy input, or artifact request."""


class CalibrationDecision(str, Enum):
    CALIBRATED_ACCEPT = "calibrated_accept"
    CALIBRATED_TRIGGER = "calibrated_trigger"
    HUMAN_REVIEW = "human_review"


@dataclass(frozen=True)
class CalibrationSample:
    """One grouped calibration observation."""

    members: npt.NDArray[np.float64]
    target: npt.NDArray[np.float64]
    stratum: str
    family_id: str
    valid: npt.NDArray[np.bool_] | None = None

    def __post_init__(self) -> None:
        members = _finite_array(self.members, "members")
        target = _finite_array(self.target, "target")
        if members.ndim < 2 or members.shape[1:] != target.shape:
            raise CalibrationError(
                "members must have shape (member, *target_shape)"
            )
        if members.shape[0] < 2:
            raise CalibrationError("ensemble calibration requires at least two members")
        if (
            not isinstance(self.stratum, str)
            or not self.stratum.strip()
            or self.stratum != self.stratum.strip()
        ):
            raise CalibrationError("stratum must be a non-empty string")
        if (
            not isinstance(self.family_id, str)
            or not self.family_id.strip()
            or self.family_id != self.family_id.strip()
        ):
            raise CalibrationError("family_id must be a non-empty string")
        if self.valid is not None:
            valid = np.asarray(self.valid, dtype=np.bool_)
            expected = (target.shape[0],) if target.ndim > 0 else ()
            if valid.shape not in (target.shape, expected):
                raise CalibrationError(
                    "valid mask must match the target or its leading atom dimension"
                )
        else:
            valid = None
        object.__setattr__(self, "members", members)
        object.__setattr__(self, "target", target)
        object.__setattr__(self, "valid", valid)


@dataclass(frozen=True)
class NormBound:
    """A calibrated Frobenius norm bound for one prediction record."""

    decision: CalibrationDecision
    bound: float | None
    quantile: float | None
    spread: float | None
    reason: str
    context: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class JointCalibrationDecision:
    """Fail-closed joint decision over marginal calibrated targets."""

    decision: CalibrationDecision
    joint_alpha: float
    worst_case_coverage: float
    reason: str
    context: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class NormConformalCalibration:
    """Versioned split-conformal scale by explicit target and stratum."""

    task: str
    mode: str
    unit: str
    reduction: Reduction
    corpus_id: str
    corpus_fingerprint: str
    policy_fingerprint: str
    model_fingerprint: str
    schema_version: int
    alpha: float
    spread_floor: float
    minimum_samples: int
    member_count: int
    sample_counts: Mapping[str, int]
    family_counts: Mapping[str, int]
    family_ids: Mapping[str, tuple[str, ...]]
    quantiles: Mapping[str, float]

    @classmethod
    def fit(
        cls,
        samples: Sequence[CalibrationSample],
        *,
        task: str,
        mode: str,
        unit: str,
        reduction: Reduction,
        corpus_id: str,
        corpus_fingerprint: str,
        policy_fingerprint: str,
        model_fingerprint: str,
        alpha: float,
        spread_floor: float,
        minimum_samples: int,
        schema_version: int = SCHEMA_VERSION,
    ) -> NormConformalCalibration:
        """Fit a finite-sample conformal scale with caller-selected policy."""
        if reduction not in ("frobenius", "max_valid_atom"):
            raise CalibrationError(f"unsupported reduction {reduction!r}")
        for name, value in (
            ("task", task),
            ("mode", mode),
            ("unit", unit),
            ("corpus_id", corpus_id),
            ("corpus_fingerprint", corpus_fingerprint),
            ("policy_fingerprint", policy_fingerprint),
        ):
            if not isinstance(value, str) or not value.strip():
                raise CalibrationError(f"{name} must be a non-empty string")
        if (
            not isinstance(model_fingerprint, str)
            or not model_fingerprint.strip()
        ):
            raise CalibrationError("model_fingerprint must be a non-empty string")
        if not math.isfinite(alpha) or not 0.0 < alpha < 1.0:
            raise CalibrationError("alpha must be finite and strictly between 0 and 1")
        if not math.isfinite(spread_floor) or spread_floor <= 0.0:
            raise CalibrationError("spread_floor must be finite and positive")
        if (
            not isinstance(minimum_samples, int)
            or isinstance(minimum_samples, bool)
            or minimum_samples < 1
        ):
            raise CalibrationError("minimum_samples must be a positive integer")
        if not isinstance(schema_version, int) or schema_version != SCHEMA_VERSION:
            raise CalibrationError(f"unsupported schema_version {schema_version!r}")
        if not samples:
            raise CalibrationError("calibration samples cannot be empty")
        if any(not isinstance(sample, CalibrationSample) for sample in samples):
            raise CalibrationError("all samples must be CalibrationSample values")

        member_count = samples[0].members.shape[0]
        if any(sample.members.shape[0] != member_count for sample in samples):
            raise CalibrationError("all calibration samples must use the same ensemble")
        hard_minimum = math.ceil(1.0 / alpha) - 1
        if minimum_samples < hard_minimum:
            raise CalibrationError(
                "minimum_samples is below the finite-sample conformal requirement "
                f"of {hard_minimum}"
            )

        seen_families: set[str] = set()
        duplicate_families: set[str] = set()
        grouped: dict[str, list[float]] = {}
        grouped_family_ids: dict[str, list[str]] = {}
        for sample in samples:
            if sample.family_id in seen_families:
                duplicate_families.add(sample.family_id)
            seen_families.add(sample.family_id)
            score, _ = _sample_score(
                sample.members, sample.target, sample.valid, reduction, spread_floor
            )
            grouped.setdefault(sample.stratum, []).append(score)
            grouped_family_ids.setdefault(sample.stratum, []).append(sample.family_id)
        if duplicate_families:
            raise CalibrationError(
                "calibration samples contain duplicate defect families: "
                f"{sorted(duplicate_families)}"
            )

        counts = {stratum: len(scores) for stratum, scores in grouped.items()}
        family_ids = {
            stratum: tuple(sorted(families))
            for stratum, families in grouped_family_ids.items()
        }
        family_counts = {
            stratum: len(set(families))
            for stratum, families in grouped_family_ids.items()
        }
        too_small = {
            stratum: count
            for stratum, count in counts.items()
            if count < minimum_samples
        }
        if too_small:
            raise CalibrationError(
                f"insufficient calibration samples for strata: {too_small}"
            )
        quantiles = {
            stratum: _finite_sample_quantile(scores, alpha)
            for stratum, scores in grouped.items()
        }
        return cls(
            task=task,
            mode=mode,
            unit=unit,
            reduction=reduction,
            corpus_id=corpus_id,
            corpus_fingerprint=corpus_fingerprint,
            policy_fingerprint=policy_fingerprint,
            model_fingerprint=model_fingerprint,
            schema_version=schema_version,
            alpha=float(alpha),
            spread_floor=float(spread_floor),
            minimum_samples=minimum_samples,
            member_count=member_count,
            sample_counts=dict(sorted(counts.items())),
            family_counts=dict(sorted(family_counts.items())),
            family_ids=dict(sorted(family_ids.items())),
            quantiles=dict(sorted(quantiles.items())),
        )

    def bound(
        self,
        members: npt.ArrayLike,
        *,
        stratum: str,
        valid: npt.NDArray[np.bool_] | None = None,
    ) -> float | None:
        """Return the calibrated norm bound, or ``None`` for unsupported strata."""
        sample = np.asarray(members, dtype=np.float64)
        if sample.ndim < 2 or not np.isfinite(sample).all():
            raise CalibrationError("members must be a finite non-scalar array")
        if sample.shape[0] != self.member_count:
            raise CalibrationError(
                "prediction member count does not match calibration artifact"
            )
        quantile = self.quantiles.get(stratum)
        if quantile is None:
            return None
        spread = _ensemble_spread(sample, valid, self.reduction, self.spread_floor)
        return float(quantile * spread)

    def decide(
        self,
        members: npt.ArrayLike,
        *,
        stratum: str,
        tolerance: float,
        valid: npt.NDArray[np.bool_] | None = None,
    ) -> NormBound:
        """Classify a prediction using an explicit physical-unit tolerance."""
        if not math.isfinite(tolerance) or tolerance < 0.0:
            raise CalibrationError("tolerance must be finite and non-negative")
        quantile = self.quantiles.get(stratum)
        if quantile is None:
            return NormBound(
                decision=CalibrationDecision.HUMAN_REVIEW,
                bound=None,
                quantile=None,
                spread=None,
                reason=f"unsupported calibration stratum {stratum!r}",
                context={
                    "failure": "unsupported_stratum",
                    "stratum": stratum,
                    "supported_strata": sorted(self.quantiles),
                },
            )
        sample = _finite_array(members, "members")
        if sample.ndim < 2 or sample.shape[0] != self.member_count:
            raise CalibrationError(
                "prediction member count does not match calibration artifact"
            )
        spread = _ensemble_spread(sample, valid, self.reduction, self.spread_floor)
        bound = float(quantile * spread)
        trigger = bound > tolerance
        return NormBound(
            decision=(
                CalibrationDecision.CALIBRATED_TRIGGER
                if trigger
                else CalibrationDecision.CALIBRATED_ACCEPT
            ),
            bound=bound,
            quantile=quantile,
            spread=spread,
            reason=(
                "calibrated bound exceeds tolerance"
                if trigger
                else "calibrated bound is within tolerance"
            ),
            context={
                "stratum": stratum,
                "tolerance": tolerance,
                "comparison": "exceeds" if trigger else "within",
            },
        )

    def validate_bundle(
        self,
        model_fingerprint: str,
        mode: str,
        *,
        corpus_fingerprint: str | None = None,
        policy_fingerprint: str | None = None,
        task: str | None = None,
        unit: str | None = None,
    ) -> None:
        """Reject calibration use with incompatible inference metadata."""
        if model_fingerprint != self.model_fingerprint:
            raise CalibrationError("model fingerprint does not match calibration")
        if mode != self.mode:
            raise CalibrationError("inference mode does not match calibration")
        if (
            corpus_fingerprint is not None
            and corpus_fingerprint != self.corpus_fingerprint
        ):
            raise CalibrationError(
                "corpus fingerprint does not match calibration"
            )
        if (
            policy_fingerprint is not None
            and policy_fingerprint != self.policy_fingerprint
        ):
            raise CalibrationError(
                "policy fingerprint does not match calibration"
            )
        if task is not None and task != self.task:
            raise CalibrationError("task does not match calibration")
        if unit is not None and unit != self.unit:
            raise CalibrationError("unit does not match calibration")

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_version": CALIBRATION_ARTIFACT_VERSION,
            "task": self.task,
            "mode": self.mode,
            "unit": self.unit,
            "reduction": self.reduction,
            "corpus_id": self.corpus_id,
            "corpus_fingerprint": self.corpus_fingerprint,
            "policy_fingerprint": self.policy_fingerprint,
            "spread_definition": (
                "sqrt(sum(component sample variances) + spread_floor^2)"
            ),
            "model_fingerprint": self.model_fingerprint,
            "schema_version": self.schema_version,
            "alpha": self.alpha,
            "spread_floor": self.spread_floor,
            "minimum_samples": self.minimum_samples,
            "member_count": self.member_count,
            "sample_counts": dict(self.sample_counts),
            "family_counts": dict(self.family_counts),
            "family_ids": {
                stratum: list(families)
                for stratum, families in self.family_ids.items()
            },
            "quantiles": dict(self.quantiles),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> NormConformalCalibration:
        try:
            version = value["artifact_version"]
            reduction = value["reduction"]
            schema_version = value["schema_version"]
            alpha = value["alpha"]
            spread_floor = value["spread_floor"]
            minimum_samples = value["minimum_samples"]
            member_count = value["member_count"]
            string_fields = {
                name: value[name]
                for name in (
                    "task",
                    "mode",
                    "unit",
                    "corpus_id",
                    "corpus_fingerprint",
                    "policy_fingerprint",
                    "model_fingerprint",
                )
            }
            integer_fields = (version, schema_version, minimum_samples, member_count)
            numeric_fields = (alpha, spread_floor)
            if not isinstance(reduction, str) or not all(
                isinstance(item, str) for item in string_fields.values()
            ):
                raise TypeError("string fields must contain strings")
            if any(
                not isinstance(item, int) or isinstance(item, bool)
                for item in integer_fields
            ):
                raise TypeError("integer fields must contain integers")
            if any(
                not isinstance(item, (int, float)) or isinstance(item, bool)
                for item in numeric_fields
            ):
                raise TypeError("numeric fields must contain numbers")
            if not isinstance(value["sample_counts"], Mapping) or not isinstance(
                value["family_counts"], Mapping
            ):
                raise TypeError("sample and family counts must be mappings")
            if not isinstance(value["family_ids"], Mapping) or not isinstance(
                value["quantiles"], Mapping
            ):
                raise TypeError("family ids and quantiles must be mappings")
            sample_counts = {
                key: count
                for key, count in value["sample_counts"].items()
                if isinstance(key, str)
                and isinstance(count, int)
                and not isinstance(count, bool)
            }
            if len(sample_counts) != len(value["sample_counts"]):
                raise TypeError("sample counts must map strings to integers")
            family_counts = {
                key: count
                for key, count in value["family_counts"].items()
                if isinstance(key, str)
                and isinstance(count, int)
                and not isinstance(count, bool)
            }
            if len(family_counts) != len(value["family_counts"]):
                raise TypeError("family counts must map strings to integers")
            if any(
                not isinstance(key, str)
                or isinstance(families, str)
                or not isinstance(families, Sequence)
                or not all(isinstance(family_id, str) for family_id in families)
                for key, families in value["family_ids"].items()
            ):
                raise TypeError("family ids must map strings to string sequences")
            family_ids = {
                key: tuple(families)
                for key, families in value["family_ids"].items()
            }
            if any(
                not isinstance(key, str)
                or not isinstance(quantile, (int, float))
                or isinstance(quantile, bool)
                for key, quantile in value["quantiles"].items()
            ):
                raise TypeError("quantiles must map strings to numbers")
            quantiles = {
                key: float(quantile)
                for key, quantile in value["quantiles"].items()
            }
            artifact = cls(
                task=string_fields["task"],
                mode=string_fields["mode"],
                unit=string_fields["unit"],
                reduction=reduction,
                corpus_id=string_fields["corpus_id"],
                corpus_fingerprint=string_fields["corpus_fingerprint"],
                policy_fingerprint=string_fields["policy_fingerprint"],
                model_fingerprint=string_fields["model_fingerprint"],
                schema_version=schema_version,
                alpha=float(alpha),
                spread_floor=float(spread_floor),
                minimum_samples=minimum_samples,
                member_count=member_count,
                sample_counts=sample_counts,
                family_counts=family_counts,
                family_ids=family_ids,
                quantiles=quantiles,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CalibrationError(f"invalid calibration artifact: {exc}") from exc
        if version != CALIBRATION_ARTIFACT_VERSION:
            raise CalibrationError(
                version_error(
                    "calibration artifact",
                    version,
                    CALIBRATION_ARTIFACT_VERSION,
                    "Recompute and re-export calibration with this release.",
                )
            )
        _validate_artifact(artifact)
        return artifact

    def save(self, path: str | Path) -> Path:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(f".{output.name}.tmp")
        try:
            temporary.write_text(
                json.dumps(self.to_dict(), indent=2, sort_keys=True, allow_nan=False),
                encoding="utf-8",
            )
            temporary.replace(output)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return output

    @classmethod
    def load(cls, path: str | Path) -> NormConformalCalibration:
        try:
            value = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CalibrationError(f"cannot load calibration artifact: {exc}") from exc
        if not isinstance(value, Mapping):
            raise CalibrationError("calibration artifact must contain a JSON object")
        return cls.from_dict(value)


def validate_family_partitions(
    **family_partitions: Sequence[str],
) -> None:
    """Reject defect-family leakage across named data partitions."""
    if not family_partitions:
        raise CalibrationError("at least one family partition is required")
    owners: dict[str, str] = {}
    overlaps: set[str] = set()
    for partition_name, family_ids in family_partitions.items():
        if not partition_name.strip():
            raise CalibrationError("family partition names must be non-empty")
        if isinstance(family_ids, str):
            raise CalibrationError(
                f"family partition {partition_name!r} must be a sequence"
            )
        values = tuple(family_ids)
        if any(
            not isinstance(family_id, str) or not family_id.strip()
            for family_id in values
        ):
            raise CalibrationError(
                f"family partition {partition_name!r} has an invalid family identifier"
            )
        if len(set(values)) != len(values):
            raise CalibrationError(
                f"family partition {partition_name!r} contains duplicate families"
            )
        for family_id in values:
            previous = owners.setdefault(family_id, partition_name)
            if previous != partition_name:
                overlaps.add(family_id)
    if overlaps:
        raise CalibrationError(
            f"defect-family leakage across partitions: {sorted(overlaps)}"
        )


def combine_calibration_decisions(
    decisions: Sequence[NormBound], alphas: Sequence[float]
) -> JointCalibrationDecision:
    """Combine marginal decisions using a fail-closed Bonferroni bound."""
    outcomes = tuple(decisions)
    marginal_alphas = tuple(alphas)
    if not outcomes or len(outcomes) != len(marginal_alphas):
        raise CalibrationError(
            "joint decisions require one alpha for each non-empty decision set"
        )
    if any(not isinstance(value, NormBound) for value in outcomes):
        raise CalibrationError("joint decisions require NormBound values")
    if any(
        not math.isfinite(alpha) or not 0.0 < alpha < 1.0
        for alpha in marginal_alphas
    ):
        raise CalibrationError("joint decision alphas must be between 0 and 1")
    joint_alpha = min(1.0, float(sum(marginal_alphas)))
    if any(value.decision is CalibrationDecision.HUMAN_REVIEW for value in outcomes):
        return JointCalibrationDecision(
            decision=CalibrationDecision.HUMAN_REVIEW,
            joint_alpha=joint_alpha,
            worst_case_coverage=1.0 - joint_alpha,
            reason="at least one marginal target requires human review",
            context={
                "marginal_reviews": [
                    {"reason": value.reason, **dict(value.context)}
                    for value in outcomes
                    if value.decision is CalibrationDecision.HUMAN_REVIEW
                ]
            },
        )
    if any(
        value.decision is CalibrationDecision.CALIBRATED_TRIGGER
        for value in outcomes
    ):
        return JointCalibrationDecision(
            decision=CalibrationDecision.CALIBRATED_TRIGGER,
            joint_alpha=joint_alpha,
            worst_case_coverage=1.0 - joint_alpha,
            reason="at least one marginal target exceeds its calibrated tolerance",
            context={
                "marginal_triggers": [
                    {"reason": value.reason, **dict(value.context)}
                    for value in outcomes
                    if value.decision is CalibrationDecision.CALIBRATED_TRIGGER
                ]
            },
        )
    return JointCalibrationDecision(
        decision=CalibrationDecision.CALIBRATED_ACCEPT,
        joint_alpha=joint_alpha,
        worst_case_coverage=1.0 - joint_alpha,
        reason="all marginal targets are within their calibrated tolerances",
        context={"marginal_decision_count": len(outcomes)},
    )


def _finite_array(value: npt.ArrayLike, name: str) -> np.ndarray:
    result = np.asarray(value, dtype=np.float64)
    if not np.isfinite(result).all():
        raise CalibrationError(f"{name} must contain only finite values")
    return result


def _valid_mask(
    valid: npt.NDArray[np.bool_] | None, shape: tuple[int, ...]
) -> np.ndarray:
    if valid is None:
        return np.ones(shape, dtype=np.bool_)
    mask = np.asarray(valid, dtype=np.bool_)
    if mask.shape == shape:
        return mask
    if shape and mask.shape == (shape[0],):
        return np.broadcast_to(mask.reshape((-1,) + (1,) * (len(shape) - 1)), shape)
    raise CalibrationError("valid mask shape is incompatible with target")


def _sample_score(
    members: np.ndarray,
    target: np.ndarray,
    valid: np.ndarray | None,
    reduction: Reduction,
    spread_floor: float,
) -> tuple[float, float]:
    mean = members.mean(axis=0)
    variance = members.var(axis=0, ddof=1)
    mask = _valid_mask(valid, target.shape)
    residual = mean - target
    if reduction == "frobenius":
        if not mask.any():
            raise CalibrationError("calibration sample has no valid target values")
        error = float(np.linalg.norm(residual[mask]))
        usable_spread = math.hypot(
            float(np.sqrt(variance[mask].sum())),
            spread_floor,
        )
        return error / usable_spread, usable_spread
    if target.ndim < 2:
        raise CalibrationError("max_valid_atom requires an atom-leading target")
    atom_mask = mask if mask.shape == (target.shape[0],) else mask.any(
        axis=tuple(range(1, mask.ndim))
    )
    if not atom_mask.any():
        raise CalibrationError("calibration sample has no valid labelled atoms")
    errors = residual.reshape(target.shape[0], -1)
    variances = variance.reshape(target.shape[0], -1)
    component_mask = mask.reshape(target.shape[0], -1)
    scores = np.empty(int(target.shape[0]), dtype=np.float64)
    atom_spreads = np.empty(int(target.shape[0]), dtype=np.float64)
    for index in np.flatnonzero(atom_mask):
        selected = component_mask[index]
        error = float(np.linalg.norm(errors[index, selected]))
        spread = math.hypot(
            float(np.sqrt(variances[index, selected].sum())),
            spread_floor,
        )
        scores[index] = error / spread
        atom_spreads[index] = spread
    return float(scores[atom_mask].max()), float(atom_spreads[atom_mask].max())


def _ensemble_spread(
    members: np.ndarray,
    valid: np.ndarray | None,
    reduction: Reduction,
    spread_floor: float,
) -> float:
    shape = members.shape[1:]
    mask = _valid_mask(valid, shape)
    variance = members.var(axis=0, ddof=1)
    if reduction == "frobenius":
        if not mask.any():
            raise CalibrationError("prediction has no valid target values")
        return math.hypot(
            float(np.sqrt(variance[mask].sum())),
            spread_floor,
        )
    if len(shape) < 2:
        raise CalibrationError("max_valid_atom requires an atom-leading prediction")
    atom_mask = mask if mask.shape == (shape[0],) else mask.any(
        axis=tuple(range(1, mask.ndim))
    )
    if not atom_mask.any():
        raise CalibrationError("prediction has no valid labelled atoms")
    flattened_variance = variance.reshape(shape[0], -1)
    component_mask = mask.reshape(shape[0], -1)
    values = np.asarray(
        [
            math.hypot(
                float(np.sqrt(flattened_variance[index, component_mask[index]].sum())),
                spread_floor,
            )
            for index in np.flatnonzero(atom_mask)
        ],
        dtype=np.float64,
    )
    return float(values.max())


def _finite_sample_quantile(values: Sequence[float], alpha: float) -> float:
    rank = math.ceil((len(values) + 1) * (1.0 - alpha))
    if rank > len(values):
        raise CalibrationError("alpha requires an infinite conformal quantile")
    return float(np.sort(np.asarray(values, dtype=np.float64))[rank - 1])


def _validate_artifact(artifact: NormConformalCalibration) -> None:
    if artifact.reduction not in ("frobenius", "max_valid_atom"):
        raise CalibrationError(f"unsupported reduction {artifact.reduction!r}")
    if artifact.schema_version != SCHEMA_VERSION:
        raise CalibrationError(
            f"unsupported schema_version {artifact.schema_version!r}"
        )
    if not artifact.corpus_id.strip():
        raise CalibrationError("artifact corpus_id must be a non-empty string")
    if not artifact.corpus_fingerprint.strip():
        raise CalibrationError(
            "artifact corpus_fingerprint must be a non-empty string"
        )
    if not artifact.policy_fingerprint.strip():
        raise CalibrationError(
            "artifact policy_fingerprint must be a non-empty string"
        )
    if not math.isfinite(artifact.alpha) or not 0.0 < artifact.alpha < 1.0:
        raise CalibrationError("artifact alpha must be strictly between 0 and 1")
    if artifact.minimum_samples < 1:
        raise CalibrationError("artifact minimum_samples must be positive")
    hard_minimum = math.ceil(1.0 / artifact.alpha) - 1
    if artifact.minimum_samples < hard_minimum:
        raise CalibrationError(
            "artifact minimum_samples is below the finite-sample conformal "
            f"requirement of {hard_minimum}"
        )
    if not math.isfinite(artifact.spread_floor) or artifact.spread_floor <= 0.0:
        raise CalibrationError("artifact spread_floor must be positive and finite")
    if artifact.member_count < 2:
        raise CalibrationError("artifact member_count must be at least two")
    if set(artifact.sample_counts) != set(artifact.quantiles):
        raise CalibrationError("artifact stratum counts and quantiles differ")
    if (
        set(artifact.sample_counts) != set(artifact.family_counts)
        or set(artifact.sample_counts) != set(artifact.family_ids)
    ):
        raise CalibrationError("artifact stratum family metadata differs")
    if any(
        artifact.family_counts[stratum] != count
        for stratum, count in artifact.sample_counts.items()
    ):
        raise CalibrationError(
            "independent-family enforcement requires one sample per family"
        )
    if any(
        artifact.family_counts[stratum] != len(set(families))
        or len(families) != artifact.sample_counts[stratum]
        or any(
            not isinstance(family_id, str)
            or not family_id.strip()
            or family_id != family_id.strip()
            for family_id in families
        )
        for stratum, families in artifact.family_ids.items()
    ):
        raise CalibrationError("artifact family counts and identifiers differ")
    all_families = [
        family_id
        for families in artifact.family_ids.values()
        for family_id in families
    ]
    if len(all_families) != len(set(all_families)):
        raise CalibrationError("artifact defect families are not globally unique")
    if not artifact.quantiles:
        raise CalibrationError("artifact must contain at least one stratum")
    if any(
        count < artifact.minimum_samples
        for count in artifact.sample_counts.values()
    ):
        raise CalibrationError("artifact contains an undersized stratum")
    if any(
        not math.isfinite(value) or value < 0.0
        for value in artifact.quantiles.values()
    ):
        raise CalibrationError("artifact quantiles must be finite and non-negative")
