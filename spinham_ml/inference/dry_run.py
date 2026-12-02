"""Side-effect-free offline prediction and decision artifacts."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from spinham_ml.schema import SpinHamRecord

DRY_RUN_ARTIFACT_VERSION = 1


class DryRunError(RuntimeError):
    """Raised when an offline dry run cannot satisfy its fail-closed contract."""


def run_dry_run(
    checkpoints: Sequence[str | os.PathLike[str]],
    *,
    config: str | os.PathLike[str],
    record: SpinHamRecord,
    output_dir: str | os.PathLike[str],
    isotope_mass_numbers: Sequence[int | None] | None = None,
    isotope_config: str | os.PathLike[str] | None = None,
    geometry_only: bool | None = None,
    device: str = "cpu",
    export_molspin: bool = False,
    calibration_artifacts: Sequence[str | os.PathLike[str]] = (),
    calibration_policy: str | os.PathLike[str] | None = None,
    calibration_stratum: str | None = None,
    calibration_corpus_id: str | None = None,
    calibration_corpus_fingerprint: str | None = None,
    source_hashes: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Run inference without network, DFT, scheduler, training, or job writes."""
    from spinham_ml.inference.predictor import InferencePredictor

    checkpoint_paths = tuple(Path(path) for path in checkpoints)
    if not checkpoint_paths:
        raise DryRunError("at least one checkpoint is required")
    config_path = Path(config)
    if not config_path.is_file():
        raise DryRunError(f"configuration does not exist: {config_path}")
    isotope_path = Path(isotope_config) if isotope_config is not None else None
    if isotope_path is not None and not isotope_path.is_file():
        raise DryRunError(f"isotope configuration does not exist: {isotope_path}")
    if calibration_artifacts and (
        calibration_policy is None or calibration_stratum is None
    ):
        raise DryRunError(
            "calibration artifacts require --calibration-policy and "
            "--calibration-stratum"
        )
    if not calibration_artifacts and calibration_policy is not None:
        raise DryRunError(
            "--calibration-policy requires at least one calibration artifact"
        )
    if not calibration_artifacts and any(
        value is not None
        for value in (
            calibration_stratum,
            calibration_corpus_id,
            calibration_corpus_fingerprint,
        )
    ):
        raise DryRunError(
            "calibration identity arguments require a calibration artifact"
        )

    destination = Path(output_dir)
    output_paths = {
        "prediction": destination / "prediction.json",
        "decision": destination / "decision.json",
        "manifest": destination / "manifest.json",
    }
    if export_molspin:
        output_paths["molspin"] = destination / "prediction.msd"
    destination.mkdir(parents=True, exist_ok=True)
    collisions = [path for path in output_paths.values() if path.exists()]
    if collisions:
        raise DryRunError(
            "dry-run output already exists and is immutable: "
            f"{', '.join(str(path) for path in collisions)}"
        )

    predictor = InferencePredictor.from_checkpoints(
        checkpoint_paths,
        config=config_path,
        isotope_config=isotope_path,
        device=device,
    )
    prediction = predictor.predict(
        record,
        isotope_mass_numbers=isotope_mass_numbers,
        geometry_only=geometry_only,
    )
    if list(prediction["record_ids"]) != [record.record_id]:
        raise DryRunError("dry run produced a record identity mismatch")

    resolved_isotope_path = (
        Path(prediction["isotope_config_path"])
        if prediction.get("isotope_config_path") is not None
        else None
    )
    input_hashes = dict(source_hashes or {})
    input_hashes.update(
        {
            "config": _hash_file(config_path),
            **{
                f"checkpoint[{index}]": _hash_file(path)
                for index, path in enumerate(checkpoint_paths)
            },
            "record": _hash_payload(record.to_numpy_dict()),
        }
    )
    if resolved_isotope_path is not None:
        input_hashes["isotope_config"] = _hash_file(resolved_isotope_path)
    if isotope_mass_numbers is not None:
        input_hashes["isotope_mass_numbers"] = _hash_payload(isotope_mass_numbers)
    if calibration_policy is not None:
        input_hashes["calibration_policy"] = _hash_file(
            Path(calibration_policy)
        )
    input_hashes.update(
        {
            f"calibration_artifact[{index}]": _hash_file(Path(path))
            for index, path in enumerate(calibration_artifacts)
        }
    )
    model_fingerprint = dry_run_model_fingerprint(checkpoint_paths, config_path)
    corpus_id = calibration_corpus_id
    corpus_fingerprint = calibration_corpus_fingerprint
    if calibration_artifacts:
        if calibration_policy is None or calibration_stratum is None:
            raise DryRunError("calibration policy and stratum are required")
        decision = _calibrated_decision(
            prediction,
            model_fingerprint=model_fingerprint,
            corpus_id=corpus_id,
            corpus_fingerprint=corpus_fingerprint,
            policy_path=Path(calibration_policy),
            artifact_paths=tuple(Path(path) for path in calibration_artifacts),
            stratum=calibration_stratum,
        )
    else:
        decision = {
            "artifact_version": DRY_RUN_ARTIFACT_VERSION,
            "status": "uncalibrated",
            "calibrated": False,
            "reason": (
                "no explicitly approved calibration artifact was supplied; "
                "ensemble spread is not a production acquisition decision"
            ),
            "targets": [],
        }

    decision.update(
        {
            "record_ids": list(prediction["record_ids"]),
            "inference_mode": (
                "geometry_only"
                if prediction["geometry_only"]
                else "prior_assisted"
            ),
            "model_fingerprint": model_fingerprint,
            "calibration_corpus_id": corpus_id,
            "calibration_corpus_fingerprint": corpus_fingerprint,
            "production_planning": False,
            "external_side_effects": False,
            "provider": "none",
        }
    )

    prediction_bytes = _json_bytes(prediction)
    _write_immutable(output_paths["prediction"], prediction_bytes)
    output_hashes = {
        "prediction": _hash_bytes(prediction_bytes),
    }
    if export_molspin:
        from spinham_ml.export.molspin_adapter import build_molspin_input

        molspin_bytes = (
            build_molspin_input(prediction, record_id=record.record_id) + "\n"
        ).encode("utf-8")
        _write_immutable(output_paths["molspin"], molspin_bytes)
        output_hashes["molspin"] = _hash_bytes(molspin_bytes)

    decision_bytes = _json_bytes(decision)
    _write_immutable(output_paths["decision"], decision_bytes)
    output_hashes["decision"] = _hash_bytes(decision_bytes)
    manifest = {
        "artifact_version": DRY_RUN_ARTIFACT_VERSION,
        "record_ids": list(prediction["record_ids"]),
        "inference_mode": decision["inference_mode"],
        "input_hashes": input_hashes,
        "output_hashes": output_hashes,
        "model_fingerprint": model_fingerprint,
        "execution": {
            "device": str(device),
            "geometry_only_requested": geometry_only,
        },
        "side_effects": {
            "network": False,
            "dft": False,
            "scheduler": False,
            "training": False,
            "job_store": False,
        },
    }
    manifest_bytes = _json_bytes(manifest)
    _write_immutable(output_paths["manifest"], manifest_bytes)
    return {
        "status": decision["status"],
        "output_dir": str(destination),
        "files": {name: str(path) for name, path in output_paths.items()},
        "input_hashes": input_hashes,
        "output_hashes": output_hashes,
        "manifest_fingerprint": _hash_bytes(manifest_bytes),
    }


