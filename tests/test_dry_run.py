from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

pytest.importorskip("torch")

from spinham_ml.cli import main  # noqa: E402
from spinham_ml.inference.calibration import (  # noqa: E402
    CalibrationSample,
    NormConformalCalibration,
)
from spinham_ml.inference.calibration_policy import (  # noqa: E402
    load_calibration_policy,
)
from spinham_ml.inference.dry_run import (  # noqa: E402
    DryRunError,
    dry_run_model_fingerprint,
    run_dry_run,
)
from spinham_ml.inference.predictor import InferencePredictor  # noqa: E402
from spinham_ml.schema import SpinHamRecord  # noqa: E402


class _FakePredictor:
    def __init__(self) -> None:
        self.prediction_calls: list[tuple[bool | None, list[int] | None]] = []

    def predict(
        self,
        record: SpinHamRecord,
        *,
        isotope_mass_numbers: list[int] | None = None,
        geometry_only: bool | None = None,
    ) -> dict[str, Any]:
        selected_geometry_only = bool(geometry_only)
        self.prediction_calls.append((geometry_only, isotope_mass_numbers))
        atom_count = int(record.atomic_numbers.size)
        zfs = np.diag([2.0, -1.0, -1.0])
        hyperfine = np.eye(3)[None].repeat(atom_count, axis=0)
        efg = np.diag([1.0e20, -0.5e20, -0.5e20])[None].repeat(
            atom_count, axis=0
        )
        strain = np.zeros((1, 3, 3, 3, 3))
        members = []
        for offset in (1.0, 1.1):
            members.append(
                {
                    "zfs_D_matrix": zfs[None] * offset,
                    "hyperfine_elec": hyperfine * offset,
                    "efg_V_matrix": efg * offset,
                    "spin_strain_M": strain * offset,
                }
            )
        return {
            "artifact_version": 1,
            "zfs_D_matrix": np.stack(
                [member["zfs_D_matrix"] for member in members]
            ).mean(axis=0),
            "hyperfine_elec": np.stack(
                [member["hyperfine_elec"] for member in members]
            ).mean(axis=0),
            "efg_V_matrix": np.stack(
                [member["efg_V_matrix"] for member in members]
            ).mean(axis=0),
            "spin_strain_M": np.stack(
                [member["spin_strain_M"] for member in members]
            ).mean(axis=0),
            "members": members,
            "record_ids": [record.record_id],
            "atoms": [
                {
                    "atom_index": index,
                    "record_id": record.record_id,
                    "atomic_number": int(number),
                    "status": "missing_mass_number",
                }
                for index, number in enumerate(record.atomic_numbers)
            ],
            "electron_spins": [1.0],
            "D": [3.0],
            "E": [0.0],
            "molspin_zfs_tensor": zfs[None],
            "molspin_hyperfine_physical": np.zeros((atom_count, 3, 3)),
            "molspin_quadrupole_tensor": np.zeros((atom_count, 3, 3)),
            "hyperfine_physical_available": np.zeros(atom_count, dtype=bool),
            "molspin_quadrupole_available": np.zeros(atom_count, dtype=bool),
            "units": {
                "zfs_D_matrix": "MHz",
                "hyperfine_elec": "MHz",
                "efg_V_matrix": "V / m^2",
                "spin_strain_M": "MHz / strain",
            },
            "geometry_only": selected_geometry_only,
            "isotope_config_path": (
                Path(__file__).parents[1]
                / "spinham_ml"
                / "resources"
                / "isotopes.yaml"
            ),
            "schema_version": 2,
            "uncertainty": {"calibrated": False, "available": True},
        }


def _inputs(tmp_path: Path) -> tuple[Path, Path]:
    checkpoint = tmp_path / "checkpoint.pt"
    checkpoint.write_bytes(b"offline-checkpoint")
    config = tmp_path / "model.yaml"
    config.write_text("schema_version: 2\nmodel: {}\n", encoding="utf-8")
    return checkpoint, config


def _install_fake_predictor(monkeypatch: pytest.MonkeyPatch) -> _FakePredictor:
    fake = _FakePredictor()
    monkeypatch.setattr(
        InferencePredictor,
        "from_checkpoints",
        classmethod(lambda cls, *args, **kwargs: fake),
    )
    return fake


