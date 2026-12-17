"""Offline matrix expansion and the closed ``StagePlan`` schema for the NV- pilot.

Implements item 3 of the Tier M work package in
``docs/qe04_nv_pilot_tier_h_protocol.md`` (QE-04-NV-PILOT-PROTOCOL-v0.2,
"Sequential matrices and step records" and "Stage-level authorization").

Nothing here runs DFT, writes a lock/review/authorization, fills a
``DATA_SLOT`` or chooses a scientific value. Every ladder rung comes from the
protocol YAML. Pieces the protocol does not yet determine are listed in
``UNRESOLVED`` and make expansion refuse (naming them) unless the caller opts
into a partial view; a ``StagePlan`` is never built from a partial expansion.
Revision 10 rulings R10-1 (``rep`` rank-count reruns, ``role`` in ``resources``)
and R10-2 (S4 ``n = 3`` ``n3_kup`` check) are implemented; ``UNRESOLVED`` is
empty.
"""

from __future__ import annotations

import platform
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from spinham_ml.dft_backends.qe_protocol import (
    EXECUTABLE_ROLES,
    RESOURCE_FIELDS,
    RUN_NAME,
    STAGE_PLAN_RECORD,
    Protocol,
    ProtocolError,
    ProtocolRefusal,
    _abs_posix,
    _closed,
    _hash,
    _int,
    _sorted_by,
    _str,
    canonical_sha256,
    decimal_string,
    parse_run_name,
    sha256_bytes,
    sha256_file,
)

RECORD_DERIVED_KEYS = (
    "geometry",
    "ecutwfc",
    "ecutrho",
    "conv_thr",
    "k_grid",
    "forc_conv_thr",
)
STAGE_PLAN_FIELDS = (
    "schema_version",
    "record",
    "protocol_record",
    "protocol_yaml_sha256",
    "plan_unit",
    "prerequisites",
    "gates",
    "renderer",
    "executables",
    "upf_sha256",
    "resources",
    "submatrices",
    "max_total_runs",
)
RESTART_COUNT = 2
RESOURCE_ROLES = ("primary", "rep")
REP_KIND = "rep"
CLOSURE_ITERATIONS = (1, 2)
STRAIN_SERIES = ("xx", "yy", "zz", "xz", "yz", "xy")
N4_UNITS = frozenset({"S4.n4", "S5.n4", "S7b"})

# Pieces of a plan unit that the protocol text does not yet determine. Each
# entry names the sub-matrix and the open question; expansion refuses while a
# unit has any. They are a Tier H ruling, not a Tier M default. Empty since
# protocol revision 10 (R10-1, R10-2).
UNRESOLVED: dict[str, tuple[str, ...]] = {}


# ---------------------------------------------------------------------------
# Plan units
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanUnit:
    name: str
    stage_tokens: tuple[str, ...]
    supercell_n: tuple[int, ...]
    prerequisites: tuple[str, ...]
    gates: tuple[str, ...]


def stage_matches(stage: str, token: str) -> bool:
    """A stage belongs to a token when equal to it or starting with ``token.``."""
    return stage == token or stage.startswith(token + ".")


def plan_units(protocol: Protocol) -> dict[str, PlanUnit]:
    table = protocol.get("authorization.plan_units")
    if not isinstance(table, Mapping):
        raise ProtocolError("authorization.plan_units: must be a mapping")
    units: dict[str, PlanUnit] = {}
    for name, entry in table.items():
        sizes = entry["supercell_n"]
        units[name] = PlanUnit(
            name=name,
            stage_tokens=tuple(entry["stage_tokens"]),
            supercell_n=tuple(sizes) if isinstance(sizes, list) else (),
            prerequisites=tuple(entry["prerequisites"]),
            gates=tuple(entry["gates"]),
        )
    return units


def unit_for_stage(protocol: Protocol, stage: str) -> PlanUnit:
    """The unique plan unit that covers ``stage``; refuse if none or several."""
    found = [
        unit
        for unit in plan_units(protocol).values()
        if any(stage_matches(stage, token) for token in unit.stage_tokens)
    ]
    if len(found) != 1:
        raise ProtocolRefusal(
            f"stage {stage!r}: belongs to {len(found)} plan units "
            f"({[u.name for u in found]}); exactly one is required"
        )
    return found[0]


def _record_stage(lock_name: str) -> str:
    if not lock_name.startswith("LOCK-"):
        raise ProtocolError(f"{lock_name!r}: not a lock record name")
    return lock_name[len("LOCK-") :]


# ---------------------------------------------------------------------------
# Sub-matrix enumeration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SubMatrix:
    stage: str
    run_names: tuple[str, ...]
    allowed_prerequisites: tuple[str, ...]
    record_derived_keys: tuple[str, ...]
    optional: bool
    sizes: tuple[int, ...]  # supercell_n values used; not part of the plan object
    # supercell_n values that hold ``rep`` runs; not part of the plan object
    rep_sizes: tuple[int, ...] = ()

    def as_plan_entry(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "run_names": list(self.run_names),
            "allowed_prerequisites": list(self.allowed_prerequisites),
            "record_derived_keys": list(self.record_derived_keys),
            "optional": self.optional,
        }