def _calibrated_decision(
    prediction: Mapping[str, Any],
    *,
    model_fingerprint: str,
    corpus_id: str | None,
    corpus_fingerprint: str | None,
    policy_path: Path,
    artifact_paths: Sequence[Path],
    stratum: str,
) -> dict[str, Any]:
    from spinham_ml.inference.calibration import (
        CalibrationDecision,
        CalibrationError,
        NormConformalCalibration,
        combine_calibration_decisions,
    )
    from spinham_ml.inference.calibration_policy import load_calibration_policy

    mode = "geometry_only" if prediction["geometry_only"] else "prior_assisted"
    outcomes = []
    alphas = []
    reports = []
    seen_tasks: set[str] = set()
    if not corpus_id or not corpus_fingerprint:
        return _calibration_human_review(
            "calibration corpus identity is incomplete",
            failure="incomplete_corpus_identity",
            context={
                "corpus_id_present": bool(corpus_id),
                "corpus_fingerprint_present": bool(corpus_fingerprint),
            },
        )
    for path in artifact_paths:
        try:
            artifact = NormConformalCalibration.load(path)
        except CalibrationError as exc:
            return _calibration_human_review(
                "calibration artifact cannot be trusted",
                failure="invalid_artifact",
                path=path,
                detail=str(exc),
            )
        if artifact.task in seen_tasks:
            return _calibration_human_review(
                "duplicate calibration target requires human review",
                failure="duplicate_task",
                path=path,
                context={"task": artifact.task},
            )
        seen_tasks.add(artifact.task)
        try:
            policy = load_calibration_policy(
                policy_path, task=artifact.task, mode=mode
            )
        except CalibrationError as exc:
            return _calibration_human_review(
                "calibration policy is unavailable or not approved",
                failure="unapproved_policy",
                path=path,
                task=artifact.task,
                detail=str(exc),
            )
        approved_corpus_id = policy.contract.get(
            "policy_contract.frozen_corpus.corpus_id"
        )
        if approved_corpus_id != corpus_id or artifact.corpus_id != corpus_id:
            return _calibration_human_review(
                "calibration corpus identity does not match the approved policy",
                failure="corpus_id_mismatch",
                path=path,
                task=artifact.task,
                context={
                    "artifact_corpus_id": artifact.corpus_id,
                    "approved_corpus_id": approved_corpus_id,
                    "requested_corpus_id": corpus_id,
                },
            )
        if artifact.corpus_fingerprint != corpus_fingerprint:
            return _calibration_human_review(
                "calibration corpus fingerprint does not match",
                failure="corpus_fingerprint_mismatch",
                path=path,
                task=artifact.task,
                context={
                    "artifact_corpus_fingerprint": artifact.corpus_fingerprint,
                    "requested_corpus_fingerprint": corpus_fingerprint,
                },
            )
        try:
            artifact.validate_bundle(
                model_fingerprint,
                mode,
                corpus_fingerprint=corpus_fingerprint,
                policy_fingerprint=policy.fingerprint(),
                task=artifact.task,
                unit=policy.unit,
            )
        except CalibrationError as exc:
            return _calibration_human_review(
                "calibration artifact does not match the inference bundle",
                failure="bundle_mismatch",
                path=path,
                task=artifact.task,
                detail=str(exc),
            )
        if (
            artifact.reduction != policy.reduction
            or artifact.alpha != policy.alpha
            or artifact.spread_floor != policy.spread_floor
            or artifact.minimum_samples != policy.minimum_samples
        ):
            return _calibration_human_review(
                "calibration parameters do not match the approved policy",
                failure="parameter_mismatch",
                path=path,
                task=artifact.task,
                context={
                    "artifact": {
                        "reduction": artifact.reduction,
                        "alpha": artifact.alpha,
                        "spread_floor": artifact.spread_floor,
                        "minimum_samples": artifact.minimum_samples,
                    },
                    "policy": {
                        "reduction": policy.reduction,
                        "alpha": policy.alpha,
                        "spread_floor": policy.spread_floor,
                        "minimum_samples": policy.minimum_samples,
                    },
                },
            )
        if set(artifact.quantiles) != set(policy.supported_strata):
            return _calibration_human_review(
                "calibration strata do not match the approved policy",
                failure="stratum_set_mismatch",
                path=path,
                task=artifact.task,
                context={
                    "artifact_strata": sorted(artifact.quantiles),
                    "policy_strata": sorted(policy.supported_strata),
                },
            )
        if prediction["units"].get(artifact.task) != policy.unit:
            return _calibration_human_review(
                "prediction unit is incomplete or does not match policy",
                failure="prediction_unit_mismatch",
                path=path,
                task=artifact.task,
                context={
                    "prediction_unit": prediction["units"].get(artifact.task),
                    "policy_unit": policy.unit,
                },
            )
        try:
            members = np.stack(
                [member[artifact.task][0] for member in prediction["members"]],
                axis=0,
            )
            outcome = artifact.decide(
                members,
                stratum=stratum,
                tolerance=policy.tolerance,
            )
        except (CalibrationError, KeyError, TypeError, ValueError) as exc:
            return _calibration_human_review(
                "prediction members cannot be evaluated by the calibration",
                failure="invalid_prediction_members",
                path=path,
                task=artifact.task,
                detail=str(exc),
            )
        outcomes.append(outcome)
        alphas.append(artifact.alpha)
        reports.append(
            {
                "task": artifact.task,
                "mode": mode,
                "unit": artifact.unit,
                "stratum": stratum,
                "decision": outcome.decision.value,
                "bound": outcome.bound,
                "quantile": outcome.quantile,
                "spread": outcome.spread,
                "tolerance": policy.tolerance,
                "reason": outcome.reason,
                "context": dict(outcome.context),
                "artifact": str(path),
            }
        )
    joint = combine_calibration_decisions(outcomes, alphas)
    return {
        "artifact_version": DRY_RUN_ARTIFACT_VERSION,
        "status": joint.decision.value,
        "calibrated": joint.decision is not CalibrationDecision.HUMAN_REVIEW,
        "reason": joint.reason,
        "joint_alpha": joint.joint_alpha,
        "worst_case_coverage": joint.worst_case_coverage,
        "context": dict(joint.context),
        "ood_evaluation": {
            "method": "approved_policy_stratum_match",
            "evaluated_structured_rules": False,
        },
        "targets": reports,
    }


