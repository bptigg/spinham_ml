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
    from .predictor import (
        InferenceError,
        InferencePredictor,
        SpinHamInference,
        load_inference_predictor,
        save_prediction_artifact,
    )

__all__ = [
    "CalibrationDecision",
    "CalibrationError",
    "CalibrationPolicy",
    "CalibrationSample",
    "InferenceError",
    "InferencePredictor",
    "JointCalibrationDecision",
    "NormBound",
    "NormConformalCalibration",
    "SpinHamInference",
    "combine_calibration_decisions",
    "load_calibration_policy",
    "load_inference_predictor",
    "save_prediction_artifact",
    "unanswered_calibration_questions",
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
