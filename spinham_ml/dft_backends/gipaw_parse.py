"""Offline parser for QE-GIPAW hyperfine and EFG outputs (contract sections 3.1-3.2).

This module has no NV knowledge. It returns arrays plus a provenance mapping and
raises :class:`GipawParseError` carrying the output-contract refusal code. Checks
that need external tables (species order, ``g_n``, quadrupole moments) take them
as arguments.

The EFG check is a self-consistency check only. It never flips a sign and does
not establish the EFG sign convention.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt

from spinham_ml.physics import (
    EFG_AU_TO_V_PER_M2,
    efg_to_scalars,
    quadrupole_scalar_mhz,
    symmetrize_traceless,
)

# Tolerances restated from the output contract (sections 3.1 and 3.2).
FERMI_SUM_TOL_MHZ = 2e-6
T_DIP_TOL_MHZ = 2e-6
G_N_ECHO_VS_TABLE_RTOL = 1e-6
G_N_TENSOR_VS_ECHO_ATOL = 5e-7
EFG_LOG_VS_MAGRES_TOL_AU = 1e-4
EFG_TRACE_TOL_AU = 2e-6
EFG_ANTISYMMETRIC_TOL_AU = 1e-6
Q_PRINT_TOL_MB = 5e-5
CQ_PRINT_TOL_MHZ = 5e-5
ETA_PRINT_TOL = 5e-6
# Below this |Vzz| (a.u.) eta is ill-conditioned at 6-decimal tensor precision.
ETA_MIN_VZZ_AU = 1e-4
# Contract v0.2.3: absolute slack on every half-ulp bound (exact rounding ties).
TIE_SLACK = 1e-12
# Analytic worst-case component rounding of the 6-decimal EFG print (a.u.).
EFG_COMPONENT_ROUNDING_AU = 1.5e-6
# |Vzz| - |Vyy| below this (a.u.) makes the sign of Cq undetermined (eta ~ 1).
ETA_ONE_GAP_AU = 3e-6

_FLOAT = r"[-+]?\d+\.\d+(?:[eEdD][-+]?\d+)?"
_ROW3 = re.compile(
    rf"^\s*([A-Za-z]{{1,2}})\s+(\d+)\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})\s*$"
)
_ROW4 = re.compile(
    rf"^\s*([A-Za-z]{{1,2}})\s+(\d+)\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})\s+({_FLOAT})\s*$"
)
_ROW1 = re.compile(rf"^\s*([A-Za-z]{{1,2}})\s+(\d+)\s+({_FLOAT})\s*$")
_ECHO_G = re.compile(r"^\s*hfi_nuclear_g_factor\((\d+)\)\s*=\s*(\S+)\s*$")
_ECHO_UNIT = re.compile(r"^\s*hfi_output_unit\s*=\s*'([^']*)'\s*$")
_EFG_SCALARS = re.compile(
    rf"^\s*([A-Za-z]{{1,2}})\s+(\d+)\s+Q=\s*({_FLOAT})\s+.*?Cq=\s*({_FLOAT})\s+MHz"
    rf"\s+eta=\s*({_FLOAT})\s*$"
)


class GipawParseError(ValueError):
    """Parse or check failure carrying an output-contract refusal code."""

    def __init__(self, code: str, path: str | Path, detail: str) -> None:
        self.code = code
        self.path = str(path)
        self.detail = detail
        super().__init__(f"{code}: {self.path}: {detail}")


@dataclass(frozen=True)
class HyperfineResult:
    """Arrays and echoes read from a GIPAW ``job = 'hyperfine'`` log."""

    path: str
    labels: tuple[str, ...]
    indices: tuple[int, ...]
    t_dip: npt.NDArray[np.float64]  # (N, 3, 3), MHz, "total dipolar (symmetrized)"
    fermi: npt.NDArray[np.float64]  # (N, 4): bare, GIPAW, core-relax, total (MHz)
    hfi_output_unit: str | None
    echo_g_n: Mapping[int, str]  # species index -> echoed text (7 decimals kept)
    g_tensor_table: tuple[tuple[str, int, float], ...]
    provenance: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class EFGResult:
    """Arrays read from a GIPAW ``job = 'efg'`` log (atomic units)."""

    path: str
    labels: tuple[str, ...]
    indices: tuple[int, ...]
    efg_au: npt.NDArray[np.float64]  # (N, 3, 3), "total EFG (symmetrized)"
    printed_q_mb: npt.NDArray[np.float64]  # number printed after ``Q=`` (millibarn)
    printed_cq_mhz: npt.NDArray[np.float64]
    printed_eta: npt.NDArray[np.float64]
    provenance: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class MagresEFG:
    """EFG tensors from a ``.magres`` file (atomic units)."""

    path: str
    labels: tuple[str, ...]
    indices: tuple[int, ...]
    efg_au: npt.NDArray[np.float64]
    units: str | None


def _read_lines(path: str | Path) -> list[str]:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise GipawParseError("E12", path, f"cannot read file: {exc}") from exc


def _sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _find_header(lines: Sequence[str], needle: str) -> int | None:
    for index, line in enumerate(lines):
        if needle in line:
            return index
    return None


def _collect_rows(
    lines: Sequence[str], start: int, pattern: re.Pattern[str]
) -> list[tuple[str, int, list[float]]]:
    """Read consecutive matching rows from ``start``, skipping blank lines."""
    rows: list[tuple[str, int, list[float]]] = []
    for line in lines[start:]:
        if not line.strip():
            if rows:
                continue
            continue
        match = pattern.match(line)
        if match is None:
            break
        values = [
            float(item.replace("D", "e").replace("d", "e"))
            for item in match.groups()[2:]
        ]
        rows.append((match.group(1), int(match.group(2)), values))
    return rows


def _group_tensors(
    rows: list[tuple[str, int, list[float]]], path: str | Path, block: str
) -> tuple[tuple[str, ...], tuple[int, ...], npt.NDArray[np.float64]]:
    if not rows or len(rows) % 3 != 0:
        raise GipawParseError("E12", path, f"{block}: expected 3 rows per atom")
    labels: list[str] = []
    indices: list[int] = []
    tensors = []
    for start in range(0, len(rows), 3):
        triple = rows[start : start + 3]
        if len({(row[0], row[1]) for row in triple}) != 1:
            raise GipawParseError("E12", path, f"{block}: rows of one atom disagree")
        labels.append(triple[0][0])
        indices.append(triple[0][1])
        tensors.append([row[2] for row in triple])
    return tuple(labels), tuple(indices), np.asarray(tensors, dtype=np.float64)


def _input_echo(lines: Sequence[str]) -> list[str]:
    start = _find_header(lines, "Input file:")
    if start is None:
        return []
    echo: list[str] = []
    for line in lines[start + 1 :]:
        if line.strip() == "/":
            break
        echo.append(line)
    return echo


def parse_atomic_species(pw_input_path: str | Path) -> list[str]:
    """Return the species labels, in order, from ``ATOMIC_SPECIES`` of a PW input."""
    lines = _read_lines(pw_input_path)
    start = None
    for index, line in enumerate(lines):
        if line.strip().upper().startswith("ATOMIC_SPECIES"):
            start = index + 1
            break
    if start is None:
        raise GipawParseError("E12", pw_input_path, "ATOMIC_SPECIES card missing")
    species: list[str] = []
    for line in lines[start:]:
        stripped = line.strip()
        if not stripped:
            if species:
                break
            continue
        species.append(stripped.split()[0])
    if not species:
        raise GipawParseError("E12", pw_input_path, "ATOMIC_SPECIES card is empty")
    return species


def parse_hyperfine_log(path: str | Path) -> HyperfineResult:
    """Parse a GIPAW hyperfine log. Does not apply any tolerance check."""
    lines = _read_lines(path)
    echo = _input_echo(lines)
    unit: str | None = None
    echo_g: dict[int, str] = {}
    for line in echo:
        unit_match = _ECHO_UNIT.match(line)
        if unit_match:
            unit = unit_match.group(1)
        g_match = _ECHO_G.match(line)
        if g_match:
            echo_g[int(g_match.group(1))] = g_match.group(2)

    header = _find_header(lines, "----- total dipolar (symmetrized) -----")
    if header is None:
        raise GipawParseError("E12", path, "total dipolar (symmetrized) block missing")
    labels, indices, t_dip = _group_tensors(
        _collect_rows(lines, header + 1, _ROW3), path, "total dipolar (symmetrized)"
    )

    fermi_header = _find_header(lines, "----- Fermi contact in MHz -----")
    if fermi_header is None:
        raise GipawParseError("E12", path, "Fermi contact block missing")
    column_line = lines[fermi_header + 1] if fermi_header + 1 < len(lines) else ""
    if column_line.split() != ["bare", "GIPAW", "core-relax", "total"]:
        raise GipawParseError(
            "E12",
            path,
            "Fermi contact header must read 'bare GIPAW core-relax total', "
            f"got {column_line.strip()!r}",
        )
    fermi_rows = _collect_rows(lines, fermi_header + 2, _ROW4)
    if len(fermi_rows) != len(labels):
        raise GipawParseError(
            "E12", path, "Fermi contact table has the wrong row count"
        )
    if tuple((row[0], row[1]) for row in fermi_rows) != tuple(
        zip(labels, indices, strict=True)
    ):
        raise GipawParseError(
            "E12", path, "Fermi contact atom order differs from T_dip"
        )
    fermi = np.asarray([row[2] for row in fermi_rows], dtype=np.float64)

    table_header = _find_header(lines, "NUCLEAR G-TENSORS FROM INPUT")
    if table_header is None:
        raise GipawParseError("E12", path, "NUCLEAR G-TENSORS FROM INPUT block missing")
    g_rows = _collect_rows(lines, table_header + 1, _ROW1)
    if not g_rows:
        raise GipawParseError("E12", path, "NUCLEAR G-TENSORS table is empty")
    g_table = tuple((row[0], row[1], row[2][0]) for row in g_rows)

    return HyperfineResult(
        path=str(path),
        labels=labels,
        indices=indices,
        t_dip=t_dip,
        fermi=fermi,
        hfi_output_unit=unit,
        echo_g_n=echo_g,
        g_tensor_table=g_table,
        provenance={"hyperfine_log_sha256": _sha256(path)},
    )


def check_hyperfine(
    result: HyperfineResult,
    species_order: Sequence[str],
    species_name: str,
    g_n_table: float,
) -> dict[str, str]:
    """Apply the contract 3.1 checks; return the worst residuals as strings."""
    path = result.path
    if result.hfi_output_unit != "MHz":
        raise GipawParseError(
            "E11",
            path,
            f"hfi_output_unit must be 'MHz', got {result.hfi_output_unit!r}",
        )
    if result.fermi.shape != (len(result.labels), 4) or result.t_dip.shape != (
        len(result.labels),
        3,
        3,
    ):
        raise GipawParseError("E12", path, "hyperfine blocks are malformed")

    fermi_residual = np.abs(result.fermi[:, :3].sum(axis=1) - result.fermi[:, 3])
    if float(fermi_residual.max()) > FERMI_SUM_TOL_MHZ + TIE_SLACK:
        raise GipawParseError(
            "E13",
            path,
            f"Fermi-contact columns differ by {float(fermi_residual.max())!r} MHz",
        )

    antisymmetric = np.abs(result.t_dip - np.swapaxes(result.t_dip, -1, -2)).max()
    trace = np.abs(np.trace(result.t_dip, axis1=-2, axis2=-1)).max()
    if (
        float(antisymmetric) > T_DIP_TOL_MHZ + TIE_SLACK
        or float(trace) > T_DIP_TOL_MHZ + TIE_SLACK
    ):
        raise GipawParseError(
            "E14",
            path,
            f"T_dip antisymmetry {float(antisymmetric)!r}, trace {float(trace)!r} MHz",
        )

    species = list(species_order)
    if species.count(species_name) != 1:
        raise GipawParseError(
            "E15",
            path,
            f"species {species_name!r} is absent or not unique in ATOMIC_SPECIES",
        )
    species_index = species.index(species_name) + 1
    if species_index not in result.echo_g_n:
        raise GipawParseError(
            "E15", path, f"hfi_nuclear_g_factor({species_index}) is not echoed"
        )
    try:
        echo_value = float(result.echo_g_n[species_index])
    except ValueError as exc:
        raise GipawParseError("E15", path, "echoed g_n is not numeric") from exc
    table_value = float(g_n_table)
    if (
        abs(echo_value - table_value)
        > G_N_ECHO_VS_TABLE_RTOL * abs(table_value) + TIE_SLACK
    ):
        raise GipawParseError(
            "E15", path, f"echo g_n {echo_value!r} differs from table {table_value!r}"
        )
    worst_tensor = 0.0
    for label, _index, value in result.g_tensor_table:
        if label not in species:
            raise GipawParseError(
                "E15", path, f"G-TENSORS label {label!r} not in ATOMIC_SPECIES"
            )
        label_index = species.index(label) + 1
        if label_index not in result.echo_g_n:
            raise GipawParseError(
                "E15", path, f"hfi_nuclear_g_factor({label_index}) is not echoed"
            )
        difference = abs(value - float(result.echo_g_n[label_index]))
        worst_tensor = max(worst_tensor, difference)
        if difference > G_N_TENSOR_VS_ECHO_ATOL + TIE_SLACK:
            raise GipawParseError(
                "E15",
                path,
                f"G-TENSORS value for {label} differs from the echo by {difference!r}",
            )
    return {
        "g_n_echo_text": result.echo_g_n[species_index],
        "g_n_species_index": str(species_index),
        "fermi_sum_max_residual_mhz": repr(float(fermi_residual.max())),
        "t_dip_max_antisymmetry_mhz": repr(float(antisymmetric)),
        "t_dip_max_trace_mhz": repr(float(trace)),
        "g_tensor_vs_echo_max_abs": repr(worst_tensor),
    }


def parse_efg_log(path: str | Path) -> EFGResult:
    """Parse the symmetrized total EFG plus per-atom printed Q, Cq and eta."""
    lines = _read_lines(path)
    header = _find_header(lines, "----- total EFG (symmetrized) -----")
    if header is None:
        raise GipawParseError("E12", path, "total EFG (symmetrized) block missing")
    labels, indices, efg = _group_tensors(
        _collect_rows(lines, header + 1, _ROW3), path, "total EFG (symmetrized)"
    )
    scalars: dict[tuple[str, int], tuple[float, float, float]] = {}
    for line in lines:
        match = _EFG_SCALARS.match(line)
        if match:
            scalars[(match.group(1), int(match.group(2)))] = (
                float(match.group(3)),
                float(match.group(4)),
                float(match.group(5)),
            )
    keys = list(zip(labels, indices, strict=True))
    if any(key not in scalars for key in keys):
        raise GipawParseError("E12", path, "per-atom Q/Cq/eta lines missing")
    return EFGResult(
        path=str(path),
        labels=labels,
        indices=indices,
        efg_au=efg,
        printed_q_mb=np.asarray([scalars[key][0] for key in keys]),
        printed_cq_mhz=np.asarray([scalars[key][1] for key in keys]),
        printed_eta=np.asarray([scalars[key][2] for key in keys]),
        provenance={"efg_log_sha256": _sha256(path)},
    )


def parse_magres_efg(path: str | Path) -> MagresEFG:
    """Parse ``efg`` rows of a ``.magres`` file; ``units efg au`` is required."""
    lines = _read_lines(path)
    in_block = False
    units: str | None = None
    rows: list[tuple[str, int, list[float]]] = []
    pattern = re.compile(r"^\s*efg\s+([A-Za-z]{1,2})\s+(\d+)\s+(.*)$")
    for line in lines:
        stripped = line.strip()
        if stripped == "[magres]":
            in_block = True
            continue
        if stripped == "[/magres]":
            break
        if not in_block:
            continue
        if stripped.startswith("units efg"):
            units = (
                stripped.split(None, 2)[2].strip() if len(stripped.split()) > 2 else ""
            )
            continue
        match = pattern.match(line)
        if match:
            try:
                values = [float(item) for item in match.group(3).split()]
            except ValueError as exc:
                raise GipawParseError(
                    "E12", path, "non-numeric magres EFG row"
                ) from exc
            if len(values) != 9:
                raise GipawParseError("E12", path, "magres EFG row must have 9 values")
            rows.append((match.group(1), int(match.group(2)), values))
    if units != "au":
        raise GipawParseError("E11", path, f"'units efg au' is required, got {units!r}")
    if not rows:
        raise GipawParseError("E12", path, "no efg rows in [magres] block")
    return MagresEFG(
        path=str(path),
        labels=tuple(row[0] for row in rows),
        indices=tuple(row[1] for row in rows),
        efg_au=np.asarray([row[2] for row in rows], dtype=np.float64).reshape(-1, 3, 3),
        units=units,
    )


class EFGCheck(dict[str, str]):
    """Residual summary (a ``dict[str, str]``) that also carries the tensors.

    ``efg_v_m2`` is the per-atom ``(N, 3, 3)`` EFG in V/m^2 after the
    symmetric, traceless projection of the log's ``total EFG (symmetrized)``
    block (``physics.EFG_AU_TO_V_PER_M2``; the sign is as printed).
    """

    efg_v_m2: npt.NDArray[np.float64]


def check_efg(
    log: EFGResult,
    magres: MagresEFG,
    q_table_mb: Mapping[str, float],
) -> EFGCheck:
    """Apply the contract 3.2 checks; return the worst residuals as strings.

    ``q_table_mb`` maps an element label to the table ``Q_mb`` expected in the
    log's printed ``Q`` (the label ``1e-30 m^2`` is ignored; the number is mb).
    """
    path = log.path
    if (log.labels, log.indices) != (magres.labels, magres.indices):
        raise GipawParseError(
            "E08", path, "atom order differs between EFG log and magres"
        )
    difference = float(np.abs(log.efg_au - magres.efg_au).max())
    if difference > EFG_LOG_VS_MAGRES_TOL_AU + TIE_SLACK:
        raise GipawParseError(
            "E18", path, f"EFG log and magres differ by {difference!r} a.u."
        )
    trace = float(np.abs(np.trace(log.efg_au, axis1=-2, axis2=-1)).max())
    antisymmetric = float(
        np.abs(0.5 * (log.efg_au - np.swapaxes(log.efg_au, -1, -2))).max()
    )
    if (
        trace > EFG_TRACE_TOL_AU + TIE_SLACK
        or antisymmetric > EFG_ANTISYMMETRIC_TOL_AU + TIE_SLACK
    ):
        raise GipawParseError(
            "E19",
            path,
            f"EFG trace {trace!r}, antisymmetric part {antisymmetric!r} a.u.",
        )

    worst_cq = 0.0
    worst_eta = 0.0
    eta_skipped = 0
    eta_checked = 0
    projected = symmetrize_traceless(log.efg_au) * EFG_AU_TO_V_PER_M2
    for index, label in enumerate(log.labels):
        if label not in q_table_mb:
            raise GipawParseError("E20", path, f"no table Q_mb for label {label!r}")
        table_q = float(q_table_mb[label])
        printed_q = float(log.printed_q_mb[index])
        if abs(printed_q - table_q) > Q_PRINT_TOL_MB + TIE_SLACK:
            raise GipawParseError(
                "E20",
                path,
                f"{label}: printed Q {printed_q!r} differs from table {table_q!r}",
            )
        scalars = efg_to_scalars(projected[index], table_q)
        vzz_au = scalars.vzz / EFG_AU_TO_V_PER_M2
        vyy_au = scalars.vyy / EFG_AU_TO_V_PER_M2
        rounding_cq = abs(quadrupole_scalar_mhz(1e-6 * EFG_AU_TO_V_PER_M2, table_q))
        parsed_cq = scalars.quadrupole_scalar_mhz
        printed_cq = float(log.printed_cq_mhz[index])
        if abs(vzz_au) - abs(vyy_au) < ETA_ONE_GAP_AU:
            # eta ~ 1: the sign of Vzz (hence of Cq) is undetermined.
            parsed_cq, printed_cq = abs(parsed_cq), abs(printed_cq)
        cq_error = abs(parsed_cq - printed_cq)
        worst_cq = max(worst_cq, cq_error)
        if cq_error > CQ_PRINT_TOL_MHZ + rounding_cq + TIE_SLACK:
            raise GipawParseError(
                "E20",
                path,
                f"{label}: Cq {scalars.quadrupole_scalar_mhz!r} does not reproduce "
                f"printed {float(log.printed_cq_mhz[index])!r}",
            )
        if abs(vzz_au) < ETA_MIN_VZZ_AU or scalars.eta is None:
            eta_skipped += 1
            continue
        eta_error = abs(abs(scalars.eta) - abs(float(log.printed_eta[index])))
        worst_eta = max(worst_eta, eta_error)
        eta_bound = (
            ETA_PRINT_TOL
            + (2.0 + abs(scalars.eta)) * EFG_COMPONENT_ROUNDING_AU / abs(vzz_au)
            + TIE_SLACK
        )
        if eta_error > eta_bound:
            raise GipawParseError(
                "E20",
                path,
                f"{label}: eta {scalars.eta!r} does not reproduce "
                f"printed {float(log.printed_eta[index])!r}",
            )
        eta_checked += 1
    summary = EFGCheck(
        {
            "efg_log_vs_magres_max_abs_au": repr(difference),
            "efg_trace_max_au": repr(trace),
            "efg_antisymmetric_max_au": repr(antisymmetric),
            "cq_max_error_mhz": repr(worst_cq),
            "eta_max_error": repr(worst_eta) if eta_checked else "not_checked",
            "eta_checked_atoms": str(eta_checked),
            "eta_skipped_atoms": str(eta_skipped),
        }
    )
    summary.efg_v_m2 = np.asarray(projected, dtype=np.float64)
    return summary
