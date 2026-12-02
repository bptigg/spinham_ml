"""Synthetic-plumbing calibration tests only; these are not scientific evidence."""

from __future__ import annotations

import numpy as np
import pytest

from spinham_ml.inference.calibration import (
    NormConformalCalibration,
    validate_family_partitions,
)
from spinham_ml.inference.synthetic_calibration import (
    generate_synthetic_calibration_populations,
)


@pytest.mark.synthetic_plumbing
def test_synthetic_calibration_populations_are_reproducible_and_disjoint() -> None:
    first = generate_synthetic_calibration_populations(
        seed=19,
        strata=("diamond:small", "diamond:large"),
        samples_per_stratum=4,
    )
    second = generate_synthetic_calibration_populations(
        seed=19,
        strata=("diamond:small", "diamond:large"),
        samples_per_stratum=4,
    )

    assert first.fingerprint == second.fingerprint
    assert len({item.fingerprint for item in first.partitions.values()}) == 3
    families = {
        name: tuple(sample.family_id for sample in partition.samples)
        for name, partition in first.partitions.items()
    }
    validate_family_partitions(**families)
    for name, partition in first.partitions.items():
        peer = second.partitions[name]
        assert partition.manifest == peer.manifest
        for left, right in zip(partition.samples, peer.samples, strict=True):
            assert np.array_equal(left.members, right.members)
            assert np.array_equal(left.target, right.target)


@pytest.mark.synthetic_plumbing
def test_synthetic_calibration_population_fits_offline_plumbing_artifact() -> None:
    populations = generate_synthetic_calibration_populations(
        seed=23, samples_per_stratum=4
    )
    samples = populations.partitions["calibration"].samples

    artifact = NormConformalCalibration.fit(
        samples,
        task="zfs_D_matrix",
        mode="geometry_only",
        unit="MHz",
        reduction="frobenius",
        corpus_id="synthetic-calibration-plumbing",
        corpus_fingerprint=populations.fingerprint,
        policy_fingerprint="sha256:test-only-policy",
        model_fingerprint="sha256:test-only-model",
        alpha=0.25,
        spread_floor=0.1,
        minimum_samples=4,
    )

    assert artifact.sample_counts == {"synthetic:small": 4}
    assert artifact.family_ids["synthetic:small"] == tuple(
        sorted(sample.family_id for sample in samples)
    )
    restored = NormConformalCalibration.from_dict(artifact.to_dict())
    assert restored == artifact
