"""Offline tests: lock graph, pins, ledger, manifests, launch refusals, CLI.

Everything runs in tmp dirs with stub executables; nothing is a real
``pw.x``. ``write_authorization`` is only called on tmp paths.
"""

from __future__ import annotations

import json
import os
import subprocess
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest

from spinham_ml.dft_backends import qe_nv_launch as ln
from spinham_ml.dft_backends import qe_nv_ledger as ledger_lib
from spinham_ml.dft_backends import qe_nv_locks as locks
from spinham_ml.dft_backends.qe_protocol import (
    ProtocolError,
    ProtocolRefusal,
    build_nv_geometry,
    canonical_json,
    canonical_sha256,
    geometry_id,
    load_protocol,
    sha256_bytes,
)

ROOT = Path(__file__).resolve().parents[1]
YAML = ROOT / "configs" / "qe_nv_pilot_protocol.yaml"
H = "b" * 64
SCRATCH = "/scratch/nv"
ROWS = [["0", "1.78", "1.78"], ["1.78", "0", "1.78"], ["1.78", "1.78", "0"]]


@pytest.fixture(scope="module")
def protocol():
    return load_protocol(YAML)


# -- helpers -----------------------------------------------------------------


def make_record(
    protocol, name, prereqs=(), values=None, geometries=(), verdict="locked"
):
    return {
        "schema_version": 1,
        "record": "QE-04-NV-PILOT-LOCK",
        "lock_name": name,
        "protocol_record": protocol.record,
        "protocol_yaml_sha256": protocol.yaml_sha256,
        "prerequisites": sorted(prereqs, key=lambda p: p["lock_name"]),
        "locked_values": values or {},
        "geometries": list(geometries),
        "evidence": [],
        "lock_rule_report_sha256": H,
        "state_check_outcomes": [],
        "decided_by": "Tier H",
        "decision_date": "2026-12-17",
        "verdict": verdict,
    }


def put_lock(protocol, lock_dir, name, **kwargs):
    lock_dir.mkdir(parents=True, exist_ok=True)
    record = make_record(protocol, name, **kwargs)
    sha = canonical_sha256(record)
    (lock_dir / f"{name}.json").write_text(json.dumps(record))
    (lock_dir / f"{name}.sha256").write_text(sha + "\n")
    return sha


def s0_spec(name, ecut=45, k=10, calc="vc-relax", rows=None, a="3.567", **extra):
    geometry = {"a_angstrom": a}
    if rows:
        geometry["cell_rows_angstrom"] = rows
    return {
        "name": name,
        "input_kind": "s0",
        "calculation": calc,
        "settings": {"ecutwfc": str(ecut), "k_grid": str(k)},
        "geometry": geometry,
        "prefix": "nv",
        "outdir": f"{SCRATCH}/{name}",
        "title": name,
        **extra,
    }


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture()
def world(tmp_path, protocol):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("x = 1\n")
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "t@example.org")
    git(repo, "config", "user.name", "t")
    git(repo, "add", "a.py")
    git(repo, "commit", "-qm", "init")
    pseudo = tmp_path / "pseudo"
    pseudo.mkdir()
    pins = {}
    for element in ("C", "N"):
        (pseudo / f"{element}.upf").write_text(f"upf {element}\n")
        pins[element] = {
            "file": f"{element}.upf",
            "sha256": sha256_bytes(f"upf {element}\n".encode()),
            "status": "interchange_evidenced",
        }
    pw = tmp_path / "fake_solver"
    pw.write_text("#!/bin/sh\nexit 0\n")
    pw.chmod(0o755)
    env = ln.Environment(
        protocol=protocol,
        run_root=tmp_path / "root",
        lock_dir=tmp_path / "locks",
        repo_root=repo,
        pins=pins,
        pseudo_dir=str(pseudo),
        executable_paths={"pw_x": str(pw)},
        freeze_digest=lambda: H,
    )
    resources = [
        {
            "supercell_n": 0,
            "role": role,
            "mpi_ranks": 1 if role == "primary" else 2,
            "omp_threads": 1,
            "scratch_dir": SCRATCH,
            "wall_time_seconds": 60,
        }
        for role in ("primary", "rep")
    ]
    return SimpleNamespace(
        env=env, repo=repo, pw=pw, pseudo=pseudo, resources=resources, tmp=tmp_path
    )


def build_plan(world, cap=3):
    world.env.run_root.mkdir(parents=True, exist_ok=True)
    return ln.render_plan(
        world.env,
        "S0",
        resources=world.resources,
        max_total_runs=cap,
        renderer_sources=["a.py"],
    )


def review_and_authorize(world, plan, sha):
    d = world.env.plan_dir
    review = {
        "schema_version": 1,
        "record": ledger_lib.REVIEW_RECORD,
        "plan_unit": plan["plan_unit"],
        "stage_plan_sha256": sha,
        "reviewer": "Tier R test",
        "date": "2026-12-17",
        "verdict": "accept",
    }
    (d / "REVIEW.json").write_text(json.dumps(review))
    phrase = ledger_lib.authorize_phrase(plan["plan_unit"], plan["max_total_runs"], sha)
    ledger_lib.write_authorization(
        d / "AUTHORIZATION.json", plan, sha, phrase, interactive=True
    )


@pytest.fixture()
def ready(world, protocol):
    """Plan, reviewed and authorized; S0.A.relax rendered with two runs; ledger."""
    plan, sha = build_plan(world)
    review_and_authorize(world, plan, sha)
    names = ["S0.A.relax.relax.ecutwfc45", "S0.A.relax.relax.ecutwfc55"]
    ln.render_submatrix(
        world.env,
        plan,
        sha,
        "S0.A.relax",
        [s0_spec(names[0], 45), s0_spec(names[1], 55)],
    )
    ledger_lib.init_ledger(world.env.ledger_path)
    world.plan, world.sha, world.names = plan, sha, names
    return world


def stub_runner(codes):
    calls = []

    def run(argv, cwd, env_vars, timeout, stdout_path):
        calls.append((argv, cwd, env_vars, timeout))
        return codes.pop(0) if codes else 0

    run.calls = calls
    return run


# -- lock graph and pins ------------------------------------------------------


def test_lock_graph_walks_and_matches_yaml(world, protocol):
    d = world.env.lock_dir
    a = put_lock(protocol, d, "LOCK-S0.A")
    b = put_lock(
        protocol, d, "LOCK-S0.B", prereqs=[{"lock_name": "LOCK-S0.A", "lock_sha256": a}]
    )
    graph = locks.verify_lock_graph(
        protocol, d, ["LOCK-S0.B"], expected_hashes={"LOCK-S0.B": b}
    )
    assert set(graph) == {"LOCK-S0.A", "LOCK-S0.B"}


def test_lock_graph_refuses_wrong_listed_prerequisites(world, protocol):
    put_lock(protocol, world.env.lock_dir, "LOCK-S0.B")  # YAML says [LOCK-S0.A]
    with pytest.raises(ProtocolRefusal, match="differ from the protocol"):
        locks.verify_lock_graph(protocol, world.env.lock_dir, ["LOCK-S0.B"])


