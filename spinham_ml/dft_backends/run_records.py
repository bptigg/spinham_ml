"""Inspection helpers for retained DFT run records."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_NONFINITE_PATTERN = re.compile(r"\b(?:nan|[+-]?inf(?:inity)?)\b", re.IGNORECASE)
_WARNING_PATTERN = re.compile(r"\bwarning\b", re.IGNORECASE)


def inspect_gipaw_log(path: str | Path) -> dict[str, Any]:
    """Record warnings and non-finite values from one retained GIPAW log."""
    log_path = Path(path)
    text = log_path.read_text(encoding="utf-8", errors="replace")
    current_block = "unclassified"
    occurrences: list[dict[str, Any]] = []
    warnings: list[str] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        current_block = _gipaw_block_name(stripped, current_block)
        if _WARNING_PATTERN.search(line):
            warnings.append(stripped)
        if _NONFINITE_PATTERN.search(line):
            occurrences.append(
                {
                    "block": current_block,
                    "line_number": line_number,
                    "line": stripped,
                }
            )
    return {
        "job_done": "JOB DONE." in text,
        "warnings": sorted(set(warnings)),
        "nonfinite_blocks": sorted({item["block"] for item in occurrences}),
        "nonfinite_occurrences": occurrences,
        "nonfinite_detected": bool(occurrences),
    }


def build_gipaw_run_status(logs: dict[str, str | Path]) -> dict[str, Any]:
    """Build fail-closed run-record status from retained GIPAW logs."""
    stages = {name: inspect_gipaw_log(path) for name, path in logs.items()}
    nonfinite = sorted(
        {
            f"{name}:{block}"
            for name, status in stages.items()
            for block in status["nonfinite_blocks"]
        }
    )
    warnings = sorted(
        {warning for status in stages.values() for warning in status["warnings"]}
    )
    incomplete = sorted(
        name for name, status in stages.items() if not status["job_done"]
    )
    return {
        "schema_version": 1,
        "stages": stages,
        "warnings": warnings,
        "nonfinite_blocks": nonfinite,
        "status": "failed" if incomplete or nonfinite else "complete",
    }


def _gipaw_block_name(line: str, current: str) -> str:
    upper = line.upper()
    if "FERMI-CONTACT" in upper:
        return "hyperfine_fermi_contact"
    if "KNIGHT SHIFT" in upper:
        return "hyperfine_knight_shift"
    if "NUCLEAR HYPERFINE COUPLINGS" in upper or "HYPERFINE" in upper:
        return "hyperfine"
    if "TOTAL EFG" in upper:
        return "efg_total"
    if "ELECTRIC FIELD GRADIENT" in upper or "EFG" in upper:
        return "efg"
    return current