def _synthetic_record():
    from spinham_ml.data import generate_synthetic_corpus

    return generate_synthetic_corpus().records[0]


@pytest.mark.model
def test_dry_run_is_uncalibrated_deterministic_and_immutable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)

    first = run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=tmp_path / "first",
        geometry_only=True,
        export_molspin=True,
    )
    second = run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=tmp_path / "second",
        geometry_only=True,
        export_molspin=True,
    )

    decision = json.loads(
        (tmp_path / "first" / "decision.json").read_text(encoding="utf-8")
    )
    prediction = json.loads(
        (tmp_path / "first" / "prediction.json").read_text(encoding="utf-8")
    )
    assert decision["status"] == "uncalibrated"
    assert decision["production_planning"] is False
    assert decision["external_side_effects"] is False
    assert prediction["uncertainty"]["calibrated"] is False
    assert prediction["zfs_D_matrix"][0][0][0] == pytest.approx(2.1)
    assert first["manifest_fingerprint"] == second["manifest_fingerprint"]
    assert fake.prediction_calls == [(True, None), (True, None)]
    assert (tmp_path / "first" / "prediction.msd").is_file()
    with pytest.raises(DryRunError, match="immutable"):
        run_dry_run(
            [checkpoint],
            config=config,
            record=_synthetic_record(),
            output_dir=tmp_path / "first",
            geometry_only=True,
        )


@pytest.mark.model
def test_dry_run_cli_rejects_mismatched_synthetic_record_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)

    with pytest.raises(ValueError, match="does not match"):
        main(
            [
                "dry-run",
                "--checkpoint",
                str(checkpoint),
                "--config",
                str(config),
                "--synthetic",
                "--record-id",
                "not-the-record",
                "--output-dir",
                str(tmp_path / "out"),
            ]
        )
    assert "production" not in capsys.readouterr().out


@pytest.mark.model
def test_dry_run_cli_exposes_explicit_prior_assisted_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)
    output = tmp_path / "prior-assisted"

    assert (
        main(
            [
                "dry-run",
                "--checkpoint",
                str(checkpoint),
                "--config",
                str(config),
                "--synthetic",
                "--prior-assisted",
                "--output-dir",
                str(output),
            ]
        )
        == 0
    )

    decision = json.loads((output / "decision.json").read_text(encoding="utf-8"))
    assert decision["status"] == "uncalibrated"
    assert decision["inference_mode"] == "prior_assisted"
    assert fake.prediction_calls == [(False, None)]


def _fill_leaves(node: dict[str, Any], value: object) -> None:
    if "description" in node and "value" in node:
        node["value"] = value
        return
    for child in node.values():
        _fill_leaves(child, value)


def _approved_policy(tmp_path: Path) -> Path:
    source = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )
    document = yaml.safe_load(source.read_text(encoding="utf-8"))
    document["review_status"]["value"] = "approved"
    _fill_leaves(document["policy_contract"], "test-only")
    document["policy_contract"]["frozen_corpus"]["corpus_id"]["value"] = (
        "offline-corpus"
    )
    target = document["targets"]["zfs_D_matrix"]
    _fill_leaves(target["data_contract"], "test-only")
    mode = target["modes"]["geometry_only"]
    mode["alpha"]["value"] = 0.25
    mode["spread_floor"]["value"] = 0.1
    mode["minimum_samples"]["value"] = 3
    mode["tolerance"]["value"] = 1.0e6
    mode["stratum_definition"]["value"] = "host:atom-count"
    mode["stratum_dimensions"]["value"] = ["host", "atom_count"]
    mode["supported_strata"]["value"] = ["diamond:small"]
    mode["ood_support_test"]["value"] = "test-only"
    mode["ood_rule"]["value"] = {
        "rule_id": "test-support",
        "rule_version": 1,
        "required_inputs": ["host", "atom_count"],
        "checks": [{"check_id": "stratum", "rule": "stratum in supported_strata"}],
        "missing_data_behavior": "human_review",
    }
    mode["heldout_validation"]["value"] = {
        "minimum_independent_families_per_stratum": 3,
        "minimum_empirical_coverage": 0.5,
    }
    path = tmp_path / "approved-policy.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


