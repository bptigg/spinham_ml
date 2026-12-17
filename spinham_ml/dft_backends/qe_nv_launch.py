"""Run directories, per-run manifests, launch checks and the fail-closed launcher.

Tier M work package items 1, 5 and 6 (library side). Nothing here chooses a
resource, writes a lock/review/authorization, or runs anything unless
``launch`` is called with the owner's explicit run names. The default runner
executes only the owner-pinned executable recorded in the reviewed plan.

Run directory layout under the owner's run root ``R``::

    R/plan/STAGE_PLAN.json  REVIEW.json  AUTHORIZATION.json  matrices/<stage>.json
    R/LEDGER.jsonl
    R/runs/<stage>/<run name>/
        run_spec.json geometry.json *.in manifest.json SHA256SUMS
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

from spinham_ml.dft_backends import qe_nv_render as render
from spinham_ml.dft_backends.qe_nv_ledger import (
    LockedLedger,
    check_review_and_authorization,
    load_json_record,
)
from spinham_ml.dft_backends.qe_nv_locks import (
    LockGraph,
    record_hashes,
    resolve_pinned_executables,
    verify_lock_graph,
    verify_upf_pins,
)
from spinham_ml.dft_backends.qe_nv_matrix import (
    REP_KIND,
    base_tag,
    build_stage_plan,
    check_symbolic_allowed,
    compute_renderer_identity,
    k_for_n,
    ladder_successor,
    pip_freeze_digest,
    plan_units,
    select_resources,
    symbolic_flag,
    validate_stage_plan,
)
from spinham_ml.dft_backends.qe_protocol import (
    Protocol,
    ProtocolError,
    ProtocolRefusal,
    build_nv_geometry,
    canonical_json,
    canonical_sha256,
    parse_run_name,
    perturb_geometry,
    sha256_bytes,
    sha256_file,
    validate_geometry,
    validate_matrix_object,
)

MANIFEST_RECORD = "QE-04-NV-PILOT-RUN-MANIFEST"
SPEC_FIELDS = (
    "name",
    "input_kind",
    "calculation",
    "settings",
    "geometry",
    "prefix",
    "outdir",
    "title",
)
OPTIONAL_SPEC_FIELDS = ("job", "symmetry_check")
INPUT_KINDS = ("s0", "defect", "state", "gipaw")
STEPS = {
    "s0": (("pw_x", "pw.in"),),
    "defect": (("pw_x", "pw.in"),),
    "state": (("pw_x", "pw.in"), ("projwfc_x", "projwfc.in")),
    "gipaw": (("gipaw_x", "gipaw.in"),),
}
RENDER_KEYS = ("ecutwfc", "ecutrho", "conv_thr", "k_grid")
_RELAX_PRED = re.compile(r"LOCK-.*\.(relax|restart[0-9]+)")
_RESTART_STAGE = re.compile(r"(.+)\.restart([0-9]+)")
_DEPENDENT_STAGE = re.compile(r"(.+?)(?:\.restart([0-9]+))?\.(scf|gipaw|zfs|state)")
_REP_EXCEPTION_KEYS = {"prefix", "outdir", "title", "tmp_dir"}
_GEOMETRY_HEADERS = ("CELL_PARAMETERS", "ATOMIC_POSITIONS")


# ---------------------------------------------------------------------------
# Value rules (launch check 6)
# ---------------------------------------------------------------------------


def _dec(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ProtocolError("booleans are not numbers")
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(str(value))


def k_rule(k_at_n2: Any, n: int) -> int:
    """S4 k rule (R12-1): ``k_for_n`` with exact half-up ties; one implementation."""
    return k_for_n(int(_dec(k_at_n2)), n)


def fixed_values(protocol: Protocol) -> dict[str, set[Decimal]]:
    """Values the protocol itself fixes, by setting (ladders and baselines)."""
    g = protocol.get
    s0, s1, s2 = (
        "stages.S0_pristine_lattice",
        "stages.S1_provisional_relaxation",
        "stages.S2_frozen_geometry_ladders",
    )
    ladders = g(f"{s2}.ladders")
    baseline = g(f"{s2}.fixed_baseline_for_unvaried_keys")
    ecutwfc = {_dec(v) for v in g(f"{s0}.ladder_A_ecutwfc_ry")}
    ecutwfc |= {_dec(v) for v in ladders["ecutwfc_ry"]}
    ecutwfc.add(_dec(g(f"{s1}.provisional_settings_carry_no_approval.ecutwfc_ry")))
    dual = {_dec(v) for v in ladders["ecutrho_over_ecutwfc"]}
    dual.add(_dec(baseline["ecutrho_over_ecutwfc"]))
    conv = {_dec(v) for v in ladders["conv_thr_ry"]}
    conv.add(_dec(baseline["conv_thr_ry"]))
    conv.add(_dec(g(f"{s1}.provisional_settings_carry_no_approval.conv_thr_ry")))
    k = {_dec(v) for v in g(f"{s0}.ladder_B_k_grid_n")}
    k |= {_dec(v) for v in ladders["k_grid_n"]}
    k.add(_dec(g(f"{s0}.ladder_A_provisional_k_grid_n")))
    k.add(_dec(baseline["k_grid_n"]))
    rho = {w * d for w in ecutwfc for d in dual}
    rho.add(_dec(g(f"{s1}.provisional_settings_carry_no_approval.ecutrho_ry")))
    return {"ecutwfc": ecutwfc, "ecutrho": rho, "conv_thr": conv, "k_grid": k}


def symbolic_ladders(protocol: Protocol, stage: str) -> dict[str, list[Fraction]]:
    """Ladders a symbolic flag steps along (R12-1 item 2), as exact fractions.

    ``S0.*`` uses ladder A for ``ecutwfc`` and ladder B for ``k_grid``; every
    other stage the S2 ladders. ``dual`` and ``conv_thr`` exist only for S2.
    """
    s2 = protocol.get("stages.S2_frozen_geometry_ladders.ladders")
    s0 = "stages.S0_pristine_lattice"
    if stage.split(".")[0] == "S0":
        out = {
            "ecutwfc": protocol.get(f"{s0}.ladder_A_ecutwfc_ry"),
            "k_grid": protocol.get(f"{s0}.ladder_B_k_grid_n"),
        }
    else:
        out = {
            "ecutwfc": s2["ecutwfc_ry"],
            "k_grid": s2["k_grid_n"],
            "dual": s2["ecutrho_over_ecutwfc"],
            "conv_thr": s2["conv_thr_ry"],
        }
    return {k: [_frac(v) for v in vals] for k, vals in out.items()}


def _frac(value: Any) -> Fraction:
    return Fraction(_dec(value))


def base_values(
    graph: LockGraph, allowed: Sequence[str], stage: str, keys: Sequence[str]
) -> dict[str, Fraction]:
    """R12-1 item 1: one ``locked_values`` entry per key in the direct records.

    Refuses a missing key and records that disagree. ``S5.*`` reads
    ``LOCK-S2D.k`` only.
    """
    names = (
        [a for a in allowed if a == "LOCK-S2D.k"]
        if stage.startswith("S5.")
        else [a for a in allowed if a in graph]
    )
    out: dict[str, Fraction] = {}
    for key in keys:
        found = {
            _frac(graph[name][0]["locked_values"][key]["value"])
            for name in names
            if name in graph and key in graph[name][0]["locked_values"]
        }
        if len(found) != 1:
            raise ProtocolRefusal(
                f"{stage}: base value {key!r} is "
                f"{'missing' if not found else 'ambiguous'} in the direct "
                f"prerequisite records {names}"
            )
        out[key] = next(iter(found))
    return out


def expected_values(
    protocol: Protocol,
    *,
    stage: str,
    tag: str,
    supercell_n: int,
    graph: LockGraph,
    allowed: Sequence[str],
    keys: Sequence[str],
) -> dict[str, Fraction]:
    """The value launch derives for each of ``keys`` (R12-1), recomputed each time.

    ``tag`` is the tag that carries the settings. Keys a flag does not name
    equal the base values (the k rule applies only in S4).
    """
    flag = symbolic_flag(tag)
    name = flag[1] if flag else None
    is_s0 = stage.split(".")[0] == "S0"
    cache: dict[str, Fraction] = {}

    def base(key: str) -> Fraction:
        if key not in cache:
            cache[key] = base_values(graph, allowed, stage, [key])[key]
            if key == "k_grid" and stage.startswith("S4."):
                cache[key] = Fraction(k_for_n(int(cache[key]), supercell_n))
        return cache[key]

    out = {k: base(k) for k in keys if not (is_s0 and k == "ecutrho")}
    if is_s0 and "ecutrho" in keys:
        out["ecutrho"] = 8 * out["ecutwfc"]  # the S0 dual is the fixed 8
    if name is None:
        return out
    ladders = symbolic_ladders(protocol, stage)
    if name == "ecutwfcup":
        out["ecutwfc"] = ladder_successor(ladders["ecutwfc"], base("ecutwfc"))
        if "ecutrho" in keys:
            dual = 8 if is_s0 else base("ecutrho") / base("ecutwfc")
            out["ecutrho"] = dual * out["ecutwfc"]
    elif name == "dualup":
        dual = ladder_successor(ladders["dual"], base("ecutrho") / base("ecutwfc"))
        out["ecutrho"] = base("ecutwfc") * dual
    elif name == "convthrup":
        out["conv_thr"] = ladder_successor(ladders["conv_thr"], base("conv_thr"))
    else:  # kup; the S4 ``n3_kup`` base is already ``k_for_n(k_2, 3)``
        out["k_grid"] = ladder_successor(ladders["k_grid"], base("k_grid"))
    return out


def check_run_values(
    protocol: Protocol,
    *,
    stage: str,
    run_name: str,
    spec: Mapping[str, Any],
    geometry_id: str,
    supercell_n: int,
    record_derived_keys: Sequence[str],
    graph: LockGraph,
    allowed: Sequence[str],
) -> None:
    """Every rendered setting is a record value, a derived value, or protocol-fixed.

    Derived values are the closed set of R12-1; records never store them.
    """
    kind, tag = parse_run_name(stage, run_name)
    btag = base_tag(kind, tag)
    check_symbolic_allowed(stage, btag)
    whitelist = set(record_derived_keys)
    settings = spec["settings"]
    is_s0 = stage.split(".")[0] == "S0"
    flag = symbolic_flag(btag)
    if flag is not None:
        named = {"ecutwfcup": "ecutwfc", "kup": "k_grid"}.get(flag[1])
        if named is not None and named not in whitelist:
            raise ProtocolRefusal(f"{run_name}: flag {flag[1]!r} needs {named!r}")
    keys = [
        k
        for k in RENDER_KEYS
        if k in settings and k in whitelist and not (is_s0 and k == "ecutrho")
    ]
    expected = expected_values(
        protocol,
        stage=stage,
        tag=btag,
        supercell_n=supercell_n,
        graph=graph,
        allowed=allowed,
        keys=keys,
    )
    locked = locked_value_sets(graph, [a for a in allowed if a in graph])
    fixed = fixed_values(protocol)
    for key in RENDER_KEYS:
        if key not in settings:
            continue
        value = _frac(settings[key])
        if is_s0 and key == "ecutrho":
            if value != 8 * _frac(settings["ecutwfc"]):
                raise ProtocolRefusal(f"{run_name}: S0 ecutrho must be 8 x ecutwfc")
        elif key in expected:
            if value != expected[key]:
                raise ProtocolRefusal(
                    f"{run_name}: {key}={_dec(settings[key])} differs from the "
                    f"record-derived value {float(expected[key]):g} (tag {tag!r})"
                )
        elif _dec(settings[key]) not in fixed[key]:
            raise ProtocolRefusal(
                f"{run_name}: {key}={_dec(settings[key])} is neither whitelisted "
                "from a record nor a protocol-fixed value"
            )
    if "geometry" in whitelist:
        ids = {
            g["geometry_id"]
            for name in allowed
            if name in graph
            for g in graph[name][0]["geometries"]
            if g["supercell_n"] == supercell_n
        }
        if geometry_id not in ids:
            raise ProtocolRefusal(
                f"{run_name}: geometry {geometry_id} is not a geometries entry "
                "of a listed prerequisite record"
            )
    else:
        _check_constructed_geometry(protocol, run_name, spec, supercell_n, locked)


def locked_value_sets(
    graph: LockGraph, names: Sequence[str]
) -> dict[str, set[Decimal]]:
    found: dict[str, set[Decimal]] = {}
    for name in names:
        record = graph[name][0]
        for key, entry in record["locked_values"].items():
            found.setdefault(key, set()).add(_dec(entry["value"]))
    return found


def _check_constructed_geometry(
    protocol: Protocol,
    run_name: str,
    spec: Mapping[str, Any],
    supercell_n: int,
    locked: Mapping[str, set[Decimal]],
) -> None:
    geometry = spec["geometry"]
    if supercell_n == 0:
        start = _dec(
            protocol.get("stages.S0_pristine_lattice.starting_lattice_angstrom")
        )
        if geometry.get("cell_rows_angstrom") or _dec(geometry["a_angstrom"]) != start:
            raise ProtocolRefusal(
                f"{run_name}: S0 geometry must be the protocol starting lattice"
            )
        return
    construct = geometry.get("construct")
    if not isinstance(construct, Mapping):
        raise ProtocolRefusal(
            f"{run_name}: geometry is not record-derived and has no construction"
        )
    a0 = _dec(construct["a0_angstrom"])
    if a0 not in locked.get("a0_angstrom", set()):
        raise ProtocolRefusal(
            f"{run_name}: construction a0 is not a locked a0_angstrom"
        )
    seed = construct.get("seed")
    seeds = protocol.get("stages.S3_relaxation_ladders.perturbation.seeds")
    if seed is not None and seed not in seeds:
        raise ProtocolRefusal(f"{run_name}: perturbation seed {seed} is not in {seeds}")
    expected = build_nv_geometry(
        supercell_n, construct["a0_angstrom"], role=geometry["object"]["role"]
    )
    if seed is not None:
        expected = perturb_geometry(expected, seed, role=geometry["object"]["role"])
    if canonical_json(expected) != canonical_json(geometry["object"]):
        raise ProtocolRefusal(f"{run_name}: geometry differs from its construction")


# ---------------------------------------------------------------------------
# Specs, geometry and rendering
# ---------------------------------------------------------------------------


def s0_geometry_id(geometry: Mapping[str, Any]) -> str:
    """Interpretation (Tier R): hash of the S0 start/relaxed cell description."""
    return canonical_sha256(
        {
            "schema_version": 1,
            "supercell_n": 0,
            "a_angstrom": str(geometry["a_angstrom"]),
            "cell_rows_angstrom": [
                [str(x) for x in row] for row in geometry.get("cell_rows_angstrom", [])
            ],
        }
    )


def validate_spec(spec: Any) -> None:
    if not isinstance(spec, Mapping):
        raise ProtocolError("run spec: must be an object")
    extra = set(spec) - set(SPEC_FIELDS) - set(OPTIONAL_SPEC_FIELDS)
    missing = [f for f in SPEC_FIELDS if f not in spec]
    if extra or missing:
        raise ProtocolError(f"run spec: unknown {sorted(extra)} / missing {missing}")
    if spec["input_kind"] not in INPUT_KINDS:
        raise ProtocolError(f"run spec: input_kind must be one of {INPUT_KINDS}")
    settings = spec["settings"]
    if not isinstance(settings, Mapping) or not set(settings) <= set(RENDER_KEYS):
        raise ProtocolError(f"run spec: settings keys must be within {RENDER_KEYS}")
    for key in ("prefix", "outdir", "title"):
        if not isinstance(spec[key], str) or not spec[key]:
            raise ProtocolError(f"run spec.{key}: non-empty string required")
    if spec["input_kind"] == "gipaw" and spec.get("job") not in ("hyperfine", "efg"):
        raise ProtocolError("run spec: gipaw needs job hyperfine or efg")


def geometry_of(spec: Mapping[str, Any]) -> tuple[str, int, dict[str, Any] | None]:
    """``(geometry_id, supercell_n, defect geometry object or None)``."""
    geometry = spec["geometry"]
    if spec["input_kind"] == "s0":
        return s0_geometry_id(geometry), 0, None
    obj = geometry["object"]
    gid = validate_geometry(obj)
    return gid, int(obj["supercell_n"]), obj


def _number(value: Any) -> int | float:
    number = _dec(value)
    return int(number) if number == number.to_integral_value() else float(number)


def render_inputs(
    protocol: Protocol,
    spec: Mapping[str, Any],
    *,
    pins: Mapping[str, Mapping[str, Any]],
    pseudo_dir: str,
    species_constants: Mapping[str, Mapping[str, float]],
) -> dict[str, str]:
    """Re-render a run's input files from its spec (the launch-time recompute)."""
    validate_spec(spec)
    kind, s = spec["input_kind"], spec["settings"]
    common: dict[str, Any] = {
        "pins": pins,
        "pseudo_dir": pseudo_dir,
        "outdir": spec["outdir"],
        "prefix": spec["prefix"],
        "title": spec["title"],
    }
    if kind == "s0":
        geometry = spec["geometry"]
        rows = geometry.get("cell_rows_angstrom")
        return {
            "pw.in": render.render_s0_input(
                protocol,
                calculation=spec["calculation"],
                a_angstrom=float(_dec(geometry["a_angstrom"])),
                ecutwfc_ry=_number(s["ecutwfc"]),
                k_grid_n=int(_dec(s["k_grid"])),
                cell_rows_angstrom=[[float(_dec(x)) for x in r] for r in rows]
                if rows
                else None,
                **common,
            )
        }
    obj = spec["geometry"]["object"]
    if kind == "gipaw":
        return {
            "gipaw.in": render.render_gipaw_input(
                protocol,
                job=spec["job"],
                prefix=spec["prefix"],
                tmp_dir=spec["outdir"],
                species_constants=species_constants,
            )
        }
    args = {
        "ecutwfc_ry": _number(s["ecutwfc"]),
        "ecutrho_ry": _number(s["ecutrho"]),
        "conv_thr_ry": float(_dec(s["conv_thr"])),
        "k_grid_n": int(_dec(s["k_grid"])),
        **common,
    }
    if kind == "defect":
        return {
            "pw.in": render.render_defect_input(
                protocol,
                obj,
                calculation=spec["calculation"],
                symmetry_check=bool(spec.get("symmetry_check", False)),
                **args,
            )
        }
    return {
        "pw.in": render.render_state_check_input(protocol, obj, **args),
        "projwfc.in": render.render_projwfc_input(
            protocol, prefix=spec["prefix"], outdir=spec["outdir"]
        ),
    }


