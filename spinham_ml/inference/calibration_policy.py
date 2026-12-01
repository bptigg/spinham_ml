"""Editable calibration-policy questionnaire loading."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from spinham_ml.inference.calibration import (
    CalibrationError,
    CalibrationSample,
    NormConformalCalibration,
    Reduction,
)

QUESTIONNAIRE_VERSION = 1
POLICY_FIELDS = (
    "alpha",
    "spread_floor",
    "minimum_samples",
    "tolerance",
    "stratum_definition",
    "supported_strata",
    "ood_support_test",
)


@dataclass(frozen=True)
class CalibrationPolicy:
    """One fully answered and validated target/mode policy."""

    task: str
    mode: str
    unit: str
    reduction: Reduction
    alpha: float
    spread_floor: float
    minimum_samples: int
    tolerance: float
    stratum_definition: str
    supported_strata: tuple[str, ...]
    ood_support_test: str

    def fit(
        self,
        samples: Sequence[CalibrationSample],
        *,
        model_fingerprint: str,
    ) -> NormConformalCalibration:
        unsupported = sorted(
            {sample.stratum for sample in samples} - set(self.supported_strata)
        )
        if unsupported:
            raise CalibrationError(
                f"calibration samples use unsupported strata: {unsupported}"
            )
        missing = set(self.supported_strata) - {
            sample.stratum for sample in samples
        }
        if missing:
            raise CalibrationError(
                f"calibration has no samples for supported strata: {sorted(missing)}"
            )
        return NormConformalCalibration.fit(
            samples,
            task=self.task,
            mode=self.mode,
            unit=self.unit,
            reduction=self.reduction,
            model_fingerprint=model_fingerprint,
            alpha=self.alpha,
            spread_floor=self.spread_floor,
            minimum_samples=self.minimum_samples,
        )


def unanswered_calibration_questions(path: str | Path) -> list[str]:
    """Return every unanswered questionnaire path without inventing values."""
    document = _load_document(path)
    unanswered: list[str] = []
    review = _mapping(document.get("review_status"), "review_status")
    if review.get("value") != "approved":
        unanswered.append(
            f"review_status.value={review.get('value')!r} (requires approved)"
        )
    for target, target_value in _mapping(document.get("targets"), "targets").items():
        modes = _mapping(
            _mapping(target_value, f"targets.{target}").get("modes"),
            f"targets.{target}.modes",
        )
        for mode, mode_value in modes.items():
            questions = _mapping(mode_value, f"targets.{target}.modes.{mode}")
            for field in POLICY_FIELDS:
                item = _mapping(
                    questions.get(field),
                    f"targets.{target}.modes.{mode}.{field}",
                )
                value = item.get("value")
                if value is None or value == "" or value == []:
                    unanswered.append(
                        f"targets.{target}.modes.{mode}.{field}.value"
                    )
    return unanswered


def load_calibration_policy(
    path: str | Path, *, task: str, mode: str
) -> CalibrationPolicy:
    """Load one target/mode policy after all of its questions are answered."""
    document = _load_document(path)
    review = _mapping(document.get("review_status"), "review_status")
    if review.get("value") != "approved":
        raise CalibrationError(
            "calibration questionnaire review_status.value must be 'approved'"
        )
    targets = _mapping(document.get("targets"), "targets")
    try:
        target_value = _mapping(targets[task], f"targets.{task}")
    except KeyError as exc:
        raise CalibrationError(f"questionnaire has no target {task!r}") from exc
    modes = _mapping(target_value.get("modes"), f"targets.{task}.modes")
    try:
        mode_value = _mapping(
            modes[mode], f"targets.{task}.modes.{mode}"
        )
    except KeyError as exc:
        raise CalibrationError(
            f"questionnaire has no mode {mode!r} for {task!r}"
        ) from exc

    answers: dict[str, Any] = {}
    missing: list[str] = []
    for field in POLICY_FIELDS:
        item = _mapping(
            mode_value.get(field), f"targets.{task}.modes.{mode}.{field}"
        )
        value = item.get("value")
        if value is None or value == "" or value == []:
            missing.append(field)
        answers[field] = value
    if missing:
        raise CalibrationError(
            f"unanswered calibration fields for {task}/{mode}: {missing}"
        )

    unit = target_value.get("unit")
    reduction = target_value.get("reduction")
    if not isinstance(unit, str) or not unit:
        raise CalibrationError(f"targets.{task}.unit must be non-empty")
    if reduction not in ("frobenius", "max_valid_atom"):
        raise CalibrationError(
            f"targets.{task}.reduction must be frobenius or max_valid_atom"
        )
    try:
        alpha = float(answers["alpha"])
        spread_floor = float(answers["spread_floor"])
        minimum_samples = int(answers["minimum_samples"])
        tolerance = float(answers["tolerance"])
        stratum_definition = str(answers["stratum_definition"])
        supported_values = list(answers["supported_strata"])
        ood_support_test = str(answers["ood_support_test"])
    except (TypeError, ValueError) as exc:
        raise CalibrationError(f"invalid calibration policy answer: {exc}") from exc
    if (
        not all(isinstance(value, str) and value for value in supported_values)
        or len(set(supported_values)) != len(supported_values)
    ):
        raise CalibrationError("supported_strata must contain unique strings")
    policy = CalibrationPolicy(
        task=task,
        mode=mode,
        unit=unit,
        reduction=reduction,
        alpha=alpha,
        spread_floor=spread_floor,
        minimum_samples=minimum_samples,
        tolerance=tolerance,
        stratum_definition=stratum_definition,
        supported_strata=tuple(supported_values),
        ood_support_test=ood_support_test,
    )
    _validate_policy(policy)
    return policy


def _validate_policy(policy: CalibrationPolicy) -> None:
    if not math.isfinite(policy.alpha) or not 0.0 < policy.alpha < 1.0:
        raise CalibrationError("alpha must be strictly between 0 and 1")
    if not math.isfinite(policy.spread_floor) or policy.spread_floor <= 0.0:
        raise CalibrationError("spread_floor must be finite and positive")
    if policy.minimum_samples < 1:
        raise CalibrationError("minimum_samples must be positive")
    if not math.isfinite(policy.tolerance) or policy.tolerance < 0.0:
        raise CalibrationError("tolerance must be finite and non-negative")
    if not policy.stratum_definition or not policy.ood_support_test:
        raise CalibrationError(
            "stratum_definition and ood_support_test must be non-empty"
        )


def _load_document(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CalibrationError(
            f"cannot load calibration questionnaire {source}: {exc}"
        ) from exc
    if not isinstance(value, Mapping):
        raise CalibrationError("calibration questionnaire must contain a mapping")
    if int(value.get("questionnaire_version", -1)) != QUESTIONNAIRE_VERSION:
        raise CalibrationError(
            f"unsupported questionnaire version {value.get('questionnaire_version')!r}"
        )
    return dict(value)


def _mapping(value: object, name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise CalibrationError(f"{name} must be a mapping")
    return dict(value)
