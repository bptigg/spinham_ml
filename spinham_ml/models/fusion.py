"""Multi-fidelity prior decomposition and modality dropout."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

try:
    import torch
    from e3nn import o3
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError("fusion requires the optional 'ml' dependencies") from exc

from spinham_ml.models.embeddings import AtomEmbedding
from spinham_ml.models.tensor_heads import TensorConversion


class FusionError(ValueError):
    """Raised when multi-fidelity tensors cannot be fused."""


class MultiFidelityFusion(torch.nn.Module):
    """Embed atoms and inject independently droppable low-fidelity priors."""

    def __init__(
        self,
        hidden_irreps: Any,
        conversion: TensorConversion,
        *,
        embedding_dim: int = 64,
        modality_dropout: float = 0.25,
        magnetic_moment_scale: float = 5.0,
    ) -> None:
        super().__init__()
        if not 0.0 <= modality_dropout <= 1.0:
            raise FusionError("modality_dropout must be in the range [0, 1]")
        self.modality_dropout = modality_dropout
        self.conversion = conversion
        self.hidden_irreps = o3.Irreps(hidden_irreps)
        self.atom_embedding = AtomEmbedding(
            embedding_dim=embedding_dim,
            magnetic_moment_scale=magnetic_moment_scale,
        )
        self.atom_projection = o3.Linear(
            o3.Irreps(f"{embedding_dim}x0e"),
            self.hidden_irreps,
        )
        prior_irreps = (
            conversion.symmetric_irreps
            + conversion.rank2_irreps
            + conversion.symmetric_irreps
            + conversion.symmetric_irreps
        )
        self.prior_irreps = prior_irreps
        self.prior_projection = o3.Linear(prior_irreps, self.hidden_irreps)

    def forward(
        self,
        *,
        atomic_numbers: Any,
        batch: Any,
        batch_size: int,
        magmoms_low: Any | None = None,
        available_magmoms_low: Any | None = None,
        zfs_D_matrix_low: Any | None = None,
        zfs_D_ss_low: Any | None = None,
        hyperfine_elec_low: Any | None = None,
        efg_V_matrix_low: Any | None = None,
        available_zfs_low: Any | None = None,
        available_zfs_ss_low: Any | None = None,
        available_hyperfine_low: Any | None = None,
        available_efg_low: Any | None = None,
        geometry_only: bool = False,
        prior_scales: Mapping[str, float] | None = None,
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor], torch.Tensor]:
        graph_batch = torch.as_tensor(
            batch, dtype=torch.long, device=atomic_numbers.device
        )
        if graph_batch.numel() != atomic_numbers.numel():
            raise FusionError("batch must contain one graph index per atom")
        if batch_size < 1:
            raise FusionError("batch_size must be positive")
        if graph_batch.numel() and (
            int(graph_batch.min()) < 0 or int(graph_batch.max()) >= batch_size
        ):
            raise FusionError("batch indices do not match batch_size")

        keep_record = self._record_keep(
            batch_size,
            atomic_numbers.device,
            geometry_only=geometry_only,
        )
        keep_node = keep_record[graph_batch].to(dtype=torch.bool)
        moment_keep = self._availability(
            available_magmoms_low,
            batch_size,
            atomic_numbers.device,
        ) & keep_record
        atom_features = self.atom_projection(
            self.atom_embedding(
                atomic_numbers,
                magmoms_low,
                available_magmoms_low=moment_keep,
                batch=graph_batch,
            )
        )

        zfs_components = self._global_prior_components(
            zfs_D_matrix_low,
            batch_size,
            atomic_numbers.device,
            available_zfs_low,
            keep_record,
        )
        zfs_ss_components = self._global_prior_components(
            zfs_D_ss_low,
            batch_size,
            atomic_numbers.device,
            available_zfs_ss_low,
            keep_record,
            name="zfs_D_ss_low",
        )
        hyperfine_components = self._node_prior_components(
            hyperfine_elec_low,
            atomic_numbers.numel(),
            atomic_numbers.device,
            available_hyperfine_low,
            keep_node,
            full_rank2=True,
            batch=graph_batch,
            batch_size=batch_size,
        )
        efg_components = self._node_prior_components(
            efg_V_matrix_low,
            atomic_numbers.numel(),
            atomic_numbers.device,
            available_efg_low,
            keep_node,
            full_rank2=False,
            batch=graph_batch,
            batch_size=batch_size,
        )
        scales = prior_scales or {}
        prior_vector = torch.cat(
            (
                self._scale_prior(
                    zfs_components[graph_batch],
                    scales.get("zfs_D_matrix", 1.0),
                ),
                self._scale_prior(
                    hyperfine_components,
                    scales.get("hyperfine_elec", 1.0),
                ),
                self._scale_prior(
                    efg_components,
                    scales.get("efg_V_matrix", 1.0),
                ),
                self._scale_prior(
                    zfs_ss_components[graph_batch],
                    scales.get("zfs_D_ss", 1.0),
                ),
            ),
            dim=-1,
        )
        fused = atom_features + self.prior_projection(prior_vector)
        residuals = {
            "zfs": zfs_components,
            "zfs_ss": zfs_ss_components,
            "hyperfine": hyperfine_components,
            "efg": efg_components,
        }
        return fused, residuals, keep_record

    @staticmethod
    def _scale_prior(values: torch.Tensor, scale: float) -> torch.Tensor:
        scale_value = float(scale)
        if not torch.isfinite(torch.tensor(scale_value)) or scale_value <= 0.0:
            raise FusionError("prior scales must be positive and finite")
        return values / scale_value

    def _record_keep(
        self,
        batch_size: int,
        device: Any,
        *,
        geometry_only: bool,
    ) -> torch.Tensor:
        if geometry_only or self.modality_dropout == 1.0:
            return torch.zeros(batch_size, dtype=torch.bool, device=device)
        if self.training and self.modality_dropout > 0.0:
            return (
                torch.rand(batch_size, device=device) >= self.modality_dropout
            )
        return torch.ones(batch_size, dtype=torch.bool, device=device)

    def _availability(
        self,
        values: Any | None,
        batch_size: int,
        device: Any,
    ) -> torch.Tensor:
        if values is None:
            return torch.zeros(batch_size, dtype=torch.bool, device=device)
        availability = torch.as_tensor(
            values, dtype=torch.bool, device=device
        ).reshape(-1)
        if availability.numel() == 1:
            availability = availability.expand(batch_size)
        if availability.numel() != batch_size:
            raise FusionError("prior availability must be scalar or graph-level")
        return availability

    def _global_prior_components(
        self,
        matrix: Any | None,
        batch_size: int,
        device: Any,
        availability: Any | None,
        keep: torch.Tensor,
        *,
        name: str = "zfs_D_matrix_low",
    ) -> torch.Tensor:
        available = self._availability(
            availability, batch_size, device
        ) & keep
        if matrix is None:
            components = torch.zeros(
                batch_size,
                self.conversion.symmetric_basis.shape[0],
                dtype=self.atom_projection.weight.dtype,
                device=device,
            )
        else:
            tensor = torch.as_tensor(
                matrix,
                dtype=self.atom_projection.weight.dtype,
                device=device,
            )
            if tensor.shape != (batch_size, 3, 3):
                raise FusionError(f"{name} must have shape (batch, 3, 3)")
            components = self.conversion.matrix_to_symmetric(tensor)
            components = components.to(self.atom_projection.weight.dtype)
        return components * available.unsqueeze(-1)

    def _node_prior_components(
        self,
        matrix: Any | None,
        node_count: int,
        device: Any,
        availability: Any | None,
        keep_node: torch.Tensor,
        *,
        full_rank2: bool,
        batch: torch.Tensor,
        batch_size: int,
    ) -> torch.Tensor:
        width = (
            self.conversion.rank2_basis.shape[0]
            if full_rank2
            else self.conversion.symmetric_basis.shape[0]
        )
        available_graph = self._availability(
            availability, batch_size, device
        )
        available_node = available_graph[batch] & keep_node
        if matrix is None:
            components = torch.zeros(
                node_count,
                width,
                dtype=self.atom_projection.weight.dtype,
                device=device,
            )
        else:
            tensor = torch.as_tensor(
                matrix,
                dtype=self.atom_projection.weight.dtype,
                device=device,
            )
            if tensor.shape != (node_count, 3, 3):
                raise FusionError(
                    "node low-fidelity priors must have shape (N, 3, 3)"
                )
            components = (
                self.conversion.matrix_to_components(tensor)
                if full_rank2
                else self.conversion.matrix_to_symmetric(tensor)
            ).to(self.atom_projection.weight.dtype)
        return components * available_node.unsqueeze(-1)
