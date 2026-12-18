"""NV- pilot record builder (contract ``docs/nv_output_contract.md`` v0.2.3, M6a).

Builds ONE validated schema-v3 :class:`~spinham_ml.schema.SpinHamRecord` from
retained, hash-verified pilot results. Offline only: it reads lock records,
retained run directories and the S7 rule report; it never launches, renders,
authorizes, writes a lock, or touches the ledger.

Conventions (``docs/tier_h_nv_m6_conventions.md``):

* C3 reference geometry: the ``relaxed_geometry.json`` of the relax run named
  by the ``LOCK-S4`` n = 4 entry when it exists, and the ``geometry.json`` of
  every label run must carry the same ``geometry_id``; before that file exists
  the label runs' input geometry is used and recorded as ``label_run_input``.
* C4 run lookup: ``<run root>/runs/<stage>/<run name>/`` through the launcher's
  ``parse_run_name``; ``manifest.json`` and ``SHA256SUMS`` are checked against
  the lock evidence hashes, then every listed file against ``SHA256SUMS``.
* C5 ``D_SS`` enters through :class:`DssResult`. No PyZFS parser exists yet
  (M6b), so a real build (``dss=None``) refuses with E21.
* C6 stage B reads ``LOCK-S7b.rule_report.json``.

Every refusal is an :class:`NVRecordError` with the contract code E01-E27.
``D_SS`` is never exported or reported as total ``D``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from spinham_ml.dft_backends import gipaw_parse
from spinham_ml.dft_backends.gipaw_parse import GipawParseError
from spinham_ml.dft_backends.qe_nv_launch import verify_sums
from spinham_ml.dft_backends.qe_nv_locks import LockGraph, load_lock, verify_lock_graph
from spinham_ml.dft_backends.qe_nv_s7_report import (
    S7_REPORT_FILENAME,
    S7ReportError,
    load_s7_report,
)
from spinham_ml.dft_backends.qe_protocol import (
    Protocol,
    ProtocolError,
    load_protocol,
    parse_run_name,
    sha256_file,
    validate_geometry,
)
from spinham_ml.dft_backends.qe_scf_xml import ScfXml, read_scf_xml
from spinham_ml.physics import (
    BOHR_TO_ANGSTROM,
    PhysicsValidationError,
    load_isotopes,
    lookup_isotope,
    nv_frame_matrix,
    spin_strain_from_nv_couplings,
    symmetrize_traceless,
)
from spinham_ml.schema import (
    ARRAY_UNITS,
    Fidelity,
    SchemaValidationError,
    Source,
    SpinHamRecord,
    make_record_id,
)

HYPERFINE_LOG = "gipaw.in.out"
EFG_LOG = "gipaw.in.out"
EFG_MAGRES = "efg.magres"
SCF_XML = "pw.xml"
SCF_INPUT = "pw.in"
RELAXED_GEOMETRY = "relaxed_geometry.json"

STAGES = ("A", "B")
# Contract thresholds (sections 1.4, 3.3, 5).
GEOMETRY_CROSS_CHECK_ANGSTROM = 1e-6
SCF_MAGNETIZATION_TOLERANCE = 0.01
SCF_CHARGE_TOLERANCE = 1e-9
NEIGHBOUR_SHELL_FACTOR = 1.2
ORIGIN_DRIFT_MAX_ANGSTROM = 0.2
DSS_AXIS_MIN_COSINE = 0.99
DSS_TRACE_FLOORS = 2.0  # trace bound = 2 * printed floor (as 2e-6 for EFG)
DSS_ANTISYMMETRIC_FLOORS = 1.0  # antisymmetric bound = 1 * printed floor
TIE_SLACK = gipaw_parse.TIE_SLACK

_RELAX_STAGE = re.compile(r"S4\.n4\.(?:relax\.)?(?:relax|restart([0-9]+))")
_STRAIN_ITEM = re.compile(r"(?:^|_)eps(?:xx|yy|zz|xy|xz|yz)[pm]")
_REQUIRED_PROVENANCE = (
    "calculation_id",
    "record_stage",
    "group_id",
    "host",
    "corpus_type",
    "protocol_id",
    "protocol_yaml_sha256",
    "lock_s4_sha256",
    "lock_s5_sha256",
    "geometry_id",
    "reference_geometry_source",
    "functional",
    "codes",
    "species_pins_sha256",
    "supercell",
    "hyperfine_convention",
    "hyperfine_core_relax",
    "hyperfine_core_relax_mhz_N",
    "hyperfine_g_n_source",
    "label_isotopes",
    "efg_source",
    "efg_sign_convention",
    "zfs_contribution",
    "pyzfs_output_frame",
    "tensor_frame",
)


class NVRecordError(ValueError):
    """A contract refusal: ``code`` is one of E01-E27 (contract section 6)."""

    def __init__(self, code: str, input: str, detail: str) -> None:  # noqa: A002
        self.code = code
        self.input = str(input)
        self.detail = detail
        super().__init__(f"{code}: {self.input}: {detail}")


@dataclass(frozen=True)
class DssResult:
    """``D_SS`` from a retained PyZFS run (conventions C5, produced by M6b).

    ``d_ss`` is ``(3, 3)`` in ``units`` (must be ``"MHz"``) in ``frame``
    (``"cell"`` or ``"nv"``). ``printed_precision_floor_mhz`` comes from the
    ED-02 PyZFS evidence. ``provenance`` must carry ``pyzfs_version``.
    """

    d_ss: npt.NDArray[np.float64]
    frame: str
    units: str
    printed_precision_floor_mhz: float | None
    run_name: str
    provenance: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class _Run:
    name: str
    stage: str
    kind: str
    path: Path
    spec: Mapping[str, Any]
    geometry_id: str


# ---------------------------------------------------------------------------
# Locks (E01-E04)
# ---------------------------------------------------------------------------


def _load_locks(protocol: Protocol, lock_dir: Path, names: Sequence[str]) -> LockGraph:
    for name in names:
        if (
            not (lock_dir / f"{name}.json").is_file()
            or not (lock_dir / f"{name}.sha256").is_file()
        ):
            raise NVRecordError("E01", name, "lock record or its .sha256 is missing")
    seen: set[str] = set()
    stack = list(names)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        try:
            record, _stored = load_lock(lock_dir, name)
        except ProtocolError as error:
            code = "E01" if name in names else "E02"
            raise NVRecordError(code, name, str(error)) from error
        if not isinstance(record, Mapping):
            raise NVRecordError("E02", name, "lock record is not an object")
        if record.get("protocol_yaml_sha256") != protocol.yaml_sha256:
            raise NVRecordError(
                "E04", name, "protocol_yaml_sha256 differs from the loaded protocol"
            )
        for item in record.get("prerequisites", []) or []:
            if isinstance(item, Mapping) and isinstance(item.get("lock_name"), str):
                stack.append(item["lock_name"])
    try:
        graph = verify_lock_graph(protocol, lock_dir, list(names))
    except ProtocolError as error:
        raise NVRecordError("E02", ",".join(names), str(error)) from error
    for name, (record, _sha) in graph.items():
        if record["verdict"] != "locked":
            raise NVRecordError(
                "E03", name, f"lock verdict is {record['verdict']!r}, not 'locked'"
            )
    return graph


# ---------------------------------------------------------------------------
# Runs (C4; E05-E07)
# ---------------------------------------------------------------------------


def _locate_run(root: Path, run_name: str) -> tuple[str, str, Path]:
    runs = root / "runs"
    found: list[tuple[str, str, Path]] = []
    if runs.is_dir():
        for stage_dir in sorted(runs.iterdir()):
            if not stage_dir.is_dir():
                continue
            try:
                kind, _tag = parse_run_name(stage_dir.name, run_name)
            except ProtocolError:
                continue
            if (stage_dir / run_name).is_dir():
                found.append((stage_dir.name, kind, stage_dir / run_name))
    if len(found) != 1:
        raise NVRecordError(
            "E06", run_name, f"expected one run directory, found {len(found)}"
        )
    return found[0]


def _listed(directory: Path) -> set[str]:
    names = set()
    for line in (directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        _digest, _, name = line.partition("  ")
        if name:
            names.add(name)
    return names


def _open_run(
    root: Path,
    evidence: Mapping[str, Mapping[str, Any]],
    run_name: str,
    *,
    required: Sequence[str] = (),
) -> _Run:
    """Locate a cited run and verify it (C4): hashes, sums, geometry, files."""
    entry = evidence.get(run_name)
    if entry is None:
        raise NVRecordError("E06", run_name, "run is not cited in the lock evidence")
    stage, kind, path = _locate_run(root, run_name)
    try:
        if sha256_file(path / "manifest.json") != entry["manifest_sha256"]:
            raise NVRecordError("E06", run_name, "manifest.json hash differs")
        if sha256_file(path / "SHA256SUMS") != entry["sums_sha256"]:
            raise NVRecordError("E06", run_name, "SHA256SUMS hash differs")
        verify_sums(path)
        listed = _listed(path)
        for name in ("manifest.json", "run_spec.json", *required):
            if name not in listed:
                raise NVRecordError(
                    "E06", run_name, f"{name} is not sealed in SHA256SUMS"
                )
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        spec = json.loads((path / "run_spec.json").read_text(encoding="utf-8"))
        gid = str(manifest["geometry_id"])
        geometry_file = path / "geometry.json"
        if geometry_file.is_file():
            obj = json.loads(geometry_file.read_text(encoding="utf-8"))
            if validate_geometry(obj) != gid:
                raise NVRecordError(
                    "E06", run_name, "geometry.json hash differs from manifest"
                )
    except NVRecordError:
        raise
    except (ProtocolError, OSError, ValueError, KeyError, TypeError) as error:
        raise NVRecordError(
            "E06", run_name, f"run fails verification: {error}"
        ) from error
    if manifest.get("run_name") != run_name:
        raise NVRecordError("E06", run_name, "manifest names a different run")
    return _Run(run_name, stage, kind, path, spec, gid)


def _evidence_map(record: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {item["run_name"]: item for item in record["evidence"]}


def _reference_entry(
    root: Path, lock_s4: Mapping[str, Any]
) -> tuple[Mapping[str, Any], str]:
    """The n = 4 geometry entry of the final non-rep relax sub-matrix (E05)."""
    candidates: list[tuple[int, Mapping[str, Any]]] = []
    for item in lock_s4["geometries"]:
        if item["supercell_n"] != 4:
            continue
        try:
            stage, kind, _path = _locate_run(root, item["run_name"])
        except NVRecordError:
            continue
        match = _RELAX_STAGE.fullmatch(stage)
        if kind == "relax" and match is not None:
            candidates.append((int(match.group(1) or 0), item))
    if not candidates:
        raise NVRecordError("E05", "LOCK-S4", "no n = 4 relax geometry entry")
    top = max(k for k, _ in candidates)
    final = [item for k, item in candidates if k == top]
    if len(final) != 1:
        raise NVRecordError(
            "E05", "LOCK-S4", f"{len(final)} entries in the final relax sub-matrix"
        )
    return final[0], str(final[0]["geometry_id"])


def _load_geometry_file(path: Path, expected_id: str, code: str) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        gid = validate_geometry(obj)
    except (OSError, ValueError, ProtocolError) as error:
        raise NVRecordError(
            code, str(path), f"geometry object unreadable: {error}"
        ) from error
    if gid != expected_id:
        raise NVRecordError(
            code, str(path), "geometry object hash differs from geometry_id"
        )
    return dict(obj)


# ---------------------------------------------------------------------------
# Section 5 geometry helpers
# ---------------------------------------------------------------------------


def _mic(vectors: npt.NDArray[np.float64], cell: npt.NDArray[np.float64]) -> Any:
    fractional = vectors @ np.linalg.inv(cell)
    return (fractional - np.round(fractional)) @ cell


def _defect_geometry(
    positions: npt.NDArray[np.float64],
    cell: npt.NDArray[np.float64],
    n: int,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return ``(defect_center, unit N-to-V vector)`` or raise E23."""
    a0 = float(np.linalg.norm(cell[0])) / n
    shell = NEIGHBOUR_SHELL_FACTOR * a0 * np.sqrt(3.0) / 4.0
    distance = np.linalg.norm(_mic(positions, cell), axis=1)
    inside = np.flatnonzero(distance <= shell)
    carbons = [int(i) for i in inside if i != 0]
    if 0 not in inside or len(carbons) != 3:
        raise NVRecordError(
            "E23",
            "geometry",
            f"origin shell holds N={0 in inside} and {len(carbons)} C atoms; "
            "expected N and exactly three C",
        )
    members = [0, *carbons]
    offsets = _mic(positions[members] - positions[0], cell)
    mean_offset = offsets.mean(axis=0)
    centre = positions[0] + mean_offset
    drift = float(np.linalg.norm(_mic(centre, cell)))
    if drift > ORIGIN_DRIFT_MAX_ANGSTROM:
        raise NVRecordError(
            "E23", "geometry", f"neighbour centroid is {drift!r} A from the origin"
        )
    fractional = centre @ np.linalg.inv(cell)
    wrapped = (fractional - np.floor(fractional)) @ cell
    direction = mean_offset / np.linalg.norm(mean_offset)
    return wrapped, direction


