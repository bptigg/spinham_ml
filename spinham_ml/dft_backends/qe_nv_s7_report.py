"""``LOCK-S7b.rule_report.json`` writer and validator (conventions C6, offline).

The S7 spin-strain result is stored as ``<lock_dir>/LOCK-S7b.rule_report.json``
in canonical JSON, with no trailing newline, so that the file's sha256 equals
``canonical_sha256(report)`` and the lock's ``lock_rule_report_sha256``. This
module builds the report from :mod:`nv_spin_strain` results, validates its
closed schema and hash, and never writes a lock record.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from spinham_ml.dft_backends.nv_spin_strain import (
    COUPLINGS,
    PAPER_H,
    SERIES,
    SIZE_ASSESSED,
    overall_verdict,
)
from spinham_ml.dft_backends.qe_protocol import (
    HASH,
    RUN_NAME,
    canonical_json,
    decimal_string,
    is_decimal_string,
    sha256_file,
)

S7_REPORT_RECORD = "QE-04-NV-S7-REPORT"
S7_LOCK_NAME = "LOCK-S7b"
S7_REPORT_FILENAME = "LOCK-S7b.rule_report.json"
OVERALL_VERDICTS = ("pass", "pass_size_not_assessed", "fail", "inconclusive")
COUPLING_OUTCOMES = OVERALL_VERDICTS
SIZE_STATES = ("assessed", "not_assessed")
_TOP = (
    "schema_version",
    "record",
    "lock_name",
    "protocol_yaml_sha256",
    "overall_verdict",
    "couplings",
    "series_run_names",
)
_COUPLING_FIELDS = (
    "value_mhz_per_strain",
    "fit_uncertainty_relative",
    "outcome",
    "size_uncertainty",
    "paper_value_mhz_per_strain",
)


class S7ReportError(ValueError):
    """The S7 report is malformed or does not match its hash (refusal E02)."""

    code = "E02"

    def __init__(self, path: str | Path, detail: str) -> None:
        self.path = str(path)
        self.detail = detail
        super().__init__(f"E02: {self.path}: {detail}")


def _decimal(value: float) -> str:
    return decimal_string(Decimal(repr(float(value))))


def build_s7_report(
    *,
    protocol_yaml_sha256: str,
    h_mhz_per_strain: Mapping[str, float],
    fit_stderr_mhz_per_strain: Mapping[str, float],
    verdicts: Mapping[str, Mapping[str, object]],
    series_run_names: Mapping[str, Sequence[str]],
) -> dict[str, Any]:
    """Assemble the C6 report from ``coupling_verdict`` results.

    ``size_uncertainty`` is ``assessed`` only for couplings in ``SIZE_ASSESSED``
    whose verdict is not the missing-size-diagnostic inconclusive.
    """
    if set(h_mhz_per_strain) != set(COUPLINGS) or set(verdicts) != set(COUPLINGS):
        raise S7ReportError("<report>", f"couplings must be exactly {list(COUPLINGS)}")
    if set(fit_stderr_mhz_per_strain) != set(COUPLINGS):
        raise S7ReportError("<report>", "fit uncertainties must cover every coupling")
    couplings: dict[str, Any] = {}
    for name in COUPLINGS:
        value = float(h_mhz_per_strain[name])
        stderr = float(fit_stderr_mhz_per_strain[name])
        relative = abs(stderr / value) if value != 0 else float("inf")
        if relative == float("inf"):
            raise S7ReportError("<report>", f"{name}: zero value has no relative error")
        verdict = verdicts[name]
        missing_size = verdict.get("reason") == "size_diagnostic_missing"
        couplings[name] = {
            "value_mhz_per_strain": _decimal(value),
            "fit_uncertainty_relative": _decimal(relative),
            "outcome": str(verdict["outcome"]),
            "size_uncertainty": (
                "assessed"
                if name in SIZE_ASSESSED and not missing_size
                else "not_assessed"
            ),
            "paper_value_mhz_per_strain": decimal_string(
                Decimal(repr(PAPER_H[name][0]))
            ),
        }
    report = {
        "schema_version": 1,
        "record": S7_REPORT_RECORD,
        "lock_name": S7_LOCK_NAME,
        "protocol_yaml_sha256": protocol_yaml_sha256,
        "overall_verdict": overall_verdict(verdicts),
        "couplings": couplings,
        "series_run_names": {key: list(series_run_names[key]) for key in SERIES},
    }
    validate_s7_report(report)
    return report


def validate_s7_report(report: Any, path: str | Path = "<report>") -> None:
    """Validate the closed C6 schema and its internal consistency."""
    if not isinstance(report, Mapping) or set(report) != set(_TOP):
        raise S7ReportError(path, f"report keys must be exactly {list(_TOP)}")
    if type(report["schema_version"]) is not int or report["schema_version"] != 1:
        raise S7ReportError(path, "schema_version must be 1")
    if report["record"] != S7_REPORT_RECORD or report["lock_name"] != S7_LOCK_NAME:
        raise S7ReportError(path, "record or lock_name is wrong")
    digest = report["protocol_yaml_sha256"]
    if not isinstance(digest, str) or HASH.fullmatch(digest) is None:
        raise S7ReportError(path, "protocol_yaml_sha256 must be 64 lowercase hex")
    if report["overall_verdict"] not in OVERALL_VERDICTS:
        raise S7ReportError(path, f"overall_verdict must be in {OVERALL_VERDICTS}")
    couplings = report["couplings"]
    if not isinstance(couplings, Mapping) or set(couplings) != set(COUPLINGS):
        raise S7ReportError(path, f"couplings must be exactly {list(COUPLINGS)}")
    for name, entry in couplings.items():
        if not isinstance(entry, Mapping) or set(entry) != set(_COUPLING_FIELDS):
            raise S7ReportError(path, f"{name}: keys must be {list(_COUPLING_FIELDS)}")
        for key in (
            "value_mhz_per_strain",
            "fit_uncertainty_relative",
            "paper_value_mhz_per_strain",
        ):
            if not is_decimal_string(entry[key]):
                raise S7ReportError(path, f"{name}.{key}: canonical decimal string")
        if entry["outcome"] not in COUPLING_OUTCOMES:
            raise S7ReportError(path, f"{name}.outcome not in {COUPLING_OUTCOMES}")
        if entry["size_uncertainty"] not in SIZE_STATES:
            raise S7ReportError(path, f"{name}.size_uncertainty not in {SIZE_STATES}")
        if entry["size_uncertainty"] == "assessed" and name not in SIZE_ASSESSED:
            raise S7ReportError(path, f"{name}: size can never be assessed")
        if entry["outcome"] == "pass" and entry["size_uncertainty"] != "assessed":
            raise S7ReportError(path, f"{name}: pass requires an assessed size")
        if (
            entry["outcome"] == "pass_size_not_assessed"
            and entry["size_uncertainty"] != "not_assessed"
        ):
            raise S7ReportError(path, f"{name}: inconsistent size state")
    recomputed = overall_verdict(
        {k: {"outcome": v["outcome"]} for k, v in couplings.items()}
    )
    if recomputed != report["overall_verdict"]:
        raise S7ReportError(
            path,
            f"overall_verdict {report['overall_verdict']!r} differs from the "
            f"coupling outcomes ({recomputed!r})",
        )
    series = report["series_run_names"]
    if not isinstance(series, Mapping) or set(series) != set(SERIES):
        raise S7ReportError(path, f"series_run_names keys must be {list(SERIES)}")
    for key, names in series.items():
        if (
            not isinstance(names, list)
            or not names
            or not all(
                isinstance(n, str) and RUN_NAME.fullmatch(n) is not None for n in names
            )
        ):
            raise S7ReportError(path, f"series_run_names.{key}: non-empty run names")


def write_s7_report(
    report: Mapping[str, Any], lock_dir: str | Path
) -> tuple[Path, str]:
    """Write ``<lock_dir>/LOCK-S7b.rule_report.json`` (never overwrites).

    Returns ``(path, sha256)``; the hash is what Tier H cites as the lock's
    ``lock_rule_report_sha256``. This never writes a lock record.
    """
    validate_s7_report(report)
    directory = Path(lock_dir)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / S7_REPORT_FILENAME
    if target.exists():
        raise S7ReportError(target, "report already exists; it is never overwritten")
    temporary = directory / f".{S7_REPORT_FILENAME}.{os.getpid()}.tmp"
    try:
        temporary.write_bytes(canonical_json(report))
        os.link(temporary, target)  # fails if the target appeared meanwhile
    finally:
        temporary.unlink(missing_ok=True)
    return target, sha256_file(target)


def load_s7_report(path: str | Path, expected_sha256: str) -> dict[str, Any]:
    """Read a report, check its file hash, canonical form and schema."""
    file = Path(path)
    try:
        raw = file.read_bytes()
    except OSError as exc:
        raise S7ReportError(file, f"unreadable: {exc}") from exc
    if sha256_file(file) != expected_sha256:
        raise S7ReportError(file, "sha256 differs from lock_rule_report_sha256")
    try:
        report = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise S7ReportError(file, f"not valid JSON: {exc}") from exc
    validate_s7_report(report, file)
    if canonical_json(report) != raw:
        raise S7ReportError(file, "report is not in canonical JSON form")
    return dict(report)


__all__ = [
    "S7ReportError",
    "S7_REPORT_FILENAME",
    "build_s7_report",
    "load_s7_report",
    "validate_s7_report",
    "write_s7_report",
]
