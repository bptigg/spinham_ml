"""O(3)-equivariant periodic-graph message passing."""

from __future__ import annotations

from typing import Any

try:
    import torch
    from e3nn import o3
    from e3nn.math import bessel
    from e3nn.nn import Gate
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError("backbone requires the optional 'ml' dependencies") from exc


class BackboneError(ValueError):
    """Raised for invalid equivariant graph inputs."""


def default_hidden_irreps(channels: int = 16, l_max: int = 4) -> o3.Irreps:
    """Return an O(3)-complete hidden representation up to ``l_max``."""
    if channels < 1 or l_max < 0:
        raise BackboneError("channels and l_max must be non-negative")
    irreps = [f"{channels}x0e"]
    for degree in range(1, l_max + 1):
        irreps.extend(
            (
                f"{channels}x{degree}e",
                f"{channels}x{degree}o",
            )
        )
    return o3.Irreps("+".join(irreps)).simplify()


class EquivariantInteraction(torch.nn.Module):
    """One radial, direction-aware fully connected tensor-product layer."""

    def __init__(
        self,
        hidden_irreps: Any,
        *,
        l_max: int,
        radial_basis_count: int,
        cutoff: float,
    ) -> None:
        super().__init__()
        self.hidden_irreps = o3.Irreps(hidden_irreps)
        self.l_max = l_max
        self.radial_basis_count = radial_basis_count
        self.cutoff = cutoff
        self.edge_irreps = o3.Irreps.spherical_harmonics(l_max)
        if self.hidden_irreps[0].ir != o3.Irrep("0e"):
            raise BackboneError("hidden irreps must start with a scalar block")

        gated_irreps = o3.Irreps(
            [
                (multiplicity, irrep)
                for multiplicity, irrep in self.hidden_irreps
                if irrep != o3.Irrep("0e")
            ]
        )
        scalar_irreps = o3.Irreps(
            [
                (multiplicity, irrep)
                for multiplicity, irrep in self.hidden_irreps
                if irrep == o3.Irrep("0e")
            ]
        )
        gate_count = sum(multiplicity for multiplicity, _ in gated_irreps)
        gate_irreps = o3.Irreps(f"{gate_count}x0e")
        self.gate = Gate(
            irreps_scalars=scalar_irreps,
            act_scalars=[torch.nn.functional.silu],
            irreps_gates=gate_irreps,
            act_gates=[torch.sigmoid],
            irreps_gated=gated_irreps,
        )
        self.tensor_product = o3.FullyConnectedTensorProduct(
            self.hidden_irreps,
            self.edge_irreps,
            self.gate.irreps_in,
            shared_weights=False,
        )
        self.radial_mlp = torch.nn.Sequential(
            torch.nn.Linear(radial_basis_count, 64),
            torch.nn.SiLU(),
            torch.nn.Linear(64, self.tensor_product.weight_numel),
        )
        self.self_interaction = o3.Linear(
            self.hidden_irreps, self.hidden_irreps
        )

    def forward(
        self,
        node_features: torch.Tensor,
        edge_index: torch.Tensor,
        edge_vector: torch.Tensor,
        edge_distance: torch.Tensor,
    ) -> torch.Tensor:
        if edge_index.shape[0] != 2:
            raise BackboneError("edge_index must have shape (2, E)")
        if edge_vector.shape != edge_distance.shape + (3,):
            raise BackboneError(
                "edge_vector and edge_distance shapes are inconsistent"
            )
        if edge_index.shape[1] != edge_distance.numel():
            raise BackboneError("edge tensors must have the same edge count")
        if edge_index.numel() and (
            int(edge_index.min()) < 0
            or int(edge_index.max()) >= node_features.shape[0]
        ):
            raise BackboneError("edge_index contains an invalid node index")

        directions = o3.spherical_harmonics(
            self.edge_irreps,
            edge_vector,
            normalize=True,
            normalization="component",
        )
        radial = bessel(
            edge_distance,
            self.radial_basis_count,
            x_max=self.cutoff,
        )
        envelope = (
            0.5
            * (
                1.0
                + torch.cos(
                    torch.pi
                    * torch.clamp(edge_distance, max=self.cutoff)
                    / self.cutoff
                )
            )
        )
        weights = self.radial_mlp(radial * envelope.unsqueeze(-1))
        source = edge_index[0]
        target = edge_index[1]
        messages = self.tensor_product(node_features[source], directions, weights)
        aggregated = torch.zeros(
            node_features.shape[0],
            messages.shape[-1],
            dtype=messages.dtype,
            device=messages.device,
        )
        aggregated.index_add_(0, target, messages)
        aggregated = self.gate(aggregated)
        output = self.self_interaction(node_features) + aggregated
        return _equivariant_rms_normalize(output)


