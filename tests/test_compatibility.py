from __future__ import annotations

from importlib import resources
from pathlib import Path

import h5py
import pytest

from spinham_ml.data import CACHE_VERSION, RecordStore, SplitManifest
from spinham_ml.data.dataset import DatasetError, SpinHamDataset
from spinham_ml.physics import load_isotopes
from spinham_ml.schema import SCHEMA_VERSION, SchemaValidationError
from tests.conftest import command_is_blocked
from tests.test_schema import _base_record


@pytest.mark.unit
def test_packaged_isotope_resource_is_available_and_valid() -> None:
    isotope_path = resources.files("spinham_ml").joinpath(
        "resources/isotopes.yaml"
    )
    assert isotope_path.is_file()
    assert ("C", 13) in load_isotopes(Path(str(isotope_path)))


@pytest.mark.unit
def test_record_schema_rejection_names_supported_version_and_action() -> None:
    payload = _base_record().to_numpy_dict()
    payload["schema_version"] = SCHEMA_VERSION + 1
    with pytest.raises(
        SchemaValidationError,
        match=r"expected 2.*re-export",
    ):
        type(_base_record()).from_numpy_dict(payload)


@pytest.mark.unit
@pytest.mark.parametrize("value", (2.0, "2", True, None))
def test_record_schema_requires_an_exact_present_version(value: object) -> None:
    payload = _base_record().to_numpy_dict()
    payload["schema_version"] = value

    with pytest.raises(SchemaValidationError, match=r"expected 2"):
        type(_base_record()).from_numpy_dict(payload)

    del payload["schema_version"]
    with pytest.raises(SchemaValidationError, match=r"expected 2"):
        type(_base_record()).from_numpy_dict(payload)


@pytest.mark.unit
@pytest.mark.parametrize("value", (2.0, "2", True))
def test_hdf5_record_schema_does_not_coerce_versions(
    tmp_path: Path, value: object
) -> None:
    path = tmp_path / "record.h5"
    _base_record().to_hdf5(path)
    with h5py.File(path, "r+") as handle:
        handle.attrs["schema_version"] = value

    with pytest.raises(SchemaValidationError, match=r"expected 2"):
        type(_base_record()).from_hdf5(path)


@pytest.mark.unit
def test_split_manifest_does_not_coerce_version_strings() -> None:
    manifest = {
        "schema_version": str(SCHEMA_VERSION),
        "storage_version": 1,
        "group_by": "structure_id",
        "splits": {"train": ["record"]},
        "record_groups": {"record": "group"},
    }
    with pytest.raises(
        Exception,
        match=r"expected 2",
    ):
        SplitManifest.from_dict(manifest)


@pytest.mark.integration
def test_dataset_and_store_version_rejections_are_actionable(
    tmp_path: Path,
) -> None:
    record = _base_record()
    store = RecordStore(tmp_path / "records.h5")
    store.append(record)
    dataset = SpinHamDataset(store, cache_dir=tmp_path / "cache")
    dataset[0]
    cache_path = tmp_path / "cache" / str(CACHE_VERSION) / f"{record.record_id}.h5"
    import h5py

    with h5py.File(cache_path, "r+") as handle:
        handle.attrs["cache_version"] = CACHE_VERSION + 1
    with pytest.raises(DatasetError, match=r"expected 1.*regenerate"):
        dataset[0]


@pytest.mark.integration
@pytest.mark.parametrize(
    "field,value", (("storage_version", 1.0), ("schema_version", "2"))
)
def test_store_versions_do_not_coerce(
    tmp_path: Path, field: str, value: object
) -> None:
    store = RecordStore(tmp_path / "records.h5")
    store.append(_base_record())
    with h5py.File(store.path, "r+") as handle:
        handle.attrs[field] = value

    with pytest.raises(Exception, match="expected"):
        store.record_ids()


@pytest.mark.integration
@pytest.mark.parametrize("value", (1.0, "1", True))
def test_cache_versions_do_not_coerce(
    tmp_path: Path, value: object
) -> None:
    record = _base_record()
    dataset = SpinHamDataset([record], cache_dir=tmp_path / "cache")
    dataset[0]
    cache_path = tmp_path / "cache" / str(CACHE_VERSION) / f"{record.record_id}.h5"
    with h5py.File(cache_path, "r+") as handle:
        handle.attrs["cache_version"] = value

    with pytest.raises(DatasetError, match=r"expected 1.*regenerate"):
        dataset[0]


@pytest.mark.model
@pytest.mark.parametrize(
    "field,value",
    (("artifact_version", True), ("schema_version", "2")),
)
def test_prediction_artifacts_reject_coerced_versions(
    tmp_path: Path, field: str, value: object
) -> None:
    from spinham_ml.inference.predictor import (
        PREDICTION_ARTIFACT_VERSION,
        InferenceError,
        save_prediction_artifact,
    )

    prediction = {
        "artifact_version": PREDICTION_ARTIFACT_VERSION,
        "schema_version": SCHEMA_VERSION,
    }
    prediction[field] = value
    with pytest.raises(InferenceError, match="expected"):
        save_prediction_artifact(prediction, tmp_path / "prediction.json")


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    (
        "pw.x -in input.in",
        b"/usr/local/bin/vasp_std",
        Path("/opt/orca/orca"),
        ["env", "pw.x", "-in", "input.in"],
        ["bash", "-c", "cd /tmp && pw.x"],
    ),
)
def test_offline_guard_blocks_normal_subprocess_command_forms(command: object) -> None:
    assert command_is_blocked(command)


@pytest.mark.unit
def test_offline_guard_allows_unrelated_commands() -> None:
    assert not command_is_blocked(["python", "-c", "print('offline')"])