def _sub(
    stage: str,
    kinds: Sequence[str],
    tags: Sequence[str],
    prerequisites: Sequence[str],
    keys: Sequence[str],
    sizes: Sequence[int],
    *,
    optional: bool = False,
    extra: Sequence[str] = (),
    rep_sizes: Sequence[int] = (),
) -> SubMatrix:
    """``extra`` holds additional ``<kind>.<tag>`` runs outside the product."""
    for key in keys:
        if key not in RECORD_DERIVED_KEYS:
            raise ProtocolError(f"{stage}: record-derived key {key!r} is not allowed")
    names = sorted(
        [f"{stage}.{kind}.{tag}" for kind in kinds for tag in tags]
        + [f"{stage}.{item}" for item in extra]
    )
    for name in names:
        kind, tag = parse_run_name(stage, name)
        check_symbolic_allowed(stage, base_tag(kind, tag))
    if len(set(names)) != len(names):
        raise ProtocolError(f"{stage}: duplicate run names")
    return SubMatrix(
        stage=stage,
        run_names=tuple(names),
        allowed_prerequisites=tuple(sorted(set(prerequisites))),
        record_derived_keys=tuple(sorted(set(keys))),
        optional=optional,
        sizes=tuple(sorted(set(sizes))),
        rep_sizes=tuple(sorted(set(rep_sizes))),
    )


def _relax_chain(
    base: str,
    stage_prerequisites: Sequence[str],
    relax_tags: Sequence[str],
    relax_keys: Sequence[str],
    dependents: Mapping[str, tuple[Sequence[str], Sequence[str], Sequence[str]]],
    sizes: Sequence[int],
    extras: Mapping[str, tuple[Sequence[str], Sequence[int]]] | None = None,
) -> list[SubMatrix]:
    """Relaxation, its restarts, and per-predecessor dependents.

    ``dependents`` maps a matrix suffix to ``(kinds, tags, keys)``. Dependents
    of ``<base>.relax`` are ``<base>.<suffix>``; those of restart ``k`` are
    ``<base>.restart<k>.<suffix>`` and are optional (protocol "Restarts and
    iterations"). ``extras`` maps ``"relax"`` or a dependent suffix to
    ``(extra <kind>.<tag> names, rep sizes)`` added at every index (R11-1):
    the ``"relax"`` extras to ``<base>.relax`` and each ``<base>.restart<k>``,
    each dependent-suffix extra to ``<prefix>.<suffix>`` for the first pass and
    every restart (R10-1 ``rep`` runs, R10-2 ``n3_kup`` runs). Suffixes
    without an entry (such as ``state``) get none.
    """
    extras = extras or {}
    relax_extra, relax_rep = extras.get("relax", ((), ()))
    out = [
        _sub(
            f"{base}.relax",
            ("relax",),
            relax_tags,
            stage_prerequisites,
            relax_keys,
            sizes,
            extra=relax_extra,
            rep_sizes=relax_rep,
        )
    ]
    predecessor = f"LOCK-{base}.relax"
    restart_names: list[tuple[str, str]] = [(f"{base}.relax", predecessor)]
    for k in range(1, RESTART_COUNT + 1):
        stage = f"{base}.restart{k}"
        out.append(
            _sub(
                stage,
                ("relax",),
                relax_tags,
                [*stage_prerequisites, predecessor],
                relax_keys,
                sizes,
                optional=True,
                extra=relax_extra,
                rep_sizes=relax_rep,
            )
        )
        predecessor = f"LOCK-{stage}"
        restart_names.append((stage, predecessor))
    for index, (_matrix, record) in enumerate(restart_names):
        prefix = base if index == 0 else f"{base}.restart{index}"
        for suffix, (kinds, tags, keys) in dependents.items():
            extra, rep_sizes = extras.get(suffix, ((), ()))
            out.append(
                _sub(
                    f"{prefix}.{suffix}",
                    kinds,
                    tags,
                    [*stage_prerequisites, record],
                    keys,
                    sizes,
                    optional=index > 0,
                    extra=extra,
                    rep_sizes=rep_sizes,
                )
            )
    return out


def _ladder(protocol: Protocol, dotted: str) -> list[Any]:
    value = protocol.get(dotted)
    if not isinstance(value, list) or not value:
        raise ProtocolRefusal(f"{dotted}: must be a non-empty ladder")
    return value


def _rung(value: Any) -> str:
    """Tag value for a ladder rung: no underscores, canonical text (``3e-4``)."""
    if isinstance(value, bool):
        raise ProtocolError("ladder rung must not be boolean")
    number = Decimal(repr(value)) if isinstance(value, float) else Decimal(value)
    number = number.normalize()
    if abs(number) < 1 and number != 0:
        return format(number, "e")
    return format(number, "f")


def _strain_tag(series: str, value: Any) -> str:
    number = Decimal(str(value))
    magnitude = decimal_string(abs(number))
    sign = "p" if number > 0 else "m"
    return f"eps{series}{sign}{magnitude}"


S2_STEPS = (
    ("ecutwfc", "ecutwfc_ry", "ecutwfc", (), ("geometry",)),
    ("dual", "ecutrho_over_ecutwfc", "dual", ("ecutwfc",), ("geometry", "ecutwfc")),
    (
        "convthr",
        "conv_thr_ry",
        "convthr",
        ("ecutwfc", "ecutrho"),
        ("geometry", "ecutwfc", "ecutrho"),
    ),
    (
        "k",
        "k_grid_n",
        "k",
        ("ecutwfc", "ecutrho", "conv_thr"),
        ("geometry", "ecutwfc", "ecutrho", "conv_thr"),
    ),
)
FULL_SETTING_KEYS = ("geometry", "ecutwfc", "ecutrho", "conv_thr", "k_grid")


def _ladder_steps(
    protocol: Protocol,
    prefix: str,
    stage_prerequisites: Sequence[str],
    kinds: Sequence[str],
) -> list[SubMatrix]:
    """The four one-parameter-at-a-time S2/S2D steps on a frozen geometry."""
    out: list[SubMatrix] = []
    previous: str | None = None
    for step, ladder_key, tag_name, _locked, keys in S2_STEPS:
        rungs = _ladder(
            protocol, f"stages.S2_frozen_geometry_ladders.ladders.{ladder_key}"
        )
        tags = [f"{tag_name}{_rung(r)}" for r in rungs]
        prerequisites = list(stage_prerequisites)
        if previous is not None:
            prerequisites.append(previous)
        out.append(_sub(f"{prefix}.{step}", kinds, tags, prerequisites, keys, (2,)))
        previous = f"LOCK-{prefix}.{step}"
    return out