class EquivariantBackbone(torch.nn.Module):
    """Stack equivariant interactions and perform invariant graph pooling."""

    def __init__(
        self,
        hidden_irreps: Any,
        *,
        num_layers: int = 3,
        l_max: int = 4,
        radial_basis_count: int = 16,
        cutoff: float = 5.5,
    ) -> None:
        super().__init__()
        if num_layers < 1:
            raise BackboneError("num_layers must be positive")
        if l_max < 1:
            raise BackboneError("l_max must be positive for directional messages")
        if radial_basis_count < 1 or cutoff <= 0:
            raise BackboneError("radial basis count and cutoff must be positive")
        self.hidden_irreps = o3.Irreps(hidden_irreps)
        self.layers = torch.nn.ModuleList(
            [
                EquivariantInteraction(
                    self.hidden_irreps,
                    l_max=l_max,
                    radial_basis_count=radial_basis_count,
                    cutoff=cutoff,
                )
                for _ in range(num_layers)
            ]
        )
        scalar_multiplicity = self.hidden_irreps[0].mul
        self.attention = torch.nn.Sequential(
            torch.nn.Linear(scalar_multiplicity + 1, scalar_multiplicity),
            torch.nn.SiLU(),
            torch.nn.Linear(scalar_multiplicity, 1),
        )

    def forward(
        self,
        node_features: torch.Tensor,
        edge_index: torch.Tensor,
        edge_vector: torch.Tensor,
        edge_distance: torch.Tensor,
    ) -> torch.Tensor:
        features = node_features
        for layer in self.layers:
            features = layer(
                features,
                edge_index,
                edge_vector,
                edge_distance,
            )
        return features

    def pool(
        self,
        node_features: torch.Tensor,
        batch: torch.Tensor,
        defect_distance: torch.Tensor,
        batch_size: int,
    ) -> torch.Tensor:
        if batch.numel() != node_features.shape[0]:
            raise BackboneError("batch must contain one graph index per node")
        if defect_distance.shape != (node_features.shape[0],):
            raise BackboneError("defect_distance must have shape (N,)")
        scalar_width = self.hidden_irreps[0].mul
        scalar = node_features[:, :scalar_width]
        scaled_distance = defect_distance.unsqueeze(-1)
        scores = self.attention(
            torch.cat((scalar, scaled_distance), dim=-1)
        ).squeeze(-1)
        outputs = []
        for graph_index in range(batch_size):
            selected = batch == graph_index
            if not bool(selected.any()):
                raise BackboneError(f"graph {graph_index} contains no nodes")
            graph_scores = scores[selected] - scores[selected].max()
            weights = torch.softmax(graph_scores, dim=0)
            outputs.append(
                torch.sum(
                    node_features[selected] * weights.unsqueeze(-1),
                    dim=0,
                )
            )
        return torch.stack(outputs, dim=0)


def _equivariant_rms_normalize(
    values: torch.Tensor,
    *,
    epsilon: float = 1e-8,
) -> torch.Tensor:
    scale = torch.sqrt(values.square().mean(dim=-1, keepdim=True) + epsilon)
    return values / scale
