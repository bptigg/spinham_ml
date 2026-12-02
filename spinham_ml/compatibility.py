"""Shared, user-actionable compatibility checks for persisted artifacts."""

from __future__ import annotations

from typing import Any

import numpy as np

PREDICTION_ARTIFACT_VERSION = 1


def version_error(
    artifact: str,
    actual: Any,
    supported: int | tuple[int, ...],
    action: str,
) -> str:
    """Build a consistent error for a persisted-format mismatch."""
    if isinstance(supported, tuple):
        expected = f"one of {sorted(supported)}"
    else:
        expected = str(supported)
    return (
        f"unsupported {artifact} version {actual!r}; expected {expected}. "
        f"{action}"
    )


def require_exact_version(
    artifact: str,
    actual: Any,
    supported: int,
    action: str,
) -> None:
    """Reject non-exact, coerced version values with migration guidance."""
    if (
        not (
            type(actual) is int
            or isinstance(actual, np.integer)
        )
        or int(actual) != supported
    ):
        raise ValueError(version_error(artifact, actual, supported, action))