def rep_inputs_equal(partner: str, rep: str, *, geometry_from_rep: bool) -> bool:
    """Check 8: equal key for key but for location keys and a rep-relax geometry."""

    def normalise(text: str) -> list[str]:
        out: list[str] = []
        skipping = False
        for line in text.splitlines():
            key = line.split("=")[0].strip() if "=" in line else ""
            if key in _REP_EXCEPTION_KEYS:
                continue
            if geometry_from_rep and line.startswith(_GEOMETRY_HEADERS):
                skipping = True
                continue
            if skipping:
                if line.strip() == "":
                    skipping = False
                else:
                    continue
            out.append(line)
        return out

    return normalise(partner) == normalise(rep)


# ---------------------------------------------------------------------------
# Environment and run directories
# ---------------------------------------------------------------------------


@dataclass
class Environment:
    """Owner-supplied paths and hooks; no scientific defaults."""

    protocol: Protocol
    run_root: Path
    lock_dir: Path
    repo_root: Path
    pins: Mapping[str, Mapping[str, Any]]
    pseudo_dir: str
    executable_paths: Mapping[str, str]
    species_constants: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    gate_evidence: Mapping[str, str] = field(default_factory=dict)
    freeze_digest: Callable[[], str] = pip_freeze_digest
    mpi_launcher: str | None = None
    check_committed: bool = True

    @property
    def plan_dir(self) -> Path:
        return self.run_root / "plan"

    @property
    def ledger_path(self) -> Path:
        return self.run_root / "LEDGER.jsonl"

    def run_dir(self, stage: str, name: str) -> Path:
        return self.run_root / "runs" / stage / name

    def matrix_path(self, stage: str) -> Path:
        return self.plan_dir / "matrices" / f"{stage}.json"


