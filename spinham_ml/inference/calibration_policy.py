"""Editable calibration-policy questionnaire loading."""

from __future__ import annotations

import hashlib
import json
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

QUESTIONNAIRE_VERSION = 2
POLICY_FIELDS = (
    "alpha",
    "spread_floor",
    "minimum_samples",
    "tolerance",
    "stratum_definition",
    "stratum_dimensions",
    "supported_strata",
    "ood_support_test",
    "ood_rule",
    "heldout_validation",
)
GLOBAL_CONTRACT_SECTION = "policy_contract"
TARGET_CONTRACT_SECTION = "data_contract"
OOD_RULE_KEYS = (
    "rule_id",
    "rule_version",
    "required_inputs",
    "checks",
    "missing_data_behavior",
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
    stratum_dimensions: tuple[str, ...]
    ood_rule: Mapping[str, Any]
    heldout_validation: Mapping[str, Any]
    contract: Mapping[str, Any]

    def fingerprint(self) -> str:
        """Return a stable identifier for every approved policy input."""
        payload = json.dumps(
            {
                "alpha": self.alpha,
                "contract": self.contract,
                "heldout_validation": self.heldout_validation,
                "minimum_samples": self.minimum_samples,
                "mode": self.mode,
                "ood_rule": self.ood_rule,
                "ood_support_test": self.ood_support_test,
                "reduction": self.reduction,
                "spread_floor": self.spread_floor,
                "stratum_definition": self.stratum_definition,
                "stratum_dimensions": self.stratum_dimensions,
                "supported_strata": self.supported_strata,
                "task": self.task,
                "tolerance": self.tolerance,
                "unit": self.unit,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return f"sha256:{hashlib.sha256(payload.encode()).hexdigest()}"

    def fit(
        self,
        samples: Sequence[CalibrationSample],
        *,
        corpus_id: str,
        corpus_fingerprint: str,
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
            corpus_id=corpus_id,
            corpus_fingerprint=corpus_fingerprint,
            policy_fingerprint=self.fingerprint(),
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
    for section in (GLOBAL_CONTRACT_SECTION,):
        unanswered.extend(
            _unanswered_leaves(document.get(section), section)
        )
    for target, target_value in _mapping(document.get("targets"), "targets").items():
        target_mapping = _mapping(target_value, f"targets.{target}")
        unanswered.extend(
            _unanswered_leaves(
                target_mapping.get(TARGET_CONTRACT_SECTION),
                f"targets.{target}.{TARGET_CONTRACT_SECTION}",
            )
        )
        modes = _mapping(target_mapping.get("modes"), f"targets.{target}.modes")
        for mode, mode_value in modes.items():
            questions = _mapping(mode_value, f"targets.{target}.modes.{mode}")
            for field in POLICY_FIELDS:
                item = _mapping(
                    questions.get(field),
                    f"targets.{target}.modes.{mode}.{field}",
                )
                if _is_unanswered(item.get("value")):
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
        if _is_unanswered(value):
            missing.append(field)
        answers[field] = value
    contract_missing = _unanswered_leaves(
        document.get(GLOBAL_CONTRACT_SECTION), GLOBAL_CONTRACT_SECTION
    ) + _unanswered_leaves(
        target_value.get(TARGET_CONTRACT_SECTION),
        f"targets.{task}.{TARGET_CONTRACT_SECTION}",
    )
    if missing or contract_missing:
        raise CalibrationError(
            f"unanswered calibration fields for {task}/{mode}: "
            f"{missing + contract_missing}"
        )
    contract = {
        **_leaf_values(document[GLOBAL_CONTRACT_SECTION], GLOBAL_CONTRACT_SECTION),
        **_leaf_values(
            target_value[TARGET_CONTRACT_SECTION],
            f"targets.{task}.{TARGET_CONTRACT_SECTION}",
        ),
    }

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
        dimension_values = list(answers["stratum_dimensions"])
        ood_support_test = str(answers["ood_support_test"])
    except (TypeError, ValueError) as exc:
        raise CalibrationError(f"invalid calibration policy answer: {exc}") from exc
    if (
        not all(isinstance(value, str) and value for value in supported_values)
        or len(set(supported_values)) != len(supported_values)
    ):
        raise CalibrationError("supported_strata must contain unique strings")
    if (
        isinstance(answers["stratum_dimensions"], str)
        or not all(isinstance(value, str) and value for value in dimension_values)
        or len(set(dimension_values)) != len(dimension_values)
    ):
        raise CalibrationError("stratum_dimensions must contain unique strings")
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
        stratum_dimensions=tuple(dimension_values),
        ood_rule=_validate_ood_rule(answers["ood_rule"]),
        heldout_validation=_validate_heldout(answers["heldout_validation"]),
        contract=contract,
    )
    _validate_policy(policy)
    return policy


def _validate_ood_rule(value: object) -> dict[str, Any]:
    rule = _mapping(value, "ood_rule")
    missing = [key for key in OOD_RULE_KEYS if key not in rule]
    if missing:
        raise CalibrationError(f"ood_rule is missing keys: {missing}")
    if not isinstance(rule["rule_id"], str) or not rule["rule_id"].strip():
        raise CalibrationError("ood_rule.rule_id must be a non-empty string")
    version = rule["rule_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise CalibrationError("ood_rule.rule_version must be an integer >= 1")
    inputs = rule["required_inputs"]
    if (
        not isinstance(inputs, list)
        or not inputs
        or not all(isinstance(item, str) and item for item in inputs)
    ):
        raise CalibrationError(
            "ood_rule.required_inputs must be a non-empty list of strings"
        )
    checks = rule["checks"]
    if not isinstance(checks, list) or not checks:
        raise CalibrationError("ood_rule.checks must be a non-empty list")
    check_ids: set[str] = set()
    for check in checks:
        if (
            not isinstance(check, Mapping)
            or not isinstance(check.get("check_id"), str)
            or not check["check_id"]
            or not isinstance(check.get("rule"), str)
            or not check["rule"]
        ):
            raise CalibrationError(
                "each ood_rule check needs non-empty check_id and rule strings"
            )
        if check["check_id"] in check_ids:
            raise CalibrationError("ood_rule check_id values must be unique")
        check_ids.add(check["check_id"])
    if rule["missing_data_behavior"] != "human_review":
        raise CalibrationError(
            "ood_rule.missing_data_behavior must be 'human_review'"
        )
    return rule


def _validate_heldout(value: object) -> dict[str, Any]:
    heldout = _mapping(value, "heldout_validation")
    families = heldout.get("minimum_independent_families_per_stratum")
    coverage = heldout.get("minimum_empirical_coverage")
    if (
        not isinstance(families, int)
        or isinstance(families, bool)
        or families < 1
    ):
        raise CalibrationError(
            "heldout_validation.minimum_independent_families_per_stratum "
            "must be an integer >= 1"
        )
    if (
        isinstance(coverage, bool)
        or not isinstance(coverage, (int, float))
        or not math.isfinite(coverage)
        or not 0.0 < coverage <= 1.0
    ):
        raise CalibrationError(
            "heldout_validation.minimum_empirical_coverage must be in (0, 1]"
        )
    return heldout


def _validate_policy(policy: CalibrationPolicy) -> None:
    if not math.isfinite(policy.alpha) or not 0.0 < policy.alpha < 1.0:
        raise CalibrationError("alpha must be strictly between 0 and 1")
    if not math.isfinite(policy.spread_floor) or policy.spread_floor <= 0.0:
        raise CalibrationError("spread_floor must be finite and positive")
    if policy.minimum_samples < 1:
        raise CalibrationError("minimum_samples must be positive")
    hard_minimum = math.ceil(1.0 / policy.alpha) - 1
    if policy.minimum_samples < hard_minimum:
        raise CalibrationError(
            "minimum_samples is below the finite-sample conformal requirement "
            f"of {hard_minimum}"
        )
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


def _is_unanswered(value: object) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _is_leaf(node: Mapping[str, Any]) -> bool:
    return "description" in node and "value" in node


def _unanswered_leaves(node: object, prefix: str) -> list[str]:
    """Return `.value` paths of unanswered leaves below a questionnaire section."""
    if not isinstance(node, Mapping):
        return [f"{prefix} (missing section)"]
    if _is_leaf(node):
        return [f"{prefix}.value"] if _is_unanswered(node["value"]) else []
    unanswered: list[str] = []
    for key, child in node.items():
        unanswered.extend(_unanswered_leaves(child, f"{prefix}.{key}"))
    return unanswered


def _leaf_values(node: Mapping[str, Any], prefix: str) -> dict[str, Any]:
    """Flatten an answered section into `{dotted.path: value}`."""
    if _is_leaf(node):
        return {prefix: node["value"]}
    values: dict[str, Any] = {}
    for key, child in node.items():
        values.update(_leaf_values(child, f"{prefix}.{key}"))
    return values
