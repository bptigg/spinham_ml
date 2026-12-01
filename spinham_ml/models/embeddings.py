"""Host-agnostic continuous atom features and trainable embeddings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt


class EmbeddingError(ValueError):
    """Raised for invalid atomic embedding inputs."""


_COVALENT_RADII: dict[int, float] = {
    1: 0.31, 2: 0.28, 3: 1.28, 4: 0.96, 5: 0.84, 6: 0.76, 7: 0.71,
    8: 0.66, 9: 0.57, 10: 0.58, 11: 1.66, 12: 1.41, 13: 1.21,
    14: 1.11, 15: 1.07, 16: 1.05, 17: 1.02, 18: 1.06, 19: 2.03,
    20: 1.76, 21: 1.70, 22: 1.60, 23: 1.53, 24: 1.39, 25: 1.39,
    26: 1.32, 27: 1.26, 28: 1.24, 29: 1.32, 30: 1.22, 31: 1.22,
    32: 1.20, 33: 1.19, 34: 1.20, 35: 1.20, 36: 1.16,
}
_ELECTRONEGATIVITY: dict[int, float] = {
    1: 2.20, 3: 0.98, 4: 1.57, 5: 2.04, 6: 2.55, 7: 3.04, 8: 3.44,
    9: 3.98, 11: 0.93, 12: 1.31, 13: 1.61, 14: 1.90, 15: 2.19,
    16: 2.58, 17: 3.16, 19: 0.82, 20: 1.00, 21: 1.36, 22: 1.54,
    23: 1.63, 24: 1.66, 25: 1.55, 26: 1.83, 27: 1.88, 28: 1.91,
    29: 1.90, 30: 1.65, 31: 1.81, 32: 2.01, 33: 2.18, 34: 2.55,
    35: 2.96,
}


@dataclass(frozen=True)
class AtomFeatureTable:
    """Reference continuous features for one element."""

    atomic_number: int
    period: int
    group: int
    valence_electrons: float
    covalent_radius: float
    electronegativity: float
    descriptor_known: float

    def as_array(self) -> npt.NDArray[np.float64]:
        """Return normalized model-boundary features."""
        return np.asarray(
            [
                self.atomic_number / 118.0,
                self.period / 7.0,
                self.group / 18.0,
                self.valence_electrons / 18.0,
                self.covalent_radius / 2.5,
                self.electronegativity / 4.0,
                self.descriptor_known,
            ],
            dtype=np.float64,
        )


def atomic_descriptors(
    atomic_numbers: npt.ArrayLike,
) -> npt.NDArray[np.float64]:
    """Return host-agnostic, normalized features in atomic-number order."""
    numbers = np.asarray(atomic_numbers)
    if numbers.dtype.kind not in {"i", "u"} or numbers.ndim != 1:
        raise EmbeddingError("atomic_numbers must be a one-dimensional integer array")
    if np.any(numbers < 1) or np.any(numbers > 118):
        raise EmbeddingError("atomic_numbers must be in the range 1..118")
    return np.stack(
        [_element_feature(int(number)).as_array() for number in numbers]
    )


def _element_feature(atomic_number: int) -> AtomFeatureTable:
    period, group = _period_group(atomic_number)
    if group <= 2:
        valence = float(group)
    elif 3 <= group <= 12:
        valence = float(group)
    else:
        valence = float(group - 10)
    radius = _COVALENT_RADII.get(atomic_number)
    electronegativity = _ELECTRONEGATIVITY.get(atomic_number)
    known = radius is not None and electronegativity is not None
    return AtomFeatureTable(
        atomic_number=atomic_number,
        period=period,
        group=group,
        valence_electrons=valence,
        covalent_radius=radius if radius is not None else _periodic_radius(period),
        electronegativity=(
            electronegativity
            if electronegativity is not None
            else 1.0 + (group - 1.0) / 6.0
        ),
        descriptor_known=float(known),
    )


def _period_group(atomic_number: int) -> tuple[int, int]:
    periods = (
        (1, 2),
        (3, 10),
        (11, 18),
        (19, 36),
        (37, 54),
        (55, 86),
        (87, 118),
    )
    for index, (first, last) in enumerate(periods, start=1):
        if first <= atomic_number <= last:
            period = index
            break
    else:
        raise EmbeddingError(f"unsupported atomic number {atomic_number}")

    if atomic_number in {1, 3, 11, 19, 37, 55, 87}:
        group = 1
    elif atomic_number in {2, 10, 18, 36, 54, 86, 118}:
        group = 18
    elif period <= 3:
        if atomic_number <= 4:
            group = atomic_number - 2
        elif atomic_number <= 10:
            group = atomic_number + 8
        elif atomic_number <= 12:
            group = atomic_number - 10
        else:
            group = atomic_number
    elif period in {4, 5}:
        first = 19 if period == 4 else 37
        group = atomic_number - first + 1
    elif period == 6:
        if atomic_number <= 56:
            group = atomic_number - 54
        elif 57 <= atomic_number <= 71:
            group = 3
        else:
            group = atomic_number - 68
    else:
        if atomic_number <= 88:
            group = atomic_number - 86
        elif 89 <= atomic_number <= 103:
            group = 3
        else:
            group = atomic_number - 100
    return period, min(max(group, 1), 18)


def _periodic_radius(period: int) -> float:
    """Provide an explicit periodic-trend estimate when no tabulated value exists."""
    return 0.30 + period * 0.28


def _require_torch() -> Any:
    try:
        import torch
    except ImportError as exc:
        raise EmbeddingError(
            "AtomEmbedding requires the optional 'ml' dependencies"
        ) from exc
    return torch


class AtomEmbedding:
    """Torch module combining learned element and continuous chemistry features."""

    def __new__(cls, *args: Any, **kwargs: Any) -> Any:
        torch = _require_torch()

        class _AtomEmbedding(torch.nn.Module):
            def __init__(
                self,
                embedding_dim: int = 64,
                *,
                include_magnetic_moment: bool = True,
                magnetic_moment_scale: float = 5.0,
            ) -> None:
                super().__init__()
                if embedding_dim < 1:
                    raise EmbeddingError("embedding_dim must be positive")
                self.include_magnetic_moment = include_magnetic_moment
                if not np.isfinite(magnetic_moment_scale) or magnetic_moment_scale <= 0:
                    raise EmbeddingError(
                        "magnetic_moment_scale must be finite and positive"
                    )
                self.magnetic_moment_scale = magnetic_moment_scale
                self.atomic_embedding = torch.nn.Embedding(119, embedding_dim)
                continuous_width = 7 + int(include_magnetic_moment) * 2
                self.feature_projection = torch.nn.Sequential(
                    torch.nn.Linear(continuous_width, embedding_dim),
                    torch.nn.SiLU(),
                    torch.nn.Linear(embedding_dim, embedding_dim),
                )

            def forward(
                self,
                atomic_numbers: Any,
                magmoms_low: Any | None = None,
                *,
                available_magmoms_low: Any | None = None,
                batch: Any | None = None,
            ) -> Any:
                if atomic_numbers.ndim != 1:
                    raise EmbeddingError("atomic_numbers must have shape (N,)")
                descriptors = torch.as_tensor(
                    atomic_descriptors(atomic_numbers.detach().cpu().numpy()),
                    dtype=self.atomic_embedding.weight.dtype,
                    device=atomic_numbers.device,
                )
                if self.include_magnetic_moment:
                    if magmoms_low is None:
                        moments = torch.zeros(
                            (len(atomic_numbers),),
                            dtype=descriptors.dtype,
                            device=atomic_numbers.device,
                        )
                        available = torch.zeros(
                            (len(atomic_numbers), 1),
                            dtype=descriptors.dtype,
                            device=atomic_numbers.device,
                        )
                    else:
                        moments = torch.as_tensor(
                            magmoms_low,
                            dtype=descriptors.dtype,
                            device=atomic_numbers.device,
                        ).reshape(-1)
                        if moments.numel() != len(atomic_numbers):
                            raise EmbeddingError(
                                "magmoms_low must contain one value per atom"
                            )
                        available = torch.ones(
                            (len(atomic_numbers), 1),
                            dtype=descriptors.dtype,
                            device=atomic_numbers.device,
                        )
                    if available_magmoms_low is not None:
                        graph_availability = torch.as_tensor(
                            available_magmoms_low,
                            dtype=torch.bool,
                            device=atomic_numbers.device,
                        ).reshape(-1)
                        if graph_availability.numel() == 1:
                            node_availability = graph_availability.expand(
                                len(atomic_numbers)
                            )
                        elif graph_availability.numel() == len(atomic_numbers):
                            node_availability = graph_availability
                        else:
                            if batch is None:
                                raise EmbeddingError(
                                    "batch is required for graph-level availability"
                                )
                            graph_batch = torch.as_tensor(
                                batch,
                                dtype=torch.long,
                                device=atomic_numbers.device,
                            )
                            if (
                                graph_batch.numel() != len(atomic_numbers)
                                or graph_batch.min() < 0
                                or graph_batch.max() >= graph_availability.numel()
                            ):
                                raise EmbeddingError(
                                    "batch indices do not match availability values"
                                )
                            node_availability = graph_availability[graph_batch]
                        moments = torch.where(
                            node_availability,
                            moments,
                            torch.zeros_like(moments),
                        )
                        available = node_availability.to(descriptors.dtype).reshape(
                            -1, 1
                        )
                    descriptors = torch.cat(
                        (
                            descriptors,
                            (moments / self.magnetic_moment_scale).unsqueeze(-1),
                            available,
                        ),
                        dim=-1,
                    )
                return self.atomic_embedding(atomic_numbers) + self.feature_projection(
                    descriptors
                )

        return _AtomEmbedding(*args, **kwargs)
