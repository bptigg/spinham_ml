"""Offline tests for NV- pilot matrix expansion and the StagePlan schema."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from spinham_ml.dft_backends import qe_nv_matrix as m
from spinham_ml.dft_backends.qe_protocol import (
    ProtocolError,
    ProtocolRefusal,
    load_protocol,
    parse_run_name,
)

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "configs" / "qe_nv_pilot_protocol.yaml"
H = "a" * 64


@pytest.fixture(scope="module")
def protocol():
    return load_protocol(YAML)


@pytest.fixture()
def approved(tmp_path):
    """Protocol copy with the owner's n = 4 cost approval (test-only)."""
    text = YAML.read_text().replace("n4_cost: pending", "n4_cost: approved")
    path = tmp_path / "protocol.yaml"
    path.write_text(text)
    return load_protocol(path)


def _plan_kwargs(protocol, unit, cap=1):
    subs, _ = m.expand_unit(protocol, unit)
    sizes = sorted({n for s in subs for n in s.sizes})
    rep_sizes = sorted({n for s in subs for n in s.rep_sizes})
    units = m.plan_units(protocol)
    return {
        "prerequisites": [
            {"lock_name": n, "lock_sha256": H} for n in units[unit].prerequisites
        ],
        "gates": [{"name": n, "evidence_sha256": H} for n in units[unit].gates],
        "renderer": {
            "sources": [{"path": "a.py", "sha256": H}],
            "python_version": "3.13.0",
            "dependency_freeze_sha256": H,
        },
        "executables": {"pw_x": {"path": "/opt/qe/pw.x", "sha256": H}},
        "upf_sha256": {"C": H, "N": H},
        "resources": [
            {
                "supercell_n": n,
                "role": role,
                "mpi_ranks": 4 if role == "primary" else 2,
                "omp_threads": 1,
                "scratch_dir": "/scratch/run",
                "wall_time_seconds": 3600,
            }
            for n in sizes
            for role in ("primary", "rep")
            if role == "primary" or n in rep_sizes
        ],
        "max_total_runs": cap,
    }


def test_stage_matching_is_prefix_with_dot():
    assert m.stage_matches("S2", "S2")
    assert m.stage_matches("S2.ecutwfc", "S2")
    assert not m.stage_matches("S2S3.iter1.relax", "S2")
    assert not m.stage_matches("S2D.k", "S2")
    assert not m.stage_matches("S5.n42", "S5.n4")


def test_unit_for_stage_is_unique(protocol):
    assert m.unit_for_stage(protocol, "S2.dual").name == "S2"
    assert m.unit_for_stage(protocol, "S2S3.iter1.relax").name == "S2S3"
    assert m.unit_for_stage(protocol, "S4.n3.scf").name == "S4.n2n3"
    assert m.unit_for_stage(protocol, "S4.n4.relax").name == "S4.n4"
    with pytest.raises(ProtocolRefusal):
        m.unit_for_stage(protocol, "S9.anything")
    with pytest.raises(ProtocolRefusal):
        m.unit_for_stage(protocol, "S4.n5.relax")


@pytest.mark.parametrize(
    "unit", ["S0", "S1", "S2", "S3", "S2S3", "S2D", "S4.n2n3", "S5.n2n3", "S7a"]
)
def test_resolved_units_expand_and_obey_invariants(protocol, unit):
    subs, unresolved = m.expand_unit(protocol, unit)
    assert unresolved == ()
    assert subs == sorted(subs, key=lambda s: s.stage)
    names = [n for s in subs for n in s.run_names]
    assert len(names) == len(set(names))
    for sub in subs:
        assert sub.run_names == tuple(sorted(sub.run_names))
        for name in sub.run_names:
            kind, tag = parse_run_name(sub.stage, name)
            assert kind and tag


def test_no_unit_is_unresolved_after_revision_10():
    assert m.UNRESOLVED == {}


def test_unresolved_machinery_still_refuses(protocol, monkeypatch):
    monkeypatch.setitem(m.UNRESOLVED, "S1", ("open question",))
    with pytest.raises(ProtocolRefusal, match="unresolved"):
        m.expand_unit(protocol, "S1")
    subs, unresolved = m.expand_unit(protocol, "S1", allow_unresolved=True)
    assert subs and unresolved == ("open question",)


def _names(subs, stage):
    return {s.stage: s for s in subs}[stage].run_names


