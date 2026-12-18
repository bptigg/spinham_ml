from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("e3nn")

from spinham_ml.models import (  # noqa: E402
    PredictorModelConfig,
    SpinHamPredictor,
)


def _model() -> Any:
    torch.manual_seed(17)
    return (
        SpinHamPredictor(
            PredictorModelConfig(
                hidden_channels=2,
                num_layers=2,
                l_max=2,
                radial_basis_count=4,
                embedding_dim=8,
                modality_dropout=0.0,
            )
        )
        .double()
        .eval()
    )


def _input() -> dict[str, torch.Tensor]:
    node_count = 3
    zfs = torch.diag(torch.tensor([1.0, -0.5, -0.5], dtype=torch.float64))
    efg = torch.randn(node_count, 3, 3, dtype=torch.float64)
    efg = 0.5 * (efg + efg.transpose(-1, -2))
    efg = (
        efg
        - torch.eye(3, dtype=torch.float64)
        * efg.diagonal(dim1=-2, dim2=-1).mean(-1)[..., None, None]
    )
    torch.manual_seed(23)
    return {
        "atomic_numbers": torch.tensor([6, 7, 14]),
        "batch": torch.zeros(node_count, dtype=torch.long),
        "edge_index": torch.tensor([[0, 1, 1, 2, 2, 0], [1, 0, 2, 1, 0, 2]]),
        "edge_vector": torch.tensor(
            [
                [1.0, 0.2, 0.0],
                [-1.0, -0.2, 0.0],
                [0.2, 1.0, 0.5],
                [-0.2, -1.0, -0.5],
                [-0.7, 0.4, 1.1],
                [0.7, -0.4, -1.1],
            ],
            dtype=torch.float64,
        ),
        "edge_distance": torch.tensor(
            [1.0199, 1.0199, 1.1358, 1.1358, 1.4089, 1.4089],
            dtype=torch.float64,
        ),
        "defect_distance": torch.tensor(
            [0.2, 1.0, 1.2], dtype=torch.float64
        ),
        "magmoms_low": torch.tensor([0.1, 0.2, -0.3], dtype=torch.float64),
        "available_magmoms_low": torch.tensor(True),
        "zfs_D_matrix_low": zfs.unsqueeze(0),
        "available_zfs_low": torch.tensor(True),
        "zfs_D_ss_low": (0.3 * zfs).unsqueeze(0),
        "available_zfs_ss_low": torch.tensor(True),
        "hyperfine_elec_low": torch.randn(
            node_count, 3, 3, dtype=torch.float64
        ),
        "available_hyperfine_low": torch.tensor(True),
        "efg_V_matrix_low": efg,
        "available_efg_low": torch.tensor(True),
    }


def _rotate_rank2(tensor: torch.Tensor, rotation: torch.Tensor) -> torch.Tensor:
    return torch.einsum("ai,...ij,bj->...ab", rotation, tensor, rotation)


def _rotate_rank4(tensor: torch.Tensor, rotation: torch.Tensor) -> torch.Tensor:
    return torch.einsum(
        "ai,bj,ck,dl,...ijkl->...abcd",
        rotation,
        rotation,
        rotation,
        rotation,
        tensor,
    )


