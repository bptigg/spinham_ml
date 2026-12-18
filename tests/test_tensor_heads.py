from __future__ import annotations

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("e3nn")

from spinham_ml.models.tensor_heads import TensorConversion  # noqa: E402


@pytest.mark.model
def test_cartesian_rank2_conversions_round_trip_double_precision() -> None:
    conversion = TensorConversion().double()
    matrix = torch.randn(4, 3, 3, dtype=torch.float64)

    restored = conversion.components_to_matrix(
        conversion.matrix_to_components(matrix)
    )

    torch.testing.assert_close(restored, matrix, rtol=0.0, atol=1e-6)


@pytest.mark.model
def test_symmetric_tensor_projection_is_traceless() -> None:
    conversion = TensorConversion().double()
    arbitrary = torch.randn(7, 3, 3, dtype=torch.float64)

    tensor = conversion.symmetric_to_matrix(
        conversion.matrix_to_symmetric(arbitrary)
    )

    torch.testing.assert_close(
        tensor,
        tensor.transpose(-1, -2),
        rtol=0.0,
        atol=1e-6,
    )
    torch.testing.assert_close(
        tensor.diagonal(dim1=-2, dim2=-1).sum(-1),
        torch.zeros(7, dtype=torch.float64),
        rtol=0.0,
        atol=1e-7,
    )


@pytest.mark.model
def test_spin_strain_uses_exact_first_pair_traceless_subspace() -> None:
    conversion = TensorConversion().double()
    tensor = torch.randn(3, 3, 3, 3, dtype=torch.float64)
    tensor = (
        tensor
        + tensor.permute(1, 0, 2, 3)
        + tensor.permute(0, 1, 3, 2)
        + tensor.permute(1, 0, 3, 2)
    ) / 4.0
    trace = torch.einsum("iikl->kl", tensor)
    tensor = (
        tensor
        - torch.eye(3, dtype=torch.float64)[:, :, None, None]
        * trace[None, None, :, :]
        / 3.0
    )

    components = conversion.rank4_to_components(tensor)
    restored = conversion.components_to_rank4(components)

    assert components.shape == (30,)
    torch.testing.assert_close(restored, tensor, rtol=0.0, atol=2e-6)
    torch.testing.assert_close(
        restored,
        restored.permute(1, 0, 2, 3),
        rtol=0.0,
        atol=1e-8,
    )
    torch.testing.assert_close(
        restored,
        restored.permute(0, 1, 3, 2),
        rtol=0.0,
        atol=1e-8,
    )
    torch.testing.assert_close(
        torch.einsum("iikl->kl", restored),
        torch.zeros(3, 3, dtype=torch.float64),
        rtol=0.0,
        atol=1e-8,
    )


@pytest.mark.model
def test_zfs_ss_head_is_symmetric_traceless_and_prior_additive() -> None:
    from e3nn import o3

    from spinham_ml.models.tensor_heads import TensorHeads

    conversion = TensorConversion().double()
    hidden = o3.Irreps("2x0e+2x1o+2x2e")
    heads = TensorHeads(hidden, conversion=conversion).double()
    nodes = torch.randn(4, hidden.dim, dtype=torch.float64)
    pooled = torch.randn(2, hidden.dim, dtype=torch.float64)

    out = heads(nodes, pooled)
    tensor = out["zfs_D_ss"]
    assert tensor.shape == (2, 3, 3)
    torch.testing.assert_close(
        tensor, tensor.transpose(-1, -2), rtol=0.0, atol=1e-7
    )
    torch.testing.assert_close(
        tensor.diagonal(dim1=-2, dim2=-1).sum(-1),
        torch.zeros(2, dtype=torch.float64),
        rtol=0.0,
        atol=1e-7,
    )
    prior = torch.randn(2, conversion.symmetric_basis.shape[0], dtype=torch.float64)
    shifted = heads(nodes, pooled, prior_components={"zfs_ss": prior})
    torch.testing.assert_close(
        shifted["zfs_ss_components"], out["zfs_ss_components"] + prior
    )
    torch.testing.assert_close(shifted["zfs_D_matrix"], out["zfs_D_matrix"])