def test_lock_graph_refuses_transitive_hash_mismatch(world, protocol):
    d = world.env.lock_dir
    put_lock(protocol, d, "LOCK-S0.A")
    put_lock(
        protocol,
        d,
        "LOCK-S0.B",
        prereqs=[{"lock_name": "LOCK-S0.A", "lock_sha256": "c" * 64}],
    )
    with pytest.raises(ProtocolRefusal, match="prerequisite LOCK-S0.A hash"):
        locks.verify_lock_graph(protocol, d, ["LOCK-S0.B"])


def test_lock_graph_refuses_missing_stored_hash_and_expected_mismatch(world, protocol):
    d = world.env.lock_dir
    sha = put_lock(protocol, d, "LOCK-S0.A")
    with pytest.raises(ProtocolRefusal, match="named by the plan"):
        locks.verify_lock_graph(
            protocol, d, ["LOCK-S0.A"], expected_hashes={"LOCK-S0.A": "d" * 64}
        )
    (d / "LOCK-S0.A.sha256").write_text("e" * 64)
    with pytest.raises(ProtocolError, match="lock_sha256 mismatch"):
        locks.verify_lock_graph(protocol, d, ["LOCK-S0.A"])
    (d / "LOCK-S0.A.sha256").unlink()
    with pytest.raises(ProtocolRefusal, match="missing"):
        locks.verify_lock_graph(protocol, d, ["LOCK-S0.A"])
    assert sha


def test_lock_graph_refuses_cycle(world, protocol):
    d = world.env.lock_dir
    put_lock(
        protocol, d, "LOCK-X1", prereqs=[{"lock_name": "LOCK-X2", "lock_sha256": H}]
    )
    put_lock(
        protocol, d, "LOCK-X2", prereqs=[{"lock_name": "LOCK-X1", "lock_sha256": H}]
    )
    with pytest.raises(ProtocolRefusal, match="cycle"):
        locks.verify_lock_graph(protocol, d, ["LOCK-X1"])


def test_lock_graph_refuses_tampered_record_and_foreign_protocol(world, protocol):
    d = world.env.lock_dir
    put_lock(protocol, d, "LOCK-S0.A")
    record = json.loads((d / "LOCK-S0.A.json").read_text())
    record["decision_date"] = "2026-12-18"
    (d / "LOCK-S0.A.json").write_text(json.dumps(record))
    with pytest.raises(ProtocolError, match="mismatch"):
        locks.verify_lock_graph(protocol, d, ["LOCK-S0.A"])
    record = make_record(protocol, "LOCK-S0.A")
    record["protocol_yaml_sha256"] = "f" * 64
    (d / "LOCK-S0.A.json").write_text(json.dumps(record))
    (d / "LOCK-S0.A.sha256").write_text(canonical_sha256(record))
    with pytest.raises(ProtocolError, match="protocol_yaml_sha256"):
        locks.verify_lock_graph(protocol, d, ["LOCK-S0.A"])


def test_executable_pin_goes_through_resolver(world):
    got = locks.resolve_pinned_executables({"pw_x": str(world.pw)})
    assert got["pw_x"]["sha256"] == sha256_bytes(world.pw.read_bytes())
    plain = world.tmp / "plain"
    plain.write_text("x")
    with pytest.raises(ProtocolRefusal, match="pw_x"):
        locks.resolve_pinned_executables({"pw_x": str(plain)})
    with pytest.raises(ProtocolError, match="absolute"):
        locks.resolve_pinned_executables({"pw_x": "pw.x"})
    with pytest.raises(ProtocolError, match="unknown role"):
        locks.resolve_pinned_executables({"mpirun": str(world.pw)})


def test_upf_pin_verification(world):
    env = world.env
    assert set(locks.verify_upf_pins(env.pins, env.pseudo_dir, ["C", "N"])) == {
        "C",
        "N",
    }
    (world.pseudo / "C.upf").write_text("changed\n")
    with pytest.raises(ProtocolRefusal, match="UPF hash"):
        locks.verify_upf_pins(env.pins, env.pseudo_dir, ["C"])
    with pytest.raises(ProtocolRefusal, match="no pinned UPF"):
        locks.verify_upf_pins(env.pins, env.pseudo_dir, ["B"])
    failed = {"C": {**env.pins["C"], "status": "interchange_failed"}}
    with pytest.raises(ProtocolRefusal, match="interchange_failed"):
        locks.verify_upf_pins(failed, env.pseudo_dir, ["C"])


# -- ledger -------------------------------------------------------------------


def test_ledger_chain_and_replay(tmp_path):
    path = tmp_path / "LEDGER.jsonl"
    ledger_lib.init_ledger(path)
    with pytest.raises(ProtocolRefusal, match="already exists"):
        ledger_lib.init_ledger(path)
    with ledger_lib.LockedLedger(path) as ledger:
        first = ledger.append_start(
            stage_plan_sha256=H,
            matrix_sha256=H,
            prerequisites=[],
            run_name="S0.A.relax.x",
        )
        assert first["seq"] == 0
        assert first["previous_line_sha256"] == sha256_bytes(b"")
        with pytest.raises(ProtocolRefusal, match="replay"):
            ledger.append_start(
                stage_plan_sha256=H,
                matrix_sha256=H,
                prerequisites=[],
                run_name="S0.A.relax.x",
            )
        ledger.append_end(
            stage_plan_sha256=H, matrix_sha256=H, run_name="S0.A.relax.x", exit_code=-9
        )
    entries = ledger_lib.read_ledger(path)
    assert [e["event"] for e in entries] == ["launch_start", "launch_end"]
    assert path.read_bytes().endswith(b"\n")


def _two_line_ledger(tmp_path):
    path = tmp_path / "L.jsonl"
    ledger_lib.init_ledger(path)
    with ledger_lib.LockedLedger(path) as ledger:
        ledger.append_start(
            stage_plan_sha256=H, matrix_sha256=H, prerequisites=[], run_name="S0.r"
        )
        ledger.append_end(
            stage_plan_sha256=H, matrix_sha256=H, run_name="S0.r", exit_code=0
        )
    return path


def test_ledger_detects_defects(tmp_path):
    path = _two_line_ledger(tmp_path)
    lines = path.read_bytes().split(b"\n")[:-1]
    cases = {
        "edited": [lines[0].replace(b'"seq":0', b'"seq":0 ')] + lines[1:],
        "removed": lines[1:],
        "orphan": [lines[1]],
        "malformed": [lines[0], b"{not json"],
        "chain": [
            lines[0].replace(b'"exit', b'"exit'),
            lines[1].replace(sha256_bytes(lines[0]).encode(), b"0" * 64),
        ],
        "duplicate_end": [*lines, lines[1]],
    }
    for label, content in cases.items():
        with pytest.raises(ProtocolError):
            ledger_lib.validate_chain(b"\n".join(content) + b"\n")
        assert label
    with pytest.raises(ProtocolRefusal, match="no LF"):
        ledger_lib.validate_chain(b"\n".join(lines))


def test_ledger_orphan_end_for_other_matrix(tmp_path):
    path = _two_line_ledger(tmp_path)
    start, end = path.read_bytes().split(b"\n")[:2]
    bad = json.loads(end)
    bad["matrix_sha256"] = "9" * 64
    with pytest.raises(ProtocolRefusal, match="orphan"):
        ledger_lib.validate_chain(start + b"\n" + canonical_json(bad) + b"\n")


