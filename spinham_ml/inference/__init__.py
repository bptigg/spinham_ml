"""Inference and reproducible prediction helpers."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .calibration import (
        CalibrationDecision,
        CalibrationError,
        CalibrationSample,
        JointCalibrationDecision,
        NormBound,
        NormConformalCalibration,
        combine_calibration_decisions,
        validate_family_partitions,
    )
    from .calibration_policy import (
        CalibrationPolicy,
        load_calibration_policy,
        unanswered_calibration_questions,
    )
    from .dry_run import (
        DRY_RUN_ARTIFACT_VERSION,
        DryRunError,
        dry_run_model_fingerprint,
        run_dry_run,
    )
    from .predictor import (
        InferenceError,
        InferencePredictor,
        SpinHamInference,
        load_inference_predictor,
        save_prediction_artifact,
        validate_prediction_artifact,
    )
    from .synthetic_calibration import (
        SYNTHETIC_CALIBRATION_VERSION,
        SyntheticCalibrationPartition,
        SyntheticCalibrationPopulations,
        generate_synthetic_calibration_populations,
    )

__all__ = [
    "CalibrationDecision",
    "CalibrationError",
    "CalibrationPolicy",
    "CalibrationSample",
    "DRY_RUN_ARTIFACT_VERSION",
    "DryRunError",
    "InferenceError",
    "InferencePredictor",
    "JointCalibrationDecision",
    "NormBound",
    "NormConformalCalibration",
    "SpinHamInference",
    "SYNTHETIC_CALIBRATION_VERSION",
    "SyntheticCalibrationPartition",
    "SyntheticCalibrationPopulations",
    "combine_calibration_decisions",
    "dry_run_model_fingerprint",
    "generate_synthetic_calibration_populations",
    "load_calibration_policy",
    "load_inference_predictor",
    "run_dry_run",
    "save_prediction_artifact",
    "unanswered_calibration_questions",
    "validate_prediction_artifact",
    "validate_family_partitions",
]


def __getattr__(name: str) -> Any:
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    if name in {
        "CalibrationPolicy",
        "load_calibration_policy",
        "unanswered_calibration_questions",
    }:
        from . import calibration_policy

        return getattr(calibration_policy, name)
    if name in {
        "DRY_RUN_ARTIFACT_VERSION",
        "DryRunError",
        "dry_run_model_fingerprint",
        "run_dry_run",
    }:
        from . import dry_run

        return getattr(dry_run, name)
    if name in {
        "SYNTHETIC_CALIBRATION_VERSION",
        "SyntheticCalibrationPartition",
        "SyntheticCalibrationPopulations",
        "generate_synthetic_calibration_populations",
    }:
        from . import synthetic_calibration

        return getattr(synthetic_calibration, name)
    if (
        name.startswith("Calibration")
        or name.startswith("Norm")
        or name in {
            "JointCalibrationDecision",
            "combine_calibration_decisions",
            "validate_family_partitions",
        }
    ):
        from . import calibration

        return getattr(calibration, name)
    from . import predictor

    return getattr(predictor, name)
