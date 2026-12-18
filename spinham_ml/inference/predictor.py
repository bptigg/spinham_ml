"""Checkpoint loading, single/ensemble inference, and prediction artifacts."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from importlib import resources
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from spinham_ml.compatibility import (
    PREDICTION_ARTIFACT_VERSION,
    version_error,
)

try:
    import torch
except ImportError as exc:  # pragma: no cover - exercised in base-only installs
    raise ImportError(
        "inference.predictor requires the optional 'ml' dependencies"
    ) from exc

from spinham_ml.data.dataset import collate_records, record_to_tensors
from spinham_ml.data.graph_builder import GraphConfig
from spinham_ml.models.predictor_model import (
    PredictorModelConfig,
    SpinHamPredictor,
)
from spinham_ml.physics import (
    IsotopeProperties,
    efg_to_molspin_tensor,
    hyperfine_to_molspin_tensor,
    load_isotopes,
    scale_hyperfine_for_isotope,
    zfs_to_molspin_tensor,
    zfs_to_scalars,
)
from spinham_ml.schema import ARRAY_UNITS, SCHEMA_VERSION, SpinHamRecord
from spinham_ml.training.losses import TargetScales
from spinham_ml.training.trainer import CHECKPOINT_VERSION, CurriculumStage

_PREDICTION_TASKS = (
    "zfs_D_matrix",
    "zfs_D_ss",
    "hyperfine_elec",
    "efg_V_matrix",
    "spin_strain_M",
)
# Tasks whose outputs feed derived quantities (D/E scalars, isotope scaling,
# quadrupole outputs) stay always-output for backward compatibility. Only the
# remaining tasks are withheld when a checkpoint was not trained on them.
_GATED_TASKS = ("zfs_D_ss", "spin_strain_M")


class InferenceError(RuntimeError):
    """Raised for incompatible bundles or invalid inference requests."""


class InferencePredictor:
    """Run strict single-checkpoint or ensemble inference."""

    def __init__(
        self,
        models: Sequence[torch.nn.Module],
        *,
        checkpoint_metadata: Sequence[Mapping[str, Any]],
        graph_config: GraphConfig,
        isotopes: Mapping[tuple[str, int], IsotopeProperties] | None = None,
        isotope_config_path: str | os.PathLike[str] | None = None,
        device: str | torch.device = "cpu",
        geometry_only: bool = False,
    ) -> None:
        if not models or len(models) != len(checkpoint_metadata):
            raise InferenceError("models and checkpoint metadata must be non-empty")
        self.device = _select_device(device)
        self.models = tuple(model.to(self.device).eval() for model in models)
        self.checkpoint_metadata = tuple(checkpoint_metadata)
        self.graph_config = graph_config
        self.isotopes = dict(isotopes or {})
        self.isotope_config_path = (
            None if isotope_config_path is None else str(isotope_config_path)
        )
        self.geometry_only_default = geometry_only
        self.unavailable_tasks = _untrained_tasks(self.checkpoint_metadata)

    @classmethod
    def from_checkpoints(
        cls,
        checkpoints: str
        | os.PathLike[str]
        | Sequence[str | os.PathLike[str]],
        *,
        config: Mapping[str, Any] | str | os.PathLike[str] | None = None,
        isotope_config: str | os.PathLike[str] | None = None,
        device: str | torch.device = "auto",
    ) -> InferencePredictor:
        """Load and validate a coherent model bundle."""
        paths = _checkpoint_paths(checkpoints)
        bundle_config = _load_config(config)
        expected_schema = (
            bundle_config["schema_version"]
            if bundle_config is not None
            else SCHEMA_VERSION
        )
        if type(expected_schema) is not int:
            raise InferenceError("configuration schema_version must be an integer")
        if expected_schema != SCHEMA_VERSION:
            raise InferenceError(
                f"configuration schema_version {expected_schema} is incompatible"
            )
        payloads = [_load_checkpoint(path, device) for path in paths]
        reference = payloads[0]
        expected_model_config = (
            dict(bundle_config["model"])
            if bundle_config is not None
            else dict(reference["model_config"])
        )
        if bundle_config is not None:
            tasks = tuple(bundle_config.get("training", {}).get("tasks", ()))
            if tasks and tuple(reference.get("loss", {}).get("tasks", ())) != tasks:
                raise InferenceError("checkpoint loss tasks do not match configuration")
        for path, payload in zip(paths, payloads, strict=True):
            _validate_checkpoint(payload, expected_model_config, expected_schema, path)
            if payload["model_config"] != reference["model_config"]:
                raise InferenceError(
                    "ensemble checkpoints have incompatible model configurations"
                )
            for field in ("schema_version", "target_scales", "loss"):
                if payload.get(field) != reference.get(field):
                    raise InferenceError(
                        f"ensemble checkpoints have incompatible {field} metadata"
                    )
            if (
                payload.get("config", {}).get("stage")
                != reference.get("config", {}).get("stage")
            ):
                raise InferenceError(
                    "ensemble checkpoints use different curriculum stages"
                )

        model_config = PredictorModelConfig(**expected_model_config)
        models = []
        metadata = []
        for payload in payloads:
            model = SpinHamPredictor(model_config)
            model_dtype = _checkpoint_dtype(payload["model_state"])
            if model_dtype is not None:
                model.to(dtype=model_dtype)
            model.load_state_dict(payload["model_state"])
            scales = TargetScales.from_dict(payload["target_scales"])
            model.set_target_scales(scales.values)
            models.append(model)
            metadata.append(_checkpoint_summary(payload))

        isotope_path = _resolve_isotope_config(isotope_config)
        isotopes = load_isotopes(isotope_path) if isotope_path is not None else {}
        stage = CurriculumStage(reference.get("config", {}).get("stage", "1A"))
        selected_device = _select_device(device)
        return cls(
            models,
            checkpoint_metadata=metadata,
            graph_config=GraphConfig(cutoff=model_config.cutoff),
            isotopes=isotopes,
            isotope_config_path=isotope_path,
            device=selected_device,
            geometry_only=stage is CurriculumStage.STAGE_1A,
        )

    @torch.no_grad()
    def predict(
        self,
        records: SpinHamRecord
        | Sequence[SpinHamRecord]
        | Mapping[str, Any],
        *,
        isotope_mass_numbers: Sequence[int | None]
        | Mapping[str, Sequence[int | None]]
        | None = None,
        geometry_only: bool | None = None,
    ) -> dict[str, Any]:
        """Predict canonical tensors and explicit uncalibrated uncertainty."""
        batch, record_examples = _prepare_batch(records, self.graph_config)
        moved = _move_batch(batch, self.device)
        use_geometry_only = (
            self.geometry_only_default
            if geometry_only is None
            else bool(geometry_only)
        )
        members = []
        for model in self.models:
            prediction = model(moved, geometry_only=use_geometry_only)
            members.append(
                {
                    task: prediction[task].detach().to(torch.float64).cpu().numpy()
                    for task in _PREDICTION_TASKS
                    if task not in self.unavailable_tasks
                }
            )
        mean, variance = _ensemble_moments(members)
        d_mean, e_mean, d_variance, e_variance = _zfs_scalar_moments(members)
        record_ids = _record_ids(batch, record_examples)
        mass_numbers = _resolve_mass_numbers(
            batch, record_ids, record_examples, isotope_mass_numbers
        )
        atoms, by_atomic_number = _resolve_atom_metadata(
            _to_numpy(batch["atomic_numbers"]), mass_numbers, self.isotopes
        )
        graph_batch = batch.get(
            "batch", np.zeros(len(atoms), dtype=np.int64)
        )
        for atom, record_index in zip(
            atoms,
            _to_numpy(graph_batch).reshape(-1).tolist(),
            strict=True,
        ):
            atom["record_id"] = record_ids[int(record_index)]
        for atom, record_index in zip(
            atoms,
            _to_numpy(batch.get("batch", np.zeros(len(atoms), dtype=np.int64)))
            .reshape(-1)
            .tolist(),
            strict=True,
        ):
            atom["record_id"] = record_ids[int(record_index)]
        isotope_outputs = _isotope_outputs(
            mean, variance, atoms, batch, by_atomic_number
        )
        result: dict[str, Any] = {
            **mean,
            "variance": variance,
            "standard_deviation": {
                task: np.sqrt(value) for task, value in variance.items()
            },
            "members": members,
            "unavailable_tasks": list(self.unavailable_tasks),
            "member_count": len(self.models),
            "uncertainty": {
                "method": (
                    "ensemble_sample_variance"
                    if len(self.models) > 1
                    else "single_checkpoint_no_epistemic_variance"
                ),
                "available": len(self.models) > 1,
                "calibrated": False,
            },
            "units": dict(ARRAY_UNITS),
            "schema_version": SCHEMA_VERSION,
            "artifact_version": PREDICTION_ARTIFACT_VERSION,
            "record_ids": record_ids,
            "atoms": atoms,
            "geometry_only": use_geometry_only,
            "checkpoint_metadata": list(self.checkpoint_metadata),
            "isotope_config_path": self.isotope_config_path,
            "D": d_mean,
            "E": e_mean,
            "D_variance": d_variance,
            "E_variance": e_variance,
            **isotope_outputs,
        }
        result["units"].update(
            {
                "hyperfine_physical": "MHz",
                "variance": {
                    task: f"({ARRAY_UNITS[task]})^2"
                    for task in _PREDICTION_TASKS
                    if task not in self.unavailable_tasks
                },
                "D": "MHz",
                "E": "MHz",
                "D_variance": "MHz^2",
                "E_variance": "MHz^2",
                "quadrupole_scalar": "MHz",
                "molspin_zfs_tensor": "rad / ns",
                "molspin_hyperfine_physical": "rad / ns",
                "molspin_quadrupole_tensor": "rad / ns",
            }
        )
        return result


SpinHamInference = InferencePredictor


def load_inference_predictor(
    checkpoints: str
    | os.PathLike[str]
    | Sequence[str | os.PathLike[str]],
    **kwargs: Any,
) -> InferencePredictor:
    """Convenience alias for :meth:`InferencePredictor.from_checkpoints`."""
    return InferencePredictor.from_checkpoints(checkpoints, **kwargs)


def save_prediction_artifact(
    prediction: Mapping[str, Any],
    path: str | os.PathLike[str],
) -> Path:
    """Atomically persist a prediction as JSON or HDF5."""
    validate_prediction_artifact(prediction)
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    suffix = output.suffix.lower()
    if suffix == ".json":
        _atomic_json(output, _json_value(dict(prediction)))
        return output
    if suffix not in {".h5", ".hdf5"}:
        raise InferenceError("prediction artifact suffix must be .json, .h5, or .hdf5")
    temporary = output.with_name(f".{output.name}.{os.getpid()}.tmp")
    try:
        import h5py

        with h5py.File(temporary, "w") as handle:
            _write_hdf5_group(handle, _json_value(dict(prediction)))
        os.replace(temporary, output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return output


def validate_prediction_artifact(prediction: Mapping[str, Any]) -> None:
    """Reject an incompatible inference artifact with remediation guidance."""
    artifact_version = prediction.get("artifact_version")
    if (
        type(artifact_version) is not int
        or artifact_version != PREDICTION_ARTIFACT_VERSION
    ):
        raise InferenceError(
            version_error(
                "inference artifact",
                artifact_version,
                PREDICTION_ARTIFACT_VERSION,
                "Re-run inference and export a new prediction artifact.",
            )
        )
    schema_version = prediction.get("schema_version")
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        raise InferenceError(
            version_error(
                "inference artifact schema",
                schema_version,
                SCHEMA_VERSION,
                "Migrate the record and re-run inference.",
            )
        )


def _checkpoint_paths(
    checkpoints: str
    | os.PathLike[str]
    | Sequence[str | os.PathLike[str]],
) -> tuple[Path, ...]:
    paths = (
        (Path(checkpoints),)
        if isinstance(checkpoints, (str, os.PathLike))
        else tuple(Path(path) for path in checkpoints)
    )
    if not paths:
        raise InferenceError("at least one checkpoint is required")
    return paths


def _load_config(
    config: Mapping[str, Any] | str | os.PathLike[str] | None,
) -> dict[str, Any] | None:
    if config is None:
        return None
    if isinstance(config, Mapping):
        return dict(config)
    data = yaml.safe_load(Path(config).read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise InferenceError("configuration must contain a mapping")
    return dict(data)


def _load_checkpoint(path: Path, device: str | torch.device) -> dict[str, Any]:
    selected = _select_device(device)
    try:
        payload = torch.load(path, map_location=selected, weights_only=False)
    except FileNotFoundError as exc:
        raise InferenceError(f"checkpoint does not exist: {path}") from exc
    if not isinstance(payload, Mapping):
        raise InferenceError(f"checkpoint is not a mapping: {path}")
    return dict(payload)


def _validate_checkpoint(
    payload: Mapping[str, Any],
    expected_model_config: Mapping[str, Any],
    expected_schema: int,
    path: Path,
) -> None:
    required = {
        "checkpoint_version",
        "schema_version",
        "config",
        "model_config",
        "model_state",
        "target_scales",
        "loss",
    }
    missing = required - set(payload)
    if missing:
        raise InferenceError(f"checkpoint {path} is missing fields: {sorted(missing)}")
    if (
        type(payload["checkpoint_version"]) is not int
        or payload["checkpoint_version"] != CHECKPOINT_VERSION
    ):
        raise InferenceError(
            version_error(
                "checkpoint",
                payload["checkpoint_version"],
                CHECKPOINT_VERSION,
                "Re-export the checkpoint from a compatible training run.",
            )
        )
    if (
        type(payload["schema_version"]) is not int
        or payload["schema_version"] != expected_schema
    ):
        raise InferenceError(
            version_error(
                "checkpoint schema_version",
                payload["schema_version"],
                expected_schema,
                "Migrate the training data and retrain or re-export.",
            )
        )
    if dict(payload["model_config"]) != dict(expected_model_config):
        raise InferenceError(f"checkpoint model configuration is incompatible: {path}")
    TargetScales.from_dict(payload["target_scales"])


def _checkpoint_summary(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "checkpoint_version": int(payload["checkpoint_version"]),
        "schema_version": int(payload["schema_version"]),
        "model_config": dict(payload["model_config"]),
        "training_config": dict(payload["config"]),
        "target_scales": dict(payload["target_scales"]),
        "loss": dict(payload["loss"]),
    }


def _checkpoint_dtype(state: Mapping[str, Any]) -> torch.dtype | None:
    for value in state.values():
        if isinstance(value, torch.Tensor) and value.is_floating_point():
            return value.dtype
    return None


def _resolve_isotope_config(
    path: str | os.PathLike[str] | None,
) -> Path | None:
    if path is not None:
        selected = Path(path)
        if not selected.is_file():
            raise InferenceError(f"isotope configuration does not exist: {selected}")
        return selected
    packaged = resources.files("spinham_ml").joinpath("resources/isotopes.yaml")
    if packaged.is_file():
        return Path(str(packaged))
    repository = Path(__file__).parents[2] / "configs" / "isotopes.yaml"
    return repository if repository.is_file() else None


def _select_device(device: str | torch.device) -> torch.device:
    if device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    selected = torch.device(device)
    if selected.type == "cuda" and not torch.cuda.is_available():
        raise InferenceError("CUDA was requested but is unavailable")
    return selected


def _prepare_batch(
    records: SpinHamRecord | Sequence[SpinHamRecord] | Mapping[str, Any],
    graph_config: GraphConfig,
) -> tuple[Mapping[str, Any], Sequence[Mapping[str, Any]]]:
    if isinstance(records, SpinHamRecord):
        examples = [
            record_to_tensors(records, graph_config=graph_config, dtype=torch.float64)
        ]
        return collate_records(examples), examples
    if isinstance(records, Mapping):
        if "edge_index" in records:
            return records, ()
        record = SpinHamRecord.from_numpy_dict(records)
        examples = [
            record_to_tensors(record, graph_config=graph_config, dtype=torch.float64)
        ]
        return collate_records(examples), examples
    selected = list(records)
    if not selected or not all(
        isinstance(record, SpinHamRecord) for record in selected
    ):
        raise InferenceError("records must be a SpinHamRecord or a non-empty sequence")
    examples = [
        record_to_tensors(record, graph_config=graph_config, dtype=torch.float64)
        for record in selected
    ]
    return collate_records(examples), examples


def _move_batch(batch: Mapping[str, Any], device: torch.device) -> dict[str, Any]:
    return {
        key: value.to(device) if isinstance(value, torch.Tensor) else value
        for key, value in batch.items()
    }


def _untrained_tasks(
    metadata: Sequence[Mapping[str, Any]],
) -> tuple[str, ...]:
    """Gated tasks absent from any member's recorded loss tasks.

    Metadata without a ``loss.tasks`` entry (hand-built predictors) is treated
    as carrying no training information, so nothing is withheld.
    """
    trained: set[str] | None = None
    for item in metadata:
        tasks = item.get("loss", {}).get("tasks") if isinstance(item, Mapping) else None
        if tasks is None:
            return ()
        member = set(tasks)
        trained = member if trained is None else trained & member
    if trained is None:
        return ()
    return tuple(task for task in _GATED_TASKS if task not in trained)


def _ensemble_moments(
    members: Sequence[Mapping[str, np.ndarray]],
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    mean: dict[str, np.ndarray] = {}
    variance: dict[str, np.ndarray] = {}
    for task in members[0]:
        stack = np.stack([member[task] for member in members], axis=0)
        mean[task] = stack.mean(axis=0)
        variance[task] = (
            stack.var(axis=0, ddof=1)
            if len(members) > 1
            else np.zeros_like(mean[task])
        )
    return mean, variance


def _record_ids(
    batch: Mapping[str, Any],
    examples: Sequence[Mapping[str, Any]],
) -> list[str]:
    values = batch.get("record_id")
    if values is not None:
        return [str(value) for value in values]
    if examples:
        return [str(example["record_id"]) for example in examples]
    count = _batch_count(batch)
    return [f"record-{index}" for index in range(count)]


def _zfs_scalar_moments(
    members: Sequence[Mapping[str, np.ndarray]],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    member_scalars = np.asarray(
        [
            [zfs_to_scalars(tensor) for tensor in member["zfs_D_matrix"]]
            for member in members
        ],
        dtype=np.float64,
    )
    d_values = member_scalars[..., 0]
    e_values = member_scalars[..., 1]
    if len(members) == 1:
        d_variance = np.zeros_like(d_values[0])
        e_variance = np.zeros_like(e_values[0])
    else:
        d_variance = d_values.var(axis=0, ddof=1)
        e_variance = e_values.var(axis=0, ddof=1)
    return d_values.mean(axis=0), e_values.mean(axis=0), d_variance, e_variance


def _batch_count(batch: Mapping[str, Any]) -> int:
    graph_batch = batch.get("batch")
    if graph_batch is not None:
        tensor = torch.as_tensor(graph_batch)
        return int(tensor.max().item()) + 1 if tensor.numel() else 0
    return 1


def _resolve_mass_numbers(
    batch: Mapping[str, Any],
    record_ids: Sequence[str],
    examples: Sequence[Mapping[str, Any]],
    supplied: Sequence[int | None]
    | Mapping[str, Sequence[int | None]]
    | None,
) -> list[int | None]:
    if supplied is None:
        supplied = batch.get("isotope_mass_numbers", batch.get("mass_numbers"))
    atom_count = int(torch.as_tensor(batch["atomic_numbers"]).numel())
    if supplied is None:
        return [None] * atom_count
    if isinstance(supplied, Mapping):
        values: list[int | None] = []
        expected = (
            [int(example["atomic_numbers"].shape[0]) for example in examples]
            if examples
            else [atom_count]
        )
        for record_id, count in zip(record_ids, expected, strict=True):
            if record_id not in supplied:
                values.extend([None] * count)
                continue
            selected = list(supplied[record_id])
            if len(selected) != count:
                raise InferenceError(
                    f"isotope masses for {record_id!r} must have {count} values"
                )
            values.extend(selected)
        return values
    values = list(supplied)
    if len(values) != atom_count:
        raise InferenceError(
            f"isotope_mass_numbers must have one value per atom ({atom_count})"
        )
    return values


def _resolve_atom_metadata(
    atomic_numbers: np.ndarray,
    mass_numbers: Sequence[int | None],
    isotopes: Mapping[tuple[str, int], IsotopeProperties],
) -> tuple[list[dict[str, Any]], Mapping[int, tuple[IsotopeProperties, ...]]]:
    by_atomic_number: dict[int, tuple[IsotopeProperties, ...]] = {}
    atoms: list[dict[str, Any]] = []
    for index, (atomic_number_value, mass_number_value) in enumerate(
        zip(atomic_numbers.tolist(), mass_numbers, strict=True)
    ):
        atomic_number = int(atomic_number_value)
        if atomic_number not in by_atomic_number:
            by_atomic_number[atomic_number] = tuple(
                isotope
                for isotope in isotopes.values()
                if isotope.atomic_number == atomic_number
            )
        candidates = by_atomic_number[atomic_number]
        if mass_number_value is None or int(mass_number_value) <= 0:
            atoms.append(
                {
                    "atom_index": index,
                    "atomic_number": atomic_number,
                    "mass_number": (
                        None if mass_number_value is None else int(mass_number_value)
                    ),
                    "status": "missing_mass_number",
                }
            )
            continue
        mass_number = int(mass_number_value)
        isotope = next(
            (item for item in candidates if item.mass_number == mass_number), None
        )
        if isotope is None:
            atoms.append(
                {
                    "atom_index": index,
                    "atomic_number": atomic_number,
                    "mass_number": mass_number,
                    "status": "unknown_isotope",
                }
            )
            continue
        atoms.append(
            {
                "atom_index": index,
                "atomic_number": atomic_number,
                "mass_number": mass_number,
                "symbol": isotope.symbol,
                "isotope": f"{isotope.symbol}-{isotope.mass_number}",
                "nuclear_spin": isotope.nuclear_spin,
                "nuclear_g_factor": isotope.nuclear_g_factor,
                "quadrupole_moment_mb": isotope.quadrupole_moment_mb,
                "status": "resolved",
            }
        )
    return atoms, by_atomic_number


def _isotope_outputs(
    mean: Mapping[str, np.ndarray],
    variance: Mapping[str, np.ndarray],
    atoms: Sequence[Mapping[str, Any]],
    batch: Mapping[str, Any],
    isotopes_by_atomic_number: Mapping[int, tuple[IsotopeProperties, ...]],
) -> dict[str, Any]:
    atom_count = len(atoms)
    hyperfine = np.zeros((atom_count, 3, 3), dtype=np.float64)
    hyperfine_variance = np.zeros_like(hyperfine)
    hyperfine_available = np.zeros(atom_count, dtype=bool)
    quadrupole = np.zeros((atom_count, 3, 3), dtype=np.float64)
    quadrupole_available = np.zeros(atom_count, dtype=bool)
    quadrupole_scalar = np.zeros(atom_count, dtype=np.float64)
    quadrupole_scalar_available = np.zeros(atom_count, dtype=bool)
    molspin_zfs = np.asarray(
        [
            zfs_to_molspin_tensor(tensor)
            for tensor in mean["zfs_D_matrix"]
        ]
    )

    for atom in atoms:
        index = int(atom["atom_index"])
        if atom["status"] != "resolved":
            continue
        isotope = next(
            candidate
            for candidate in isotopes_by_atomic_number[
                int(atom["atomic_number"])
            ]
            if candidate.mass_number == int(atom["mass_number"])
        )
        physical = scale_hyperfine_for_isotope(
            mean["hyperfine_elec"][index], isotope
        )
        hyperfine[index] = physical
        hyperfine_variance[index] = (
            variance["hyperfine_elec"][index]
            * isotope.nuclear_g_factor**2
        )
        hyperfine_available[index] = True
        if isotope.nuclear_spin < 1.0:
            continue
        quadrupole[index] = efg_to_molspin_tensor(
            mean["efg_V_matrix"][index],
            isotope.quadrupole_moment_mb,
            isotope.nuclear_spin,
        )
        quadrupole_available[index] = True
        quadrupole_scalar_available[index] = True

    from spinham_ml.physics import quadrupole_scalar_mhz

    quadrupole_scalar[:] = 0.0
    for atom in atoms:
        index = int(atom["atom_index"])
        if not quadrupole_scalar_available[index]:
            continue
        isotope = next(
            candidate
            for candidate in isotopes_by_atomic_number[
                int(atom["atomic_number"])
            ]
            if candidate.mass_number == int(atom["mass_number"])
        )
        eigenvalues = np.linalg.eigvalsh(mean["efg_V_matrix"][index])
        order = np.argsort(np.abs(eigenvalues), kind="stable")
        quadrupole_scalar[index] = quadrupole_scalar_mhz(
            float(eigenvalues[order[-1]]), isotope.quadrupole_moment_mb
        )

    spin_multiplicities = batch.get("spin_multiplicity")
    if spin_multiplicities is None:
        electron_spins = [None] * _batch_count(batch)
    else:
        electron_spins = [
            (int(value) - 1) / 2.0
            for value in (
                spin_multiplicities
                if isinstance(spin_multiplicities, (list, tuple))
                else torch.as_tensor(spin_multiplicities).reshape(-1).tolist()
            )
        ]
    return {
        "hyperfine_physical": hyperfine,
        "hyperfine_physical_variance": hyperfine_variance,
        "hyperfine_physical_available": hyperfine_available,
        "quadrupole_scalar": quadrupole_scalar,
        "quadrupole_scalar_available": quadrupole_scalar_available,
        "molspin_zfs_tensor": molspin_zfs,
        "molspin_hyperfine_physical": np.asarray(
            [
                hyperfine_to_molspin_tensor(tensor)
                if available
                else np.zeros((3, 3), dtype=np.float64)
                for tensor, available in zip(
                    hyperfine, hyperfine_available, strict=True
                )
            ]
        ),
        "molspin_quadrupole_tensor": quadrupole,
        "molspin_quadrupole_available": quadrupole_available,
        "electron_spins": electron_spins,
    }


def _to_numpy(value: Any) -> np.ndarray:
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().numpy()
    return np.asarray(value)


def _json_value(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().tolist()
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _write_hdf5_group(group: Any, value: Mapping[str, Any]) -> None:
    for key, item in value.items():
        if isinstance(item, Mapping):
            child = group.create_group(key)
            _write_hdf5_group(child, item)
        elif isinstance(item, list) and item and isinstance(item[0], Mapping):
            group.create_dataset(
                key,
                data=json.dumps(item, sort_keys=True),
                dtype="S" + str(max(1, len(json.dumps(item, sort_keys=True)))),
            )
        elif isinstance(item, list) and item and all(
            isinstance(member, str) for member in item
        ):
            import h5py

            group.create_dataset(
                key,
                data=np.asarray(item, dtype=object),
                dtype=h5py.string_dtype("utf-8"),
            )
        elif item is None:
            group.create_dataset(key, data=h5py_string("null"))
        elif isinstance(item, (str, bool, int, float)):
            group.create_dataset(key, data=item)
        else:
            group.create_dataset(key, data=np.asarray(item))


def h5py_string(value: str) -> bytes:
    return value.encode("utf-8")