@pytest.mark.model
def test_dry_run_accepts_only_matching_approved_calibration_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)
    policy_path = _approved_policy(tmp_path)
    policy = load_calibration_policy(
        policy_path, task="zfs_D_matrix", mode="geometry_only"
    )
    target = np.diag([2.0, -1.0, -1.0])
    samples = [
        CalibrationSample(
            members=np.stack((target, target + index * 0.1)),
            target=target,
            stratum="diamond:small",
            family_id=f"family-{index}",
        )
        for index in range(3)
    ]
    artifact = NormConformalCalibration.fit(
        samples,
        task="zfs_D_matrix",
        mode="geometry_only",
        unit="MHz",
        reduction="frobenius",
        corpus_id="offline-corpus",
        corpus_fingerprint="sha256:offline-corpus",
        policy_fingerprint=policy.fingerprint(),
        model_fingerprint=dry_run_model_fingerprint((checkpoint,), config),
        alpha=policy.alpha,
        spread_floor=policy.spread_floor,
        minimum_samples=policy.minimum_samples,
    )
    calibration = artifact.save(tmp_path / "calibration.json")

    run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=tmp_path / "out",
        geometry_only=True,
        calibration_artifacts=[calibration],
        calibration_policy=policy_path,
        calibration_stratum="diamond:small",
        calibration_corpus_id="offline-corpus",
        calibration_corpus_fingerprint="sha256:offline-corpus",
    )

    decision = json.loads(
        (tmp_path / "out" / "decision.json").read_text(encoding="utf-8")
    )
    assert decision["status"] == "calibrated_accept"
    assert decision["calibrated"] is True
    assert decision["targets"][0]["task"] == "zfs_D_matrix"

    mismatched = tmp_path / "mismatched"
    run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=mismatched,
        geometry_only=True,
        calibration_artifacts=[calibration],
        calibration_policy=policy_path,
        calibration_stratum="diamond:small",
        calibration_corpus_id="other-corpus",
        calibration_corpus_fingerprint="sha256:offline-corpus",
    )
    mismatched_decision = json.loads(
        (mismatched / "decision.json").read_text(encoding="utf-8")
    )
    assert mismatched_decision["status"] == "human_review"
    assert mismatched_decision["calibrated"] is False
    assert mismatched_decision["context"]["failure"] == "corpus_id_mismatch"


def _matching_calibration_artifact(
    tmp_path: Path, checkpoint: Path, config: Path, policy_path: Path
) -> NormConformalCalibration:
    policy = load_calibration_policy(
        policy_path, task="zfs_D_matrix", mode="geometry_only"
    )
    target = np.diag([2.0, -1.0, -1.0])
    return NormConformalCalibration.fit(
        [
            CalibrationSample(
                members=np.stack((target, target + index * 0.1)),
                target=target,
                stratum="diamond:small",
                family_id=f"fault-family-{index}",
            )
            for index in range(3)
        ],
        task="zfs_D_matrix",
        mode="geometry_only",
        unit="MHz",
        reduction="frobenius",
        corpus_id="offline-corpus",
        corpus_fingerprint="sha256:offline-corpus",
        policy_fingerprint=policy.fingerprint(),
        model_fingerprint=dry_run_model_fingerprint((checkpoint,), config),
        alpha=policy.alpha,
        spread_floor=policy.spread_floor,
        minimum_samples=policy.minimum_samples,
    )


@pytest.mark.synthetic_plumbing
@pytest.mark.model
@pytest.mark.parametrize("failure", ["unknown_version", "incomplete", "stale"])
def test_dry_run_calibration_file_faults_require_human_review(
    failure: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)
    policy_path = _approved_policy(tmp_path)
    artifact = _matching_calibration_artifact(
        tmp_path, checkpoint, config, policy_path
    )
    payload = artifact.to_dict()
    if failure == "unknown_version":
        payload["artifact_version"] = 999
    elif failure == "incomplete":
        del payload["model_fingerprint"]
    else:
        payload["model_fingerprint"] = "sha256:stale-model"
    path = tmp_path / f"{failure}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    output = tmp_path / f"out-{failure}"
    run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=output,
        geometry_only=True,
        calibration_artifacts=[path],
        calibration_policy=policy_path,
        calibration_stratum="diamond:small",
        calibration_corpus_id="offline-corpus",
        calibration_corpus_fingerprint="sha256:offline-corpus",
    )

    decision = json.loads((output / "decision.json").read_text(encoding="utf-8"))
    assert decision["status"] == "human_review"
    assert decision["calibrated"] is False
    assert decision["production_planning"] is False
    assert decision["context"]["failure"] in {
        "invalid_artifact",
        "bundle_mismatch",
    }


