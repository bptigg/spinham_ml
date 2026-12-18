"""Equivariant output heads and Cartesian tensor conversions."""

from __future__ import annotations

from typing import Any

try:
    import torch
    from e3nn import o3
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError(
        "tensor_heads requires the optional 'ml' dependencies"
    ) from exc


class TensorHeadError(ValueError):
    """Raised when tensor-head inputs violate the model contract."""


class TensorConversion(torch.nn.Module):
    """Convert between Cartesian tensors and orthonormal O(3) irreps."""

    def __init__(self) -> None:
        super().__init__()
        symmetric = o3.ReducedTensorProducts(
            "ij=ji",
            filter_ir_out=[o3.Irrep("2e")],
            i="1o",
        )
        full_rank2 = o3.ReducedTensorProducts("ij", i="1o", j="1o")
        pair_full = o3.ReducedTensorProducts("ij=ji", i="1o")
        rank4_product = o3.FullTensorProduct(
            symmetric.irreps_out,
            pair_full.irreps_out,
            irrep_normalization="component",
        ).double()
        rank4_map = []
        for first_index in range(symmetric.irreps_out.dim):
            for second_index in range(pair_full.irreps_out.dim):
                first = torch.zeros(symmetric.irreps_out.dim, dtype=torch.float64)
                second = torch.zeros(pair_full.irreps_out.dim, dtype=torch.float64)
                first[first_index] = 1.0
                second[second_index] = 1.0
                rank4_map.append(rank4_product(first, second))
        rank4_forward = torch.stack(rank4_map, dim=1)
        rank4_inverse = torch.linalg.inv(rank4_forward)

        self.register_buffer("symmetric_basis", symmetric.change_of_basis)
        self.register_buffer("rank2_basis", full_rank2.change_of_basis)
        self.register_buffer("pair_full_basis", pair_full.change_of_basis)
        self.register_buffer("rank4_forward", rank4_forward)
        self.register_buffer("rank4_inverse", rank4_inverse)
        self.symmetric_irreps = symmetric.irreps_out
        self.rank2_irreps = full_rank2.irreps_out
        self.rank4_irreps = rank4_product.irreps_out

    @property
    def rank2_component_irreps(self) -> o3.Irreps:
        return self.rank2_irreps

    @property
    def rank4_component_irreps(self) -> o3.Irreps:
        return self.rank4_irreps

    def matrix_to_symmetric(self, matrix: Any) -> torch.Tensor:
        tensor = torch.as_tensor(
            matrix,
            dtype=self.symmetric_basis.dtype,
            device=self.symmetric_basis.device,
        )
        if tensor.shape[-2:] != (3, 3):
            raise TensorHeadError("matrix must have trailing shape (3, 3)")
        return torch.einsum("aij,...ij->...a", self.symmetric_basis, tensor)

    def symmetric_to_matrix(self, components: Any) -> torch.Tensor:
        values = torch.as_tensor(
            components,
            dtype=self.symmetric_basis.dtype,
            device=self.symmetric_basis.device,
        )
        if values.shape[-1] != self.symmetric_basis.shape[0]:
            raise TensorHeadError(
                f"symmetric components must end in {self.symmetric_basis.shape[0]}"
            )
        return torch.einsum("...a,aij->...ij", values, self.symmetric_basis)

    def matrix_to_components(self, matrix: Any) -> torch.Tensor:
        tensor = torch.as_tensor(
            matrix,
            dtype=self.rank2_basis.dtype,
            device=self.rank2_basis.device,
        )
        if tensor.shape[-2:] != (3, 3):
            raise TensorHeadError("matrix must have trailing shape (3, 3)")
        return torch.einsum("aij,...ij->...a", self.rank2_basis, tensor)

    def components_to_matrix(self, components: Any) -> torch.Tensor:
        values = torch.as_tensor(
            components,
            dtype=self.rank2_basis.dtype,
            device=self.rank2_basis.device,
        )
        if values.shape[-1] != self.rank2_basis.shape[0]:
            raise TensorHeadError(
                f"matrix components must end in {self.rank2_basis.shape[0]}"
            )
        return torch.einsum("...a,aij->...ij", values, self.rank2_basis)

    def rank4_to_components(self, tensor: Any) -> torch.Tensor:
        values = torch.as_tensor(
            tensor,
            dtype=self.symmetric_basis.dtype,
            device=self.symmetric_basis.device,
        )
        if values.shape[-4:] != (3, 3, 3, 3):
            raise TensorHeadError("rank-4 tensor must have trailing shape (3,3,3,3)")
        first = torch.einsum(
            "aij,...ijkl->...akl", self.symmetric_basis, values
        )
        pair_components = torch.einsum(
            "bkl,...akl->...ab", self.pair_full_basis, first
        )
        return torch.einsum(
            "zq,...q->...z",
            self.rank4_forward,
            pair_components.reshape(*pair_components.shape[:-2], -1),
        )

    def components_to_rank4(self, components: Any) -> torch.Tensor:
        values = torch.as_tensor(
            components,
            dtype=self.rank4_inverse.dtype,
            device=self.rank4_inverse.device,
        )
        if values.shape[-1] != self.rank4_inverse.shape[0]:
            raise TensorHeadError(
                f"rank-4 components must end in {self.rank4_inverse.shape[0]}"
            )
        pair_components = torch.matmul(
            values, self.rank4_inverse.transpose(0, 1)
        ).reshape(*values.shape[:-1], 5, 6)
        return torch.einsum(
            "...ab,aij,bkl->...ijkl",
            pair_components,
            self.symmetric_basis,
            self.pair_full_basis,
        )


