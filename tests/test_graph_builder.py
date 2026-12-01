from __future__ import annotations

import numpy as np
import pytest

from spinham_ml.data import GraphConfig as ExportedGraphConfig
from spinham_ml.data.graph_builder import (
    AtomicGraph,
    GraphConfig,
    GraphConstructionError,
    build_graph,
)
from spinham_ml.models import atomic_descriptors


def _structure(
    positions: list[list[float]],
    *,
    periodic: bool = False,
    cell: list[list[float]] | None = None,
) -> dict[str, object]:
    return {
        "atomic_numbers": np.asarray([6] * len(positions), dtype=np.int64),
        "positions": np.asarray(positions, dtype=np.float64),
        "cell": None if cell is None else np.asarray(cell, dtype=np.float64),
        "available_cell": np.asarray(periodic),
        "defect_center": np.zeros(3),
        "is_periodic": np.asarray(periodic),
    }


def test_cluster_radius_graph_is_directed_and_handles_no_neighbors() -> None:
    graph = build_graph(
        _structure([[0.0, 0.0, 0.0], [1.5, 0.0, 0.0]]),
        config=GraphConfig(cutoff=2.0),
    )

    assert graph.edge_index.tolist() == [[1, 0], [0, 1]]
    np.testing.assert_allclose(graph.edge_distance, [1.5, 1.5])

    isolated = build_graph(
        _structure([[0.0, 0.0, 0.0], [3.0, 0.0, 0.0]]),
        config=GraphConfig(cutoff=1.0),
    )
    assert isolated.edge_index.shape == (2, 0)
    assert isolated.edge_vector.shape == (0, 3)


def test_periodic_boundary_edges_preserve_source_image() -> None:
    graph = build_graph(
        _structure(
            [[0.1, 0.0, 0.0], [9.9, 0.0, 0.0]],
            periodic=True,
            cell=[[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]],
        ),
        config=GraphConfig(cutoff=0.5),
    )

    assert graph.edge_index.tolist() == [[1, 0], [0, 1]]
    assert graph.edge_shift.tolist() == [[-1, 0, 0], [1, 0, 0]]
    np.testing.assert_allclose(graph.edge_vector, [[-0.2, 0.0, 0.0], [0.2, 0.0, 0.0]])


def test_self_images_are_explicit_and_deterministic() -> None:
    structure = _structure(
        [[0.0, 0.0, 0.0]],
        periodic=True,
        cell=[[2.0, 0.0, 0.0], [0.0, 8.0, 0.0], [0.0, 0.0, 8.0]],
    )

    no_images = build_graph(structure, config=GraphConfig(cutoff=2.1))
    with_images = build_graph(
        structure,
        config=GraphConfig(cutoff=2.1, include_self_images=True),
    )

    assert no_images.edge_index.size == 0
    assert with_images.edge_shift.tolist() == [[-1, 0, 0], [1, 0, 0]]


def test_triclinic_graph_and_defect_offsets_are_translation_invariant() -> None:
    structure = _structure(
        [[0.2, 0.0, 0.0], [4.8, 2.0, 0.0]],
        periodic=True,
        cell=[[5.0, 0.0, 0.0], [4.0, 5.0, 0.0], [0.0, 0.0, 7.0]],
    )
    original = build_graph(structure, config=GraphConfig(cutoff=1.0))
    translated = dict(structure)
    translation = np.asarray([12.3, -7.1, 4.9])
    translated["positions"] = np.asarray(structure["positions"]) + translation
    translated["defect_center"] = (
        np.asarray(structure["defect_center"]) + translation
    )
    moved = build_graph(translated, config=GraphConfig(cutoff=1.0))

    np.testing.assert_array_equal(moved.edge_index, original.edge_index)
    np.testing.assert_array_equal(moved.edge_shift, original.edge_shift)
    np.testing.assert_allclose(moved.edge_vector, original.edge_vector)
    np.testing.assert_allclose(moved.defect_offset, original.defect_offset)


