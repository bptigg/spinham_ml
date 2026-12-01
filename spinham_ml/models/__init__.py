"""Model components for spinham_ml."""

from .embeddings import AtomEmbedding, AtomFeatureTable, atomic_descriptors

__all__ = [
    "AtomEmbedding",
    "AtomFeatureTable",
    "EquivariantBackbone",
    "PredictorModelConfig",
    "SpinHamPredictor",
    "TensorConversion",
    "atomic_descriptors",
]


def __getattr__(name: str):
    if name == "EquivariantBackbone":
        from .backbone import EquivariantBackbone

        return EquivariantBackbone
    if name in {"PredictorModelConfig", "SpinHamPredictor"}:
        from .predictor_model import PredictorModelConfig, SpinHamPredictor

        return {
            "PredictorModelConfig": PredictorModelConfig,
            "SpinHamPredictor": SpinHamPredictor,
        }[name]
    if name == "TensorConversion":
        from .tensor_heads import TensorConversion

        return TensorConversion
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