def test_r10_1_s0_rep_runs(protocol):
    subs, _ = m.expand_unit(protocol, "S0")
    assert "S0.joint.relax.rep.relax_lock" in _names(subs, "S0.joint.relax")
    assert "S0.joint.scf.rep.scf_lock" in _names(subs, "S0.joint.scf")
    by = {s.stage: s for s in subs}
    assert by["S0.joint.relax"].rep_sizes == (0,)
    for k in (1, 2):
        relax = f"S0.joint.restart{k}"
        scf = f"S0.joint.restart{k}.scf"
        assert f"{relax}.rep.relax_lock" in _names(subs, relax)
        assert f"{scf}.rep.scf_lock" in _names(subs, scf)
        assert by[relax].rep_sizes == (0,) and by[scf].rep_sizes == (0,)
        assert by[relax].optional and by[scf].optional
    for stage, sub in by.items():
        if not stage.startswith("S0.joint"):
            assert not sub.rep_sizes and not any(".rep." in n for n in sub.run_names)
    for sub in subs:
        m._check_rep_runs(sub)


def test_r10_1_s2_final_runs(protocol):
    subs, _ = m.expand_unit(protocol, "S2")
    assert _names(subs, "S2.final") == tuple(
        sorted(
            f"S2.final.{x}"
            for x in (
                "sym.sym",
                "scf.lock",
                "gipaw.lock",
                "rep.scf_lock",
                "rep.gipaw_lock",
            )
        )
    )


def test_r10_1_s5_rep_runs(protocol, approved):
    (sub,), _ = m.expand_unit(protocol, "S5.n2n3")
    assert set(sub.run_names) == {
        f"S5.n2n3.{k}.n{n}" for k in ("scf", "zfs") for n in (2, 3)
    } | {f"S5.n2n3.rep.{k}_n{n}" for k in ("scf", "zfs") for n in (2, 3)}
    assert sub.rep_sizes == (2, 3)
    (sub4,), _ = m.expand_unit(approved, "S5.n4")
    assert sub4.rep_sizes == (4,)


def test_r10_2_s4_n3_kup_runs(protocol):
    subs, _ = m.expand_unit(protocol, "S4.n2n3")
    assert _names(subs, "S4.n3.scf") == (
        "S4.n3.scf.gipaw.n3",
        "S4.n3.scf.gipaw.n3_kup",
        "S4.n3.scf.scf.n3",
        "S4.n3.scf.scf.n3_kup",
    )
    assert _names(subs, "S4.n2.scf") == ("S4.n2.scf.gipaw.n2", "S4.n2.scf.scf.n2")
    assert _names(subs, "S4.n3.state") == ("S4.n3.state.state.n3",)
    assert not any("kup" in n for s in subs for n in s.run_names if ".n2." in n)
    for k in (1, 2):
        assert _names(subs, f"S4.n3.restart{k}.scf") == (
            f"S4.n3.restart{k}.scf.gipaw.n3",
            f"S4.n3.restart{k}.scf.gipaw.n3_kup",
            f"S4.n3.restart{k}.scf.scf.n3",
            f"S4.n3.restart{k}.scf.scf.n3_kup",
        )
        assert _names(subs, f"S4.n3.restart{k}.state") == (
            f"S4.n3.restart{k}.state.state.n3",
        )
    assert not any(
        "kup" in n
        for s in subs
        for n in s.run_names
        if ".n2." in n or ".state." in n or ".relax." in n
    )
    for sub in subs:
        m._check_rep_runs(sub)
        if sub.stage.startswith("S4.n3.restart"):
            assert sub.optional


def test_rep_runs_in_s0_and_s2_plans(protocol):
    for unit in ("S0", "S2"):
        plan = m.build_stage_plan(protocol, unit, **_plan_kwargs(protocol, unit))
        size = 0 if unit == "S0" else 2
        assert [(r["supercell_n"], r["role"]) for r in plan["resources"]] == [
            (size, "primary"),
            (size, "rep"),
        ]
        m.validate_stage_plan(plan, protocol)
        kwargs = _plan_kwargs(protocol, unit)
        kwargs["resources"] = [r for r in kwargs["resources"] if r["role"] == "primary"]
        with pytest.raises(ProtocolError, match="rep"):
            m.build_stage_plan(protocol, unit, **kwargs)
    s0 = m.build_stage_plan(protocol, "S0", **_plan_kwargs(protocol, "S0"))
    stages = {s["stage"] for s in s0["submatrices"]}
    assert {"S0.joint.restart1", "S0.joint.restart2.scf"} <= stages


def test_rep_partner_size_tied_to_rep_entry():
    wrong = m._sub(
        "S5.n2n3",
        ("scf",),
        ["n2", "n3"],
        [],
        (),
        (2, 3),
        extra=["rep.scf_n3"],
        rep_sizes=(2,),
    )
    with pytest.raises(ProtocolError, match="no rep resources entry"):
        m._check_rep_runs(wrong)
    unused = m._sub(
        "S5.n2n3",
        ("scf",),
        ["n2", "n3"],
        [],
        (),
        (2, 3),
        extra=["rep.scf_n2"],
        rep_sizes=(2, 3),
    )
    with pytest.raises(ProtocolError, match="differ from the sizes"):
        m._check_rep_runs(unused)
    ambiguous = m._sub(
        "S5.n2n3", ("scf",), ["lock"], [], (), (2, 3), extra=["rep.scf_lock"],
        rep_sizes=(2,),
    )
    with pytest.raises(ProtocolError, match="does not fix a size"):
        m._check_rep_runs(ambiguous)


