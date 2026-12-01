"""Training utilities for masked multi-task spin-Hamiltonian models."""

from .losses import (
    LossResult,
    MultiTaskLoss,
    TargetScales,
    TrainingDataError,
)
from .metrics import (
    EnsembleMetrics,
    MetricGroup,
    compute_ensemble_metrics,
    compute_physical_metrics,
)
from .trainer import (
    CurriculumStage,
    SpinHamTrainer,
    TrainingConfig,
    TrainingError,
    train_checkpoint_ensemble,
)

__all__ = [
    "CurriculumStage",
    "EnsembleMetrics",
    "LossResult",
    "MetricGroup",
    "MultiTaskLoss",
    "SpinHamTrainer",
    "TargetScales",
    "TrainingConfig",
    "TrainingDataError",
    "TrainingError",
    "compute_ensemble_metrics",
    "compute_physical_metrics",
    "train_checkpoint_ensemble",
]