def _cartesian(geometry: Mapping[str, Any]) -> tuple[Any, Any]:
    lattice = np.array(
        [
            [float(Decimal(x)) for x in row]
            for row in geometry["lattice_vectors_angstrom"]
        ]
    )
    crystal = np.array(
        [[float(Decimal(x)) for x in a["position_crystal"]] for a in geometry["atoms"]]
    )
    return crystal @ lattice, lattice


# ---------------------------------------------------------------------------
# D_SS (section 3.3; E21, E22, E26)
# ---------------------------------------------------------------------------


def _dss_tensor(
    dss: DssResult | None, direction: npt.NDArray[np.float64]
) -> tuple[npt.NDArray[np.float64], str]:
    if dss is None:
        raise NVRecordError(
            "E21",
            "D_SS",
            "no PyZFS D_SS result: the PyZFS parser and ED-02 PyZFS evidence "
            "do not exist yet (M6b)",
        )
    if dss.frame not in ("cell", "nv"):
        raise NVRecordError(
            "E21", dss.run_name, f"unknown pyzfs_output_frame {dss.frame!r}"
        )
    floor = dss.printed_precision_floor_mhz
    if (
        floor is None
        or isinstance(floor, bool)
        or not np.isfinite(float(floor))
        or float(floor) <= 0.0
    ):
        raise NVRecordError(
            "E21", dss.run_name, "printed_precision_floor_mhz is unset or not positive"
        )
    if dss.units != "MHz":
        raise NVRecordError(
            "E21", dss.run_name, f"D_SS units must be MHz, got {dss.units!r}"
        )
    tensor = np.asarray(dss.d_ss, dtype=np.float64)
    if tensor.shape != (3, 3):
        raise NVRecordError("E22", dss.run_name, f"D_SS has shape {tensor.shape}")
    if not np.all(np.isfinite(tensor)):
        raise NVRecordError("E26", dss.run_name, "D_SS is non-finite")
    if dss.frame == "nv":
        rotation = nv_frame_matrix()
        tensor = rotation @ tensor @ rotation.T
    floor = float(floor)
    trace = abs(float(np.trace(tensor)))
    antisymmetric = float(np.abs(0.5 * (tensor - tensor.T)).max())
    if (
        trace > DSS_TRACE_FLOORS * floor + TIE_SLACK
        or antisymmetric > DSS_ANTISYMMETRIC_FLOORS * floor + TIE_SLACK
    ):
        raise NVRecordError(
            "E22",
            dss.run_name,
            f"D_SS projection removes trace {trace!r}, antisymmetric {antisymmetric!r}",
        )
    projected = symmetrize_traceless(tensor)
    values, vectors = np.linalg.eigh(projected)
    axis = vectors[:, int(np.argmax(np.abs(values)))]
    cosine = abs(float(axis @ direction))
    if cosine < DSS_AXIS_MIN_COSINE:
        raise NVRecordError(
            "E22",
            dss.run_name,
            f"D_SS principal axis has |cos| {cosine!r} with the N-to-V vector",
        )
    return projected, dss.frame


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------