class TensorHeads(torch.nn.Module):
    """Project equivariant node features into all physical target tensors."""

    def __init__(self, hidden_irreps: Any, *, conversion: TensorConversion) -> None:
        super().__init__()
        self.conversion = conversion
        self.zfs = o3.Linear(hidden_irreps, conversion.symmetric_irreps)
        # Spin-spin part of D only; never the total zero-field splitting.
        self.zfs_ss = o3.Linear(hidden_irreps, conversion.symmetric_irreps)
        self.hyperfine = o3.Linear(hidden_irreps, conversion.rank2_irreps)
        self.efg = o3.Linear(hidden_irreps, conversion.symmetric_irreps)
        self.spin_strain = o3.Linear(hidden_irreps, conversion.rank4_irreps)
        self._hidden_irreps = o3.Irreps(hidden_irreps)

    def forward(
        self,
        node_features: Any,
        pooled_features: Any,
        *,
        prior_components: dict[str, torch.Tensor] | None = None,
    ) -> dict[str, torch.Tensor]:
        priors = prior_components or {}
        zfs_components = self.zfs(pooled_features)
        zfs_ss_components = self.zfs_ss(pooled_features)
        strain_components = self.spin_strain(pooled_features)
        hyperfine_components = self.hyperfine(node_features)
        efg_components = self.efg(node_features)

        if "zfs" in priors:
            zfs_components = zfs_components + priors["zfs"]
        if "zfs_ss" in priors:
            zfs_ss_components = zfs_ss_components + priors["zfs_ss"]
        if "hyperfine" in priors:
            hyperfine_components = hyperfine_components + priors["hyperfine"]
        if "efg" in priors:
            efg_components = efg_components + priors["efg"]

        return {
            "zfs_D_matrix": self.conversion.symmetric_to_matrix(zfs_components),
            "zfs_D_ss": self.conversion.symmetric_to_matrix(zfs_ss_components),
            "hyperfine_elec": self.conversion.components_to_matrix(
                hyperfine_components
            ),
            "efg_V_matrix": self.conversion.symmetric_to_matrix(efg_components),
            "spin_strain_M": self.conversion.components_to_rank4(
                strain_components
            ),
            "zfs_components": zfs_components,
            "zfs_ss_components": zfs_ss_components,
            "hyperfine_components": hyperfine_components,
            "efg_components": efg_components,
            "spin_strain_components": strain_components,
        }