def test_symbolic_tags_and_ladder_successor():
    assert m.parse_symbolic_tag("kup") == (None, "k_grid")
    assert m.parse_symbolic_tag("n3_kup") == ("n3", "k_grid")
    assert m.parse_symbolic_tag("ecutwfcup") == (None, "ecutwfc")
    assert m.parse_symbolic_tag("dualup") == (None, "dual")
    assert m.parse_symbolic_tag("convthrup") == (None, "conv_thr")
    assert m.parse_symbolic_tag("n2_epsxxp0.001_ecutwfcup") == (
        "n2_epsxxp0.001",
        "ecutwfc",
    )
    for tag in ("lock", "n3", "k3", "n3_lock", "_kup", "n3_kupx"):
        assert m.parse_symbolic_tag(tag) is None
    ladders = {"k_grid": [1, 2, 3, 4], "ecutwfc": [45, 55]}
    assert m.resolve_symbolic_tag("n3_kup", {"k_grid": 1}, ladders) == ("k_grid", 2)
    assert m.resolve_symbolic_tag("ecutwfcup", {"ecutwfc": 45}, ladders) == (
        "ecutwfc",
        55,
    )
    with pytest.raises(ProtocolRefusal, match="top rung"):
        m.resolve_symbolic_tag("kup", {"k_grid": 4}, ladders)
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        m.resolve_symbolic_tag("kup", {"k_grid": 7}, ladders)
    with pytest.raises(ProtocolRefusal, match="no record value"):
        m.resolve_symbolic_tag("dualup", {"k_grid": 1}, ladders)
    with pytest.raises(ProtocolError, match="not symbolic"):
        m.resolve_symbolic_tag("lock", {}, ladders)


def test_select_resources_by_kind(protocol):
    resources = _plan_kwargs(protocol, "S5.n2n3")["resources"]
    assert m.select_resources(resources, "rep", 2)["role"] == "rep"
    assert m.select_resources(resources, "scf", 2)["role"] == "primary"
    assert m.select_resources(resources, "zfs", 3)["supercell_n"] == 3
    with pytest.raises(ProtocolRefusal):
        m.select_resources(resources, "rep", 4)
    with pytest.raises(ProtocolRefusal):
        m.select_resources(
            [r for r in resources if r["role"] == "primary"], "rep", 2
        )


def test_validate_stage_plan_requires_protocol(protocol):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    with pytest.raises(ProtocolError, match="protocol is required"):
        m.validate_stage_plan(plan, None)
    with pytest.raises(TypeError):
        m.validate_stage_plan(plan)  # type: ignore[call-arg]


def test_rep_run_needs_a_partner_in_its_submatrix():
    sub = m._sub(
        "S5.n2n3", ("scf",), ["n2"], [], (), (2,), extra=["rep.zfs_n2"], rep_sizes=(2,)
    )
    with pytest.raises(ProtocolError, match="no partner"):
        m._check_rep_runs(sub)
    sub = m._sub("S5.n2n3", ("scf",), ["n2"], [], (), (2,), extra=["rep.scf_n2"])
    with pytest.raises(ProtocolError, match="disagree"):
        m._check_rep_runs(sub)


def test_n4_units_need_owner_cost_approval(protocol, approved):
    for unit in ("S4.n4", "S5.n4", "S7b"):
        with pytest.raises(ProtocolRefusal, match="n4_cost"):
            m.expand_unit(protocol, unit)
    subs, _ = m.expand_unit(approved, "S7b")
    assert all(s.sizes == (4,) for s in subs)
    subs, _ = m.expand_unit(approved, "S4.n4")
    assert {s.stage for s in subs} >= {"S4.n4.relax", "S4.n4.scf", "S4.n4.state"}


def test_s6_is_not_renderable(protocol):
    with pytest.raises(ProtocolRefusal, match="S6"):
        m.expand_unit(protocol, "S6")


def test_unknown_unit_refuses(protocol):
    with pytest.raises(ProtocolRefusal):
        m.expand_unit(protocol, "S99")


def test_s7_needs_owner_confirmation_record(tmp_path):
    text = YAML.read_text().replace(
        "nv_17_tm_11: confirmed_as_written_s7a_gated_on_strain_rotation_fixture",
        "nv_17_tm_11: pending",
    )
    path = tmp_path / "p.yaml"
    path.write_text(text)
    with pytest.raises(ProtocolRefusal, match="nv_17_tm_11"):
        m.expand_unit(load_protocol(path), "S7a")