def _wrap(error: GipawParseError) -> NVRecordError:
    return NVRecordError(error.code, error.path, error.detail)


def _isotope_data(path: Path | None, protocol: Protocol) -> tuple[float, float, float]:
    """``(g_n(14N), Q_mb(14N), Q_mb(13C))`` from the isotope table (E16)."""
    source = path or Path(__file__).parents[1] / "resources" / "isotopes.yaml"
    label = protocol.get("system.label_isotope")
    host = protocol.get("system.host_isotope_binding")
    try:
        table = load_isotopes(source)
        nitrogen = lookup_isotope(table, label["element"], int(label["mass_number"]))
        carbon = lookup_isotope(table, host["element"], int(host["mass_number"]))
    except (OSError, ValueError, PhysicsValidationError) as error:
        raise NVRecordError("E16", str(source), f"isotope table: {error}") from error
    return (
        float(nitrogen.nuclear_g_factor),
        float(nitrogen.quadrupole_moment_mb),
        float(carbon.quadrupole_moment_mb),
    )


def _check_geometry_binding(protocol: Protocol, geometry: Mapping[str, Any]) -> None:
    label = protocol.get("system.label_isotope")
    host = protocol.get("system.host_isotope_binding")
    atoms = geometry["atoms"]
    elements = [a["element"] for a in atoms]
    if (
        len(atoms) != 511
        or elements[0] != label["element"]
        or elements.count(label["element"]) != 1
        or elements.count(host["element"]) != 510
    ):
        raise NVRecordError(
            "E17", "geometry", "expected exactly one N (index 0) and 510 C atoms"
        )
    if atoms[0]["mass_number"] != int(label["mass_number"]) or any(
        a["mass_number"] != int(host["mass_number"]) for a in atoms[1:]
    ):
        raise NVRecordError(
            "E17", "geometry", "isotope binding differs from the protocol (C 13, N 14)"
        )