def test_max_neighbors_uses_distance_then_atom_and_image_order() -> None:
    structure = _structure(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]]
    )
    graph = build_graph(
        structure, config=GraphConfig(cutoff=2.0, max_neighbors=1)
    )

    assert graph.edge_index.T.tolist() == [[1, 0], [2, 0], [0, 1], [0, 2]]


def test_soft_neighbor_cap_preserves_equal_distance_chemistry() -> None:
    original = _structure(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]]
    )
    original["atomic_numbers"] = np.asarray([8, 6, 7])
    permuted = dict(original)
    order = np.asarray([0, 2, 1])
    permuted["positions"] = np.asarray(original["positions"])[order]
    permuted["atomic_numbers"] = np.asarray(original["atomic_numbers"])[order]
    config = ExportedGraphConfig(cutoff=1.5, max_neighbors=1)

    first = build_graph(original, config=config)
    second = build_graph(permuted, config=config)
    first_species = sorted(
        first.atomic_numbers[first.edge_index[0, first.edge_index[1] == 0]]
        .tolist()
    )
    second_species = sorted(
        second.atomic_numbers[second.edge_index[0, second.edge_index[1] == 0]]
        .tolist()
    )

    assert first_species == second_species == [6, 7]


@pytest.mark.parametrize("value", [0, -1, 1.5, True, "2", None])
def test_graph_config_rejects_invalid_max_neighbors(value: object) -> None:
    with pytest.raises(GraphConstructionError, match="max_neighbors"):
        GraphConfig(max_neighbors=value)  # type: ignore[arg-type]


def test_duplicate_coordinates_do_not_create_duplicate_edges() -> None:
    graph = build_graph(_structure([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]))

    assert graph.edge_index.shape == (2, 2)
    assert len({tuple(row) for row in graph.edge_index.T}) == 2


def test_graph_rejects_inconsistent_dense_dataset_geometry() -> None:
    structure = _structure([[0.0, 0.0, 0.0]])
    structure["is_periodic"] = np.asarray(True)
    structure["available_cell"] = np.asarray(False)

    with pytest.raises(GraphConstructionError, match="cell"):
        build_graph(structure)


def test_atomic_descriptors_are_continuous_and_host_independent() -> None:
    numbers = np.asarray([1, 5, 6, 7, 12, 14], dtype=np.int64)
    descriptors = atomic_descriptors(numbers)

    assert descriptors.shape == (6, 7)
    assert np.all(np.isfinite(descriptors))
    np.testing.assert_array_equal(
        descriptors,
        atomic_descriptors(numbers.copy()),
    )
    assert descriptors[2, 0] == pytest.approx(6 / 118)
    assert descriptors[:, -1].tolist() == [1.0] * 6


@pytest.mark.model
def test_embedding_supports_geometry_only_and_magnetic_moment() -> None:
    torch = pytest.importorskip("torch")
    from spinham_ml.models import AtomEmbedding

    numbers = torch.tensor([5, 7, 14], dtype=torch.long)
    model = AtomEmbedding(embedding_dim=8)

    geometry_only = model(numbers, available_magmoms_low=torch.tensor(False))
    with_prior = model(
        numbers,
        magmoms_low=torch.tensor([0.1, 0.2, 0.0]),
        available_magmoms_low=torch.tensor(True),
    )

    assert isinstance(geometry_only, torch.Tensor)
    assert geometry_only.shape == with_prior.shape == (3, 8)
    assert not torch.equal(geometry_only, with_prior)

    batched = model(
        torch.tensor([5, 7, 14, 8, 12], dtype=torch.long),
        magmoms_low=torch.tensor([0.1, 0.2, 0.0, 0.4, 0.5]),
        available_magmoms_low=torch.tensor([True, False]),
        batch=torch.tensor([0, 0, 0, 1, 1]),
    )
    assert batched.shape == (5, 8)


def test_atomic_graph_copy_mapping_has_no_shared_arrays() -> None:
    graph = build_graph(_structure([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]))
    values = graph.as_dict()

    values["positions"][0, 0] = 99.0

    assert graph.positions[0, 0] == 0.0
    assert isinstance(graph, AtomicGraph)