@pytest.mark.model
@pytest.mark.parametrize(
    "rotation",
    (
        torch.tensor(
            [[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]],
            dtype=torch.float64,
        ),
        torch.tensor(
            [[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
            dtype=torch.float64,
        ),
    ),
    ids=("proper-rotation", "reflection"),
)
def test_model_is_o3_equivariant(rotation: torch.Tensor) -> None:
    model = _model()
    data = _input()
    expected = model(data)
    transformed = dict(data)
    transformed["edge_vector"] = data["edge_vector"] @ rotation.T
    for field in (
        "zfs_D_matrix_low",
        "zfs_D_ss_low",
        "hyperfine_elec_low",
        "efg_V_matrix_low",
    ):
        transformed[field] = _rotate_rank2(data[field], rotation)

    actual = model(transformed)

    for key in ("zfs_D_matrix", "zfs_D_ss", "hyperfine_elec", "efg_V_matrix"):
        torch.testing.assert_close(
            actual[key],
            _rotate_rank2(expected[key], rotation),
            rtol=0.0,
            atol=1e-5,
        )
    torch.testing.assert_close(
        actual["spin_strain_M"],
        _rotate_rank4(expected["spin_strain_M"], rotation),
        rtol=0.0,
        atol=1e-5,
    )


@pytest.mark.model
def test_model_is_invariant_to_atom_permutation() -> None:
    model = _model()
    data = _input()
    expected = model(data)
    order = torch.tensor([2, 0, 1])
    inverse = torch.argsort(order)
    permuted = dict(data)
    for field in (
        "atomic_numbers",
        "defect_distance",
        "magmoms_low",
        "hyperfine_elec_low",
        "efg_V_matrix_low",
    ):
        permuted[field] = data[field][order]
    permuted["batch"] = data["batch"][order]
    permuted["edge_index"] = inverse[data["edge_index"]]

    actual = model(permuted)

    torch.testing.assert_close(
        actual["hyperfine_elec"][inverse],
        expected["hyperfine_elec"],
        rtol=0.0,
        atol=1e-5,
    )
    torch.testing.assert_close(
        actual["efg_V_matrix"][inverse],
        expected["efg_V_matrix"],
        rtol=0.0,
        atol=1e-5,
    )
    for key in ("zfs_D_matrix", "spin_strain_M"):
        torch.testing.assert_close(actual[key], expected[key], atol=1e-5, rtol=0.0)


@pytest.mark.model
def test_model_is_invariant_to_global_translation() -> None:
    model = _model()
    data = _input()
    translated = dict(data)
    translated["positions"] = torch.randn(3, 3, dtype=torch.float64) + 17.0
    expected = model(data)

    actual = model(translated)

    for field in (
        "zfs_D_matrix",
        "hyperfine_elec",
        "efg_V_matrix",
        "spin_strain_M",
    ):
        torch.testing.assert_close(
            actual[field],
            expected[field],
            rtol=0.0,
            atol=0.0,
        )


@pytest.mark.model
def test_model_batch_graphs_are_independent() -> None:
    model = _model()
    first = _input()
    expected = model(first)
    second = _input()
    node_offset = int(first["atomic_numbers"].numel())
    batched = _batch_two_graphs(first, second, node_offset)

    actual = model(batched)

    torch.testing.assert_close(
        actual["hyperfine_elec"][:node_offset],
        expected["hyperfine_elec"],
        rtol=0.0,
        atol=1e-5,
    )
    torch.testing.assert_close(
        actual["zfs_D_matrix"][:1],
        expected["zfs_D_matrix"],
        rtol=0.0,
        atol=1e-5,
    )


@pytest.mark.model
def test_geometry_only_ignores_all_available_priors() -> None:
    model = _model()
    with_priors = _input()
    no_priors = dict(with_priors)
    for field in (
        "magmoms_low",
        "zfs_D_matrix_low",
        "hyperfine_elec_low",
        "efg_V_matrix_low",
    ):
        no_priors[field] = torch.zeros_like(with_priors[field])
    for field in (
        "available_magmoms_low",
        "available_zfs_low",
        "available_hyperfine_low",
        "available_efg_low",
    ):
        no_priors[field] = torch.tensor(False)

    expected = model(with_priors, geometry_only=True)
    actual = model(no_priors, geometry_only=True)

    for field in (
        "zfs_D_matrix",
        "hyperfine_elec",
        "efg_V_matrix",
        "spin_strain_M",
    ):
        torch.testing.assert_close(actual[field], expected[field], atol=0.0, rtol=0.0)
    assert not expected["prior_keep"].any()
    assert not actual["prior_keep"].any()


@pytest.mark.model
def test_isolated_atoms_and_missing_priors_produce_finite_constraints() -> None:
    model = _model()
    data = _input()
    data["edge_index"] = torch.empty(2, 0, dtype=torch.long)
    data["edge_vector"] = torch.empty(0, 3, dtype=torch.float64)
    data["edge_distance"] = torch.empty(0, dtype=torch.float64)
    for field in (
        "available_magmoms_low",
        "available_zfs_low",
        "available_hyperfine_low",
        "available_efg_low",
    ):
        data[field] = torch.tensor(False)

    prediction = model(data)

    for field in (
        "zfs_D_matrix",
        "hyperfine_elec",
        "efg_V_matrix",
        "spin_strain_M",
    ):
        assert torch.isfinite(prediction[field]).all()
    torch.testing.assert_close(
        prediction["zfs_D_matrix"],
        prediction["zfs_D_matrix"].transpose(-1, -2),
        rtol=0.0,
        atol=1e-8,
    )
    torch.testing.assert_close(
        prediction["zfs_D_matrix"].diagonal(dim1=-2, dim2=-1).sum(-1),
        torch.zeros(1, dtype=torch.float64),
        rtol=0.0,
        atol=1e-8,
    )
    strain = prediction["spin_strain_M"]
    torch.testing.assert_close(
        strain, strain.permute(0, 2, 1, 3, 4), rtol=0.0, atol=1e-8
    )
    torch.testing.assert_close(
        strain, strain.permute(0, 1, 2, 4, 3), rtol=0.0, atol=1e-8
    )
    torch.testing.assert_close(
        torch.einsum("biikl->bkl", strain),
        torch.zeros(1, 3, 3, dtype=torch.float64),
        rtol=0.0,
        atol=1e-8,
    )


@pytest.mark.model
def test_modality_values_change_outputs_without_shape_dependent_priors() -> None:
    model = _model()
    data = _input()
    prior = model(data)
    unavailable = dict(data)
    for field in (
        "available_magmoms_low",
        "available_zfs_low",
        "available_hyperfine_low",
        "available_efg_low",
    ):
        unavailable[field] = torch.tensor(False)

    geometry = model(unavailable)

    assert any(
        not torch.equal(prior[field], geometry[field])
        for field in ("zfs_D_matrix", "hyperfine_elec", "efg_V_matrix")
    )
    for field, shape in (
        ("zfs_D_matrix", (1, 3, 3)),
        ("hyperfine_elec", (3, 3, 3)),
        ("efg_V_matrix", (3, 3, 3)),
        ("spin_strain_M", (1, 3, 3, 3, 3)),
    ):
        assert prior[field].shape == geometry[field].shape == shape


@pytest.mark.model
def test_low_fidelity_priors_are_scaled_before_hidden_projection() -> None:
    model = _model()
    data = _input()
    data["efg_V_matrix_low"] *= 1e20
    model.set_target_scales(
        {
            "zfs_D_matrix": 1.0,
            "hyperfine_elec": 1.0,
            "efg_V_matrix": 1e20,
        }
    )
    projected_inputs = []
    handle = model.fusion.prior_projection.register_forward_pre_hook(
        lambda _module, inputs: projected_inputs.append(inputs[0].detach())
    )
    try:
        prediction = model(data)
    finally:
        handle.remove()

    assert projected_inputs
    assert torch.isfinite(projected_inputs[0]).all()
    assert projected_inputs[0].abs().max().item() < 10.0
    assert torch.isfinite(prediction["efg_V_matrix"]).all()


def _batch_two_graphs(
    first: Mapping[str, torch.Tensor],
    second: Mapping[str, torch.Tensor],
    node_offset: int,
) -> dict[str, torch.Tensor]:
    batched: dict[str, Any] = {}
    node_fields = {
        "atomic_numbers",
        "magmoms_low",
        "defect_distance",
        "hyperfine_elec_low",
        "efg_V_matrix_low",
    }
    graph_fields = {
        "available_magmoms_low",
        "available_zfs_low",
        "available_hyperfine_low",
        "available_efg_low",
        "zfs_D_matrix_low",
        "available_zfs_ss_low",
        "zfs_D_ss_low",
    }
    edge_fields = {"edge_vector", "edge_distance"}
    for field in set(first) - {"edge_index", "batch"}:
        if field in node_fields:
            batched[field] = torch.cat((first[field], second[field]), dim=0)
        elif field in graph_fields:
            batched[field] = torch.stack(
                (first[field].reshape(-1), second[field].reshape(-1)), dim=0
            )
        elif field in edge_fields:
            batched[field] = torch.cat((first[field], second[field]), dim=0)
        else:
            batched[field] = first[field]
    batched["edge_index"] = torch.cat(
        (first["edge_index"], second["edge_index"] + node_offset), dim=1
    )
    batched["batch"] = torch.cat((first["batch"], torch.ones_like(second["batch"])))
    batched["zfs_D_matrix_low"] = batched["zfs_D_matrix_low"].reshape(2, 3, 3)
    batched["zfs_D_ss_low"] = batched["zfs_D_ss_low"].reshape(2, 3, 3)
    for field in graph_fields - {"zfs_D_matrix_low", "zfs_D_ss_low"}:
        batched[field] = batched[field].reshape(2)
    return batched