def write_sums(directory: Path) -> str:
    """Write ``SHA256SUMS`` for every file but itself; return its digest."""
    lines = [
        f"{sha256_file(p)}  {p.name}\n"
        for p in sorted(directory.iterdir())
        if p.is_file() and p.name != "SHA256SUMS"
    ]
    (directory / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
    return sha256_file(directory / "SHA256SUMS")


def verify_sums(directory: Path) -> None:
    sums = directory / "SHA256SUMS"
    if not sums.is_file():
        raise ProtocolRefusal(f"{directory}: SHA256SUMS is missing")
    listed: dict[str, str] = {}
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        listed[name] = digest
    actual = {
        p.name for p in directory.iterdir() if p.is_file() and p.name != "SHA256SUMS"
    }
    # Outputs of an earlier launch may sit beside the inputs; only the rendered
    # set is bound by SHA256SUMS, so extra files are ignored but listed ones
    # must match.
    for name, digest in listed.items():
        if name not in actual:
            raise ProtocolRefusal(f"{directory}: listed file {name} is missing")
        if sha256_file(directory / name) != digest:
            raise ProtocolRefusal(f"{directory}: {name} differs from SHA256SUMS")


def _plan_executables_for(
    plan: Mapping[str, Any], roles: Sequence[str]
) -> dict[str, Any]:
    out = {}
    for role in roles:
        if role not in plan["executables"]:
            raise ProtocolRefusal(f"plan: executable role {role!r} is not pinned")
        out[role] = dict(plan["executables"][role])
    return out


def _elements(protocol: Protocol, kind: str) -> list[str]:
    if kind == "s0":
        return ["C"]
    return list(protocol.get("defect_stage_fixed.geometry_keys.species_order"))


def render_submatrix(
    env: Environment,
    plan: Mapping[str, Any],
    plan_sha256: str,
    stage: str,
    specs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Write run directories and the sub-matrix object; return the matrix object.

    ``specs`` must cover every run of the stage that the owner wants to launch
    (any subset of the enumerated names). Refuses unenumerated names.
    """
    entry = _plan_stage(plan, stage)
    unit = plan_units(env.protocol)[plan["plan_unit"]]
    graph = verify_lock_graph(
        env.protocol,
        env.lock_dir,
        sorted(
            {
                *entry["allowed_prerequisites"],
                *(p["lock_name"] for p in plan["prerequisites"]),
            }
        ),
        expected_hashes={
            p["lock_name"]: p["lock_sha256"] for p in plan["prerequisites"]
        },
    )
    runs: list[dict[str, Any]] = []
    staged: list[tuple[Path, Mapping[str, Any], dict[str, str], dict[str, Any]]] = []
    for spec in sorted(specs, key=lambda s: s["name"]):
        validate_spec(spec)
        name = spec["name"]
        if name not in entry["run_names"]:
            raise ProtocolRefusal(
                f"{name}: not enumerated in the plan sub-matrix {stage}"
            )
        kind, _ = parse_run_name(stage, name)
        gid, size, _obj = geometry_of(spec)
        inputs = render_inputs(
            env.protocol,
            spec,
            pins=env.pins,
            pseudo_dir=env.pseudo_dir,
            species_constants=env.species_constants,
        )
        resources = select_resources(plan["resources"], kind, size)
        if size not in unit.supercell_n:
            raise ProtocolRefusal(
                f"{name}: supercell_n {size} is outside the unit {unit.supercell_n}"
            )
        check_run_values(
            env.protocol,
            stage=stage,
            run_name=name,
            spec=spec,
            geometry_id=gid,
            supercell_n=size,
            record_derived_keys=entry["record_derived_keys"],
            graph=graph,
            allowed=entry["allowed_prerequisites"],
        )
        roles = [role for role, _file in STEPS[spec["input_kind"]]]
        upf = verify_upf_pins(
            env.pins, env.pseudo_dir, _elements(env.protocol, spec["input_kind"])
        )
        run = {
            "name": name,
            "geometry_id": gid,
            "supercell_n": size,
            "rendered_inputs": {k: sha256_bytes(v.encode()) for k, v in inputs.items()},
            "upf_sha256": upf,
            "executables": _plan_executables_for(plan, roles),
            "resources": {
                k: resources[k]
                for k in (
                    "mpi_ranks",
                    "omp_threads",
                    "scratch_dir",
                    "wall_time_seconds",
                )
            },
        }
        runs.append(run)
        staged.append((env.run_dir(stage, name), spec, inputs, run))
    matrix = {
        "schema_version": 1,
        "protocol_record": env.protocol.record,
        "protocol_yaml_sha256": env.protocol.yaml_sha256,
        "stage_plan_sha256": plan_sha256,
        "stage": stage,
        "prerequisites": record_hashes(graph, entry["allowed_prerequisites"]),
        "runs": runs,
    }
    matrix_sha = validate_matrix_object(matrix, env.protocol)
    for directory, spec, inputs, run in staged:
        _write_run_dir(
            env, plan, plan_sha256, stage, matrix_sha, directory, spec, inputs, run
        )
    path = env.matrix_path(stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(matrix) + b"\n")
    return matrix


def _write_run_dir(
    env: Environment,
    plan: Mapping[str, Any],
    plan_sha256: str,
    stage: str,
    matrix_sha: str,
    directory: Path,
    spec: Mapping[str, Any],
    inputs: Mapping[str, str],
    run: Mapping[str, Any],
) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    _, _, obj = geometry_of(spec)
    stored = json.loads(json.dumps(spec))
    if obj is not None:
        stored["geometry"] = {
            k: v for k, v in stored["geometry"].items() if k != "object"
        }
        (directory / "geometry.json").write_bytes(canonical_json(obj) + b"\n")
    (directory / "run_spec.json").write_text(
        json.dumps(stored, sort_keys=True, indent=1) + "\n", encoding="utf-8"
    )
    for filename, text in inputs.items():
        (directory / filename).write_text(text, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "record": MANIFEST_RECORD,
        "run_name": run["name"],
        "stage": stage,
        "geometry_id": run["geometry_id"],
        "parent_geometry_id": obj["parent_geometry_id"] if obj else "none",
        "executables": run["executables"],
        "upf_sha256": run["upf_sha256"],
        "rendered_inputs": run["rendered_inputs"],
        "protocol_record": env.protocol.record,
        "protocol_yaml_sha256": env.protocol.yaml_sha256,
        "matrix_sha256": matrix_sha,
        "stage_plan_sha256": plan_sha256,
        "resources": run["resources"],
    }
    (directory / "manifest.json").write_bytes(canonical_json(manifest) + b"\n")
    write_sums(directory)


def load_run_spec(directory: Path) -> dict[str, Any]:
    spec = json.loads((directory / "run_spec.json").read_text(encoding="utf-8"))
    geometry = directory / "geometry.json"
    if geometry.is_file():
        spec["geometry"]["object"] = json.loads(geometry.read_text(encoding="utf-8"))
    return spec


def verify_manifest(
    directory: Path, matrix_sha: str, plan_sha: str, run: Mapping[str, Any]
) -> None:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (
        manifest.get("matrix_sha256") != matrix_sha
        or manifest.get("stage_plan_sha256") != plan_sha
        or manifest.get("run_name") != run["name"]
        or manifest.get("rendered_inputs") != run["rendered_inputs"]
        or manifest.get("executables") != run["executables"]
        or manifest.get("upf_sha256") != run["upf_sha256"]
        or manifest.get("resources") != run["resources"]
        or manifest.get("geometry_id") != run["geometry_id"]
    ):
        raise ProtocolRefusal(f"{run['name']}: manifest.json differs from the matrix")


# ---------------------------------------------------------------------------
# Launch checks
# ---------------------------------------------------------------------------


def _plan_stage(plan: Mapping[str, Any], stage: str) -> Mapping[str, Any]:
    for entry in plan["submatrices"]:
        if entry["stage"] == stage:
            return entry
    raise ProtocolRefusal(f"stage {stage!r} is not in the stage plan")


def load_plan(env: Environment) -> tuple[dict[str, Any], str]:
    plan = load_json_record(env.plan_dir / "STAGE_PLAN.json", "stage plan")
    return plan, validate_stage_plan(plan, env.protocol)


def verify_environment(env: Environment, plan: Mapping[str, Any]) -> None:
    """Launch checks 3 (hashes), 4 (renderer) and the gate evidence of check 5."""
    sources = [s["path"] for s in plan["renderer"]["sources"]]
    identity = compute_renderer_identity(
        env.repo_root,
        sources,
        dependency_freeze_sha256=env.freeze_digest(),
        check_committed=env.check_committed,
    )
    if identity != plan["renderer"]:
        raise ProtocolRefusal("renderer identity differs from the plan (hash mismatch)")
    actual = resolve_pinned_executables({r: p for r, p in env.executable_paths.items()})
    for role, entry in plan["executables"].items():
        if actual.get(role) != entry:
            raise ProtocolRefusal(f"executable {role!r} differs from the plan (drift)")
    elements = sorted(plan["upf_sha256"])
    if verify_upf_pins(env.pins, env.pseudo_dir, elements) != plan["upf_sha256"]:
        raise ProtocolRefusal("UPF hashes differ from the plan (drift)")
    for gate in plan["gates"]:
        path = env.gate_evidence.get(gate["name"])
        if path is None or not Path(path).is_file():
            raise ProtocolRefusal(f"gate {gate['name']!r}: evidence is missing")
        if sha256_file(path) != gate["evidence_sha256"]:
            raise ProtocolRefusal(f"gate {gate['name']!r}: evidence hash mismatch")


@dataclass(frozen=True)
class PreparedRun:
    name: str
    directory: Path
    matrix_sha256: str
    steps: tuple[tuple[str, str], ...]
    resources: Mapping[str, Any]
    executables: Mapping[str, Mapping[str, str]]


def _check_predecessors(stage: str, allowed: Sequence[str], graph: LockGraph) -> None:
    restart = _RESTART_STAGE.fullmatch(stage)
    if restart:
        base, k = restart.group(1), int(restart.group(2))
        expected = f"LOCK-{base}.relax" if k == 1 else f"LOCK-{base}.restart{k - 1}"
        found = [a for a in allowed if _RELAX_PRED.fullmatch(a)]
        if found != [expected]:
            raise ProtocolRefusal(f"{stage}: wrong restart predecessor {found}")
        if graph[expected][0]["verdict"] != "relax_not_converged":
            raise ProtocolRefusal(
                f"{stage}: restart needs verdict relax_not_converged on {expected}"
            )
        return
    dependent = _DEPENDENT_STAGE.fullmatch(stage)
    preds = [a for a in allowed if _RELAX_PRED.fullmatch(a)]
    if dependent and (preds or dependent.group(2)):
        base, k = dependent.group(1), dependent.group(2)
        expected = f"LOCK-{base}.restart{k}" if k else f"LOCK-{base}.relax"
        if preds != [expected]:
            raise ProtocolRefusal(
                f"{stage}: dependent predecessor {preds} is not {[expected]}"
            )
        if graph[expected][0]["verdict"] != "locked":
            raise ProtocolRefusal(f"{stage}: predecessor {expected} is not locked")


def check_launch(
    env: Environment,
    stage: str,
    run_names: Sequence[str],
    *,
    ledger: LockedLedger | None,
    verify_env: bool = True,
) -> tuple[dict[str, Any], str, list[PreparedRun]]:
    """All NV-14 and stage-plan launch checks; raises ``ProtocolRefusal``.

    Returns ``(plan, stage_plan_sha256, prepared runs)``. When ``ledger`` is
    given its replay and cap checks run as well (it must hold the flock).
    """
    if not run_names or len(set(run_names)) != len(run_names):
        raise ProtocolRefusal("launch: explicit, unique --run names are required")
    plan, plan_sha = load_plan(env)
    review = load_json_record(env.plan_dir / "REVIEW.json", "REVIEW.json")
    authorization = load_json_record(
        env.plan_dir / "AUTHORIZATION.json", "AUTHORIZATION.json"
    )
    check_review_and_authorization(plan, plan_sha, review, authorization)
    entry = _plan_stage(plan, stage)
    for name in run_names:
        if name not in entry["run_names"]:
            raise ProtocolRefusal(f"{name}: run name is not enumerated in {stage}")
    _check_pairs_together(stage, run_names, entry["run_names"])
    if verify_env:
        verify_environment(env, plan)
    unit = plan_units(env.protocol)[plan["plan_unit"]]
    matrix = load_json_record(env.matrix_path(stage), "matrix")
    matrix_sha = validate_matrix_object(matrix, env.protocol)
    if matrix["stage"] != stage or matrix["stage_plan_sha256"] != plan_sha:
        raise ProtocolRefusal(f"{stage}: matrix does not name this stage plan")
    allowed = entry["allowed_prerequisites"]
    if [p["lock_name"] for p in matrix["prerequisites"]] != allowed:
        raise ProtocolRefusal(f"{stage}: matrix prerequisites differ from the plan")
    plan_prereq = {p["lock_name"]: p["lock_sha256"] for p in plan["prerequisites"]}
    graph = verify_lock_graph(
        env.protocol,
        env.lock_dir,
        sorted({*allowed, *plan_prereq}),
        expected_hashes={
            **plan_prereq,
            **{p["lock_name"]: p["lock_sha256"] for p in matrix["prerequisites"]},
        },
    )
    _check_predecessors(stage, allowed, graph)
    by_name = {r["name"]: r for r in matrix["runs"]}
    prepared: list[PreparedRun] = []
    rendered: dict[str, dict[str, str]] = {}
    for name in run_names:
        run = by_name.get(name)
        if run is None:
            raise ProtocolRefusal(f"{name}: not in the matrix of {stage}")
        directory = env.run_dir(stage, name)
        verify_sums(directory)
        verify_manifest(directory, matrix_sha, plan_sha, run)
        spec = load_run_spec(directory)
        if spec["name"] != name:
            raise ProtocolRefusal(f"{name}: run spec names {spec['name']!r}")
        kind, _tag = parse_run_name(stage, name)
        gid, size, _obj = geometry_of(spec)
        if gid != run["geometry_id"] or size != run["supercell_n"]:
            raise ProtocolRefusal(f"{name}: geometry differs from the matrix")
        if size not in unit.supercell_n:
            raise ProtocolRefusal(
                f"{name}: supercell_n {size} is outside the unit {unit.supercell_n}"
            )
        resources = select_resources(plan["resources"], kind, size)
        if run["resources"] != {
            k: resources[k]
            for k in ("mpi_ranks", "omp_threads", "scratch_dir", "wall_time_seconds")
        }:
            raise ProtocolRefusal(f"{name}: resources differ from the plan entry")
        if not spec["outdir"].startswith(resources["scratch_dir"].rstrip("/") + "/"):
            raise ProtocolRefusal(f"{name}: outdir is outside the plan scratch_dir")
        roles = [role for role, _file in STEPS[spec["input_kind"]]]
        if run["executables"] != _plan_executables_for(plan, roles):
            raise ProtocolRefusal(f"{name}: executables differ from the plan")
        if run["upf_sha256"] != {
            e: plan["upf_sha256"].get(e)
            for e in _elements(env.protocol, spec["input_kind"])
        }:
            raise ProtocolRefusal(f"{name}: UPF hashes differ from the plan")
        inputs = render_inputs(
            env.protocol,
            spec,
            pins=env.pins,
            pseudo_dir=env.pseudo_dir,
            species_constants=env.species_constants,
        )
        if {k: sha256_bytes(v.encode()) for k, v in inputs.items()} != run[
            "rendered_inputs"
        ]:
            raise ProtocolRefusal(f"{name}: recomputed inputs differ from the matrix")
        for filename, digest in run["rendered_inputs"].items():
            if sha256_file(directory / filename) != digest:
                raise ProtocolRefusal(f"{name}: {filename} was modified")
        check_run_values(
            env.protocol,
            stage=stage,
            run_name=name,
            spec=spec,
            geometry_id=gid,
            supercell_n=size,
            record_derived_keys=entry["record_derived_keys"],
            graph=graph,
            allowed=allowed,
        )
        rendered[name] = inputs
        prepared.append(
            PreparedRun(
                name,
                directory,
                matrix_sha,
                STEPS[spec["input_kind"]],
                run["resources"],
                run["executables"],
            )
        )
    _check_rep_partners(env, stage, entry, matrix, run_names, rendered)
    if ledger is not None:
        replayed = ledger.started_names() & set(run_names)
        if replayed:
            raise ProtocolRefusal(f"replay: {sorted(replayed)} already launched")
        used = ledger.starts_for_plan(plan_sha)
        if used + len(run_names) > plan["max_total_runs"]:
            raise ProtocolRefusal(
                f"cap: {used} launched + {len(run_names)} requested exceeds "
                f"max_total_runs {plan['max_total_runs']}"
            )
    return plan, plan_sha, prepared


def paired_runs(stage: str, name: str, enumerated: Sequence[str]) -> set[str]:
    """Runs that must be launched in the same invocation as ``name`` (check 9).

    A ``rep`` run and its partner; ``scf``/``gipaw`` ``n3_kup`` and the ``n3``
    run of the same kind (interpretation: same kind, as the force comparison
    is per kind).
    """
    kind, tag = parse_run_name(stage, name)
    out: set[str] = set()
    if kind == REP_KIND:
        partner_kind, _, partner_tag = tag.partition("_")
        out.add(f"{stage}.{partner_kind}.{partner_tag}")
    elif f"{stage}.{REP_KIND}.{kind}_{tag}" in enumerated:
        out.add(f"{stage}.{REP_KIND}.{kind}_{tag}")
    if kind in ("scf", "gipaw") and tag in ("n3", "n3_kup"):
        other = "n3_kup" if tag == "n3" else "n3"
        candidate = f"{stage}.{kind}.{other}"
        if tag == "n3_kup" or candidate in enumerated:
            out.add(candidate)
    return out


def _check_pairs_together(
    stage: str, run_names: Sequence[str], enumerated: Sequence[str]
) -> None:
    named = set(run_names)
    for name in run_names:
        missing = sorted(paired_runs(stage, name, enumerated) - named)
        if missing:
            raise ProtocolRefusal(
                f"{name}: pair member(s) {missing} must be named in the same launch"
            )


def _check_rep_partners(
    env: Environment,
    stage: str,
    entry: Mapping[str, Any],
    matrix: Mapping[str, Any],
    run_names: Sequence[str],
    rendered: Mapping[str, Mapping[str, str]],
) -> None:
    """Launch checks 2 (partner size) and 8 (input identity) for ``rep`` runs."""
    by_name = {r["name"]: r for r in matrix["runs"]}
    for name in run_names:
        kind, tag = parse_run_name(stage, name)
        if kind != REP_KIND:
            continue
        partner_kind, _, partner_tag = tag.partition("_")
        partner = f"{stage}.{partner_kind}.{partner_tag}"
        if partner not in by_name:
            raise ProtocolRefusal(f"{name}: partner {partner} is not in the matrix")
        if by_name[partner]["supercell_n"] != by_name[name]["supercell_n"]:
            raise ProtocolRefusal(
                f"{name}: supercell_n differs from its partner {partner}"
            )
        if partner not in rendered:
            raise ProtocolRefusal(f"{name}: partner {partner} was not checked")
        if set(rendered[partner]) != set(rendered[name]):
            raise ProtocolRefusal(f"{name}: rep input files differ from its partner")
        geometry_from_rep = partner_kind in ("scf", "gipaw", "zfs")
        for filename, text in rendered[name].items():
            if not rep_inputs_equal(
                rendered[partner][filename], text, geometry_from_rep=geometry_from_rep
            ):
                raise ProtocolRefusal(
                    f"{name}: rep input differs from its partner outside the R10-1 "
                    "exceptions"
                )


def render_plan(
    env: Environment,
    unit_name: str,
    *,
    resources: Sequence[Mapping[str, Any]],
    max_total_runs: int,
    renderer_sources: Sequence[str],
) -> tuple[dict[str, Any], str]:
    """Build and validate the ``StagePlan`` from owner-supplied values; write it.

    Prerequisite locks come from the store (graph-walked), gate evidence and
    executable/UPF hashes are recomputed here. Nothing is defaulted.
    """
    unit = plan_units(env.protocol)[unit_name]
    graph = verify_lock_graph(env.protocol, env.lock_dir, list(unit.prerequisites))
    gates = []
    for name in unit.gates:
        path = env.gate_evidence.get(name)
        if path is None or not Path(path).is_file():
            raise ProtocolRefusal(f"gate {name!r}: evidence is missing")
        gates.append({"name": name, "evidence_sha256": sha256_file(path)})
    elements = ["C", *_elements(env.protocol, "defect")]
    plan = build_stage_plan(
        env.protocol,
        unit_name,
        prerequisites=record_hashes(graph, unit.prerequisites),
        gates=gates,
        renderer=compute_renderer_identity(
            env.repo_root,
            renderer_sources,
            dependency_freeze_sha256=env.freeze_digest(),
            check_committed=env.check_committed,
        ),
        executables=resolve_pinned_executables(dict(env.executable_paths)),
        upf_sha256=verify_upf_pins(env.pins, env.pseudo_dir, elements),
        resources=resources,
        max_total_runs=max_total_runs,
    )
    sha = validate_stage_plan(plan, env.protocol)
    path = env.plan_dir / "STAGE_PLAN.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ProtocolRefusal(f"{path}: a stage plan already exists")
    path.write_bytes(canonical_json(plan) + b"\n")
    return plan, sha


# ---------------------------------------------------------------------------
# Commands and the launcher
# ---------------------------------------------------------------------------

Runner = Callable[[list[str], Path, dict[str, str], int, Path], int]


def build_commands(env: Environment, run: PreparedRun) -> list[list[str]]:
    ranks = int(run.resources["mpi_ranks"])
    commands = []
    for role, filename in run.steps:
        argv = [run.executables[role]["path"], "-in", filename]
        if ranks > 1:
            if env.mpi_launcher is None:
                raise ProtocolRefusal(f"{run.name}: mpi_ranks > 1 needs --mpi-launcher")
            argv = [env.mpi_launcher, "-np", str(ranks), *argv]
        commands.append(argv)
    return commands


def subprocess_runner(
    argv: list[str],
    cwd: Path,
    env_vars: dict[str, str],
    timeout: int,
    stdout_path: Path,
) -> int:
    """Run one command, no shell, no retry; signals are recorded as ``-N``."""
    with stdout_path.open("wb") as handle:
        process = subprocess.Popen(  # noqa: S603 - owner-pinned argv, no shell
            argv, cwd=cwd, env=env_vars, stdout=handle, stderr=subprocess.STDOUT
        )
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            return -9


def dry_run(
    env: Environment, stage: str, run_names: Sequence[str]
) -> list[tuple[str, list[list[str]]]]:
    """Checks that do not touch the ledger, then the commands that would run."""
    _plan, _sha, prepared = check_launch(env, stage, run_names, ledger=None)
    return [(run.name, build_commands(env, run)) for run in prepared]


def launch(
    env: Environment,
    stage: str,
    run_names: Sequence[str],
    *,
    execute: bool,
    runner: Runner = subprocess_runner,
) -> list[dict[str, Any]]:
    """Fail-closed launch: every check, then ledger-before-process, in order."""
    if not execute:
        raise ProtocolRefusal("launch: --execute is required")
    results: list[dict[str, Any]] = []
    with LockedLedger(env.ledger_path) as ledger:
        plan, plan_sha, prepared = check_launch(env, stage, run_names, ledger=ledger)
        commands = {run.name: build_commands(env, run) for run in prepared}
        prerequisites = list(
            json.loads(env.matrix_path(stage).read_text())["prerequisites"]
        )
        for run in prepared:
            ledger.append_start(
                stage_plan_sha256=plan_sha,
                matrix_sha256=run.matrix_sha256,
                prerequisites=prerequisites,
                run_name=run.name,
            )
            exit_code = 0
            variables = {"OMP_NUM_THREADS": str(run.resources["omp_threads"])}
            for argv, (_role, filename) in zip(
                commands[run.name], run.steps, strict=True
            ):
                exit_code = runner(
                    argv,
                    run.directory,
                    variables,
                    int(run.resources["wall_time_seconds"]),
                    run.directory / f"{filename}.out",
                )
                if exit_code != 0:
                    break
            ledger.append_end(
                stage_plan_sha256=plan_sha,
                matrix_sha256=run.matrix_sha256,
                run_name=run.name,
                exit_code=exit_code,
            )
            results.append({"run_name": run.name, "exit_code": exit_code})
    return results