def _expand_s0(protocol: Protocol) -> list[SubMatrix]:
    ladder_a = _ladder(protocol, "stages.S0_pristine_lattice.ladder_A_ecutwfc_ry")
    ladder_b = _ladder(protocol, "stages.S0_pristine_lattice.ladder_B_k_grid_n")
    tags_a = [f"ecutwfc{_rung(v)}" for v in ladder_a]
    tags_b = [f"k{_rung(v)}" for v in ladder_b]
    joint_tags = ["ecutwfcup", "kup", "lock"]
    out: list[SubMatrix] = []
    out += _relax_chain(
        "S0.A", [], tags_a, [], {"scf": (("scf",), tags_a, ("geometry",))}, (0,)
    )
    out += _relax_chain(
        "S0.B",
        ["LOCK-S0.A"],
        tags_b,
        ["ecutwfc"],
        {"scf": (("scf",), tags_b, ("ecutwfc", "geometry"))},
        (0,),
    )
    out += _relax_chain(
        "S0.joint",
        ["LOCK-S0.B"],
        joint_tags,
        ["ecutwfc", "k_grid"],
        {"scf": (("scf",), joint_tags, ("ecutwfc", "k_grid", "geometry"))},
        (0,),
        extras={
            "relax": (("rep.relax_lock",), (0,)),
            "scf": (("rep.scf_lock",), (0,)),
        },
    )
    return out


def _expand_s1() -> list[SubMatrix]:
    return _relax_chain(
        "S1",
        ["LOCK-S0"],
        ["n2"],
        ["geometry"],
        {"state": (("state",), ["n2"], ("geometry",))},
        (2,),
    )


def _expand_s2(protocol: Protocol) -> list[SubMatrix]:
    out = _ladder_steps(protocol, "S2", ["LOCK-S1"], ("scf", "gipaw"))
    out.append(
        _sub(
            "S2.final",
            ("sym",),
            ["sym"],
            ["LOCK-S1", "LOCK-S2.k"],
            FULL_SETTING_KEYS,
            (2,),
            extra=(
                "scf.lock",
                "gipaw.lock",
                "rep.scf_lock",
                "rep.gipaw_lock",
            ),
            rep_sizes=(2,),
        )
    )
    return out


def _expand_s3(protocol: Protocol) -> list[SubMatrix]:
    forc = _ladder(
        protocol, "stages.S3_relaxation_ladders.forc_conv_thr_ry_per_bohr_rungs"
    )
    seeds = _ladder(protocol, "stages.S3_relaxation_ladders.perturbation.seeds")
    starts = ["sym", *[f"seed{s}" for s in seeds]]
    tags = [f"forc{_rung(f)}_{start}" for f in forc for start in starts]
    return _relax_chain(
        "S3",
        ["LOCK-S2"],
        tags,
        FULL_SETTING_KEYS,
        {"scf": (("scf", "gipaw"), tags, FULL_SETTING_KEYS)},
        (2,),
    )


def _expand_s2s3() -> list[SubMatrix]:
    out: list[SubMatrix] = []
    joint_tags = ["convthrup", "dualup", "ecutwfcup", "kup", "lock"]
    for j in CLOSURE_ITERATIONS:
        out += _relax_chain(
            f"S2S3.iter{j}",
            ["LOCK-S2", "LOCK-S3"],
            [f"iter{j}"],
            FULL_SETTING_KEYS,
            {
                "joint": (("scf", "gipaw"), joint_tags, FULL_SETTING_KEYS),
                "state": (("state",), [f"iter{j}"], FULL_SETTING_KEYS),
            },
            (2,),
        )
    return out


def _expand_s2d(protocol: Protocol) -> list[SubMatrix]:
    return _ladder_steps(protocol, "S2D", ["LOCK-S2S3"], ("scf", "zfs"))


def _expand_s4(sizes: Sequence[int]) -> list[SubMatrix]:
    out: list[SubMatrix] = []
    for n in sizes:
        tag = [f"n{n}"]
        # R10-2: one relaxation; SCF/GIPAW again one k rung up on the n = 3 geometry.
        extras = {"scf": (("scf.n3_kup", "gipaw.n3_kup"), ())} if n == 3 else None
        out += _relax_chain(
            f"S4.n{n}",
            ["LOCK-S2S3"],
            tag,
            FULL_SETTING_KEYS,
            {
                "scf": (("scf", "gipaw"), tag, FULL_SETTING_KEYS),
                "state": (("state",), tag, FULL_SETTING_KEYS),
            },
            (n,),
            extras,
        )
    return out


def _expand_s5(unit: str, sizes: Sequence[int]) -> list[SubMatrix]:
    prerequisites = ["LOCK-S2S3", "LOCK-S4-n2n3", "LOCK-S2D.k"]
    if unit == "S5.n4":
        prerequisites = ["LOCK-S2S3", "LOCK-S4-n2n3", "LOCK-S4", "LOCK-S2D.k"]
    tags = [f"n{n}" for n in sizes]
    reps = [f"rep.{kind}_{tag}" for kind in ("scf", "zfs") for tag in tags]
    return [
        _sub(
            unit,
            ("scf", "zfs"),
            tags,
            prerequisites,
            FULL_SETTING_KEYS,
            sizes,
            extra=reps,
            rep_sizes=sizes,
        )
    ]