def test_ledger_missing_and_locked(tmp_path):
    with pytest.raises(ProtocolRefusal, match="missing"):
        ledger_lib.read_ledger(tmp_path / "none.jsonl")
    with pytest.raises(ProtocolRefusal, match="missing"):
        with ledger_lib.LockedLedger(tmp_path / "none.jsonl"):
            pass
    path = _two_line_ledger(tmp_path)
    with ledger_lib.LockedLedger(path):
        with pytest.raises(ProtocolRefusal, match="locked by another"):
            with ledger_lib.LockedLedger(path):
                pass


# -- authorization ------------------------------------------------------------


def test_authorize_needs_tty_and_exact_phrase(world, tmp_path):
    plan, sha = build_plan(world)
    target = tmp_path / "AUTHORIZATION.json"
    phrase = ledger_lib.authorize_phrase("S0", plan["max_total_runs"], sha)
    assert phrase == f"AUTHORIZE S0 {plan['max_total_runs']} {sha[:12]}"
    with pytest.raises(ProtocolRefusal, match="TTY"):
        ledger_lib.write_authorization(target, plan, sha, phrase, interactive=False)
    for wrong in ("", phrase + " ", phrase.lower(), phrase.replace("S0", "S1")):
        with pytest.raises(ProtocolRefusal, match="phrase"):
            ledger_lib.write_authorization(target, plan, sha, wrong, interactive=True)
    assert not target.exists()
    record = ledger_lib.write_authorization(target, plan, sha, phrase, interactive=True)
    assert json.loads(target.read_text()) == record
    with pytest.raises(ProtocolRefusal, match="already exists"):
        ledger_lib.write_authorization(target, plan, sha, phrase, interactive=True)


# -- render, manifests, check, launch -----------------------------------------


def test_render_writes_manifest_and_sums(ready):
    env = ready.env
    directory = env.run_dir("S0.A.relax", ready.names[0])
    manifest = json.loads((directory / "manifest.json").read_text())
    matrix = json.loads(env.matrix_path("S0.A.relax").read_text())
    assert manifest["stage_plan_sha256"] == ready.sha
    assert manifest["matrix_sha256"] == canonical_sha256(matrix)
    assert manifest["protocol_yaml_sha256"] == env.protocol.yaml_sha256
    assert manifest["resources"] == matrix["runs"][0]["resources"]
    assert manifest["parent_geometry_id"] == "none"
    ln.verify_sums(directory)
    (directory / "pw.in").write_text("changed")
    with pytest.raises(ProtocolRefusal, match="differs from SHA256SUMS"):
        ln.verify_sums(directory)


def test_happy_path_check_dry_run_and_launch(ready):
    env = ready.env
    dry = ln.dry_run(env, "S0.A.relax", ready.names[:1])
    assert dry[0][1] == [[str(ready.pw), "-in", "pw.in"]]
    runner = stub_runner([0, 3])
    results = ln.launch(env, "S0.A.relax", ready.names, execute=True, runner=runner)
    assert [r["exit_code"] for r in results] == [0, 3]
    assert runner.calls[0][2] == {"OMP_NUM_THREADS": "1"}
    entries = ledger_lib.read_ledger(env.ledger_path)
    assert [e["event"] for e in entries] == ["launch_start", "launch_end"] * 2
    assert entries[0]["stage_plan_sha256"] == ready.sha


def test_launch_with_real_stub_executable(ready):
    env = ready.env
    results = ln.launch(env, "S0.A.relax", ready.names[:1], execute=True)
    assert results == [{"run_name": ready.names[0], "exit_code": 0}]


def test_launch_requires_execute_and_names(ready):
    env = ready.env
    with pytest.raises(ProtocolRefusal, match="--execute"):
        ln.launch(env, "S0.A.relax", ready.names, execute=False)
    with ledger_lib.LockedLedger(env.ledger_path) as ledger:
        for names in ([], [ready.names[0]] * 2):
            with pytest.raises(ProtocolRefusal, match="explicit"):
                ln.check_launch(env, "S0.A.relax", names, ledger=ledger)


def test_replay_failed_run_and_cap(ready):
    env = ready.env
    ln.launch(env, "S0.A.relax", ready.names[:1], execute=True, runner=stub_runner([1]))
    with pytest.raises(ProtocolRefusal, match="replay"):
        ln.launch(
            env, "S0.A.relax", ready.names[:1], execute=True, runner=stub_runner([])
        )
    # cap is 3: one used, requesting a second works, a third plus fourth would not
    ln.launch(env, "S0.A.relax", ready.names[1:], execute=True, runner=stub_runner([]))
    assert (
        ledger_lib.LockedLedger(env.ledger_path).__enter__().starts_for_plan(ready.sha)
        == 2
    )


def test_cap_counted_before_any_run(world, protocol):
    plan, sha = build_plan(world, cap=1)
    review_and_authorize(world, plan, sha)
    names = ["S0.A.relax.relax.ecutwfc45", "S0.A.relax.relax.ecutwfc55"]
    ln.render_submatrix(
        world.env, plan, sha, "S0.A.relax", [s0_spec(names[0]), s0_spec(names[1], 55)]
    )
    ledger_lib.init_ledger(world.env.ledger_path)
    runner = stub_runner([])
    with pytest.raises(ProtocolRefusal, match="cap"):
        ln.launch(world.env, "S0.A.relax", names, execute=True, runner=runner)
    assert runner.calls == []
    assert ledger_lib.read_ledger(world.env.ledger_path) == []


def test_replay_across_plans_by_run_name(ready):
    env = ready.env
    with ledger_lib.LockedLedger(env.ledger_path) as ledger:
        ledger.append_start(
            stage_plan_sha256="1" * 64,
            matrix_sha256="2" * 64,
            prerequisites=[],
            run_name=ready.names[0],
        )
    with pytest.raises(ProtocolRefusal, match="replay"):
        ln.launch(
            env, "S0.A.relax", ready.names[:1], execute=True, runner=stub_runner([])
        )


def test_missing_and_broken_ledger(ready):
    env = ready.env
    env.ledger_path.write_bytes(
        canonical_json(
            {
                "schema_version": 1,
                "record": ledger_lib.LEDGER_RECORD,
                "event": "launch_end",
                "seq": 0,
                "previous_line_sha256": sha256_bytes(b""),
                "stage_plan_sha256": H,
                "matrix_sha256": H,
                "run_name": "orphan",
                "exit_code": 0,
                "date": "2026-12-17T00:00:00Z",
            }
        )
        + b"\n"
    )
    with pytest.raises(ProtocolRefusal, match="orphan"):
        ln.launch(
            env, "S0.A.relax", ready.names[:1], execute=True, runner=stub_runner([])
        )
    env.ledger_path.unlink()
    with pytest.raises(ProtocolRefusal, match="missing"):
        ln.launch(
            env, "S0.A.relax", ready.names[:1], execute=True, runner=stub_runner([])
        )


@pytest.mark.parametrize("which", ["REVIEW.json", "AUTHORIZATION.json"])
def test_missing_review_or_authorization(ready, which):
    (ready.env.plan_dir / which).unlink()
    with pytest.raises(ProtocolRefusal, match=which):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