def test_s1_chain_matches_protocol_text(protocol):
    subs, _ = m.expand_unit(protocol, "S1")
    by_stage = {s.stage: s for s in subs}
    assert set(by_stage) == {
        "S1.relax",
        "S1.restart1",
        "S1.restart2",
        "S1.state",
        "S1.restart1.state",
        "S1.restart2.state",
    }
    assert by_stage["S1.relax"].allowed_prerequisites == ("LOCK-S0",)
    assert by_stage["S1.state"].allowed_prerequisites == ("LOCK-S0", "LOCK-S1.relax")
    assert by_stage["S1.restart1"].allowed_prerequisites == (
        "LOCK-S0",
        "LOCK-S1.relax",
    )
    assert by_stage["S1.restart2"].allowed_prerequisites == (
        "LOCK-S0",
        "LOCK-S1.restart1",
    )
    assert by_stage["S1.restart1.state"].allowed_prerequisites == (
        "LOCK-S0",
        "LOCK-S1.restart1",
    )
    assert not by_stage["S1.relax"].optional and not by_stage["S1.state"].optional
    assert all(by_stage[s].optional for s in by_stage if "restart" in s)
    assert by_stage["S1.relax"].run_names == ("S1.relax.relax.n2",)


def test_s2_ladder_steps_are_sequential_and_enumerated(protocol):
    subs, _ = m.expand_unit(protocol, "S2", allow_unresolved=True)
    by_stage = {s.stage: s for s in subs}
    assert by_stage["S2.ecutwfc"].allowed_prerequisites == ("LOCK-S1",)
    assert by_stage["S2.dual"].allowed_prerequisites == ("LOCK-S1", "LOCK-S2.ecutwfc")
    assert by_stage["S2.convthr"].allowed_prerequisites == ("LOCK-S1", "LOCK-S2.dual")
    assert by_stage["S2.k"].allowed_prerequisites == ("LOCK-S1", "LOCK-S2.convthr")
    assert by_stage["S2.final"].allowed_prerequisites == ("LOCK-S1", "LOCK-S2.k")
    assert "S2.ecutwfc.scf.ecutwfc65" in by_stage["S2.ecutwfc"].run_names
    assert "S2.ecutwfc.gipaw.ecutwfc65" in by_stage["S2.ecutwfc"].run_names
    assert "S2.convthr.scf.convthr1e-10" in by_stage["S2.convthr"].run_names
    assert "S2.dual.scf.dual10" in by_stage["S2.dual"].run_names
    assert "S2.k.scf.k4" in by_stage["S2.k"].run_names
    # ladder values are fixed; only geometry is record-derived at the first step
    assert by_stage["S2.ecutwfc"].record_derived_keys == ("geometry",)
    assert "ecutwfc" in by_stage["S2.dual"].record_derived_keys
    assert "conv_thr" in by_stage["S2.k"].record_derived_keys


def test_s2d_uses_closure_lock_and_has_no_g_ref(protocol):
    subs, _ = m.expand_unit(protocol, "S2D")
    for sub in subs:
        assert "LOCK-S1" not in sub.allowed_prerequisites
        assert "LOCK-S2S3" in sub.allowed_prerequisites
        assert all(n.split(".")[2] in ("scf", "zfs") for n in sub.run_names)


def test_s3_names_follow_the_grammar(protocol):
    subs, _ = m.expand_unit(protocol, "S3")
    by_stage = {s.stage: s for s in subs}
    relax = by_stage["S3.relax"].run_names
    assert len(relax) == 4 * 3  # four force rungs, symmetric plus two seeds
    assert "S3.relax.relax.forc3e-4_seed20261217" in relax
    assert "S3.relax.relax.forc1e-3_sym" in relax
    assert by_stage["S3.scf"].allowed_prerequisites == ("LOCK-S2", "LOCK-S3.relax")
    # restart dependents have exactly one relaxation predecessor
    assert by_stage["S3.restart2.scf"].allowed_prerequisites == (
        "LOCK-S2",
        "LOCK-S3.restart2",
    )


def test_closure_iterations_and_joint_runs(protocol):
    subs, _ = m.expand_unit(protocol, "S2S3")
    stages = {s.stage for s in subs}
    assert {"S2S3.iter1.relax", "S2S3.iter2.relax"} <= stages
    assert {"S2S3.iter1.joint", "S2S3.iter2.joint"} <= stages
    by_stage = {s.stage: s for s in subs}
    assert by_stage["S2S3.iter1.joint"].allowed_prerequisites == (
        "LOCK-S2",
        "LOCK-S2S3.iter1.relax",
        "LOCK-S3",
    )
    joint = by_stage["S2S3.iter1.joint"].run_names
    assert "S2S3.iter1.joint.scf.dualup" in joint
    assert "S2S3.iter1.joint.gipaw.lock" in joint