def _strain_points(protocol: Protocol) -> list[tuple[str, Any]]:
    rungs = _ladder(protocol, "stages.S7b_spin_strain.strain_rungs")
    series = [
        s.removeprefix("eps_")
        for s in _ladder(protocol, "stages.S7b_spin_strain.series")
    ]
    if sorted(series) != sorted(STRAIN_SERIES):
        raise ProtocolError("stages.S7b_spin_strain.series: unexpected series set")
    nonzero = [r for r in rungs if float(r) != 0.0]
    return [(s, r) for s in series for r in nonzero]


def _expand_s7(protocol: Protocol, unit: str) -> list[SubMatrix]:
    owner = protocol.get("owner_confirmation")
    if not str(owner.get("nv_17_tm_11", "")).startswith("confirmed"):
        raise ProtocolRefusal(
            "owner_confirmation.nv_17_tm_11: S7 expansion needs the "
            "owner confirmation record"
        )
    points = _strain_points(protocol)
    if unit == "S7a":
        settings = ("lock", "ecutwfcup", "kup")
        tags = [
            f"n2_{_strain_tag(s, r)}_{setting}"
            for s, r in points
            for setting in settings
        ]
        tags += [f"n3_{_strain_tag(s, r)}_lock" for s, r in points if s in ("zz", "yz")]
        stage_prerequisites = ["LOCK-S4", "LOCK-S5"]
        sizes = (2, 3)
    else:
        tags = [f"n4_{_strain_tag(s, r)}_lock" for s, r in points]
        stage_prerequisites = ["LOCK-S4", "LOCK-S7a"]
        sizes = (4,)
    return _relax_chain(
        unit,
        stage_prerequisites,
        tags,
        FULL_SETTING_KEYS,
        {
            "scf": (("scf", "zfs"), tags, FULL_SETTING_KEYS),
            "state": (("state",), tags, FULL_SETTING_KEYS),
        },
        sizes,
    )


def expand_unit(
    protocol: Protocol, unit_name: str, *, allow_unresolved: bool = False
) -> tuple[list[SubMatrix], tuple[str, ...]]:
    """Expand a plan unit into enumerated sub-matrices.

    Returns ``(submatrices, unresolved)``. Refuses when the unit has unresolved
    pieces unless ``allow_unresolved`` (a diagnostic view; never plan-ready),
    when the owner has not approved an ``n = 4`` unit, and for ``S6``.
    """
    protocol.require_renderable()
    units = plan_units(protocol)
    if unit_name not in units:
        raise ProtocolRefusal(f"plan unit {unit_name!r} is not in the protocol")
    unit = units[unit_name]
    if unit_name == "S6":
        raise ProtocolRefusal(
            "S6: not renderable until its data slots "
            "(stages.S6_gp07_reference.data_slots) are filled by Tier H"
        )
    if (
        unit_name in N4_UNITS
        and protocol.get("owner_confirmation.n4_cost") == "pending"
    ):
        raise ProtocolRefusal(
            "owner_confirmation.n4_cost: n = 4 work needs owner cost approval (pending)"
        )
    if unit_name == "S0":
        subs = _expand_s0(protocol)
    elif unit_name == "S1":
        subs = _expand_s1()
    elif unit_name == "S2":
        subs = _expand_s2(protocol)
    elif unit_name == "S3":
        subs = _expand_s3(protocol)
    elif unit_name == "S2S3":
        subs = _expand_s2s3()
    elif unit_name == "S2D":
        subs = _expand_s2d(protocol)
    elif unit_name == "S4.n2n3":
        subs = _expand_s4((2, 3))
    elif unit_name == "S4.n4":
        subs = _expand_s4((4,))
    elif unit_name in ("S5.n2n3", "S5.n4"):
        subs = _expand_s5(unit_name, unit.supercell_n)
    elif unit_name in ("S7a", "S7b"):
        subs = _expand_s7(protocol, unit_name)
    else:  # pragma: no cover - table and code kept in step by tests
        raise ProtocolRefusal(f"plan unit {unit_name!r} has no expansion")
    check_unit_invariants(unit, subs)
    unresolved = UNRESOLVED.get(unit_name, ())
    if unresolved and not allow_unresolved:
        raise ProtocolRefusal(
            f"plan unit {unit_name!r} has unresolved pieces needing Tier H: "
            + "; ".join(unresolved)
        )
    return sorted(subs, key=lambda s: s.stage), unresolved


def check_unit_invariants(unit: PlanUnit, submatrices: Sequence[SubMatrix]) -> None:
    """Stage membership, unique names, sizes and the prerequisite invariant."""
    seen_stages: set[str] = set()
    seen_names: set[str] = set()
    for sub in submatrices:
        if sub.stage in seen_stages:
            raise ProtocolError(
                f"{sub.stage}: duplicate sub-matrix in unit {unit.name}"
            )
        seen_stages.add(sub.stage)
        if not any(stage_matches(sub.stage, t) for t in unit.stage_tokens):
            raise ProtocolError(f"{sub.stage}: outside plan unit {unit.name}")
        for name in sub.run_names:
            if name in seen_names:
                raise ProtocolError(f"{name}: run name repeats within plan unit")
            seen_names.add(name)
        if not set(sub.sizes) <= set(unit.supercell_n):
            raise ProtocolError(f"{sub.stage}: supercell_n outside unit {unit.name}")
        _check_rep_runs(sub)
        for prerequisite in sub.allowed_prerequisites:
            if prerequisite in unit.prerequisites:
                continue
            stage = _record_stage(prerequisite)
            if not any(stage_matches(stage, t) for t in unit.stage_tokens):
                raise ProtocolError(
                    f"{sub.stage}: prerequisite {prerequisite} is neither a plan "
                    f"prerequisite nor a step record of unit {unit.name}"
                )
            if stage == sub.stage:
                raise ProtocolError(
                    f"{sub.stage}: lists its own record as prerequisite"
                )
    check_dependents(submatrices)