@pytest.mark.parametrize("which", ["REVIEW.json", "AUTHORIZATION.json"])
@pytest.mark.parametrize("change", ["hash", "unit", "verdict"])
def test_mismatched_review_or_authorization(ready, which, change):
    path = ready.env.plan_dir / which
    record = json.loads(path.read_text())
    if change == "hash":
        record["stage_plan_sha256"] = "7" * 64
    elif change == "unit":
        record["plan_unit"] = "S1"
        if which == "AUTHORIZATION.json":
            record["phrase"] = ledger_lib.authorize_phrase(
                "S1", record["max_total_runs"], record["stage_plan_sha256"]
            )
    else:
        if which == "AUTHORIZATION.json":
            record["phrase"] = "AUTHORIZE S0 3 000000000000"
        else:
            record["verdict"] = "reject"
    path.write_text(json.dumps(record))
    with pytest.raises(ProtocolError):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_stage_and_run_not_in_plan(ready):
    env = ready.env
    with pytest.raises(ProtocolRefusal, match="not in the stage plan"):
        ln.launch(
            env, "S0.Z.relax", ready.names[:1], execute=True, runner=stub_runner([])
        )
    with pytest.raises(ProtocolRefusal, match="not enumerated"):
        ln.launch(
            env,
            "S0.A.relax",
            ["S0.A.relax.relax.ecutwfc46"],
            execute=True,
            runner=stub_runner([]),
        )
    with pytest.raises(ProtocolRefusal, match="not enumerated"):
        ln.render_submatrix(
            env, ready.plan, ready.sha, "S0.A.relax", [s0_spec("S0.A.relax.relax.q")]
        )