def test_s4_names_carry_the_size(protocol):
    subs, _ = m.expand_unit(protocol, "S4.n2n3", allow_unresolved=True)
    stages = {s.stage for s in subs}
    assert {"S4.n2.relax", "S4.n3.relax", "S4.n2.scf", "S4.n3.state"} <= stages
    by_stage = {s.stage: s for s in subs}
    assert by_stage["S4.n3.relax"].run_names == ("S4.n3.relax.relax.n3",)
    assert by_stage["S4.n2.relax"].sizes == (2,)
    assert by_stage["S4.n3.scf"].allowed_prerequisites == (
        "LOCK-S2S3",
        "LOCK-S4.n3.relax",
    )


def test_s5_prerequisites_follow_protocol(protocol, approved):
    (sub,), _ = m.expand_unit(protocol, "S5.n2n3", allow_unresolved=True)
    assert sub.allowed_prerequisites == (
        "LOCK-S2D.k",
        "LOCK-S2S3",
        "LOCK-S4-n2n3",
    )
    (sub4,), _ = m.expand_unit(approved, "S5.n4", allow_unresolved=True)
    assert "LOCK-S4" in sub4.allowed_prerequisites
    assert {"S5.n4.scf.n4", "S5.n4.zfs.n4"} <= set(sub4.run_names)


def test_s7a_strain_points(protocol):
    subs, _ = m.expand_unit(protocol, "S7a")
    by_stage = {s.stage: s for s in subs}
    relax = by_stage["S7a.relax"].run_names
    # six series x four non-zero rungs x three settings at n = 2, plus
    # eps_zz and eps_yz at n = 3 (locked settings only)
    assert len(relax) == 6 * 4 * 3 + 2 * 4
    assert "S7a.relax.relax.n2_epszzp0.005_lock" in relax
    assert "S7a.relax.relax.n2_epsxym0.01_kup" in relax
    assert "S7a.relax.relax.n3_epsyzp0.01_lock" in relax
    assert not any("n3_epsxx" in n for n in relax)
    assert not any("epszz0" in n or "p0_" in n for n in relax)  # no zero point
    assert by_stage["S7a.relax"].allowed_prerequisites == ("LOCK-S4", "LOCK-S5")
    assert by_stage["S7a.scf"].allowed_prerequisites == (
        "LOCK-S4",
        "LOCK-S5",
        "LOCK-S7a.relax",
    )


def test_s7b_prerequisites_and_size(approved):
    subs, _ = m.expand_unit(approved, "S7b")
    by_stage = {s.stage: s for s in subs}
    assert len(by_stage["S7b.relax"].run_names) == 24
    assert by_stage["S7b.relax"].allowed_prerequisites == ("LOCK-S4", "LOCK-S7a")
    assert all(
        n.startswith("S7b.relax.relax.n4_") for n in by_stage["S7b.relax"].run_names
    )


def test_rung_tags_have_no_underscores(protocol):
    assert m._rung(3.0e-4) == "3e-4"
    assert m._rung(1.0e-10) == "1e-10"
    assert m._rung(65) == "65"
    assert m._rung(0.0001) == "1e-4"


def test_invariant_rejects_foreign_prerequisite(protocol):
    unit = m.plan_units(protocol)["S1"]
    bad = m._sub("S1.relax", ("relax",), ["n2"], ["LOCK-S2.k"], (), (2,))
    with pytest.raises(ProtocolError, match="neither a plan prerequisite"):
        m.check_unit_invariants(unit, [bad])


def test_invariant_rejects_stage_outside_unit_and_bad_size(protocol):
    unit = m.plan_units(protocol)["S1"]
    outside = m._sub("S2.k", ("scf",), ["k1"], ["LOCK-S0"], (), (2,))
    with pytest.raises(ProtocolError, match="outside plan unit"):
        m.check_unit_invariants(unit, [outside])
    wrong_size = m._sub("S1.relax", ("relax",), ["n2"], ["LOCK-S0"], (), (4,))
    with pytest.raises(ProtocolError, match="supercell_n"):
        m.check_unit_invariants(unit, [wrong_size])


def test_invariant_rejects_two_relax_predecessors_and_required_restart(protocol):
    unit = m.plan_units(protocol)["S1"]
    two = m._sub(
        "S1.state",
        ("state",),
        ["n2"],
        ["LOCK-S0", "LOCK-S1.relax", "LOCK-S1.restart1"],
        (),
        (2,),
    )
    with pytest.raises(ProtocolError, match="relaxation predecessor"):
        m.check_unit_invariants(unit, [two])
    required = m._sub(
        "S1.restart1", ("relax",), ["n2"], ["LOCK-S0", "LOCK-S1.relax"], (), (2,)
    )
    with pytest.raises(ProtocolError, match="must be optional"):
        m.check_unit_invariants(unit, [required])