@pytest.mark.synthetic_plumbing
@pytest.mark.model
def test_dry_run_unsupported_stratum_is_human_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)
    policy_path = _approved_policy(tmp_path)
    calibration = _matching_calibration_artifact(
        tmp_path, checkpoint, config, policy_path
    ).save(tmp_path / "calibration.json")

    output = tmp_path / "unsupported"
    run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=output,
        geometry_only=True,
        calibration_artifacts=[calibration],
        calibration_policy=policy_path,
        calibration_stratum="diamond:unseen",
        calibration_corpus_id="offline-corpus",
        calibration_corpus_fingerprint="sha256:offline-corpus",
    )

    decision = json.loads((output / "decision.json").read_text(encoding="utf-8"))
    assert decision["status"] == "human_review"
    assert decision["context"]["marginal_reviews"][0]["failure"] == (
        "unsupported_stratum"
    )


@pytest.mark.synthetic_plumbing
@pytest.mark.model
def test_dry_run_missing_calibration_strata_require_human_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)
    policy_path = _approved_policy(tmp_path)
    document = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    mode = document["targets"]["zfs_D_matrix"]["modes"]["geometry_only"]
    mode["supported_strata"]["value"] = ["diamond:small", "diamond:large"]
    policy_path.write_text(
        yaml.safe_dump(document, sort_keys=False), encoding="utf-8"
    )
    calibration = _matching_calibration_artifact(
        tmp_path, checkpoint, config, policy_path
    ).save(tmp_path / "calibration.json")

    output = tmp_path / "missing-strata"
    run_dry_run(
        [checkpoint],
        config=config,
        record=_synthetic_record(),
        output_dir=output,
        geometry_only=True,
        calibration_artifacts=[calibration],
        calibration_policy=policy_path,
        calibration_stratum="diamond:small",
        calibration_corpus_id="offline-corpus",
        calibration_corpus_fingerprint="sha256:offline-corpus",
    )

    decision = json.loads((output / "decision.json").read_text(encoding="utf-8"))
    assert decision["status"] == "human_review"
    assert decision["context"]["failure"] == "stratum_set_mismatch"


@pytest.mark.synthetic_plumbing
@pytest.mark.model
def test_dry_run_unapproved_policy_and_incomplete_identity_require_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_predictor(monkeypatch)
    checkpoint, config = _inputs(tmp_path)
    policy_path = _approved_policy(tmp_path)
    calibration = _matching_calibration_artifact(
        tmp_path, checkpoint, config, policy_path
    ).save(tmp_path / "calibration.json")

    unapproved_document = yaml.safe_load(
        policy_path.read_text(encoding="utf-8")
    )
    unapproved_document["review_status"]["value"] = "awaiting_tier_h"
    unapproved_path = tmp_path / "unapproved-policy.yaml"
    unapproved_path.write_text(
        yaml.safe_dump(unapproved_document, sort_keys=False), encoding="utf-8"
    )

    common = {
        "config": config,
        "record": _synthetic_record(),
        "geometry_only": True,
        "calibration_artifacts": [calibration],
        "calibration_stratum": "diamond:small",
    }
    unapproved_output = tmp_path / "unapproved"
    run_dry_run(
        [checkpoint],
        output_dir=unapproved_output,
        calibration_policy=unapproved_path,
        calibration_corpus_id="offline-corpus",
        calibration_corpus_fingerprint="sha256:offline-corpus",
        **common,
    )
    incomplete_output = tmp_path / "incomplete-identity"
    run_dry_run(
        [checkpoint],
        output_dir=incomplete_output,
        calibration_policy=policy_path,
        **common,
    )

    unapproved = json.loads(
        (unapproved_output / "decision.json").read_text(encoding="utf-8")
    )
    incomplete = json.loads(
        (incomplete_output / "decision.json").read_text(encoding="utf-8")
    )
    assert unapproved["status"] == "human_review"
    assert unapproved["context"]["failure"] == "unapproved_policy"
    assert incomplete["status"] == "human_review"
    assert incomplete["context"]["failure"] == "incomplete_corpus_identity"