def test_modified_input_refused(ready):
    directory = ready.env.run_dir("S0.A.relax", ready.names[0])
    (directory / "pw.in").write_text("tampered\n")
    with pytest.raises(ProtocolRefusal, match="SHA256SUMS"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )
    # even with SUMS and manifest regenerated, the matrix hash still binds the input
    ln.write_sums(directory)
    with pytest.raises(ProtocolRefusal, match="modified|differ"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_modified_spec_changes_recomputed_input(ready):
    directory = ready.env.run_dir("S0.A.relax", ready.names[0])
    spec = json.loads((directory / "run_spec.json").read_text())
    spec["settings"]["ecutwfc"] = "55"
    (directory / "run_spec.json").write_text(json.dumps(spec))
    ln.write_sums(directory)
    with pytest.raises(ProtocolRefusal, match="recomputed inputs"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def _retarget(env, stage, mutate):
    """Rewrite a matrix and its manifests consistently (to test later checks)."""
    path = env.matrix_path(stage)
    matrix = json.loads(path.read_text())
    mutate(matrix)
    sha = canonical_sha256(matrix)
    path.write_bytes(canonical_json(matrix) + b"\n")
    for run in matrix["runs"]:
        directory = env.run_dir(stage, run["name"])
        manifest = json.loads((directory / "manifest.json").read_text())
        manifest.update(
            matrix_sha256=sha,
            resources=run["resources"],
            executables=run["executables"],
            upf_sha256=run["upf_sha256"],
            geometry_id=run["geometry_id"],
        )
        (directory / "manifest.json").write_bytes(canonical_json(manifest) + b"\n")
        ln.write_sums(directory)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda m: m["runs"][0]["resources"].update(mpi_ranks=8), "resources differ"),
        (
            lambda m: m["runs"][0]["executables"]["pw_x"].update(sha256="3" * 64),
            "executables differ",
        ),
        (lambda m: m["runs"][0]["upf_sha256"].update(C="4" * 64), "UPF hashes differ"),
        (lambda m: m["runs"][0].update(geometry_id="5" * 64), "geometry differs"),
        (
            lambda m: m["prerequisites"].append(
                {"lock_name": "LOCK-S0", "lock_sha256": H}
            ),
            "prerequisites differ",
        ),
        (
            lambda m: m.update(stage_plan_sha256="6" * 64),
            "does not name this stage plan",
        ),
    ],
)
def test_matrix_tampering_refused(ready, mutation, message):
    _retarget(ready.env, "S0.A.relax", mutation)
    with pytest.raises(ProtocolRefusal, match=message):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_supercell_outside_unit_refused(ready, monkeypatch):
    real = ln.plan_units

    def other(protocol):
        units = real(protocol)
        return {
            **units,
            "S0": units["S0"].__class__(
                **{**units["S0"].__dict__, "supercell_n": (2,)}
            ),
        }

    monkeypatch.setattr(ln, "plan_units", other)
    with pytest.raises(ProtocolRefusal, match="outside the unit"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_defect_size_without_resources_refused_at_render(world, protocol):
    plan, sha = build_plan(world)
    geometry = build_nv_geometry(2, "3.567", role="x")
    spec = {
        "name": "S0.A.relax.relax.ecutwfc45",
        "input_kind": "defect",
        "calculation": "relax",
        "settings": {
            "ecutwfc": "45",
            "ecutrho": "360",
            "conv_thr": "1e-10",
            "k_grid": "10",
        },
        "geometry": {"object": geometry},
        "prefix": "p",
        "outdir": f"{SCRATCH}/o",
        "title": "t",
    }
    with pytest.raises(ProtocolRefusal, match="need exactly one primary entry"):
        ln.render_submatrix(world.env, plan, sha, "S0.A.relax", [spec])
    assert geometry_id(geometry)


def test_outdir_outside_scratch_refused(ready):
    directory = ready.env.run_dir("S0.A.relax", ready.names[0])
    spec = json.loads((directory / "run_spec.json").read_text())
    spec["outdir"] = "/elsewhere/x"
    (directory / "run_spec.json").write_text(json.dumps(spec))
    ln.write_sums(directory)
    with pytest.raises(ProtocolRefusal):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_renderer_drift_refused(ready):
    repo = ready.repo
    (repo / "a.py").write_text("x = 2\n")
    with pytest.raises(ProtocolRefusal, match="uncommitted"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )
    git(repo, "commit", "-qam", "change")
    with pytest.raises(ProtocolRefusal, match="renderer identity"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_dependency_freeze_drift_refused(ready):
    ready.env.freeze_digest = lambda: "8" * 64
    with pytest.raises(ProtocolRefusal, match="renderer identity"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_executable_and_upf_drift_refused(ready):
    (ready.pseudo / "N.upf").write_text("drift\n")
    with pytest.raises(ProtocolRefusal, match="UPF hash"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )
    (ready.pseudo / "N.upf").write_text("upf N\n")
    ready.pw.write_text("#!/bin/sh\nexit 1\n")
    with pytest.raises(ProtocolRefusal, match="drift"):
        ln.launch(
            ready.env,
            "S0.A.relax",
            ready.names[:1],
            execute=True,
            runner=stub_runner([]),
        )


def test_gate_evidence_mismatch(ready, tmp_path):
    evidence = tmp_path / "evidence.json"
    evidence.write_text("ok")
    plan = {
        **ready.plan,
        "gates": [{"name": "g", "evidence_sha256": sha256_bytes(b"ok")}],
    }
    ready.env.gate_evidence = {"g": str(evidence)}
    ln.verify_environment(ready.env, plan)
    evidence.write_text("changed")
    with pytest.raises(ProtocolRefusal, match="evidence hash mismatch"):
        ln.verify_environment(ready.env, plan)
    ready.env.gate_evidence = {}
    with pytest.raises(ProtocolRefusal, match="evidence is missing"):
        ln.verify_environment(ready.env, plan)


def test_missing_resource_field_and_rep_entry_problems(world):
    fresh = [dict(r) for r in world.resources]
    bad = [dict(r) for r in fresh]
    del bad[0]["wall_time_seconds"]
    world.resources = bad
    with pytest.raises(ProtocolError, match="wall_time_seconds"):
        build_plan(world)
    world.resources = [r for r in fresh if r["role"] == "primary"]
    with pytest.raises(ProtocolError, match="rep entry"):
        build_plan(world)
    world.resources = [{**r, "mpi_ranks": 1} for r in fresh]
    with pytest.raises(ProtocolError, match="rep mpi_ranks must differ"):
        build_plan(world)


# -- restart, dependents, value rules, rep inputs ------------------------------


def _chain_locks(world, protocol, a_values=None, relax_verdict="locked"):
    d = world.env.lock_dir
    gid = ln.s0_geometry_id({"a_angstrom": "3.567", "cell_rows_angstrom": ROWS})
    return put_lock(
        protocol,
        d,
        "LOCK-S0.A.relax",
        geometries=[
            {
                "role": "pristine",
                "supercell_n": 0,
                "geometry_id": gid,
                "run_name": "S0.A.relax.relax.ecutwfc45",
            }
        ],
        verdict=relax_verdict,
    )


def _render_dependent(world, protocol, stage, name, spec, verdict="locked"):
    plan, sha = build_plan(world)
    review_and_authorize(world, plan, sha)
    _chain_locks(world, protocol, relax_verdict=verdict)
    ln.render_submatrix(world.env, plan, sha, stage, [spec])
    ledger_lib.init_ledger(world.env.ledger_path)
    return plan, sha


def test_dependent_with_locked_predecessor_passes(world, protocol):
    name = "S0.A.scf.scf.ecutwfc45"
    spec = s0_spec(name, 45, calc="scf", rows=ROWS)
    _render_dependent(world, protocol, "S0.A.scf", name, spec)
    ln.launch(world.env, "S0.A.scf", [name], execute=True, runner=stub_runner([]))


def test_dependent_after_unconverged_relax_refused(world, protocol):
    name = "S0.A.scf.scf.ecutwfc45"
    spec = s0_spec(name, 45, calc="scf", rows=ROWS)
    _render_dependent(
        world, protocol, "S0.A.scf", name, spec, verdict="relax_not_converged"
    )
    with pytest.raises(ProtocolRefusal, match="not locked"):
        ln.launch(world.env, "S0.A.scf", [name], execute=True, runner=stub_runner([]))


def test_restart_needs_relax_not_converged(world, protocol):
    name = "S0.A.restart1.relax.ecutwfc45"
    _render_dependent(world, protocol, "S0.A.restart1", name, s0_spec(name, 45))
    with pytest.raises(ProtocolRefusal, match="relax_not_converged"):
        ln.launch(
            world.env, "S0.A.restart1", [name], execute=True, runner=stub_runner([])
        )


def test_restart_after_unconverged_relax_passes(world, protocol):
    name = "S0.A.restart1.relax.ecutwfc45"
    _render_dependent(
        world,
        protocol,
        "S0.A.restart1",
        name,
        s0_spec(name, 45),
        verdict="relax_not_converged",
    )
    ln.launch(world.env, "S0.A.restart1", [name], execute=True, runner=stub_runner([]))


def test_predecessor_rules_direct():
    graph = {
        "LOCK-S0.A.relax": ({"verdict": "locked"}, H),
        "LOCK-S0.A.restart1": ({"verdict": "locked"}, H),
    }
    ln._check_predecessors("S0.A.scf", ["LOCK-S0.A.relax"], graph)
    ln._check_predecessors("S0.A.restart1.scf", ["LOCK-S0.A.restart1"], graph)
    with pytest.raises(ProtocolRefusal, match="dependent predecessor"):
        ln._check_predecessors("S0.A.scf", ["LOCK-S0.A.restart1"], graph)
    with pytest.raises(ProtocolRefusal, match="dependent predecessor"):
        ln._check_predecessors("S0.A.restart1.scf", ["LOCK-S0.A.relax"], graph)
    with pytest.raises(ProtocolRefusal, match="wrong restart predecessor"):
        ln._check_predecessors("S0.A.restart2", ["LOCK-S0.A.relax"], graph)


def test_non_whitelisted_and_record_mismatched_values(world, protocol):
    plan, sha = build_plan(world)
    _chain_locks(world, protocol)
    bad_geometry = ln.s0_geometry_id({"a_angstrom": "3.6", "cell_rows_angstrom": ROWS})
    for spec, message in (
        (
            s0_spec("S0.A.scf.scf.ecutwfc45", 46, calc="scf", rows=ROWS),
            "neither whitelisted",
        ),
        (
            s0_spec("S0.A.scf.scf.ecutwfc45", 45, calc="scf", rows=ROWS, a="3.6"),
            "not a geometries entry",
        ),
    ):
        with pytest.raises(ProtocolRefusal, match=message):
            ln.render_submatrix(world.env, plan, sha, "S0.A.scf", [spec])
    assert bad_geometry
    with pytest.raises(ProtocolRefusal, match="starting lattice"):
        ln.render_submatrix(
            world.env,
            plan,
            sha,
            "S0.A.relax",
            [s0_spec("S0.A.relax.relax.ecutwfc45", a="3.6")],
        )


def test_s0_joint_record_values_and_symbolic_tags(world, protocol):
    d = world.env.lock_dir
    a = put_lock(protocol, d, "LOCK-S0.A")
    values = {
        "ecutwfc": {"value": 65, "unit": "Ry"},
        "k_grid": {"value": 10, "unit": "n"},
    }
    put_lock(
        protocol,
        d,
        "LOCK-S0.B",
        prereqs=[{"lock_name": "LOCK-S0.A", "lock_sha256": a}],
        values=values,
    )
    plan, sha = build_plan(world, cap=5)
    review_and_authorize(world, plan, sha)
    stage = "S0.joint.relax"
    ok = [
        s0_spec(f"{stage}.relax.lock", 65, 10),
        s0_spec(f"{stage}.relax.ecutwfcup", 80, 10),
        s0_spec(f"{stage}.relax.kup", 65, 12),
    ]
    ln.render_submatrix(world.env, plan, sha, stage, ok)
    for spec, message in (
        (s0_spec(f"{stage}.relax.lock", 80, 10), "differs from the record"),
        (s0_spec(f"{stage}.relax.ecutwfcup", 100, 10), "record-derived value 80"),
        (s0_spec(f"{stage}.relax.kup", 65, 10), "record-derived value 12"),
    ):
        shutil_rm(world.env.run_dir(stage, spec["name"]))
        with pytest.raises(ProtocolRefusal, match=message):
            ln.render_submatrix(world.env, plan, sha, stage, [spec])


def shutil_rm(path):
    import shutil

    shutil.rmtree(path, ignore_errors=True)


def test_rep_runs_equal_partner_outside_exceptions(world, protocol):
    d = world.env.lock_dir
    a = put_lock(protocol, d, "LOCK-S0.A")
    values = {
        "ecutwfc": {"value": 65, "unit": "Ry"},
        "k_grid": {"value": 10, "unit": "n"},
    }
    put_lock(
        protocol,
        d,
        "LOCK-S0.B",
        prereqs=[{"lock_name": "LOCK-S0.A", "lock_sha256": a}],
        values=values,
    )
    plan, sha = build_plan(world, cap=5)
    review_and_authorize(world, plan, sha)
    ledger_lib.init_ledger(world.env.ledger_path)
    stage = "S0.joint.relax"
    partner = f"{stage}.relax.lock"
    rep = f"{stage}.rep.relax_lock"
    rep_spec = s0_spec(rep, 65, 10)
    ln.render_submatrix(
        world.env, plan, sha, stage, [s0_spec(partner, 65, 10), rep_spec]
    )
    with ledger_lib.LockedLedger(world.env.ledger_path) as ledger:
        ln.check_launch(world.env, stage, [rep, partner], ledger=ledger)
    # rep runs use the rep resources entry (2 ranks); the partner the primary one
    _plan, _sha, prepared = ln.check_launch(
        world.env, stage, [rep, partner], ledger=None
    )
    assert {r.name: r.resources["mpi_ranks"] for r in prepared} == {
        rep: 2,
        partner: 1,
    }
    assert ln.select_resources(plan["resources"], "rep", 0)["mpi_ranks"] == 2


def _joint_world(world, protocol):
    d = world.env.lock_dir
    a = put_lock(protocol, d, "LOCK-S0.A")
    values = {
        "ecutwfc": {"value": 65, "unit": "Ry"},
        "k_grid": {"value": 10, "unit": "n"},
    }
    put_lock(
        protocol,
        d,
        "LOCK-S0.B",
        prereqs=[{"lock_name": "LOCK-S0.A", "lock_sha256": a}],
        values=values,
    )
    plan, sha = build_plan(world, cap=5)
    review_and_authorize(world, plan, sha)
    ledger_lib.init_ledger(world.env.ledger_path)
    stage = "S0.joint.relax"
    partner = f"{stage}.relax.lock"
    rep = f"{stage}.rep.relax_lock"
    ln.render_submatrix(
        world.env,
        plan,
        sha,
        stage,
        [s0_spec(partner, 65, 10), s0_spec(rep, 65, 10)],
    )
    return stage, partner, rep


def test_pair_must_be_launched_together(world, protocol):
    """Launch check 9: either member alone is refused."""
    stage, partner, rep = _joint_world(world, protocol)
    for alone in ([rep], [partner]):
        with pytest.raises(ProtocolRefusal, match="same launch"):
            ln.check_launch(world.env, stage, alone, ledger=None)
    ln.check_launch(world.env, stage, [partner, rep], ledger=None)


def test_paired_runs_rules():
    stage = "S4.n3.scf"
    enumerated = [
        f"{stage}.{k}.{t}" for k in ("scf", "gipaw") for t in ("n3", "n3_kup")
    ]
    assert ln.paired_runs(stage, f"{stage}.scf.n3_kup", enumerated) == {
        f"{stage}.scf.n3"
    }
    assert ln.paired_runs(stage, f"{stage}.gipaw.n3", enumerated) == {
        f"{stage}.gipaw.n3_kup"
    }
    # a launch naming only one member of an n3/n3_kup pair is refused
    with pytest.raises(ProtocolRefusal, match="same launch"):
        ln._check_pairs_together(stage, [f"{stage}.scf.n3_kup"], enumerated)
    with pytest.raises(ProtocolRefusal, match="same launch"):
        ln._check_pairs_together(stage, [f"{stage}.gipaw.n3"], enumerated)
    ln._check_pairs_together(
        stage, [f"{stage}.scf.n3_kup", f"{stage}.scf.n3"], enumerated
    )
    rep_stage = "S5.n2n3"
    names = [f"{rep_stage}.scf.n2", f"{rep_stage}.rep.scf_n2"]
    assert ln.paired_runs(rep_stage, names[0], names) == {names[1]}
    assert ln.paired_runs(rep_stage, names[1], names) == {names[0]}


def test_rep_input_identity_and_partner_size_checks(world, protocol):
    """Launch checks 8 and 2 on the rendered inputs and the matrix sizes."""
    stage, partner, rep = _joint_world(world, protocol)
    matrix = json.loads(world.env.matrix_path(stage).read_text())
    text = "&c\n prefix = 'a'\n ecutwfc = 65\n/\n"
    rendered = {partner: {"pw.in": text}, rep: {"pw.in": text.replace("'a'", "'b'")}}
    ln._check_rep_partners(world.env, stage, {}, matrix, [rep, partner], rendered)
    drift = {**rendered, partner: {"pw.in": text.replace("65", "66")}}
    with pytest.raises(ProtocolRefusal, match="rep input differs"):
        ln._check_rep_partners(world.env, stage, {}, matrix, [rep, partner], drift)
    missing = {**rendered, partner: {"other.in": text}}
    with pytest.raises(ProtocolRefusal, match="files differ"):
        ln._check_rep_partners(world.env, stage, {}, matrix, [rep, partner], missing)
    with pytest.raises(ProtocolRefusal, match="was not checked"):
        ln._check_rep_partners(
            world.env, stage, {}, matrix, [rep], {rep: rendered[rep]}
        )
    resized = json.loads(json.dumps(matrix))
    for run in resized["runs"]:
        if run["name"] == partner:
            run["supercell_n"] = 2
    with pytest.raises(ProtocolRefusal, match="supercell_n differs"):
        ln._check_rep_partners(world.env, stage, {}, resized, [rep, partner], rendered)
    gone = {**matrix, "runs": [r for r in matrix["runs"] if r["name"] != partner]}
    with pytest.raises(ProtocolRefusal, match="not in the matrix"):
        ln._check_rep_partners(world.env, stage, {}, gone, [rep, partner], rendered)


def test_rep_geometry_exception_only_for_scf_like_partners():
    cell = "CELL_PARAMETERS angstrom\n1 0 0\n\nATOMIC_POSITIONS crystal\nC 0 0 0\n"
    other = cell.replace("1 0 0", "2 0 0")
    assert ln.rep_inputs_equal(cell, other, geometry_from_rep=True)
    assert not ln.rep_inputs_equal(cell, other, geometry_from_rep=False)


def test_run_resources_and_size_bind_to_plan(world, protocol, monkeypatch):
    """Launch checks 2 and 3 for a rep run."""
    stage, partner, rep = _joint_world(world, protocol)
    original = ln.select_resources

    def primary_only(resources, kind, n):
        return original(resources, "scf", n)

    monkeypatch.setattr(ln, "select_resources", primary_only)
    with pytest.raises(ProtocolRefusal, match="resources differ from the plan"):
        ln.check_launch(world.env, stage, [rep, partner], ledger=None)
    monkeypatch.undo()
    real = ln.geometry_of

    def wrong_size(spec):
        gid, _size, obj = real(spec)
        return gid, 3, obj

    monkeypatch.setattr(ln, "geometry_of", wrong_size)
    with pytest.raises(ProtocolRefusal, match="geometry differs from the matrix"):
        ln.check_launch(world.env, stage, [rep, partner], ledger=None)


def test_rep_input_comparison_exceptions():
    partner = "&c\n prefix = 'a'\n outdir = '/x'\n title = 't'\n ecutwfc = 45\n/\n"
    same = partner.replace("'a'", "'b'").replace("/x", "/y").replace("'t'", "'u'")
    assert ln.rep_inputs_equal(partner, same, geometry_from_rep=False)
    assert not ln.rep_inputs_equal(
        partner, same.replace("45", "46"), geometry_from_rep=False
    )
    cell = (
        "CELL_PARAMETERS angstrom\n1 0 0\n\n"
        "ATOMIC_POSITIONS crystal\nC 0 0 0\n\nK_POINTS\n"
    )
    other = cell.replace("1 0 0", "2 0 0")
    assert not ln.rep_inputs_equal(cell, other, geometry_from_rep=False)
    assert ln.rep_inputs_equal(cell, other, geometry_from_rep=True)


def test_k_rule_and_symbolic_helpers():
    assert [ln.k_rule(k, 3) for k in (1, 2, 3, 4)] == [1, 1, 2, 3]
    assert [ln.k_rule(k, 4) for k in (1, 3, 5)] == [1, 2, 3]  # halves round up
    assert ln.k_rule(4, 2) == 4
    assert ln.k_rule("3", 4) == 2  # records hold canonical strings or ints
    assert ln.k_rule(5, 4) == ln.k_for_n(5, 4)  # one implementation


# -- R12-1 derived values --------------------------------------------------------


def fake_graph(**records):
    """``name -> {key: value}`` as a lock graph of minimal records."""
    return {
        name: (
            {
                "locked_values": {
                    k: {"value": v, "unit": "x"} for k, v in values.items()
                },
                "geometries": [],
            },
            H,
        )
        for name, values in records.items()
    }


S2S3_BASE = {
    "ecutwfc": 65,
    "ecutrho": 520,
    "conv_thr": "0.0000000001",
    "k_grid": 2,
}
JOINT = "S2S3.iter1.joint"
JOINT_ALLOWED = ["LOCK-S2", "LOCK-S2S3.iter1.relax"]
FULL = ("ecutwfc", "ecutrho", "conv_thr", "k_grid")


def derive(protocol, stage, tag, graph, allowed, *, n=2, keys=FULL):
    return ln.expected_values(
        protocol,
        stage=stage,
        tag=tag,
        supercell_n=n,
        graph=graph,
        allowed=allowed,
        keys=keys,
    )


def test_flags_derive_only_the_named_keys(protocol):
    graph = fake_graph(**{"LOCK-S2": S2S3_BASE, "LOCK-S2S3.iter1.relax": {}})
    base = {"ecutwfc": 65, "ecutrho": 520, "conv_thr": Fraction(1, 10**10), "k_grid": 2}
    got = derive(protocol, JOINT, "lock", graph, JOINT_ALLOWED)
    assert got == base
    # ecutwfcup holds the dual (8): ecutrho = d x ecutwfc, others stay at the base
    got = derive(protocol, JOINT, "ecutwfcup", graph, JOINT_ALLOWED)
    assert got == {**base, "ecutwfc": 80, "ecutrho": 640}
    # dualup raises ecutrho at the base ecutwfc: 65 x 10
    got = derive(protocol, JOINT, "dualup", graph, JOINT_ALLOWED)
    assert got == {**base, "ecutrho": 650}
    got = derive(protocol, JOINT, "convthrup", graph, JOINT_ALLOWED)
    assert got == {**base, "conv_thr": Fraction(1, 10**12)}
    got = derive(protocol, JOINT, "kup", graph, JOINT_ALLOWED)
    assert got == {**base, "k_grid": 3}


def test_dual_is_derived_from_the_record_not_assumed(protocol):
    graph = fake_graph(**{"LOCK-S2": {**S2S3_BASE, "ecutrho": 650}})  # dual 10
    got = derive(protocol, JOINT, "ecutwfcup", graph, ["LOCK-S2"])
    assert got["ecutrho"] == 800  # 10 x 80
    got = derive(protocol, JOINT, "dualup", graph, ["LOCK-S2"])
    assert got["ecutrho"] == 65 * 12


def test_ladder_refusals_off_ladder_and_top_rung(protocol):
    top = fake_graph(**{"LOCK-S2": {**S2S3_BASE, "ecutwfc": 100, "ecutrho": 800}})
    with pytest.raises(ProtocolRefusal, match="top rung"):
        derive(protocol, JOINT, "ecutwfcup", top, ["LOCK-S2"])
    off = fake_graph(**{"LOCK-S2": {**S2S3_BASE, "ecutwfc": 70, "ecutrho": 560}})
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        derive(protocol, JOINT, "ecutwfcup", off, ["LOCK-S2"])
    # exact decimal comparison: a value one digit off the rung is not on it
    close = fake_graph(**{"LOCK-S2": {**S2S3_BASE, "conv_thr": "0.00000000011"}})
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        derive(protocol, JOINT, "convthrup", close, ["LOCK-S2"])
    last_dual = fake_graph(**{"LOCK-S2": {**S2S3_BASE, "ecutrho": 780}})  # dual 12
    with pytest.raises(ProtocolRefusal, match="top rung"):
        derive(protocol, JOINT, "dualup", last_dual, ["LOCK-S2"])
    last_k = fake_graph(**{"LOCK-S2": {**S2S3_BASE, "k_grid": 4}})
    with pytest.raises(ProtocolRefusal, match="top rung"):
        derive(protocol, JOINT, "kup", last_k, ["LOCK-S2"])


def test_ambiguous_and_missing_base_records_refused(protocol):
    graph = fake_graph(
        **{"LOCK-S2": S2S3_BASE, "LOCK-S2S3.iter1.relax": {"k_grid": 3}}
    )
    with pytest.raises(ProtocolRefusal, match="ambiguous"):
        derive(protocol, JOINT, "lock", graph, JOINT_ALLOWED)
    # agreeing records are fine
    agree = fake_graph(
        **{"LOCK-S2": S2S3_BASE, "LOCK-S2S3.iter1.relax": {"k_grid": 2}}
    )
    assert derive(protocol, JOINT, "lock", agree, JOINT_ALLOWED)["k_grid"] == 2
    with pytest.raises(ProtocolRefusal, match="missing"):
        derive(protocol, JOINT, "lock", fake_graph(**{"LOCK-S2": {}}), ["LOCK-S2"])


def test_s5_reads_only_the_d_lock_k(protocol):
    graph = fake_graph(
        **{
            "LOCK-S2D.k": S2S3_BASE,
            "LOCK-S2S3": {**S2S3_BASE, "ecutwfc": 80, "ecutrho": 640, "k_grid": 3},
        }
    )
    allowed = ["LOCK-S2S3", "LOCK-S2D.k"]
    got = derive(protocol, "S5.n2n3", "n2", graph, allowed)
    assert got["ecutwfc"] == 65 and got["k_grid"] == 2  # no k_for_n outside S4
    got = derive(protocol, "S5.n2n3", "n3", graph, allowed, n=3)
    assert got["k_grid"] == 2
    # elsewhere the same two records disagree
    with pytest.raises(ProtocolRefusal, match="ambiguous"):
        derive(protocol, "S4.n2.scf", "n2", graph, allowed)
    with pytest.raises(ProtocolRefusal, match="missing"):
        derive(protocol, "S5.n2n3", "n2", graph, ["LOCK-S2S3"])


def test_k_rule_only_in_s4_and_n3_kup_base(protocol):
    allowed = ["LOCK-S2S3"]
    for k_2, k_3, k_4, k_3up in ((2, 1, 1, 2), (3, 2, 2, 3)):
        graph = fake_graph(**{"LOCK-S2S3": {**S2S3_BASE, "k_grid": k_2}})
        n2 = derive(protocol, "S4.n2.scf", "n2", graph, allowed)
        n3 = derive(protocol, "S4.n3.scf", "n3", graph, allowed, n=3)
        n4 = derive(protocol, "S4.n4.scf", "n4", graph, allowed, n=4)
        up = derive(protocol, "S4.n3.scf", "n3_kup", graph, allowed, n=3)
        assert (n2["k_grid"], n3["k_grid"], n4["k_grid"]) == (k_2, k_3, k_4)
        assert up["k_grid"] == k_3up  # succ(S2 k, k_for_n(k_2, 3))
        assert up["ecutwfc"] == 65  # the other keys stay at the base
        # S7a and S5 never apply the k rule (Q12-A is open)
        s7 = derive(protocol, "S7a.scf", "n3_epszzp0.005_lock", graph, allowed, n=3)
        assert s7["k_grid"] == k_2
    # k_2 = 5 is off the ladder but k_for_n(5, 3) = 3 is on it; k_2 = 7 -> 5 is not
    off = fake_graph(**{"LOCK-S2S3": {**S2S3_BASE, "k_grid": 7}})
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        derive(protocol, "S4.n3.scf", "n3_kup", off, allowed, n=3)


def test_s0_flags_use_ladders_a_and_b_not_the_s2_ladders(protocol):
    graph = fake_graph(**{"LOCK-S0.B": {"ecutwfc": 65, "k_grid": 10}})
    allowed = ["LOCK-S0.B"]
    keys = ("ecutwfc", "k_grid")
    stage = "S0.joint.relax"
    # S0 ladder B is 6, 8, ..., 14 (k = 10 -> 12); the S2 k ladder is 1..4
    assert derive(protocol, stage, "kup", graph, allowed, n=0, keys=keys) == {
        "ecutwfc": 65,
        "k_grid": 12,
    }
    got = derive(protocol, stage, "ecutwfcup", graph, allowed, n=0, keys=keys)
    assert got == {"ecutwfc": 80, "k_grid": 10}
    got = derive(
        protocol, stage, "ecutwfcup", graph, allowed, n=0, keys=(*keys, "ecutrho")
    )
    assert got["ecutrho"] == 640  # S0 dual is the fixed 8
    # the same k = 10 value is off the ladder where the S2 ladders apply
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        derive(protocol, JOINT, "kup", graph, allowed, keys=keys)
    # k = 3 is a rung of the S2 ladder only
    small = fake_graph(**{"LOCK-S0.B": {"ecutwfc": 65, "k_grid": 3}})
    with pytest.raises(ProtocolRefusal, match="not on the ladder"):
        derive(protocol, stage, "kup", small, allowed, n=0, keys=keys)
    assert derive(protocol, JOINT, "kup", small, allowed, keys=keys)["k_grid"] == 4
    assert ln.symbolic_ladders(protocol, "S0.joint.relax")["k_grid"][0] == 6
    assert ln.symbolic_ladders(protocol, "S2S3.iter1.joint")["k_grid"][0] == 1


def test_check_run_values_refuses_retired_and_misplaced_flags(protocol):
    graph = fake_graph(**{"LOCK-S2": S2S3_BASE})

    def run(stage, name, settings):
        ln.check_run_values(
            protocol,
            stage=stage,
            run_name=name,
            spec={"settings": settings},
            geometry_id="g",
            supercell_n=2,
            record_derived_keys=FULL,
            graph=graph,
            allowed=["LOCK-S2"],
        )

    with pytest.raises(ProtocolRefusal, match="retired"):
        run("S7a.scf", "S7a.scf.scf.n2_epsxxp0.001_ecutup", {"ecutwfc": 80})
    with pytest.raises(ProtocolRefusal, match="not allowed"):
        run("S4.n2.scf", "S4.n2.scf.scf.n2_kup", {"k_grid": 3})
    with pytest.raises(ProtocolRefusal, match="not allowed"):
        run("S2S3.iter1.state", "S2S3.iter1.state.state.kup", {"k_grid": 3})
    # a rep run's flag comes from its partner's tag and is checked the same way
    with pytest.raises(ProtocolRefusal, match="not allowed"):
        run("S4.n2.scf", "S4.n2.scf.rep.scf_n3_kup", {"k_grid": 3})
def test_command_needs_launcher_for_mpi(ready):
    run = ln.PreparedRun(
        "r",
        Path("."),
        H,
        (("pw_x", "pw.in"),),
        {"mpi_ranks": 4, "omp_threads": 1},
        {"pw_x": {"path": "/x/pw.x", "sha256": H}},
    )
    with pytest.raises(ProtocolRefusal, match="mpi-launcher"):
        ln.build_commands(ready.env, run)
    ready.env.mpi_launcher = "/usr/bin/mpirun"
    assert ln.build_commands(ready.env, run) == [
        ["/usr/bin/mpirun", "-np", "4", "/x/pw.x", "-in", "pw.in"]
    ]


def test_runner_records_signal_and_timeout(tmp_path):
    script = tmp_path / "s.sh"
    script.write_text("#!/bin/sh\nkill -TERM $$\n")
    script.chmod(0o755)
    assert ln.subprocess_runner([str(script)], tmp_path, {}, 5, tmp_path / "o") == -15
    sleeper = tmp_path / "z.sh"
    sleeper.write_text("#!/bin/sh\nsleep 5\n")
    sleeper.chmod(0o755)
    assert ln.subprocess_runner([str(sleeper)], tmp_path, {}, 1, tmp_path / "o2") == -9


# -- CLI ----------------------------------------------------------------------


def _cli():
    from scripts import qe_nv_pilot

    return qe_nv_pilot


def test_cli_authorize_and_init_ledger_refuse_without_tty(ready, capsys):
    cli = _cli()
    config = ready.tmp / "owner.json"
    config.write_text(
        json.dumps(
            {
                "run_root": str(ready.env.run_root),
                "lock_dir": str(ready.env.lock_dir),
                "repo_root": str(ready.repo),
                "pseudo_dir": ready.env.pseudo_dir,
                "executables": {"pw_x": str(ready.pw)},
            }
        )
    )
    (ready.env.plan_dir / "AUTHORIZATION.json").unlink()
    assert cli.main(["authorize", "--config", str(config)]) == 1
    assert not (ready.env.plan_dir / "AUTHORIZATION.json").exists()
    ready.env.ledger_path.unlink()
    assert cli.main(["init-ledger", "--config", str(config)]) == 1
    assert not ready.env.ledger_path.exists()
    assert "TTY" in capsys.readouterr().err


def test_cli_build_geometry_and_launch_needs_execute(tmp_path, capsys):
    cli = _cli()
    out = tmp_path / "g.json"
    assert (
        cli.main(
            [
                "build-geometry",
                "--n",
                "2",
                "--a0",
                "3.567",
                "--role",
                "t",
                "--out",
                str(out),
                "--defect-out",
                str(tmp_path / "d.json"),
            ]
        )
        == 0
    )
    geometry = json.loads(out.read_text())
    assert len(geometry["atoms"]) == 63
    assert f"geometry_id {geometry_id(geometry)}" in capsys.readouterr().out
    assert (tmp_path / "d.json").is_file()
    assert os.access(out, os.R_OK)
