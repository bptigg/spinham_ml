"""Minimal reader for the retained ``pw.x`` XML (QE 7.6 ``qes`` schema), offline.

Returns only what the NV- record builder cross-checks (contract section 1.4,
refusals E08-E10): atom symbols in order, positions and cell in bohr, the
rendered ``tot_charge`` and ``tot_magnetization`` (input section) and the
converged total and absolute magnetization (output section). It applies no
tolerance and has no NV knowledge.
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt

from spinham_ml.dft_backends.gipaw_parse import GipawParseError


@dataclass(frozen=True)
class ScfXml:
    """Values read from one ``pw.xml`` (atomic units: bohr)."""

    path: str
    symbols: tuple[str, ...]
    positions_bohr: npt.NDArray[np.float64]  # (N, 3), output atomic structure
    cell_bohr: npt.NDArray[np.float64]  # (3, 3), rows a1, a2, a3
    tot_charge: float  # input section, rendered net charge
    tot_magnetization_input: float  # input section, rendered tot_magnetization
    total_magnetization: float  # output section, converged total
    absolute_magnetization: float | None
    exit_status: int | None
    provenance: Mapping[str, str] = field(default_factory=dict)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(parent: ET.Element, path: str, file: str) -> ET.Element:
    node: ET.Element | None = parent
    for part in path.split("/"):
        found = None
        if node is not None:
            for child in node:
                if _local(child.tag) == part:
                    found = child
                    break
        node = found
        if node is None:
            raise GipawParseError("E12", file, f"SCF XML element {path!r} is missing")
    assert node is not None
    return node


def _floats(text: str | None, count: int, file: str, what: str) -> list[float]:
    try:
        values = [float(item.replace("D", "E")) for item in (text or "").split()]
    except ValueError as exc:
        raise GipawParseError("E12", file, f"{what}: non-numeric value") from exc
    if len(values) != count:
        raise GipawParseError(
            "E12", file, f"{what}: expected {count} values, got {len(values)}"
        )
    return values


def _scalar(parent: ET.Element, path: str, file: str) -> float:
    return _floats(_child(parent, path, file).text, 1, file, path)[0]


def read_scf_xml(path: str | Path) -> ScfXml:
    """Parse a retained ``pw.xml``; raises :class:`GipawParseError` (E12)."""
    file = str(path)
    try:
        raw = Path(path).read_bytes()
        root = ET.fromstring(raw)  # noqa: S314 - local retained file, no network
    except (OSError, ET.ParseError) as exc:
        raise GipawParseError("E12", file, f"unreadable SCF XML: {exc}") from exc

    structure = _child(root, "output/atomic_structure", file)
    try:
        expected = int(structure.attrib["nat"])
    except (KeyError, ValueError) as exc:
        raise GipawParseError("E12", file, "atomic_structure has no valid nat") from exc
    atoms = [
        child
        for child in _child(structure, "atomic_positions", file)
        if _local(child.tag) == "atom"
    ]
    if len(atoms) != expected:
        raise GipawParseError(
            "E08", file, f"atomic_positions holds {len(atoms)} atoms, nat={expected}"
        )
    symbols: list[str] = []
    positions: list[list[float]] = []
    for position, atom in enumerate(atoms, start=1):
        if atom.attrib.get("index") != str(position):
            raise GipawParseError(
                "E08", file, f"atom {position} has index {atom.attrib.get('index')!r}"
            )
        name = atom.attrib.get("name")
        if not name:
            raise GipawParseError("E12", file, f"atom {position} has no name")
        symbols.append(name)
        positions.append(_floats(atom.text, 3, file, f"atom {position} position"))
    cell = [
        _floats(_child(structure, f"cell/a{axis}", file).text, 3, file, f"cell a{axis}")
        for axis in (1, 2, 3)
    ]
    absolute: float | None
    try:
        absolute = _scalar(root, "output/magnetization/absolute", file)
    except GipawParseError:
        absolute = None
    exit_node = next((c for c in root if _local(c.tag) == "exit_status"), None)
    try:
        exit_status = None if exit_node is None else int((exit_node.text or "").strip())
    except ValueError as exc:
        raise GipawParseError("E12", file, "exit_status is not an integer") from exc
    return ScfXml(
        path=file,
        symbols=tuple(symbols),
        positions_bohr=np.asarray(positions, dtype=np.float64),
        cell_bohr=np.asarray(cell, dtype=np.float64),
        tot_charge=_scalar(root, "input/bands/tot_charge", file),
        tot_magnetization_input=_scalar(root, "input/bands/tot_magnetization", file),
        total_magnetization=_scalar(root, "output/magnetization/total", file),
        absolute_magnetization=absolute,
        exit_status=exit_status,
        provenance={"scf_xml_sha256": hashlib.sha256(raw).hexdigest()},
    )


__all__ = ["ScfXml", "read_scf_xml"]
