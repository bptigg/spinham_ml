"""Deterministic synthetic fixtures for calibration-plumbing validation only."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from spinham_ml.inference.calibration import (
    CalibrationSample,
    validate_family_partitions,
)

SYNTHETIC_CALIBRATION_VERSION = 1
DEFAULT_SYNTHETIC_CALIBRATION_SEED = 20261202


@dataclass(frozen=True)
class SyntheticCalibrationPartition:
    """One independently partitioned synthetic residual population."""

    name: str
    samples: tuple[CalibrationSample, ...]
    manifest: Mapping[str, Any]

    @property
    def fingerprint(self) -> str:
        """Return the deterministic digest for this partition."""
        return str(self.manifest["partition_fingerprint"])


@dataclass(frozen=True)
class SyntheticCalibrationPopulations:
    """Disjoint synthetic calibration, selection, and test populations."""

    partitions: Mapping[str, SyntheticCalibrationPartition]
    manifest: Mapping[str, Any]

    @property
    def fingerprint(self) -> str:
        """Return the digest covering all synthetic partitions."""
        return str(self.manifest["population_fingerprint"])


def generate_synthetic_calibration_populations(
    *,
    seed: int = DEFAULT_SYNTHETIC_CALIBRATION_SEED,
    strata: Sequence[str] = ("synthetic:small",),
    samples_per_stratum: int = 4,
) -> SyntheticCalibrationPopulations:
    """Generate disjoint residual populations for offline plumbing tests."""
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    stratum_names = tuple(strata)
    if (
        isinstance(strata, str)
        or not stratum_names
        or any(
            not isinstance(name, str)
            or not name.strip()
            or name != name.strip()
            for name in stratum_names
        )
        or len(set(stratum_names)) != len(stratum_names)
    ):
        raise ValueError("strata must contain unique non-empty strings")
    if (
        not isinstance(samples_per_stratum, int)
        or isinstance(samples_per_stratum, bool)
        or samples_per_stratum < 1
    ):
        raise ValueError("samples_per_stratum must be a positive integer")

    rng = np.random.default_rng(seed)
    partitions: dict[str, SyntheticCalibrationPartition] = {}
    for partition_name in (
        "calibration",
        "threshold_selection",
        "independent_test",
    ):
        samples: list[CalibrationSample] = []
        sample_manifests: list[dict[str, Any]] = []
        for stratum in stratum_names:
            for index in range(samples_per_stratum):
                target = _symmetric_traceless(rng)
                members = np.stack(
                    (
                        target + _symmetric_general(rng, scale=0.05),
                        target + _symmetric_general(rng, scale=0.10),
                        target + _symmetric_general(rng, scale=0.15),
                    )
                )
                family_id = (
                    f"synthetic-family:{seed}:{partition_name}:{stratum}:{index}"
                )
                sample = CalibrationSample(
                    members=members,
                    target=target,
                    stratum=stratum,
                    family_id=family_id,
                )
                samples.append(sample)
                sample_manifests.append(
                    {
                        "family_id": family_id,
                        "stratum": stratum,
                        "sample_fingerprint": _array_payload_fingerprint(
                            members, target
                        ),
                    }
                )
        manifest_body = {
            "manifest_version": SYNTHETIC_CALIBRATION_VERSION,
            "fixture_type": "synthetic-calibration-plumbing-only",
            "seed": seed,
            "partition": partition_name,
            "samples": sample_manifests,
        }
        manifest = {
            **manifest_body,
            "partition_fingerprint": _fingerprint(manifest_body),
        }
        partitions[partition_name] = SyntheticCalibrationPartition(
            name=partition_name,
            samples=tuple(samples),
            manifest=manifest,
        )

    validate_family_partitions(
        **{
            name: tuple(sample.family_id for sample in partition.samples)
            for name, partition in partitions.items()
        }
    )
    manifest_body = {
        "manifest_version": SYNTHETIC_CALIBRATION_VERSION,
        "fixture_type": "synthetic-calibration-plumbing-only",
        "seed": seed,
        "strata": list(stratum_names),
        "samples_per_stratum": samples_per_stratum,
        "partitions": {
            name: partition.fingerprint for name, partition in partitions.items()
        },
    }
    manifest = {
        **manifest_body,
        "population_fingerprint": _fingerprint(manifest_body),
    }
    return SyntheticCalibrationPopulations(
        partitions=partitions,
        manifest=manifest,
    )


def _symmetric_general(
    rng: np.random.Generator, *, scale: float = 1.0
) -> np.ndarray:
    raw = rng.normal(size=(3, 3))
    return scale * (raw + raw.T) / 2.0


def _symmetric_traceless(rng: np.random.Generator) -> np.ndarray:
    tensor = _symmetric_general(rng)
    return tensor - np.trace(tensor) * np.eye(3) / 3.0


def _array_payload_fingerprint(
    members: np.ndarray, target: np.ndarray
) -> str:
    return _fingerprint(
        {
            "members": _array_manifest(members),
            "target": _array_manifest(target),
        }
    )


def _array_manifest(value: np.ndarray) -> dict[str, Any]:
    return {
        "dtype": value.dtype.str,
        "shape": list(value.shape),
        "data": value.tobytes().hex(),
    }


def _fingerprint(value: object) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"
