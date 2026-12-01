"""Translation-invariant periodic and nonperiodic atomic graph construction."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Integral
from typing import Any

import numpy as np
import numpy.typing as npt

from spinham_ml.schema import SpinHamRecord


class GraphConstructionError(ValueError):
    """Raised when atomic geometry cannot produce a valid neighbor graph."""


@dataclass(frozen=True)
class GraphConfig:
    """Controls neighbor generation for periodic and cluster structures."""

    cutoff: float = 5.5
    max_neighbors: int = 64
    include_self_images: bool = False

    def __post_init__(self) -> None:
        if not np.isfinite(self.cutoff) or self.cutoff <= 0:
            raise GraphConstructionError("cutoff must be finite and positive")
        if (
            isinstance(self.max_neighbors, bool)
            or not isinstance(self.max_neighbors, Integral)
            or self.max_neighbors < 1
        ):
            raise GraphConstructionError("max_neighbors must be a positive integer")


@dataclass(frozen=True)
class AtomicGraph:
    """Graph arrays over one canonical atomic structure."""

    atomic_numbers: npt.NDArray[np.int64]
    positions: npt.NDArray[np.float64]
    cell: npt.NDArray[np.float64] | None
    edge_index: npt.NDArray[np.int64]
    edge_shift: npt.NDArray[np.int64]
    edge_vector: npt.NDArray[np.float64]
    edge_distance: npt.NDArray[np.float64]
    defect_offset: npt.NDArray[np.float64]
    defect_distance: npt.NDArray[np.float64]
    is_periodic: bool

    def as_dict(self) -> dict[str, Any]:
        """Return independent arrays suitable for conversion to ML tensors."""
        return {
            "atomic_numbers": self.atomic_numbers.copy(),
            "positions": self.positions.copy(),
            "cell": None if self.cell is None else self.cell.copy(),
            "edge_index": self.edge_index.copy(),
            "edge_shift": self.edge_shift.copy(),
            "edge_vector": self.edge_vector.copy(),
            "edge_distance": self.edge_distance.copy(),
            "defect_offset": self.defect_offset.copy(),
            "defect_distance": self.defect_distance.copy(),
            "is_periodic": self.is_periodic,
        }


def build_graph(
    structure: SpinHamRecord | Mapping[str, Any],
    *,
    config: GraphConfig | None = None,
) -> AtomicGraph:
    """Build deterministic radius neighbors from a record or T4 example."""
    settings = config or GraphConfig()
    values = _structure_values(structure)
    positions = values["positions"]
    numbers = values["atomic_numbers"]
    is_periodic = values["is_periodic"]
    cell = values["cell"]

    if positions.ndim != 2 or positions.shape[1] != 3 or not len(positions):
        raise GraphConstructionError("positions must have shape (N, 3), N > 0")
    if numbers.shape != (len(positions),):
        raise GraphConstructionError("atomic_numbers must have shape (N,)")
    if is_periodic:
        if cell is None or cell.shape != (3, 3):
            raise GraphConstructionError("periodic graphs require a (3, 3) cell")
        if abs(float(np.linalg.det(cell))) <= 1e-12:
            raise GraphConstructionError("periodic cell must be nonsingular")
    elif cell is not None:
        raise GraphConstructionError("cluster graphs require cell=None")

    if values["defect_center"] is None:
        defect_offset = np.zeros((len(positions), 3), dtype=np.float64)
    else:
        defect_offset = np.stack(
            [
                _nearest_vector(
                    values["defect_center"] - position,
                    cell if is_periodic else None,
                )
                for position in positions
            ]
        )
    edges: list[tuple[int, int, tuple[int, int, int], npt.NDArray[np.float64]]] = []
    for target in range(len(positions)):
        candidates = _target_neighbors(
            target,
            positions,
            cell,
            settings.cutoff,
            settings.include_self_images,
        )
        candidates.sort(
            key=lambda item: (
                float(np.dot(item[3], item[3])),
                item[0],
                item[2],
            )
        )
        if len(candidates) > settings.max_neighbors:
            cutoff_distance_squared = float(
                np.dot(
                    candidates[settings.max_neighbors - 1][3],
                    candidates[settings.max_neighbors - 1][3],
                )
            )
            candidates = [
                candidate
                for candidate in candidates
                if float(np.dot(candidate[3], candidate[3]))
                <= cutoff_distance_squared + 1e-12
            ]
        edges.extend(candidates)

    edge_index = np.empty((2, len(edges)), dtype=np.int64)
    edge_shift = np.empty((len(edges), 3), dtype=np.int64)
    edge_vector = np.empty((len(edges), 3), dtype=np.float64)
    for edge, (source, target, shift, vector) in enumerate(edges):
        edge_index[:, edge] = source, target
        edge_shift[edge] = shift
        edge_vector[edge] = vector
    edge_distance = np.linalg.norm(edge_vector, axis=1)
    return AtomicGraph(
        atomic_numbers=numbers,
        positions=positions,
        cell=cell,
        edge_index=edge_index,
        edge_shift=edge_shift,
        edge_vector=edge_vector,
        edge_distance=edge_distance,
        defect_offset=defect_offset,
        defect_distance=np.linalg.norm(defect_offset, axis=1),
        is_periodic=is_periodic,
    )


def _structure_values(
    structure: SpinHamRecord | Mapping[str, Any],
) -> dict[str, Any]:
    if isinstance(structure, SpinHamRecord):
        return {
            "atomic_numbers": structure.atomic_numbers.astype(np.int64, copy=True),
            "positions": structure.positions.astype(np.float64, copy=True),
            "cell": (
                None
                if structure.cell is None
                else structure.cell.astype(np.float64, copy=True)
            ),
            "defect_center": (
                None
                if structure.defect_center is None
                else structure.defect_center.astype(np.float64, copy=True)
            ),
            "is_periodic": structure.is_periodic,
        }
    required = {
        "atomic_numbers",
        "positions",
        "cell",
        "defect_center",
        "is_periodic",
    }
    missing = required - set(structure)
    if missing:
        raise GraphConstructionError(f"structure is missing fields: {sorted(missing)}")
    values: dict[str, Any] = {}
    for name in ("atomic_numbers", "positions", "cell", "defect_center"):
        value = structure[name]
        if value is None or _is_empty_cell(name, structure):
            values[name] = None
            continue
        values[name] = np.asarray(_to_numpy(value)).copy()
    periodic = np.asarray(_to_numpy(structure["is_periodic"])).item()
    if not isinstance(periodic, (bool, np.bool_)):
        raise GraphConstructionError("is_periodic must be a bool")
    values["is_periodic"] = bool(periodic)
    values["atomic_numbers"] = values["atomic_numbers"].astype(
        np.int64, copy=False
    )
    values["positions"] = values["positions"].astype(np.float64, copy=False)
    if values["defect_center"] is not None:
        values["defect_center"] = values["defect_center"].astype(
            np.float64, copy=False
        )
    if values["cell"] is not None:
        values["cell"] = values["cell"].astype(np.float64, copy=False)
    return values


def _is_empty_cell(name: str, structure: Mapping[str, Any]) -> bool:
    if name != "cell":
        return False
    available = structure.get("available_cell")
    if available is None:
        return False
    return not bool(np.asarray(_to_numpy(available)).item())


def _to_numpy(value: Any) -> Any:
    detach = getattr(value, "detach", None)
    if detach is not None:
        value = detach()
    cpu = getattr(value, "cpu", None)
    if cpu is not None:
        value = cpu()
    numpy = getattr(value, "numpy", None)
    return numpy() if numpy is not None else value


def _target_neighbors(
    target: int,
    positions: npt.NDArray[np.float64],
    cell: npt.NDArray[np.float64] | None,
    cutoff: float,
    include_self_images: bool,
) -> list[tuple[int, int, tuple[int, int, int], npt.NDArray[np.float64]]]:
    candidates = []
    for source in range(len(positions)):
        displacement = positions[source] - positions[target]
        if cell is None:
            if source == target:
                continue
            vector = displacement
            if np.linalg.norm(vector) <= cutoff:
                candidates.append((source, target, (0, 0, 0), vector))
            continue

        for shift in _image_shifts(displacement, cell, cutoff):
            if source == target and shift == (0, 0, 0):
                continue
            if source == target and not include_self_images:
                continue
            shift_array = np.asarray(shift, dtype=np.float64)
            vector = displacement + shift_array @ cell
            if np.linalg.norm(vector) <= cutoff + 1e-12:
                candidates.append((source, target, shift, vector))
    return candidates


def _image_shifts(
    displacement: npt.NDArray[np.float64],
    cell: npt.NDArray[np.float64],
    radius: float,
) -> list[tuple[int, int, int]]:
    inverse = np.linalg.inv(cell)
    fractional = displacement @ inverse
    component_bounds = radius * np.linalg.norm(inverse, axis=0) + 1e-12
    ranges = [
        range(
            int(np.ceil(-fractional[index] - component_bounds[index])),
            int(np.floor(-fractional[index] + component_bounds[index])) + 1,
        )
        for index in range(3)
    ]
    return [
        (int(first), int(second), int(third))
        for first in ranges[0]
        for second in ranges[1]
        for third in ranges[2]
    ]


def _nearest_vector(
    displacement: npt.NDArray[np.float64],
    cell: npt.NDArray[np.float64] | None,
) -> npt.NDArray[np.float64]:
    if cell is None:
        return displacement.copy()
    initial = displacement
    radius = float(np.linalg.norm(initial)) + np.max(np.linalg.norm(cell, axis=1))
    candidates = [
        displacement + np.asarray(shift, dtype=np.float64) @ cell
        for shift in _image_shifts(displacement, cell, radius)
    ]
    return min(
        candidates,
        key=lambda value: (
            float(np.dot(value, value)),
            tuple(value.tolist()),
        ),
    )
