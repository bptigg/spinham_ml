"""Post-run *retain and reseal* step for NV- pilot run directories (offline).

Implements NV-M6-CONVENTIONS C1 and C2 (``docs/tier_h_nv_m6_conventions.md``).
For one finished run directory it:

1. verifies the existing ``SHA256SUMS`` (the inputs are unchanged since render);
2. locates the run kind's required outputs, each with exactly one candidate in
   the run directory or the run's scratch ``outdir``;
3. copies them under their fixed names (C2) and rewrites ``SHA256SUMS`` over
   every file;
4. refuses to run again on a directory that already holds retained outputs.

Nothing here writes a lock, review or authorization record, and nothing runs a
DFT program.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from spinham_ml.dft_backends.qe_nv_launch import (
    STEPS,
    validate_spec,
    verify_sums,
    write_sums,
)
from spinham_ml.dft_backends.qe_protocol import ProtocolRefusal


@dataclass(frozen=True)
class RetainedOutput:
    """One C2 output: fixed destination name and where it may come from."""

    destination: str
    # ``None``: the launcher's stdout capture, already in the run directory.
    # Otherwise the file name looked up in the run directory, then ``outdir``.
    source_name: str | None


def retained_outputs(spec: Mapping[str, Any]) -> tuple[RetainedOutput, ...]:
    """The C2 table for one run spec (no wildcards, no renaming)."""
    validate_spec(spec)
    kind = spec["input_kind"]
    outputs = [RetainedOutput(f"{name}.out", None) for _role, name in STEPS[kind]]
    prefix = spec["prefix"]
    if kind in ("s0", "defect", "state"):
        outputs.append(RetainedOutput("pw.xml", f"{prefix}.xml"))
    elif kind == "gipaw" and spec["job"] == "efg":
        outputs.append(RetainedOutput("efg.magres", f"{prefix}.efg.magres"))
    return tuple(outputs)


def _listed_names(directory: Path) -> set[str]:
    names: set[str] = set()
    for line in (directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        _digest, _, name = line.partition("  ")
        if name:
            names.add(name)
    return names


def _candidates(run_dir: Path, outdir: Path, output: RetainedOutput) -> list[Path]:
    if output.source_name is None:
        paths = [run_dir / output.destination]
    else:
        paths = [
            run_dir / output.destination,
            run_dir / output.source_name,
            outdir / output.source_name,
        ]
    found: dict[Path, Path] = {}
    for path in paths:
        if path.is_file() and not path.is_symlink():
            found.setdefault(path.resolve(), path)
    return list(found.values())


def retain_run(run_dir: str | Path) -> str:
    """Retain the required outputs of one run directory and reseal it.

    Returns the new ``SHA256SUMS`` digest (the value a lock record cites as
    ``sums_sha256``). Raises :class:`ProtocolRefusal` and leaves the directory
    unchanged when any check fails.
    """
    directory = Path(run_dir)
    if not directory.is_dir():
        raise ProtocolRefusal(f"retain: {directory} is not a run directory")
    verify_sums(directory)
    try:
        spec = json.loads((directory / "run_spec.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProtocolRefusal(f"retain: unreadable run_spec.json: {error}") from error
    outputs = retained_outputs(spec)
    outdir = Path(spec["outdir"])
    listed = _listed_names(directory)
    for output in outputs:
        if output.destination in listed:
            raise ProtocolRefusal(
                f"retain: {output.destination} is already sealed in "
                "SHA256SUMS; a retained run is never re-sealed"
            )

    plan: list[tuple[RetainedOutput, Path]] = []
    for output in outputs:
        found = _candidates(directory, outdir, output)
        if len(found) != 1:
            raise ProtocolRefusal(
                f"retain: {output.destination}: expected exactly one candidate, "
                f"found {len(found)} ({[str(p) for p in found]})"
            )
        source = found[0]
        if source.stat().st_size == 0:
            raise ProtocolRefusal(f"retain: {source} is empty")
        destination = directory / output.destination
        if output.source_name is not None and destination.exists():
            if source.resolve() != destination.resolve():
                raise ProtocolRefusal(
                    f"retain: {output.destination} already exists in the run "
                    "directory; an existing retained output is never overwritten"
                )
        plan.append((output, source))

    copied: list[Path] = []
    try:
        for output, source in plan:
            destination = directory / output.destination
            if source.resolve() == destination.resolve():
                continue
            temporary = destination.with_name(f".{destination.name}.retain.tmp")
            shutil.copyfile(source, temporary)
            os.replace(temporary, destination)
            copied.append(destination)
        return write_sums(directory)
    except BaseException:
        for path in copied:
            path.unlink(missing_ok=True)
        raise


__all__ = ["RetainedOutput", "retain_run", "retained_outputs"]