def test_record_derived_key_must_be_whitelisted():
    with pytest.raises(ProtocolError, match="not allowed"):
        m._sub("S1.relax", ("relax",), ["n2"], [], ("mixing_beta",), (2,))


def test_build_and_validate_stage_plan(protocol):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    digest = m.validate_stage_plan(plan, protocol)
    assert len(digest) == 64
    assert digest == m.validate_stage_plan(copy.deepcopy(plan), protocol)
    assert plan["record"] == "QE-04-NV-PILOT-STAGE-PLAN"
    assert plan["gates"] == []
    assert [p["lock_name"] for p in plan["prerequisites"]] == ["LOCK-S0"]


def test_stage_plan_hash_changes_on_any_mutation(protocol):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    base = m.validate_stage_plan(plan, protocol)
    changed = copy.deepcopy(plan)
    changed["max_total_runs"] = 2
    assert m.validate_stage_plan(changed, protocol) != base
    changed = copy.deepcopy(plan)
    changed["resources"][0]["mpi_ranks"] = 8
    assert m.validate_stage_plan(changed, protocol) != base


def test_plan_requires_gates_for_pyzfs_units(protocol):
    kwargs = _plan_kwargs(protocol, "S2D", cap=1)
    plan = m.build_stage_plan(protocol, "S2D", **kwargs)
    assert [g["name"] for g in plan["gates"]] == ["pyzfs_prerequisites"]
    kwargs["gates"] = []
    with pytest.raises(ProtocolError, match="plan.gates"):
        m.build_stage_plan(protocol, "S2D", **kwargs)


def test_plan_refuses_unresolved_unit(protocol, monkeypatch):
    kwargs = _plan_kwargs(protocol, "S1")
    monkeypatch.setitem(m.UNRESOLVED, "S1", ("open question",))
    with pytest.raises(ProtocolRefusal, match="unresolved"):
        m.build_stage_plan(protocol, "S1", **kwargs)


def _s5_plan(protocol):
    return m.build_stage_plan(
        protocol, "S5.n2n3", **_plan_kwargs(protocol, "S5.n2n3", cap=3)
    )


def test_rep_plan_has_primary_and_rep_resources(protocol):
    plan = _s5_plan(protocol)
    assert [(r["supercell_n"], r["role"]) for r in plan["resources"]] == [
        (2, "primary"),
        (2, "rep"),
        (3, "primary"),
        (3, "rep"),
    ]
    m.validate_stage_plan(plan, protocol)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda p: p["resources"].pop(1), "one rep entry"),
        (lambda p: p["resources"][1].update(mpi_ranks=4), "must differ"),
        (lambda p: p["resources"][1].update(role="other"), "role"),
        (lambda p: p["resources"][1].update(role="primary"), "duplicate|sorted"),
        (lambda p: p["resources"][1].pop("role"), "missing field"),
        (lambda p: p["resources"].reverse(), "sorted"),
    ],
)
def test_rep_resources_refusals(protocol, mutate, message):
    plan = _s5_plan(protocol)
    mutate(plan)
    with pytest.raises(ProtocolError, match=message):
        m.validate_stage_plan(plan, protocol)


def test_rep_entry_without_rep_runs_is_refused(protocol):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    plan["resources"].append({**plan["resources"][0], "role": "rep", "mpi_ranks": 2})
    with pytest.raises(ProtocolError, match="rep entry is needed exactly"):
        m.validate_stage_plan(plan, protocol)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda p: p.pop("gates"), "missing field"),
        (lambda p: p.update(extra=1), "unknown field"),
        (lambda p: p.update(schema_version=2), "schema_version"),
        (lambda p: p.update(record="x"), "plan.record"),
        (lambda p: p.update(max_total_runs=0), "max_total_runs"),
        (lambda p: p.update(max_total_runs=10**6), "max_total_runs"),
        (lambda p: p["resources"][0].pop("scratch_dir"), "missing field"),
        (lambda p: p["resources"][0].update(mpi_ranks=0), "positive"),
        (lambda p: p["resources"][0].update(scratch_dir="rel/path"), "absolute"),
        (lambda p: p["executables"].update(bogus={"path": "/x", "sha256": H}), "role"),
        (lambda p: p["upf_sha256"].update(C="nothex"), "64 lowercase"),
        (
            lambda p: p["prerequisites"].append({"lock_name": "A", "lock_sha256": H}),
            "sorted",
        ),
        (
            lambda p: p["submatrices"][0]["run_names"].insert(0, "S1.relax.relax.zz"),
            "sorted",
        ),
        (
            lambda p: p["submatrices"][0]["record_derived_keys"].append("zzz"),
            "sorted|whitelisted",
        ),
        (lambda p: p["submatrices"][0].update(optional="no"), "boolean"),
        (lambda p: p["submatrices"].reverse(), "sorted"),
        (lambda p: p["renderer"].update(sources=[]), "must not be empty"),
        (lambda p: p.update(plan_unit="S2"), "prerequisites|protocol"),
        (
            lambda p: p["submatrices"][0]["run_names"].append("S1.relax.relax.zz"),
            "sorted|differ",
        ),
    ],
)
def test_stage_plan_schema_refusals(protocol, mutate, message):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    mutate(plan)
    with pytest.raises(ProtocolError, match=message):
        m.validate_stage_plan(plan, protocol)


