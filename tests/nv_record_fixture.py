"""Fixture world for the NV- record builder tests (no DFT; everything is fake).

Builds, under a tmp path: the full lock graph the protocol requires for
``LOCK-S4``/``LOCK-S5``/``LOCK-S7b`` (empty, valid records with real hashes),
a run root ``R/runs/<stage>/<run>/`` with retained synthetic GIPAW/SCF outputs
written in the formats the parsers read, and an optional ``LOCK-S7b`` rule
report. Only the lock schema documented in the protocol is used.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from spinham_ml.dft_backends import nv_spin_strain as ss
from spinham_ml.dft_backends.qe_nv_launch import write_sums
from spinham_ml.dft_backends.qe_nv_records import DssResult
from spinham_ml.dft_backends.qe_nv_s7_report import build_s7_report, write_s7_report
from spinham_ml.dft_backends.qe_protocol import (
    LOCK_RECORD,
    Protocol,
    build_nv_geometry,
    canonical_json,
    canonical_sha256,
    load_protocol,
    perturb_geometry,
    sha256_file,
    validate_geometry,
)
from spinham_ml.physics import (
    BOHR_TO_ANGSTROM,
    EFG_AU_TO_V_PER_M2,
    nv_frame_matrix,
    quadrupole_scalar_mhz,
)

REPO = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = REPO / "configs" / "qe_nv_pilot_protocol.yaml"
G_N = 0.403761
G_C = 1.4048236
N_FERMI = (28.553104, 612.412310, -0.070029, 640.895385)
N_T_DIP = np.diag([-1.25, -1.25, 2.5])
N_VZZ_AU = -0.3  # N EFG: zero diagonal, off-diagonal Vzz/2 (axis along 111)

RELAX = "S4.n4.relax.relax.base"
SCF = "S4.n4.scf.scf.base"
HYPERFINE = "S4.n4.gipaw.gipaw.hyperfine"
EFG = "S4.n4.gipaw.gipaw.efg"
REP = "S4.n4.gipaw.rep.gipaw_hyperfine"
ZFS = "S5.n4.zfs.n4"
ZERO_STRAIN = "S7b.relax.relax.n4"


def _fixed(value: float, width: int, decimals: int) -> str:
    return f"{value:{width}.{decimals}f}"


def hyperfine_log(
    symbols: Sequence[str],
    *,
    unit_line: str = "    hfi_output_unit = 'MHz'\n",
    g_echo: tuple[str, str] = ("0.403761", "1.4048236"),
) -> str:
    out = [
        "     ------------------- Input file: --------------------\n",
        "&inputgipaw\n    job = 'hyperfine'\n",
        unit_line,
        f"    hfi_nuclear_g_factor(1) = {g_echo[0]}\n",
        f"    hfi_nuclear_g_factor(2) = {g_echo[1]}\n",
        "/\n\n     NUCLEAR G-TENSORS FROM INPUT:\n",
    ]
    for index, symbol in enumerate(symbols, start=1):
        g = G_N if symbol == "N" else 1.404824
        out.append(f"     {symbol:<2}{index:>5}      {g:.6f}\n")
    out.append("\n     ----- total dipolar (symmetrized) -----\n")
    for index, symbol in enumerate(symbols, start=1):
        tensor = N_T_DIP if symbol == "N" else np.zeros((3, 3))
        for row in tensor:
            out.append(
                f"     {symbol:<2}{index:>5}  "
                + "  ".join(_fixed(v, 14, 6) for v in row)
                + "\n"
            )
        out.append("\n")
    out.append(
        "     ----- Fermi contact in MHz -----\n"
        "               bare            GIPAW           core-relax      total\n"
    )
    for index, symbol in enumerate(symbols, start=1):
        values = N_FERMI if symbol == "N" else (0.0, 0.0, 0.0, 0.0)
        out.append(
            f"     {symbol:<2}{index:>5}  "
            + "  ".join(_fixed(v, 14, 6) for v in values)
            + "\n"
        )
    out.append("\n")
    return "".join(out)


def _n_efg() -> np.ndarray:
    half = N_VZZ_AU / 2
    return np.array(
        [[0.0, half, half], [half, 0.0, half], [half, half, 0.0]], dtype=np.float64
    )


def efg_log(symbols: Sequence[str], *, cq_scale: float = 1.0) -> str:
    out = ["     ----- total EFG (symmetrized) -----\n"]
    for index, symbol in enumerate(symbols, start=1):
        tensor = _n_efg() if symbol == "N" else np.zeros((3, 3))
        for row in tensor:
            out.append(
                f"     {symbol:<2}{index:>5}  "
                + "  ".join(_fixed(v, 14, 6) for v in row)
                + "\n"
            )
        out.append("\n")
    out.append("     NQR/NMR SPECTROSCOPIC PARAMETERS:\n")
    cq = quadrupole_scalar_mhz(N_VZZ_AU * EFG_AU_TO_V_PER_M2, 20.44) * cq_scale
    for index, symbol in enumerate(symbols, start=1):
        if symbol == "N":
            out.append(
                f"     {symbol:<2}{index:>5}  Q=        20.4400 1e-30 m^2  "
                f"Cq= {cq:12.4f} MHz  eta= 0.00000\n\n"
            )
        else:
            out.append(
                f"     {symbol:<2}{index:>5}  Q=         0.0000 1e-30 m^2  "
                "Cq=      -0.0000 MHz  eta= 0.00000\n\n"
            )
    return "".join(out)


def magres(symbols: Sequence[str]) -> str:
    out = ["[magres]\n  units efg au\n"]
    for index, symbol in enumerate(symbols, start=1):
        tensor = _n_efg() if symbol == "N" else np.zeros((3, 3))
        values = "  ".join(f"{v:12.4f}" for v in tensor.reshape(-1))
        out.append(f"  efg {symbol:<2}{index:>9}  {values}\n")
    out.append("[/magres]\n")
    return "".join(out)


def scf_xml(
    symbols: Sequence[str],
    cart_angstrom: np.ndarray,
    lattice_angstrom: np.ndarray,
    *,
    charge: float = -1.0,
    tot_magnetization: float = 2.0,
    total: float = 2.0,
) -> str:
    def row(values: Any) -> str:
        return "  ".join(f"{v / BOHR_TO_ANGSTROM:.15E}" for v in values)

    atoms = "\n".join(
        f'<atom name="{symbol}" index="{i}">{row(cart_angstrom[i - 1])}</atom>'
        for i, symbol in enumerate(symbols, start=1)
    )
    cell = "\n".join(
        f"<a{j + 1}>{row(lattice_angstrom[j])}</a{j + 1}>" for j in range(3)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<qes:espresso xmlns:qes="http://www.quantum-espresso.org/ns/qes/qes-1.0">\n'
        f"<input><bands><tot_charge>{charge:.15E}</tot_charge>"
        f"<tot_magnetization>{tot_magnetization:.15E}</tot_magnetization></bands></input>\n"
        f'<output><atomic_structure nat="{len(symbols)}"><atomic_positions>\n{atoms}\n'
        f"</atomic_positions><cell>\n{cell}\n</cell></atomic_structure>\n"
        f"<magnetization><total>{total:.15E}</total><absolute>2.4E+000</absolute>"
        "</magnetization></output>\n<exit_status>0</exit_status>\n</qes:espresso>\n"
    )


PW_INPUT = (
    "&control\n/\nATOMIC_SPECIES\n"
    "  N 14.003074 N.pbe-n-kjpaw_psl.1.0.0.UPF\n"
    "  C 13.00335484 C.pbe-n-kjpaw_psl.1.0.0.UPF\n\nK_POINTS automatic\n"
)


@dataclass
class World:
    tmp: Path
    protocol: Protocol
    lock_dir: Path
    root: Path
    geometry: dict[str, Any]
    unrelaxed: dict[str, Any]
    reference_id: str
    symbols: list[str]
    cart: np.ndarray
    lattice: np.ndarray
    run_hashes: dict[str, dict[str, str]] = field(default_factory=dict)
    lock_shas: dict[str, str] = field(default_factory=dict)
    pins: Path = REPO / "configs" / "qe_species_pins.yaml"
    extras: dict[str, dict[str, Any]] = field(default_factory=dict)
    s4_evidence: tuple[str, ...] = (RELAX, SCF, HYPERFINE, EFG, REP)
    s5_evidence: tuple[str, ...] = (ZFS,)

    # -- runs ---------------------------------------------------------------

    def make_run(
        self,
        name: str,
        stage: str,
        *,
        input_kind: str,
        geometry: Mapping[str, Any] | None = None,
        job: str | None = None,
        files: Mapping[str, str] | None = None,
        relaxed_geometry: Mapping[str, Any] | None = None,
    ) -> Path:
        directory = self.root / "runs" / stage / name
        directory.mkdir(parents=True)
        geometry = geometry if geometry is not None else self.geometry
        gid = validate_geometry(geometry)
        spec: dict[str, Any] = {
            "name": name,
            "input_kind": input_kind,
            "calculation": "scf",
            "settings": {},
            "geometry": {},
            "prefix": "nv",
            "outdir": str(self.tmp / "scratch"),
            "title": name,
        }
        if job:
            spec["job"] = job
        (directory / "run_spec.json").write_text(json.dumps(spec), encoding="utf-8")
        (directory / "geometry.json").write_bytes(canonical_json(geometry) + b"\n")
        if relaxed_geometry is not None:
            (directory / "relaxed_geometry.json").write_bytes(
                canonical_json(relaxed_geometry) + b"\n"
            )
        (directory / "manifest.json").write_bytes(
            canonical_json({"run_name": name, "geometry_id": gid, "stage": stage})
            + b"\n"
        )
        for filename, text in (files or {}).items():
            (directory / filename).write_text(text, encoding="utf-8")
        write_sums(directory)
        self.run_hashes[name] = {
            "run_name": name,
            "manifest_sha256": sha256_file(directory / "manifest.json"),
            "sums_sha256": sha256_file(directory / "SHA256SUMS"),
        }
        return directory

    # -- locks --------------------------------------------------------------

    def _write_lock(self, record: dict[str, Any]) -> str:
        sha = canonical_sha256(record)
        name = record["lock_name"]
        (self.lock_dir / f"{name}.json").write_bytes(canonical_json(record))
        (self.lock_dir / f"{name}.sha256").write_text(sha + "\n", encoding="utf-8")
        self.lock_shas[name] = sha
        return sha

    def ensure_lock(self, name: str, extra: Mapping[str, Any] | None = None) -> str:
        """Write ``name`` and its prerequisites (empty valid records)."""
        if name in self.lock_shas and not extra:
            return self.lock_shas[name]
        table = self.protocol.get("lock_records.prerequisites")
        prerequisites = [
            {"lock_name": p, "lock_sha256": self.ensure_lock(p)}
            for p in sorted(table[name])
        ]
        record: dict[str, Any] = {
            "schema_version": 1,
            "record": LOCK_RECORD,
            "lock_name": name,
            "protocol_record": self.protocol.record,
            "protocol_yaml_sha256": self.protocol.yaml_sha256,
            "prerequisites": prerequisites,
            "locked_values": {},
            "geometries": [],
            "evidence": [],
            "lock_rule_report_sha256": "0" * 64,
            "state_check_outcomes": [],
            "decided_by": "Tier H",
            "decision_date": "2026-12-17",
            "verdict": "locked",
        }
        record.update(extra or {})
        record.update(self.extras.get(name, {}))
        return self._write_lock(record)

    def evidence(self, names: Sequence[str]) -> list[dict[str, str]]:
        return sorted((self.run_hashes[n] for n in names), key=lambda e: e["run_name"])

    def mutate_file(
        self, run_name: str, filename: str, transform: Callable[[str], str]
    ) -> None:
        """Change a retained file, reseal the run and rewrite the locks."""
        directory = next((self.root / "runs").glob(f"*/{run_name}"))
        path = directory / filename
        path.write_text(transform(path.read_text(encoding="utf-8")), encoding="utf-8")
        write_sums(directory)
        self.run_hashes[run_name] = {
            "run_name": run_name,
            "manifest_sha256": sha256_file(directory / "manifest.json"),
            "sums_sha256": sha256_file(directory / "SHA256SUMS"),
        }
        self.write_locks()

    def write_locks(
        self,
        *,
        s4_evidence: Sequence[str] | None = None,
        s5_evidence: Sequence[str] | None = None,
    ) -> None:
        s4_evidence = self.s4_evidence if s4_evidence is None else tuple(s4_evidence)
        s5_evidence = self.s5_evidence if s5_evidence is None else tuple(s5_evidence)
        self.s4_evidence, self.s5_evidence = tuple(s4_evidence), tuple(s5_evidence)
        self.lock_shas.clear()
        for stale in self.lock_dir.glob("LOCK-*"):
            stale.unlink()
        self.ensure_lock(
            "LOCK-S4",
            {
                "geometries": [
                    {
                        "role": "relaxed",
                        "supercell_n": 4,
                        "geometry_id": self.reference_id,
                        "run_name": RELAX,
                    }
                ],
                "evidence": self.evidence(s4_evidence),
            },
        )
        self.ensure_lock("LOCK-S5", {"evidence": self.evidence(s5_evidence)})

    def write_s7b(
        self,
        *,
        scale: float = 1.0,
        size: bool = True,
        zero_geometry_id: str | None = None,
        corrupt_report: bool = False,
    ) -> str:
        h = {n: ss.PAPER_H[n][0] * scale for n in ss.COUPLINGS}
        stderr = {n: abs(v) * 0.001 for n, v in h.items()}
        verdicts = {
            n: ss.coupling_verdict(
                n,
                h[n],
                stderr[n],
                size_uncertainty=(0.001 * abs(h[n]) if size else None),
            )
            for n in ss.COUPLINGS
        }
        report = build_s7_report(
            protocol_yaml_sha256=self.protocol.yaml_sha256,
            h_mhz_per_strain=h,
            fit_stderr_mhz_per_strain=stderr,
            verdicts=verdicts,
            series_run_names={
                s: [f"S7b.relax.relax.n4_eps{s}p0.01"] for s in ss.SERIES
            },
        )
        path = self.lock_dir / "LOCK-S7b.rule_report.json"
        if path.exists():
            path.unlink()
        _, digest = write_s7_report(report, self.lock_dir)
        if corrupt_report:
            path.write_bytes(path.read_bytes() + b" ")
        return self.ensure_lock(
            "LOCK-S7b",
            {
                "geometries": [
                    {
                        "role": "zero_strain",
                        "supercell_n": 4,
                        "geometry_id": zero_geometry_id or self.reference_id,
                        "run_name": ZERO_STRAIN,
                    }
                ],
                "lock_rule_report_sha256": digest,
            },
        )

    # -- D_SS -----------------------------------------------------------------

    def dss(
        self,
        *,
        frame: str = "cell",
        magnitude: float = 1500.0,
        floor: float | None = 1e-4,
        run_name: str = ZFS,
        units: str = "MHz",
        provenance: Mapping[str, str] | None = None,
    ) -> DssResult:
        d_nv = np.diag([-magnitude / 3, -magnitude / 3, 2 * magnitude / 3])
        rotation = nv_frame_matrix()
        tensor = d_nv if frame == "nv" else rotation @ d_nv @ rotation.T
        return DssResult(
            d_ss=tensor,
            frame=frame,
            units=units,
            printed_precision_floor_mhz=floor,
            run_name=run_name,
            provenance=(
                {"pyzfs_version": "0.0-fixture"}
                if provenance is None
                else dict(provenance)
            ),
        )


def make_world(
    tmp_path: Path,
    *,
    relaxed_output: bool = False,
    perturb: bool = True,
    mutate: Callable[[dict[str, Any]], None] | None = None,
    scf_kwargs: Mapping[str, Any] | None = None,
) -> World:
    protocol = load_protocol(PROTOCOL_PATH)
    unrelaxed = build_nv_geometry(4, "3.567", role="unrelaxed")
    geometry = (
        perturb_geometry(unrelaxed, 20261216, role="relaxed")
        if perturb
        else {
            **unrelaxed,
            "role": "relaxed",
            "parent_geometry_id": validate_geometry(unrelaxed),
        }
    )
    if mutate is not None:
        mutate(geometry)
    reference_id = validate_geometry(geometry)
    symbols = [a["element"] for a in geometry["atoms"]]
    lattice = np.array(
        [[float(x) for x in row] for row in geometry["lattice_vectors_angstrom"]]
    )
    crystal = np.array(
        [[float(x) for x in a["position_crystal"]] for a in geometry["atoms"]]
    )
    cart = crystal @ lattice
    lock_dir = tmp_path / "locks"
    lock_dir.mkdir(parents=True)
    (tmp_path / "scratch").mkdir()
    world = World(
        tmp=tmp_path,
        protocol=protocol,
        lock_dir=lock_dir,
        root=tmp_path / "R",
        geometry=geometry,
        unrelaxed=unrelaxed,
        reference_id=reference_id,
        symbols=symbols,
        cart=cart,
        lattice=lattice,
    )
    world.make_run(
        RELAX,
        "S4.n4.relax",
        input_kind="defect",
        geometry=unrelaxed,
        relaxed_geometry=geometry if relaxed_output else None,
    )
    world.make_run(
        SCF,
        "S4.n4.scf",
        input_kind="defect",
        files={
            "pw.in": PW_INPUT,
            "pw.in.out": "pw stdout\n",
            "pw.xml": scf_xml(symbols, cart, lattice, **(scf_kwargs or {})),
        },
    )
    world.make_run(
        HYPERFINE,
        "S4.n4.gipaw",
        input_kind="gipaw",
        job="hyperfine",
        files={"gipaw.in.out": hyperfine_log(symbols)},
    )
    world.make_run(
        EFG,
        "S4.n4.gipaw",
        input_kind="gipaw",
        job="efg",
        files={"gipaw.in.out": efg_log(symbols), "efg.magres": magres(symbols)},
    )
    # A rep run on its own (different) geometry: it must never be read.
    world.make_run(
        REP,
        "S4.n4.gipaw",
        input_kind="gipaw",
        job="hyperfine",
        geometry=unrelaxed,
        files={"gipaw.in.out": "garbage\n"},
    )
    world.make_run(ZFS, "S5.n4", input_kind="state")
    world.write_locks()
    return world