def _calibration_human_review(
    reason: str,
    *,
    failure: str,
    path: Path | None = None,
    task: str | None = None,
    detail: str | None = None,
    context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    failure_context = {
        "failure": failure,
        **({"path": str(path)} if path is not None else {}),
        **({"task": task} if task is not None else {}),
        **({"detail": detail} if detail is not None else {}),
        **dict(context or {}),
    }
    return {
        "artifact_version": DRY_RUN_ARTIFACT_VERSION,
        "status": "human_review",
        "calibrated": False,
        "reason": reason,
        "joint_alpha": None,
        "worst_case_coverage": None,
        "ood_evaluation": {
            "method": "approved_policy_stratum_match",
            "evaluated_structured_rules": False,
        },
        "context": failure_context,
        "targets": [
            {
                "task": task,
                "decision": "human_review",
                "reason": reason,
                "context": failure_context,
                **({"artifact": str(path)} if path is not None else {}),
            }
        ],
    }


def dry_run_model_fingerprint(
    checkpoints: Sequence[str | os.PathLike[str]],
    config: str | os.PathLike[str],
) -> str:
    """Return the exact checkpoint/config identity used by WP2 calibration."""
    checkpoint_paths = tuple(Path(path) for path in checkpoints)
    config_path = Path(config)
    if not checkpoint_paths:
        raise DryRunError("at least one checkpoint is required")
    return _hash_payload(
        {
            "checkpoints": [_hash_file(path) for path in checkpoint_paths],
            "config": _hash_file(config_path),
        }
    )


def _hash_file(path: Path) -> str:
    try:
        return _hash_bytes(path.read_bytes())
    except OSError as exc:
        raise DryRunError(f"cannot hash required input {path}: {exc}") from exc


def _hash_payload(value: object) -> str:
    return _hash_bytes(_canonical_bytes(value))


def _hash_bytes(value: bytes) -> str:
    return f"sha256:{hashlib.sha256(value).hexdigest()}"


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        _hash_value(value),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            _json_value(value),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    if hasattr(value, "tolist"):
        return value.tolist()
    return value


def _hash_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _hash_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_hash_value(item) for item in value]
    if isinstance(value, np.ndarray):
        return {
            "dtype": value.dtype.str,
            "shape": list(value.shape),
            "data": value.tobytes().hex(),
        }
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    return value


def _write_immutable(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        temporary.write_bytes(value)
        try:
            os.link(temporary, path)
        except FileExistsError as exc:
            raise DryRunError(
                f"dry-run output already exists and is immutable: {path}"
            ) from exc
    finally:
        temporary.unlink(missing_ok=True)
