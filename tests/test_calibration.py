from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml

from spinham_ml.cli import main
from spinham_ml.inference.calibration import (
    CalibrationDecision,
    CalibrationError,
    CalibrationSample,
    NormConformalCalibration,
    combine_calibration_decisions,
    validate_family_partitions,
)
from spinham_ml.inference.calibration_policy import (
    load_calibration_policy,
    unanswered_calibration_questions,
)


def _artifact(tmp_path: Path | None = None) -> NormConformalCalibration:
    target = np.diag([2.0, -1.0, -1.0])
    samples = []
    for index, error in enumerate((0.5, 1.0, 1.5)):
        samples.append(
            CalibrationSample(
                members=np.stack((target, target + error / 2)),
                target=target,
                stratum="few-atoms",
                family_id=f"family-{index}",
            )
        )
    artifact = NormConformalCalibration.fit(
        samples,
        task="zfs_D_matrix",
        mode="geometry_only",
        unit="MHz",
        reduction="frobenius",
        corpus_id="synthetic-corpus-v1",
        corpus_fingerprint="sha256:test-corpus",
        policy_fingerprint="sha256:test-policy",
        model_fingerprint="model-v1",
        alpha=0.25,
        spread_floor=0.1,
        minimum_samples=3,
    )
    return artifact


def test_conformal_fit_uses_finite_sample_rank_and_floor() -> None:
    artifact = _artifact()

    assert artifact.sample_counts == {"few-atoms": 3}
    assert artifact.family_counts == {"few-atoms": 3}
    expected_scores = [
        (0.75 * error) / np.sqrt(9.0 * error**2 / 8.0 + 0.1**2)
        for error in (0.5, 1.0, 1.5)
    ]
    assert artifact.quantiles["few-atoms"] == pytest.approx(max(expected_scores))


def test_calibration_fit_rejects_duplicate_defect_families() -> None:
    target = np.zeros((3, 3))
    samples = [
        CalibrationSample(
            members=np.zeros((2, 3, 3)),
            target=target,
            stratum=stratum,
            family_id="shared-family",
        )
        for stratum in ("first", "second")
    ]

    with pytest.raises(CalibrationError, match="duplicate defect families"):
        NormConformalCalibration.fit(
            samples,
            task="zfs_D_matrix",
            mode="geometry_only",
            unit="MHz",
            reduction="frobenius",
            corpus_id="synthetic-corpus-v1",
            corpus_fingerprint="sha256:test-corpus",
            policy_fingerprint="sha256:test-policy",
            model_fingerprint="model-v1",
            alpha=0.5,
            spread_floor=0.1,
            minimum_samples=1,
        )


def test_family_partition_leakage_is_rejected() -> None:
    validate_family_partitions(
        calibration=("family-a", "family-b"),
        threshold_selection=("family-c",),
        independent_test=("family-d",),
    )

    with pytest.raises(CalibrationError, match="leakage"):
        validate_family_partitions(
            calibration=("family-a",),
            independent_test=("family-a",),
        )


def test_zero_spread_calibration_observations_are_retained() -> None:
    sample = CalibrationSample(
        members=np.zeros((2, 3, 3)),
        target=np.eye(3),
        stratum="all",
        family_id="family-zero-spread",
    )
    artifact = NormConformalCalibration.fit(
        [sample],
        task="zfs_D_matrix",
        mode="geometry_only",
        unit="MHz",
        reduction="frobenius",
        corpus_id="synthetic-corpus-v1",
        corpus_fingerprint="sha256:test-corpus",
        policy_fingerprint="sha256:test-policy",
        model_fingerprint="model-v1",
        alpha=0.5,
        spread_floor=0.2,
        minimum_samples=1,
    )

    assert artifact.quantiles["all"] == pytest.approx(np.sqrt(3) / 0.2)


def test_atomwise_reduction_uses_maximum_labelled_atom_score() -> None:
    target = np.zeros((2, 3, 3))
    members = np.stack((np.zeros_like(target), np.eye(3)[None].repeat(2, 0)))
    members[1, 1] *= 4.0
    sample = CalibrationSample(
        members=members,
        target=target,
        stratum="two-atoms",
        family_id="family-two-atoms",
        valid=np.array([True, False]),
    )
    artifact = NormConformalCalibration.fit(
        [sample],
        task="hyperfine_elec",
        mode="prior_assisted",
        unit="MHz",
        reduction="max_valid_atom",
        corpus_id="synthetic-corpus-v1",
        corpus_fingerprint="sha256:test-corpus",
        policy_fingerprint="sha256:test-policy",
        model_fingerprint="model-v2",
        alpha=0.5,
        spread_floor=0.1,
        minimum_samples=1,
    )

    bound = artifact.bound(members, stratum="two-atoms", valid=sample.valid)
    assert bound is not None and bound > 0.0