def test_plan_not_matching_expansion_is_refused(protocol):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    plan["submatrices"][0]["allowed_prerequisites"] = ["LOCK-S0", "LOCK-S1.relax"]
    with pytest.raises(ProtocolError, match="differ from the protocol expansion"):
        m.validate_stage_plan(plan, protocol)


def test_plan_resources_must_cover_exactly_the_sizes_used(protocol):
    kwargs = _plan_kwargs(protocol, "S1")
    kwargs["resources"].append(
        {
            "supercell_n": 3,
            "role": "primary",
            "mpi_ranks": 1,
            "omp_threads": 1,
            "scratch_dir": "/scratch/x",
            "wall_time_seconds": 10,
        }
    )
    with pytest.raises(ProtocolError, match="one primary entry per size"):
        m.build_stage_plan(protocol, "S1", **kwargs)


def test_plan_bound_to_protocol_hash(protocol):
    plan = m.build_stage_plan(protocol, "S1", **_plan_kwargs(protocol, "S1", cap=3))
    plan["protocol_yaml_sha256"] = "b" * 64
    with pytest.raises(ProtocolError, match="protocol identity"):
        m.validate_stage_plan(plan, protocol)


def test_renderer_identity_hashes_files_and_refuses_dirty(tmp_path):
    import subprocess

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("x = 1\n")
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "a.py"], check=True)
    subprocess.run(
        [*git, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"],
        check=True,
    )
    identity = m.compute_renderer_identity(repo, ["a.py"], dependency_freeze_sha256=H)
    assert identity["sources"][0]["path"] == "a.py"
    assert len(identity["sources"][0]["sha256"]) == 64
    (repo / "a.py").write_text("x = 2\n")
    with pytest.raises(ProtocolRefusal, match="uncommitted"):
        m.compute_renderer_identity(repo, ["a.py"], dependency_freeze_sha256=H)
    with pytest.raises(ProtocolError, match="repository-relative"):
        m.compute_renderer_identity(
            repo, ["../a.py"], dependency_freeze_sha256=H, check_committed=False
        )
    with pytest.raises(ProtocolRefusal):
        m.compute_renderer_identity(repo, [], dependency_freeze_sha256=H)


def test_repo_modules_listing_is_relative_and_sorted():
    listed = m.repo_modules_in_sys_modules(ROOT)
    assert "spinham_ml/dft_backends/qe_nv_matrix.py" in listed
    assert listed == sorted(listed)
    assert all(not p.startswith("/") for p in listed)


# -- R12 symbolic flags, k rule ------------------------------------------------


def test_k_for_n_exact_half_up_ties():
    assert [m.k_for_n(k, 2) for k in (1, 2, 3, 5)] == [1, 2, 3, 5]
    assert [m.k_for_n(k, 3) for k in (1, 2, 3, 4, 5)] == [1, 1, 2, 3, 3]
    assert [m.k_for_n(k, 4) for k in (1, 2, 3, 5)] == [1, 1, 2, 3]  # 1.5 -> 2, 2.5 -> 3
    assert m.k_for_n(1, 8) == 1  # 0.25 -> floor at 1
    for bad in (0, -1, 1.5, True):
        with pytest.raises(ProtocolError, match="k_2"):
            m.k_for_n(bad, 3)
    with pytest.raises(ProtocolError, match="n must"):
        m.k_for_n(2, 0)


def test_prefixed_resolution_applies_k_rule_to_k_2():
    ladders = {"k_grid": [1, 2, 3, 4], "ecutwfc": [45, 55]}
    # n3_kup: succ(k_for_n(k_2, 3)); k_2 = 2 -> 1 -> 2 ; k_2 = 3 -> 2 -> 3
    assert m.resolve_symbolic_tag("n3_kup", {"k_grid": 2}, ladders) == ("k_grid", 2)
    assert m.resolve_symbolic_tag("n3_kup", {"k_grid": 3}, ladders) == ("k_grid", 3)
    # an unprefixed kup is the plain successor, and a non-n<k> prefix is untouched
    assert m.resolve_symbolic_tag("kup", {"k_grid": 3}, ladders) == ("k_grid", 4)
    assert m.resolve_symbolic_tag("n2_epsxxp0.001_kup", {"k_grid": 3}, ladders) == (
        "k_grid",
        4,
    )
    # the k-rule value must itself be on the ladder
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        m.resolve_symbolic_tag("n3_kup", {"k_grid": 3}, {"k_grid": [1, 3]})


def test_ecutup_is_retired_and_misplaced_flags_refused():
    for tag in ("ecutup", "n2_epsxxp0.001_ecutup", "kup_ecutup"):
        with pytest.raises(ProtocolRefusal, match="retired"):
            m.parse_symbolic_tag(tag)
    assert "ecutup" not in m.SYMBOLIC_TAGS
    for tag in ("kup_lock", "n3_kup_x", "kup_ecutwfcup", "dualup_kup"):
        with pytest.raises(ProtocolRefusal, match="last item"):
            m.parse_symbolic_tag(tag)


@pytest.mark.parametrize(
    "stage, tag",
    [
        ("S0.joint.relax", "ecutwfcup"),
        ("S0.joint.restart1.scf", "kup"),
        ("S2S3.iter1.joint", "ecutwfcup"),
        ("S2S3.iter2.restart1.joint", "dualup"),
        ("S2S3.iter1.joint", "convthrup"),
        ("S2S3.iter1.restart2.joint", "kup"),
        ("S7a.scf", "n2_epsxxp0.001_ecutwfcup"),
        ("S7a.restart1.scf", "n2_epszzm0.005_kup"),
        ("S4.n3.scf", "n3_kup"),
        ("S4.n3.restart2.scf", "n3_kup"),
    ],
)
def test_flags_allowed_in_their_sub_matrices(stage, tag):
    m.check_symbolic_allowed(stage, tag)


@pytest.mark.parametrize(
    "stage, tag",
    [
        ("S0.A.relax", "kup"),  # S0 ladders A/B take no flag
        ("S0.joint.scf", "dualup"),  # dualup/convthrup are S2S3 only
        ("S0.joint.scf", "convthrup"),
        ("S2S3.iter1.relax", "kup"),  # only the joint sub-matrices
        ("S2S3.iter1.state", "ecutwfcup"),
        ("S2.scf", "ecutwfcup"),
        ("S4.n2.scf", "n3_kup"),  # n3_kup only in S4.n3
        ("S4.n3.relax", "n3_kup"),
        ("S4.n3.scf", "kup"),  # S4 takes only the n3_ prefixed form
        ("S5.n2n3", "kup"),
        ("S7b.scf", "n4_epsxxp0.001_kup"),
        ("S7a.scf", "kup"),  # S7a needs the n2_ prefix
        ("S7a.scf", "n3_epsxxp0.001_kup"),
        ("S7a.scf", "n2_epsxxp0.001_dualup"),
        ("S2S3.iter1.joint", "n3_kup"),  # a prefix is refused outside S4/S7a
        ("S0.joint.scf", "n3_ecutwfcup"),
    ],
)
def test_flags_refused_outside_their_sub_matrices(stage, tag):
    with pytest.raises(ProtocolRefusal, match="not allowed"):
        m.check_symbolic_allowed(stage, tag)


def test_plans_enumerate_only_allowed_flags_and_never_ecutup(protocol):
    s7a, _ = m.expand_unit(protocol, "S7a")
    names = [n for sub in s7a for n in sub.run_names]
    assert any(n.endswith("_ecutwfcup") for n in names)
    assert not any("ecutup" in n for n in names)
    assert {n.rsplit("_", 1)[1] for n in names if "_kup" in n or "up" in n} >= {
        "ecutwfcup",
        "kup",
    }
    # _sub refuses a flag in a sub-matrix that the table does not allow
    with pytest.raises(ProtocolRefusal, match="not allowed"):
        m._sub("S2S3.iter1.relax", ("relax",), ["kup"], [], (), (2,))
    with pytest.raises(ProtocolRefusal, match="retired"):
        m._sub("S0.joint.relax", ("relax",), ["ecutup"], [], (), (0,))


def test_validate_stage_plan_refuses_disallowed_or_retired_names(protocol):
    kwargs = _plan_kwargs(protocol, "S0")
    plan = m.build_stage_plan(protocol, "S0", **kwargs)
    for name, message in (
        ("S0.A.relax.relax.kup", "not allowed"),
        ("S0.A.relax.relax.ecutup", "retired"),
    ):
        bad = copy.deepcopy(plan)
        sub = bad["submatrices"][0]
        sub["run_names"] = sorted([*sub["run_names"], name])
        with pytest.raises(ProtocolRefusal, match=message):
            m.validate_stage_plan(bad, protocol)