def _check_scf(
    scf: ScfXml,
    geometry: Mapping[str, Any],
    cart: Any,
    lattice: Any,
    protocol: Protocol,
) -> None:
    symbols = tuple(a["element"] for a in geometry["atoms"])
    if scf.symbols != symbols:
        raise NVRecordError("E08", scf.path, "SCF XML atom order or count differs")
    cell_error = float(np.abs(scf.cell_bohr * BOHR_TO_ANGSTROM - lattice).max())
    position_error = float(np.abs(scf.positions_bohr * BOHR_TO_ANGSTROM - cart).max())
    if max(cell_error, position_error) > GEOMETRY_CROSS_CHECK_ANGSTROM:
        raise NVRecordError(
            "E09",
            scf.path,
            f"cell differs by {cell_error!r} A, positions by {position_error!r} A",
        )
    charge = float(protocol.get("system.charge"))
    magnetization = float(protocol.get("system.tot_magnetization"))
    if (
        abs(scf.tot_charge - charge) > SCF_CHARGE_TOLERANCE
        or abs(scf.tot_magnetization_input - magnetization) > SCF_CHARGE_TOLERANCE
        or abs(scf.total_magnetization - magnetization) > SCF_MAGNETIZATION_TOLERANCE
    ):
        raise NVRecordError(
            "E10",
            scf.path,
            f"tot_charge {scf.tot_charge!r}, tot_magnetization "
            f"{scf.tot_magnetization_input!r}, SCF total {scf.total_magnetization!r}",
        )