def test_explicit_decisions_include_human_review_for_unsupported_stratum() -> None:
    artifact = _artifact()
    members = np.zeros((2, 3, 3))
    outcome = artifact.decide(
        members,
        stratum="unknown-domain",
        tolerance=0.0,
    )
    assert outcome.decision is CalibrationDecision.HUMAN_REVIEW
    assert outcome.bound is None

    accepted = artifact.decide(
        members, stratum="few-atoms", tolerance=100.0
    )
    assert accepted.decision is CalibrationDecision.CALIBRATED_ACCEPT


def test_joint_decisions_are_fail_closed_and_include_bonferroni_bound() -> None:
    accepted = _artifact().decide(
        np.zeros((2, 3, 3)), stratum="few-atoms", tolerance=100.0
    )
    review = _artifact().decide(
        np.zeros((2, 3, 3)), stratum="unsupported", tolerance=1.0
    )

    joint = combine_calibration_decisions((accepted, review), (0.1, 0.2))

    assert joint.decision is CalibrationDecision.HUMAN_REVIEW
    assert joint.joint_alpha == pytest.approx(0.3)
    assert joint.worst_case_coverage == pytest.approx(0.7)


def test_artifact_round_trip_and_bundle_mismatch_rejection(tmp_path: Path) -> None:
    artifact = _artifact()
    path = artifact.save(tmp_path / "calibration.json")

    restored = NormConformalCalibration.load(path)
    assert restored == artifact
    with pytest.raises(CalibrationError, match="fingerprint"):
        restored.validate_bundle("other-model", "geometry_only")
    with pytest.raises(CalibrationError, match="mode"):
        restored.validate_bundle("model-v1", "prior_assisted")
    with pytest.raises(CalibrationError, match="corpus fingerprint"):
        restored.validate_bundle(
            "model-v1",
            "geometry_only",
            corpus_fingerprint="sha256:other-corpus",
        )
    with pytest.raises(CalibrationError, match="policy fingerprint"):
        restored.validate_bundle(
            "model-v1",
            "geometry_only",
            policy_fingerprint="sha256:other-policy",
        )


@pytest.mark.synthetic_plumbing
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("artifact_version", True),
        ("schema_version", True),
        ("minimum_samples", "3"),
        ("model_fingerprint", None),
    ],
)
def test_calibration_artifact_rejects_coerced_json_types(
    field: str, value: object
) -> None:
    payload = _artifact().to_dict()
    payload[field] = value

    with pytest.raises(CalibrationError, match="invalid calibration artifact"):
        NormConformalCalibration.from_dict(payload)


@pytest.mark.parametrize(
    ("alpha", "minimum_samples", "message"),
    [
        (0.0, 3, "alpha"),
        (0.25, 2, "finite-sample"),
    ],
)
def test_policy_inputs_are_required_and_validated(
    alpha: float, minimum_samples: int, message: str
) -> None:
    with pytest.raises(CalibrationError, match=message):
        NormConformalCalibration.fit(
            [
                CalibrationSample(
                    members=np.zeros((2, 3, 3)),
                    target=np.zeros((3, 3)),
                    stratum="all",
                    family_id="family-policy-input",
                )
            ],
            task="zfs_D_matrix",
            mode="geometry_only",
            unit="MHz",
            reduction="frobenius",
            corpus_id="synthetic-corpus-v1",
            corpus_fingerprint="sha256:test-corpus",
            policy_fingerprint="sha256:test-policy",
            model_fingerprint="model-v1",
            alpha=alpha,
            spread_floor=0.1,
            minimum_samples=minimum_samples,
        )


def test_invalid_nonfinite_and_member_count_data_fail_closed() -> None:
    artifact = _artifact()
    with pytest.raises(CalibrationError, match="finite"):
        artifact.bound(
            np.full((2, 3, 3), np.nan),
            stratum="few-atoms",
        )
    with pytest.raises(CalibrationError, match="member count"):
        artifact.bound(np.zeros((3, 3, 3)), stratum="few-atoms")


def _fill_leaves(node: dict, value: object) -> None:
    if "description" in node and "value" in node:
        node["value"] = value
        return
    for child in node.values():
        _fill_leaves(child, value)