def _check_rep_runs(sub: SubMatrix) -> None:
    """R10-1: each ``rep`` run has a partner in the same sub-matrix."""
    names = set(sub.run_names)
    reps = [n for n in sub.run_names if parse_run_name(sub.stage, n)[0] == REP_KIND]
    if bool(reps) != bool(sub.rep_sizes):
        raise ProtocolError(f"{sub.stage}: rep runs and rep sizes disagree")
    if not set(sub.rep_sizes) <= set(sub.sizes):
        raise ProtocolError(f"{sub.stage}: rep size outside the sub-matrix sizes")
    used: set[int] = set()
    for name in reps:
        _, tag = parse_run_name(sub.stage, name)
        kind, _, partner_tag = tag.partition("_")
        if f"{sub.stage}.{kind}.{partner_tag}" not in names or kind == REP_KIND:
            raise ProtocolError(f"{name}: rep run has no partner in {sub.stage}")
        size = _partner_size(sub, partner_tag)
        if size not in sub.rep_sizes:
            raise ProtocolError(
                f"{name}: partner size n={size} has no rep resources entry "
                f"(rep sizes {sub.rep_sizes})"
            )
        used.add(size)
    if used != set(sub.rep_sizes):
        raise ProtocolError(
            f"{sub.stage}: rep sizes {sub.rep_sizes} differ from the sizes of the "
            f"rep partners {sorted(used)}"
        )


_SIZED_TAG = re.compile(r"n([0-9]+)")


def _partner_size(sub: SubMatrix, partner_tag: str) -> int:
    """Supercell size of a ``rep`` partner: ``n<k>`` tag, else the sole size."""
    match = _SIZED_TAG.fullmatch(partner_tag)
    if match:
        return int(match.group(1))
    if len(sub.sizes) != 1:
        raise ProtocolError(
            f"{sub.stage}: rep partner tag {partner_tag!r} does not fix a size "
            f"and the sub-matrix has sizes {sub.sizes}"
        )
    return sub.sizes[0]


# ---------------------------------------------------------------------------
# Launch-check helpers (pure; no CLI)
# ---------------------------------------------------------------------------

# Symbolic run-tag flag -> the setting it raises by one ladder rung (R12-1).
SYMBOLIC_TAGS = {
    "ecutwfcup": "ecutwfc",
    "dualup": "dual",
    "convthrup": "conv_thr",
    "kup": "k_grid",
}
# R12-9: retired spelling; a plan may not enumerate it and launch refuses it.
RETIRED_FLAGS = ("ecutup",)

_JOINT_S0 = r"S0\.joint(\..+)?"
_JOINT_S2S3 = r"S2S3\.iter[0-9]+\.(restart[0-9]+\.)?joint"
_S7A = r"S7a\..+"
_S4_N3_SCF = r"S4\.n3\.(restart[0-9]+\.)?scf"
# flag -> (sub-matrix stage regex, allowed tag prefix test) per the R12-1 table.
_FLAG_STAGES: dict[str, tuple[tuple[str, str], ...]] = {
    "ecutwfcup": ((_JOINT_S0, "none"), (_JOINT_S2S3, "none"), (_S7A, "n2")),
    "dualup": ((_JOINT_S2S3, "none"),),
    "convthrup": ((_JOINT_S2S3, "none"),),
    "kup": (
        (_JOINT_S0, "none"),
        (_JOINT_S2S3, "none"),
        (_S7A, "n2"),
        (_S4_N3_SCF, "n3"),
    ),
}


def symbolic_flag(tag: str) -> tuple[str | None, str] | None:
    """Split a symbolic tag into ``(prefix, flag)``; ``None`` if not symbolic.

    A flag is only the last ``_``-separated item and a tag has at most one;
    any other placement and the retired ``ecutup`` raise ``ProtocolRefusal``.
    """
    items = tag.split("_")
    known = (*SYMBOLIC_TAGS, *RETIRED_FLAGS)
    flagged = [i for i, item in enumerate(items) if item in known]
    if not flagged:
        return None
    if any(items[i] in RETIRED_FLAGS for i in flagged):
        raise ProtocolRefusal(f"tag {tag!r}: 'ecutup' is retired; use 'ecutwfcup'")
    if len(flagged) > 1 or flagged[0] != len(items) - 1:
        raise ProtocolRefusal(
            f"tag {tag!r}: a symbolic flag must be the last item and appear once"
        )
    prefix = "_".join(items[:-1])
    if len(items) > 1 and not prefix:
        return None
    return (prefix or None, items[-1])


def parse_symbolic_tag(tag: str) -> tuple[str | None, str] | None:
    """Split a symbolic tag into ``(prefix, setting)``; ``None`` if not symbolic.

    ``kup`` -> ``(None, "k_grid")``; ``n3_kup`` -> ``("n3", "k_grid")``;
    ``n2_epsxxp0.001_ecutwfcup`` -> ``("n2_epsxxp0.001", "ecutwfc")``.
    """
    flag = symbolic_flag(tag)
    if flag is None:
        return None
    return (flag[0], SYMBOLIC_TAGS[flag[1]])


def base_tag(kind: str, tag: str) -> str:
    """The tag that carries a run's settings (a ``rep`` run's is its partner's)."""
    return tag.partition("_")[2] if kind == REP_KIND else tag


