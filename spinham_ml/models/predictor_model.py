"""End-to-end equivariant spin-Hamiltonian predictor."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

try:
    import torch
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError(
        "predictor_model requires the optional 'ml' dependencies"
    ) from exc

from spinham_ml.models.backbone import EquivariantBackbone, default_hidden_irreps
from spinham_ml.models.fusion import MultiFidelityFusion
from spinham_ml.models.tensor_heads import TensorConversion, TensorHeads


class PredictorModelError(ValueError):
    """Raised for invalid end-to-end predictor inputs."""


@dataclass(frozen=True)
class PredictorModelConfig:
    """Serializable architecture defaults for Phase 1 models."""

    hidden_channels: int = 16
    num_layers: int = 3
    l_max: int = 4
    radial_basis_count: int = 16
    cutoff: float = 5.5
    embedding_dim: int = 64
    modality_dropout: float = 0.25
    magnetic_moment_scale: float = 5.0

    def __post_init__(self) -> None:
        if (
            self.hidden_channels < 1
            or self.num_layers < 1
            or self.l_max < 1
            or self.radial_basis_count < 1
        ):
            raise PredictorModelError("model dimensions must be positive")
        if self.cutoff <= 0.0 or self.magnetic_moment_scale <= 0.0:
            raise PredictorModelError("physical model scales must be positive")
        if not 0.0 <= self.modality_dropout <= 1.0:
            raise PredictorModelError(
                "modality_dropout must be in the range [0, 1]"
            )


class SpinHamPredictor(torch.nn.Module):
    """Fuse optional priors, pass messages, and predict constrained tensors."""

    def __init__(self, config: PredictorModelConfig | Mapping[str, Any] | None = None):
        super().__init__()
        if isinstance(config, Mapping):
            config = PredictorModelConfig(**config)
        self.config = config or PredictorModelConfig()
        hidden_irreps = default_hidden_irreps(
            self.config.hidden_channels,
            self.config.l_max,
        )
        self.hidden_irreps = hidden_irreps
        self.conversion = TensorConversion()
        self.fusion = MultiFidelityFusion(
            hidden_irreps,
            self.conversion,
            embedding_dim=self.config.embedding_dim,
            modality_dropout=self.config.modality_dropout,
            magnetic_moment_scale=self.config.magnetic_moment_scale,
        )
        self.backbone = EquivariantBackbone(
            hidden_irreps,
            num_layers=self.config.num_layers,
            l_max=self.config.l_max,
            radial_basis_count=self.config.radial_basis_count,
            cutoff=self.config.cutoff,
        )
        self.heads = TensorHeads(
            hidden_irreps,
            conversion=self.conversion,
        )
        self._prior_scales: dict[str, float] = {}

    def set_target_scales(self, values: Mapping[str, float]) -> None:
        """Set train-derived target scales used before prior projection."""
        normalized: dict[str, float] = {}
        for name in ("zfs_D_matrix", "zfs_D_ss", "hyperfine_elec", "efg_V_matrix"):
            if name not in values:
                continue
            scale = float(values[name])
            if not torch.isfinite(torch.tensor(scale)) or scale <= 0.0:
                raise PredictorModelError(
                    f"target scale for {name!r} must be positive"
                )
            normalized[name] = scale
        self._prior_scales = normalized

    def forward(
        self,
        batch: Mapping[str, Any],
        *,
        geometry_only: bool = False,
    ) -> dict[str, torch.Tensor]:
        for required in (
            "atomic_numbers",
            "edge_index",
            "edge_vector",
            "edge_distance",
            "defect_distance",
        ):
            if required not in batch:
                raise PredictorModelError(
                    f"model input is missing graph field {required!r}"
                )
        atomic_numbers = torch.as_tensor(
            batch["atomic_numbers"], dtype=torch.long
        )
        if atomic_numbers.ndim != 1 or atomic_numbers.numel() == 0:
            raise PredictorModelError(
                "atomic_numbers must contain at least one atom"
            )
        graph_batch = torch.as_tensor(
            batch.get(
                "batch",
                torch.zeros(
                    atomic_numbers.numel(),
                    dtype=torch.long,
                    device=atomic_numbers.device,
                ),
            ),
            dtype=torch.long,
            device=atomic_numbers.device,
        )
        batch_size = _batch_size(batch, graph_batch)
        parameter = next(self.parameters())
        device = atomic_numbers.device
        edge_index = torch.as_tensor(
            batch["edge_index"], dtype=torch.long, device=device
        )
        edge_vector = torch.as_tensor(
            batch["edge_vector"], dtype=parameter.dtype, device=device
        )
        edge_distance = torch.as_tensor(
            batch["edge_distance"], dtype=parameter.dtype, device=device
        )
        defect_distance = torch.as_tensor(
            batch["defect_distance"], dtype=parameter.dtype, device=device
        )

        fused, prior_components, keep_record = self.fusion(
            atomic_numbers=atomic_numbers,
            batch=graph_batch,
            batch_size=batch_size,
            magmoms_low=batch.get("magmoms_low"),
            available_magmoms_low=batch.get("available_magmoms_low"),
            zfs_D_matrix_low=batch.get("zfs_D_matrix_low"),
            zfs_D_ss_low=batch.get("zfs_D_ss_low"),
            hyperfine_elec_low=batch.get("hyperfine_elec_low"),
            efg_V_matrix_low=batch.get("efg_V_matrix_low"),
            available_zfs_low=batch.get("available_zfs_low"),
            available_zfs_ss_low=batch.get("available_zfs_ss_low"),
            available_hyperfine_low=batch.get("available_hyperfine_low"),
            available_efg_low=batch.get("available_efg_low"),
            geometry_only=geometry_only,
            prior_scales=self._prior_scales,
        )
        node_features = self.backbone(
            fused,
            edge_index,
            edge_vector,
            edge_distance,
        )
        pooled = self.backbone.pool(
            node_features,
            graph_batch,
            defect_distance,
            batch_size,
        )
        head_parameter = next(self.heads.parameters())
        with torch.autocast(
            device_type=head_parameter.device.type, enabled=False
        ):
            prediction = self.heads(
                node_features.to(head_parameter.dtype),
                pooled.to(head_parameter.dtype),
                prior_components={
                    name: value.to(head_parameter.dtype)
                    for name, value in prior_components.items()
                },
            )
        prediction["prior_keep"] = keep_record
        return prediction


def _batch_size(batch: Mapping[str, Any], graph_batch: torch.Tensor) -> int:
    if "record_id" in batch:
        record_ids = batch["record_id"]
        if isinstance(record_ids, (list, tuple)):
            return len(record_ids)
        return 1
    if graph_batch.numel() == 0:
        raise PredictorModelError("cannot infer graph batch size")
    return int(graph_batch.max()) + 1