def _answered_document(source: Path, *, minimum_samples: int) -> dict:
    """Return a structurally valid, approved questionnaire with test answers."""
    document = yaml.safe_load(source.read_text(encoding="utf-8"))
    document["review_status"]["value"] = "approved"
    _fill_leaves(document["policy_contract"], "test-answer")
    target = document["targets"]["zfs_D_matrix"]
    _fill_leaves(target["data_contract"], "test-answer")
    questions = target["modes"]["geometry_only"]
    questions["alpha"]["value"] = 0.1
    questions["spread_floor"]["value"] = 0.25
    questions["minimum_samples"]["value"] = minimum_samples
    questions["tolerance"]["value"] = 3.0
    questions["stratum_definition"]["value"] = "host:atom_count_bin"
    questions["stratum_dimensions"]["value"] = ["host", "atom_count_bin"]
    questions["supported_strata"]["value"] = ["diamond:small"]
    questions["ood_support_test"]["value"] = "host_and_atom_count_in_calibration"
    questions["ood_rule"]["value"] = {
        "rule_id": "host-atom-count-support",
        "rule_version": 1,
        "required_inputs": ["host", "atom_count"],
        "checks": [{"check_id": "stratum", "rule": "stratum in supported_strata"}],
        "missing_data_behavior": "human_review",
    }
    questions["heldout_validation"]["value"] = {
        "minimum_independent_families_per_stratum": 10,
        "minimum_empirical_coverage": 0.9,
    }
    return document


def test_questionnaire_reports_every_unanswered_policy_item() -> None:
    path = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )

    unanswered = unanswered_calibration_questions(path)

    assert "review_status.value='awaiting_tier_h' (requires approved)" in unanswered
    assert (
        "targets.zfs_D_matrix.modes.geometry_only.alpha.value" in unanswered
    )
    assert (
        "targets.spin_strain_M.modes.prior_assisted.ood_support_test.value"
        in unanswered
    )
    with pytest.raises(CalibrationError, match="review_status"):
        load_calibration_policy(
            path, task="zfs_D_matrix", mode="geometry_only"
        )


def test_questionnaire_cli_reports_edit_points(capsys: pytest.CaptureFixture[str]):
    path = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )

    assert main(["calibration-policy", "--config", str(path)]) == 1
    output = capsys.readouterr().out
    assert "unanswered calibration policy question" in output
    assert "targets.zfs_D_matrix.modes.geometry_only.alpha.value" in output


def test_questionnaire_values_can_be_loaded_after_editing(
    tmp_path: Path,
) -> None:
    source = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )
    document = _answered_document(source, minimum_samples=20)
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    policy = load_calibration_policy(
        path, task="zfs_D_matrix", mode="geometry_only"
    )
    assert policy.alpha == pytest.approx(0.1)
    assert policy.spread_floor == pytest.approx(0.25)
    assert policy.tolerance == pytest.approx(3.0)
    assert policy.supported_strata == ("diamond:small",)
    assert policy.fingerprint().startswith("sha256:")

    assert main(["calibration-policy", "--config", str(path)]) == 1


def test_policy_loader_rejects_minimum_below_conformal_floor(
    tmp_path: Path,
) -> None:
    source = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )
    document = _answered_document(source, minimum_samples=8)
    path = tmp_path / "invalid-policy.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(CalibrationError, match="finite-sample"):
        load_calibration_policy(
            path, task="zfs_D_matrix", mode="geometry_only"
        )



def test_questionnaire_reports_provenance_and_label_contract_questions() -> None:
    path = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )

    unanswered = unanswered_calibration_questions(path)

    assert "policy_contract.frozen_corpus.corpus_id.value" in unanswered
    assert "policy_contract.family_identity.id_source.value" in unanswered
    assert (
        "targets.zfs_D_matrix.data_contract.approved_label_sources.value"
        in unanswered
    )
    assert (
        "targets.hyperfine_elec.modes.prior_assisted.ood_rule.value"
        in unanswered
    )


def test_policy_loader_requires_answered_data_contract(tmp_path: Path) -> None:
    source = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )
    document = _answered_document(source, minimum_samples=20)
    document["policy_contract"]["frozen_corpus"]["corpus_id"]["value"] = None
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(CalibrationError, match="frozen_corpus.corpus_id"):
        load_calibration_policy(
            path, task="zfs_D_matrix", mode="geometry_only"
        )


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda rule: rule.pop("required_inputs"), "missing keys"),
        (
            lambda rule: rule.update(missing_data_behavior="accept"),
            "human_review",
        ),
        (lambda rule: rule.update(checks=[{"check_id": "x"}]), "check_id"),
    ],
)
def test_policy_loader_rejects_invalid_structured_ood_rule(
    tmp_path: Path, mutate, message: str
) -> None:
    source = (
        Path(__file__).parents[1]
        / "configs"
        / "calibration_policy_questionnaire.yaml"
    )
    document = _answered_document(source, minimum_samples=20)
    mode = document["targets"]["zfs_D_matrix"]["modes"]["geometry_only"]
    mutate(mode["ood_rule"]["value"])
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(CalibrationError, match=message):
        load_calibration_policy(
            path, task="zfs_D_matrix", mode="geometry_only"
        )