def check_symbolic_allowed(stage: str, tag: str) -> None:
    """Refuse a symbolic flag in a sub-matrix the R12-1 table does not allow."""
    flag = symbolic_flag(tag)
    if flag is None:
        return
    prefix, name = flag
    for pattern, rule in _FLAG_STAGES[name]:
        if not re.fullmatch(pattern, stage):
            continue
        if rule == "none" and prefix is None:
            return
        if rule == "n2" and prefix is not None and prefix.startswith("n2_"):
            return
        if rule == "n3" and prefix == "n3":
            return
    raise ProtocolRefusal(
        f"{stage}: symbolic flag {name!r} is not allowed in tag {tag!r}"
    )


def k_for_n(k_2: int, n: int) -> int:
    """S4 k rule ``max(1, floor(2 k_2 / n + 1/2))``: exact, ties round up (R12-1).

    Integer form ``(4 k_2 + n) // (2 n)``; Python ``round()`` (half-even) is
    never used.
    """
    for label, value in (("k_2", k_2), ("n", n)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ProtocolError(f"k_for_n: {label} must be a positive integer")
    return max(1, (4 * k_2 + n) // (2 * n))


def ladder_successor(ladder: Sequence[Any], value: Any) -> Any:
    """The rung after ``value``; refuse if off the ladder or already the top."""
    rungs = list(ladder)
    if value not in rungs:
        raise ProtocolRefusal(f"value {value!r} is not on the ladder {rungs}")
    index = rungs.index(value)
    if index + 1 >= len(rungs):
        raise ProtocolRefusal(f"value {value!r} is the top rung of {rungs}: no step up")
    return rungs[index + 1]


def resolve_symbolic_tag(
    tag: str, record_values: Mapping[str, Any], ladders: Mapping[str, Sequence[Any]]
) -> tuple[str, Any]:
    """What a symbolic tag denotes: ``(setting, successor of the record value)``."""
    parsed = parse_symbolic_tag(tag)
    if parsed is None:
        raise ProtocolError(f"tag {tag!r} is not symbolic")
    prefix, setting = parsed
    if setting not in record_values or setting not in ladders:
        raise ProtocolRefusal(f"tag {tag!r}: no record value or ladder for {setting!r}")
    base = record_values[setting]
    if setting == "k_grid" and prefix is not None and re.fullmatch(r"n[0-9]+", prefix):
        base = k_for_n(int(base), int(prefix[1:]))
    return setting, ladder_successor(ladders[setting], base)


def select_resources(
    resources: Sequence[Mapping[str, Any]], kind: str, supercell_n: int
) -> Mapping[str, Any]:
    """The ``rep`` entry for kind ``rep``, else the ``primary`` entry, of one size."""
    role = "rep" if kind == REP_KIND else "primary"
    found = [
        r for r in resources if r["supercell_n"] == supercell_n and r["role"] == role
    ]
    if len(found) != 1:
        raise ProtocolRefusal(
            f"resources: need exactly one {role} entry for n={supercell_n}, "
            f"found {len(found)}"
        )
    return found[0]


_RELAX_RECORD = re.compile(r"LOCK-.*\.(relax|restart[0-9]+)")


def check_dependents(submatrices: Sequence[SubMatrix]) -> None:
    """At most one relaxation predecessor per sub-matrix; restarts optional."""
    for sub in submatrices:
        predecessors = [
            p for p in sub.allowed_prerequisites if _RELAX_RECORD.fullmatch(p)
        ]
        if len(predecessors) > 1:
            raise ProtocolError(
                f"{sub.stage}: more than one relaxation predecessor {predecessors}"
            )
        if re.search(r"\.restart[0-9]+(\.|$)", sub.stage) and not sub.optional:
            raise ProtocolError(f"{sub.stage}: restart sub-matrices must be optional")


# ---------------------------------------------------------------------------
# Renderer identity
# ---------------------------------------------------------------------------


def pip_freeze_digest() -> str:
    """SHA-256 of ``pip freeze --all`` with sorted, LF-terminated lines."""
    output = subprocess.run(  # noqa: S603 - fixed argv, offline
        [sys.executable, "-m", "pip", "freeze", "--all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    lines = sorted(line for line in output.splitlines() if line)
    return sha256_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def repo_modules_in_sys_modules(repo_root: str | Path) -> list[str]:
    """Repo-relative POSIX paths of repository files currently imported."""
    root = Path(repo_root).resolve()
    found: set[str] = set()
    for module in list(sys.modules.values()):
        file = getattr(module, "__file__", None)
        if not file:
            continue
        path = Path(file).resolve()
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if any(part in ("site-packages", ".venv", "venv") for part in relative.parts):
            continue
        if path.suffix == ".py":
            found.add(relative.as_posix())
    return sorted(found)


def _uncommitted(repo_root: Path, paths: Sequence[str]) -> list[str]:
    result = subprocess.run(  # noqa: S603 - fixed argv, offline
        ["git", "-C", str(repo_root), "status", "--porcelain", "--", *paths],
        check=True,
        capture_output=True,
        text=True,
    )
    return [line[3:] for line in result.stdout.splitlines() if line]


def compute_renderer_identity(
    repo_root: str | Path,
    sources: Sequence[str],
    *,
    dependency_freeze_sha256: str,
    check_committed: bool = True,
) -> dict[str, Any]:
    """Renderer identity object; refuses when a listed source is uncommitted."""
    root = Path(repo_root).resolve()
    unique = sorted(set(sources))
    if not unique:
        raise ProtocolRefusal("renderer.sources: must not be empty")
    if check_committed:
        dirty = _uncommitted(root, unique)
        if dirty:
            raise ProtocolRefusal(f"renderer sources with uncommitted changes: {dirty}")
    entries = []
    for relative in unique:
        if relative.startswith("/") or ".." in Path(relative).parts:
            raise ProtocolError(
                f"renderer.sources: {relative!r} is not repository-relative"
            )
        entries.append({"path": relative, "sha256": sha256_file(root / relative)})
    return {
        "sources": entries,
        "python_version": platform.python_version(),
        "dependency_freeze_sha256": _hash(
            dependency_freeze_sha256, "renderer.dependency_freeze_sha256"
        ),
    }


# ---------------------------------------------------------------------------
# StagePlan
# ---------------------------------------------------------------------------


def _validate_pairs(items: Any, name_key: str, hash_key: str, path: str) -> None:
    if not isinstance(items, list):
        raise ProtocolError(f"{path}: must be an array")
    for index, item in enumerate(items):
        _closed(item, (name_key, hash_key), f"{path}[{index}]")
        _str(item[name_key], f"{path}[{index}].{name_key}")
        _hash(item[hash_key], f"{path}[{index}].{hash_key}")
    _sorted_by(items, (name_key,), path)
    names = [item[name_key] for item in items]
    if len(set(names)) != len(names):
        raise ProtocolError(f"{path}: duplicate {name_key}")


def validate_stage_plan(plan: Any, protocol: Protocol) -> str:
    """Validate the closed ``StagePlan`` schema; return ``stage_plan_sha256``.

    ``protocol`` is required (fail closed): the unit is re-expanded and the
    plan's sub-matrices, prerequisites, gates and resources must equal the
    protocol's.
    """
    if protocol is None:
        raise ProtocolError("validate_stage_plan: protocol is required")
    _closed(plan, STAGE_PLAN_FIELDS, "plan")
    if _int(plan["schema_version"], "plan.schema_version") != 1:
        raise ProtocolError("plan.schema_version must be 1")
    if plan["record"] != STAGE_PLAN_RECORD:
        raise ProtocolError(f"plan.record must be {STAGE_PLAN_RECORD!r}")
    _str(plan["protocol_record"], "plan.protocol_record")
    _hash(plan["protocol_yaml_sha256"], "plan.protocol_yaml_sha256")
    unit_name = _str(plan["plan_unit"], "plan.plan_unit")
    _validate_pairs(
        plan["prerequisites"], "lock_name", "lock_sha256", "plan.prerequisites"
    )
    _validate_pairs(plan["gates"], "name", "evidence_sha256", "plan.gates")
    renderer = _closed(
        plan["renderer"],
        ("sources", "python_version", "dependency_freeze_sha256"),
        "plan.renderer",
    )
    _validate_pairs(renderer["sources"], "path", "sha256", "plan.renderer.sources")
    if not renderer["sources"]:
        raise ProtocolError("plan.renderer.sources: must not be empty")
    _str(renderer["python_version"], "plan.renderer.python_version")
    _hash(
        renderer["dependency_freeze_sha256"], "plan.renderer.dependency_freeze_sha256"
    )
    executables = plan["executables"]
    if not isinstance(executables, Mapping) or not executables:
        raise ProtocolError("plan.executables: must be a non-empty object")
    for role, entry in executables.items():
        if role not in EXECUTABLE_ROLES:
            raise ProtocolError(f"plan.executables: unknown role {role!r}")
        _closed(entry, ("path", "sha256"), f"plan.executables.{role}")
        _abs_posix(entry["path"], f"plan.executables.{role}.path")
        _hash(entry["sha256"], f"plan.executables.{role}.sha256")
    upf = plan["upf_sha256"]
    if not isinstance(upf, Mapping) or not upf:
        raise ProtocolError("plan.upf_sha256: must be a non-empty object")
    for element, digest in upf.items():
        _hash(digest, f"plan.upf_sha256.{element}")
    resources = plan["resources"]
    if not isinstance(resources, list) or not resources:
        raise ProtocolError("plan.resources: must be a non-empty array")
    for index, item in enumerate(resources):
        path = f"plan.resources[{index}]"
        _closed(item, ("supercell_n", "role", *RESOURCE_FIELDS), path)
        _int(item["supercell_n"], f"{path}.supercell_n")
        if item["role"] not in RESOURCE_ROLES:
            raise ProtocolError(f"{path}.role: must be one of {RESOURCE_ROLES}")
        for key, kind in RESOURCE_FIELDS.items():
            if kind is int:
                if _int(item[key], f"{path}.{key}") <= 0:
                    raise ProtocolError(f"{path}.{key}: must be positive")
            else:
                _abs_posix(item[key], f"{path}.{key}")
    _sorted_by(resources, ("supercell_n", "role"), "plan.resources")
    if len({(r["supercell_n"], r["role"]) for r in resources}) != len(resources):
        raise ProtocolError("plan.resources: duplicate supercell_n and role")
    primary = {r["supercell_n"]: r for r in resources if r["role"] == "primary"}
    rep_entries = [r for r in resources if r["role"] == "rep"]
    for entry in rep_entries:
        base = primary.get(entry["supercell_n"])
        if base is None:
            raise ProtocolError(
                f"plan.resources: rep entry for n={entry['supercell_n']} has no "
                "primary entry"
            )
        if base["mpi_ranks"] == entry["mpi_ranks"]:
            raise ProtocolError(
                f"plan.resources: rep mpi_ranks must differ from primary "
                f"(n={entry['supercell_n']})"
            )
    submatrices = plan["submatrices"]
    if not isinstance(submatrices, list) or not submatrices:
        raise ProtocolError("plan.submatrices: must be a non-empty array")
    total = 0
    rep_run_count = 0
    all_names: set[str] = set()
    for index, item in enumerate(submatrices):
        path = f"plan.submatrices[{index}]"
        _closed(
            item,
            (
                "stage",
                "run_names",
                "allowed_prerequisites",
                "record_derived_keys",
                "optional",
            ),
            path,
        )
        stage = _str(item["stage"], f"{path}.stage")
        for field in ("run_names", "allowed_prerequisites", "record_derived_keys"):
            values = item[field]
            if not isinstance(values, list) or any(
                not isinstance(v, str) for v in values
            ):
                raise ProtocolError(f"{path}.{field}: must be an array of strings")
            if values != sorted(values) or len(set(values)) != len(values):
                raise ProtocolError(f"{path}.{field}: must be sorted and unique")
        if not item["run_names"]:
            raise ProtocolError(f"{path}.run_names: must not be empty")
        for key in item["record_derived_keys"]:
            if key not in RECORD_DERIVED_KEYS:
                raise ProtocolError(
                    f"{path}.record_derived_keys: {key!r} not whitelisted"
                )
        if not isinstance(item["optional"], bool):
            raise ProtocolError(f"{path}.optional: must be a boolean")
        for name in item["run_names"]:
            if RUN_NAME.fullmatch(name) is None:
                raise ProtocolError(f"{path}.run_names: bad run name {name!r}")
            kind, tag = parse_run_name(stage, name)
            check_symbolic_allowed(stage, base_tag(kind, tag))
            if kind == REP_KIND:
                rep_run_count += 1
            if name in all_names:
                raise ProtocolError(f"{path}.run_names: {name!r} repeats in the plan")
            all_names.add(name)
        total += len(item["run_names"])
    _sorted_by(submatrices, ("stage",), "plan.submatrices")
    if len({s["stage"] for s in submatrices}) != len(submatrices):
        raise ProtocolError("plan.submatrices: duplicate stage")
    if bool(rep_run_count) != bool(rep_entries):
        raise ProtocolError(
            "plan.resources: a rep entry is needed exactly when the plan has rep runs"
        )
    cap = _int(plan["max_total_runs"], "plan.max_total_runs")
    if not 1 <= cap <= total:
        raise ProtocolError(
            f"plan.max_total_runs: must be between 1 and the {total} enumerated runs"
        )
    _check_against_protocol(plan, unit_name, protocol)
    return canonical_sha256(plan)


def _check_against_protocol(
    plan: Mapping[str, Any], unit_name: str, protocol: Protocol
) -> None:
    if (
        plan["protocol_record"] != protocol.record
        or plan["protocol_yaml_sha256"] != protocol.yaml_sha256
    ):
        raise ProtocolError("plan protocol identity differs from the loaded protocol")
    units = plan_units(protocol)
    if unit_name not in units:
        raise ProtocolError(f"plan.plan_unit {unit_name!r} is not a protocol plan unit")
    unit = units[unit_name]
    names = [p["lock_name"] for p in plan["prerequisites"]]
    if sorted(unit.prerequisites) != names:
        raise ProtocolError(
            f"plan.prerequisites: must be exactly "
            f"{sorted(unit.prerequisites)}, got {names}"
        )
    gates = [g["name"] for g in plan["gates"]]
    if sorted(unit.gates) != gates:
        raise ProtocolError(
            f"plan.gates: must be exactly {sorted(unit.gates)}, got {gates}"
        )
    expected, _ = expand_unit(protocol, unit_name)
    if [s.as_plan_entry() for s in expected] != plan["submatrices"]:
        raise ProtocolError(
            "plan.submatrices: differ from the protocol expansion of the unit"
        )
    sizes = sorted({n for s in expected for n in s.sizes})
    plan_sizes = [r["supercell_n"] for r in plan["resources"] if r["role"] == "primary"]
    if plan_sizes != sizes:
        raise ProtocolError(
            f"plan.resources: must have one primary entry per size used {sizes}, "
            f"got {plan_sizes}"
        )
    rep_sizes = sorted({n for s in expected for n in s.rep_sizes})
    plan_rep_sizes = [r["supercell_n"] for r in plan["resources"] if r["role"] == "rep"]
    if plan_rep_sizes != rep_sizes:
        raise ProtocolError(
            f"plan.resources: must have one rep entry per size with rep runs "
            f"{rep_sizes}, got {plan_rep_sizes}"
        )


def build_stage_plan(
    protocol: Protocol,
    unit_name: str,
    *,
    prerequisites: Sequence[Mapping[str, str]],
    gates: Sequence[Mapping[str, str]],
    renderer: Mapping[str, Any],
    executables: Mapping[str, Mapping[str, str]],
    upf_sha256: Mapping[str, str],
    resources: Sequence[Mapping[str, Any]],
    max_total_runs: int,
) -> dict[str, Any]:
    """Assemble and validate a ``StagePlan``; every owner input is required.

    No resource, executable, cap or gate value is defaulted. Refuses when the
    unit has unresolved pieces. The returned object is not written to disk.
    """
    submatrices, _ = expand_unit(protocol, unit_name)
    plan = {
        "schema_version": 1,
        "record": STAGE_PLAN_RECORD,
        "protocol_record": protocol.record,
        "protocol_yaml_sha256": protocol.yaml_sha256,
        "plan_unit": unit_name,
        "prerequisites": sorted(
            (dict(p) for p in prerequisites), key=lambda p: p["lock_name"]
        ),
        "gates": sorted((dict(g) for g in gates), key=lambda g: g["name"]),
        "renderer": dict(renderer),
        "executables": {k: dict(v) for k, v in executables.items()},
        "upf_sha256": dict(upf_sha256),
        "resources": sorted(
            (dict(r) for r in resources),
            key=lambda r: (r["supercell_n"], str(r.get("role"))),
        ),
        "submatrices": [s.as_plan_entry() for s in submatrices],
        "max_total_runs": max_total_runs,
    }
    validate_stage_plan(plan, protocol)
    return plan