def _primary(
    root: Path,
    evidence: Mapping[str, Mapping[str, Any]],
    *,
    kind: str,
    job: str | None,
    required: Sequence[str],
    stage_prefix: str = "S4.n4",
) -> _Run:
    matches = []
    for run_name in evidence:
        try:
            stage, run_kind, path = _locate_run(root, run_name)
        except NVRecordError:
            continue
        if run_kind != kind or not (
            stage == stage_prefix or stage.startswith(stage_prefix + ".")
        ):
            continue
        try:
            spec = json.loads((path / "run_spec.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise NVRecordError("E06", run_name, "unreadable run_spec.json") from error
        if job is not None and spec.get("job") != job:
            continue
        matches.append(run_name)
    label = f"{kind}{'/' + job if job else ''}"
    if len(matches) != 1:
        raise NVRecordError(
            "E06", f"S4.n4 {label}", f"expected one primary run, found {len(matches)}"
        )
    return _open_run(root, evidence, matches[0], required=required)


def build_nv_record(
    protocol_path: str | Path,
    lock_dir: str | Path,
    evidence_root: str | Path,
    *,
    stage: str,
    dss: DssResult | None = None,
    isotope_path: str | Path | None = None,
    species_pins_path: str | Path | None = None,
) -> SpinHamRecord:
    """Build the one current NV- pilot record (stage ``"A"`` or ``"B"``).

    ``evidence_root`` is the run root ``R`` (``R/runs/<stage>/<run>/``).
    ``dss`` is the injected ``D_SS`` (conventions C5); ``None`` refuses E21.
    """
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {STAGES}")
    root, locks = Path(evidence_root), Path(lock_dir)
    try:
        protocol = load_protocol(protocol_path)
    except (OSError, ProtocolError) as error:
        raise NVRecordError("E04", str(protocol_path), f"protocol: {error}") from error
    names = ["LOCK-S4", "LOCK-S5", *(["LOCK-S7b"] if stage == "B" else [])]
    graph = _load_locks(protocol, locks, names)
    lock_s4, lock_s5 = graph["LOCK-S4"][0], graph["LOCK-S5"][0]

    # -- reference geometry (C3, E05, E07) --------------------------------
    entry, reference_id = _reference_entry(root, lock_s4)
    evidence4 = _evidence_map(lock_s4)
    scf_run = _primary(
        root, evidence4, kind="scf", job=None, required=(SCF_INPUT, SCF_XML)
    )
    hyperfine_run = _primary(
        root, evidence4, kind="gipaw", job="hyperfine", required=(HYPERFINE_LOG,)
    )
    efg_run = _primary(
        root, evidence4, kind="gipaw", job="efg", required=(EFG_LOG, EFG_MAGRES)
    )
    for run in (scf_run, hyperfine_run, efg_run):
        if run.geometry_id != reference_id:
            raise NVRecordError(
                "E07", run.name, "run geometry_id differs from the reference geometry"
            )
    relax_run = _open_run(root, evidence4, entry["run_name"])
    relaxed_file = relax_run.path / RELAXED_GEOMETRY
    if relaxed_file.is_file():
        if RELAXED_GEOMETRY not in _listed(relax_run.path):
            raise NVRecordError(
                "E05", relax_run.name, f"{RELAXED_GEOMETRY} is not sealed"
            )
        geometry = _load_geometry_file(relaxed_file, reference_id, "E05")
        reference_source = "relax_output"
    else:
        geometry = _load_geometry_file(
            hyperfine_run.path / "geometry.json", reference_id, "E05"
        )
        reference_source = "label_run_input"
    if geometry.get("supercell_n") != 4:
        raise NVRecordError("E05", "geometry", "reference geometry is not n = 4")
    _check_geometry_binding(protocol, geometry)
    cart, lattice = _cartesian(geometry)

    # -- isotope table (E16) and SCF cross-check (E08-E10) ------------------
    g_n, q_nitrogen, q_carbon = _isotope_data(
        None if isotope_path is None else Path(isotope_path), protocol
    )
    try:
        scf = read_scf_xml(scf_run.path / SCF_XML)
        species_order = gipaw_parse.parse_atomic_species(scf_run.path / SCF_INPUT)
    except GipawParseError as error:
        raise _wrap(error) from error
    _check_scf(scf, geometry, cart, lattice, protocol)

    # -- hyperfine (section 3.1) -----------------------------------------
    symbols = tuple(a["element"] for a in geometry["atoms"])
    expected_indices = tuple(range(1, len(symbols) + 1))
    try:
        hyperfine = gipaw_parse.parse_hyperfine_log(hyperfine_run.path / HYPERFINE_LOG)
        hyperfine_summary = gipaw_parse.check_hyperfine(
            hyperfine, species_order, "N", g_n
        )
        efg_log = gipaw_parse.parse_efg_log(efg_run.path / EFG_LOG)
        magres = gipaw_parse.parse_magres_efg(efg_run.path / EFG_MAGRES)
        efg_summary = gipaw_parse.check_efg(
            efg_log, magres, {"N": q_nitrogen, "C": q_carbon}
        )
    except GipawParseError as error:
        raise _wrap(error) from error
    for label, indices, source in (
        (hyperfine.labels, hyperfine.indices, "hyperfine log"),
        (efg_log.labels, efg_log.indices, "EFG log"),
    ):
        if tuple(label) != symbols or tuple(indices) != expected_indices:
            raise NVRecordError(
                "E08", source, "atom order or count differs from geometry"
            )

    atom_count = len(symbols)
    a_iso = float(hyperfine.fermi[0, 3])
    hyperfine_elec = np.zeros((atom_count, 3, 3), dtype=np.float64)
    hyperfine_elec[0] = (a_iso * np.eye(3) + hyperfine.t_dip[0]) / g_n
    efg = np.zeros((atom_count, 3, 3), dtype=np.float64)
    efg[0] = efg_summary.efg_v_m2[0]
    atom_mask = np.zeros(atom_count, dtype=bool)
    atom_mask[0] = True
    for name, array in (("hyperfine_elec", hyperfine_elec), ("efg_V_matrix", efg)):
        if not np.all(np.isfinite(array)):
            raise NVRecordError("E26", name, "tensor is non-finite")

    # -- defect centre and D_SS (sections 5, 3.3; E21-E23) ----------------
    centre, direction = _defect_geometry(cart, lattice, 4)
    d_ss, frame = _dss_tensor(dss, direction)
    assert dss is not None
    evidence5 = _evidence_map(lock_s5)
    dss_run = _open_run(root, evidence5, dss.run_name)
    if dss_run.kind != "zfs" or not (
        dss_run.stage == "S5.n4" or dss_run.stage.startswith("S5.n4.")
    ):
        raise NVRecordError(
            "E06", dss.run_name, "D_SS run is not a primary S5.n4 zfs run"
        )
    if dss_run.geometry_id != reference_id:
        raise NVRecordError(
            "E07", dss.run_name, "S5.n4 run geometry_id differs from the reference"
        )
    pyzfs_version = dss.provenance.get("pyzfs_version")
    if not isinstance(pyzfs_version, str) or not pyzfs_version:
        raise NVRecordError("E25", dss.run_name, "pyzfs_version provenance is missing")

    # -- strain (stage B; E02, E07, E24) -------------------------------------
    strain_tensor = None
    strain_provenance: dict[str, str] = {}
    if stage == "B":
        lock_s7b, sha_s7b = graph["LOCK-S7b"]
        try:
            report = load_s7_report(
                locks / S7_REPORT_FILENAME, lock_s7b["lock_rule_report_sha256"]
            )
        except S7ReportError as error:
            raise NVRecordError("E02", S7_REPORT_FILENAME, error.detail) from error
        if report["protocol_yaml_sha256"] != protocol.yaml_sha256:
            raise NVRecordError(
                "E04", S7_REPORT_FILENAME, "report protocol hash differs"
            )
        if report["overall_verdict"] not in ("pass", "pass_size_not_assessed"):
            raise NVRecordError(
                "E24", "LOCK-S7b", f"S7 verdict {report['overall_verdict']!r}"
            )
        zero = [
            g
            for g in lock_s7b["geometries"]
            if g["supercell_n"] == 4 and not _STRAIN_ITEM.search(g["run_name"])
        ]
        if not zero:
            raise NVRecordError(
                "E06", "LOCK-S7b", "no n = 4 zero-strain geometry entry"
            )
        if any(g["geometry_id"] != reference_id for g in zero):
            raise NVRecordError(
                "E07", "LOCK-S7b", "zero-strain geometry_id differs from the reference"
            )
        couplings = report["couplings"]
        h = {
            name: float(Decimal(couplings[name]["value_mhz_per_strain"]))
            for name in couplings
        }
        strain_tensor = spin_strain_from_nv_couplings(h)
        strain_provenance = {
            "lock_s7b_sha256": sha_s7b,
            "strain_overall_verdict": str(report["overall_verdict"]),
            **{
                f"strain_size_uncertainty_{name}": str(entry["size_uncertainty"])
                for name, entry in couplings.items()
            },
        }
        if not np.all(np.isfinite(strain_tensor)):
            raise NVRecordError("E26", "spin_strain_M", "tensor is non-finite")

    # -- assemble -----------------------------------------------------------
    sha_s4, sha_s5 = graph["LOCK-S4"][1], graph["LOCK-S5"][1]
    calculation_id = f"nv-pilot:{sha_s4}:{sha_s5}" + (
        f":{strain_provenance['lock_s7b_sha256']}" if stage == "B" else ""
    )
    pins = Path(
        species_pins_path
        or Path(__file__).parents[2] / "configs" / "qe_species_pins.yaml"
    )
    try:
        pins_sha = hashlib.sha256(pins.read_bytes()).hexdigest()
    except OSError as error:
        raise NVRecordError(
            "E25", str(pins), "species pins file is unreadable"
        ) from error
    echo = float(hyperfine.echo_g_n[int(hyperfine_summary["g_n_species_index"])])
    provenance = {
        "calculation_id": calculation_id,
        "record_stage": stage,
        "group_id": "diamond-NV-1",
        "host": "diamond",
        "corpus_type": "reference_validation_pilot",
        "protocol_id": protocol.record,
        "protocol_yaml_sha256": protocol.yaml_sha256,
        "lock_s4_sha256": sha_s4,
        "lock_s5_sha256": sha_s5,
        "geometry_id": reference_id,
        "reference_geometry_source": reference_source,
        "functional": "PBE",
        "codes": f"pw.x 7.6; gipaw.x 7.6; pyzfs {pyzfs_version}",
        "species_pins_sha256": pins_sha,
        "supercell": "n4_conventional_512",
        "hyperfine_convention": "nuclear_decoupled",
        "hyperfine_core_relax": "included",
        "hyperfine_core_relax_mhz_N": repr(float(hyperfine.fermi[0, 2])),
        "hyperfine_g_n_source": f"isotope_table:N14={g_n!r};gipaw_echo={echo!r}",
        "label_isotopes": "N:14",
        "efg_source": "gipaw_log_symmetrized;magres_crosscheck",
        "efg_sign_convention": "gipaw_as_printed_unverified",
        "zfs_contribution": "D_SS_only",
        "pyzfs_output_frame": frame,
        "tensor_frame": "record_cartesian",
        **strain_provenance,
        **{f"dss_{k}": str(v) for k, v in dss.provenance.items()},
        **{f"hyperfine_check_{k}": v for k, v in hyperfine_summary.items()},
        **{f"efg_check_{k}": v for k, v in efg_summary.items()},
    }
    for key in _REQUIRED_PROVENANCE:
        if not isinstance(provenance.get(key), str) or not provenance[key]:
            raise NVRecordError("E25", key, "required provenance key missing or empty")
    structure_id = "diamond-NV-1.n4." + reference_id
    try:
        record = SpinHamRecord(
            record_id=make_record_id(
                structure_id=structure_id,
                source=Source.QE,
                fidelity=Fidelity.LOW,
                charge=-1,
                spin_multiplicity=3,
                calculation_id=calculation_id,
            ),
            structure_id=structure_id,
            source=Source.QE,
            fidelity=Fidelity.LOW,
            is_periodic=True,
            atomic_numbers=np.array(
                [7 if s == "N" else 6 for s in symbols], dtype=np.int64
            ),
            positions=cart,
            cell=lattice,
            charge=-1,
            spin_multiplicity=3,
            defect_center=centre,
            hyperfine_elec=hyperfine_elec,
            efg_V_matrix=efg,
            spin_strain_M=strain_tensor,
            mask_hyperfine=True,
            mask_efg=True,
            mask_strain=strain_tensor is not None,
            mask_hyperfine_atoms=atom_mask.copy(),
            mask_efg_atoms=atom_mask.copy(),
            zfs_D_ss=d_ss,
            mask_zfs_ss=True,
            mass_numbers=np.array(
                [14 if s == "N" else 0 for s in symbols], dtype=np.int64
            ),
            provenance=provenance,
            units=dict(ARRAY_UNITS),
        )
    except (SchemaValidationError, ValueError) as error:
        raise NVRecordError(
            "E27", structure_id, f"schema constructor refused: {error}"
        ) from error
    return record


def write_nv_record_file(record: SpinHamRecord, path: str | Path) -> Path:
    """Write the single current record file (contract section 4 rules).

    The file is written atomically (temporary file, then rename). Stage B may
    replace stage A; B is never replaced by A; a file with a different
    ``geometry_id`` is never replaced. Refusals are E24 and leave the file
    unchanged.
    """
    target = Path(path)
    stage = record.provenance.get("record_stage")
    geometry = record.provenance.get("geometry_id")
    if stage not in STAGES or not geometry:
        raise NVRecordError(
            "E25", str(target), "record lacks record_stage or geometry_id"
        )
    if target.exists():
        try:
            existing = SpinHamRecord.from_hdf5(target)
        except Exception as error:  # noqa: BLE001 - any unreadable file refuses
            raise NVRecordError(
                "E24", str(target), f"existing record file is unreadable: {error}"
            ) from error
        old_stage = existing.provenance.get("record_stage")
        if existing.provenance.get("geometry_id") != geometry:
            raise NVRecordError(
                "E24", str(target), "existing record has a different geometry_id"
            )
        if old_stage == "B" and stage == "A":
            raise NVRecordError(
                "E24", str(target), "stage B is never replaced by stage A"
            )
        if old_stage == stage:
            if existing.equivalent(record):
                return target
            raise NVRecordError(
                "E24", str(target), f"a different stage {stage} record already exists"
            )
    record.to_hdf5(target)
    return target


__all__ = [
    "DssResult",
    "NVRecordError",
    "build_nv_record",
    "write_nv_record_file",
]
