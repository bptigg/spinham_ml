"""Thin CLI for the offline NV- pilot (QE-04).

Logic lives in ``spinham_ml.dft_backends``.

``dry-run`` is the default way to see what would run. ``authorize`` and
``init-ledger`` need an interactive TTY and are for the owner only; agents must
never run them. ``launch`` needs ``--execute`` and every NV-14 check passing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from spinham_ml.dft_backends import qe_nv_launch as launch_lib
from spinham_ml.dft_backends.qe_nv_ledger import (
    LockedLedger,
    init_ledger,
    read_ledger,
    write_authorization,
)
from spinham_ml.dft_backends.qe_nv_locks import load_species_pins
from spinham_ml.dft_backends.qe_nv_matrix import repo_modules_in_sys_modules
from spinham_ml.dft_backends.qe_nv_retain import retain_run
from spinham_ml.dft_backends.qe_protocol import (
    ProtocolError,
    build_nv_geometry,
    canonical_json,
    geometry_id,
    load_protocol,
    nv_defect_info,
    perturb_geometry,
)

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_YAML = "configs/qe_nv_pilot_protocol.yaml"
PINS_YAML = "configs/qe_species_pins.yaml"


def _config(path: str) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _environment(config: dict[str, Any], mpi_launcher: str | None = None):
    protocol = load_protocol(config.get("protocol", ROOT / PROTOCOL_YAML))
    return launch_lib.Environment(
        protocol=protocol,
        run_root=Path(config["run_root"]),
        lock_dir=Path(config["lock_dir"]),
        repo_root=Path(config.get("repo_root", ROOT)),
        pins=load_species_pins(config.get("pins", ROOT / PINS_YAML)),
        pseudo_dir=config["pseudo_dir"],
        executable_paths=config["executables"],
        species_constants=config.get("species_constants", {}),
        gate_evidence=config.get("gate_evidence", {}),
        mpi_launcher=mpi_launcher or config.get("mpi_launcher"),
    )


def cmd_build_geometry(args: argparse.Namespace) -> int:
    geometry = build_nv_geometry(args.n, args.a0, role=args.role)
    if args.seed is not None:
        geometry = perturb_geometry(geometry, args.seed, role=args.role)
    Path(args.out).write_bytes(canonical_json(geometry) + b"\n")
    if args.defect_out:
        info = nv_defect_info(geometry, args.a0)
        Path(args.defect_out).write_bytes(canonical_json(info) + b"\n")
    print(f"geometry_id {geometry_id(geometry)}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    config = _config(args.config)
    env = _environment(config)
    plan_path = env.plan_dir / "STAGE_PLAN.json"
    if not plan_path.exists():
        sources = sorted(
            {*repo_modules_in_sys_modules(env.repo_root), PROTOCOL_YAML, PINS_YAML}
        )
        _plan, sha = launch_lib.render_plan(
            env,
            config["plan_unit"],
            resources=config["resources"],
            max_total_runs=config["max_total_runs"],
            renderer_sources=sources,
        )
        print(f"stage_plan_sha256 {sha}")
    if args.stage:
        plan, sha = launch_lib.load_plan(env)
        specs = json.loads(Path(args.requests).read_text(encoding="utf-8"))
        matrix = launch_lib.render_submatrix(env, plan, sha, args.stage, specs)
        print(f"rendered {len(matrix['runs'])} run(s) for {args.stage}")
    return 0


def cmd_dry_run(args: argparse.Namespace) -> int:
    env = _environment(_config(args.config), args.mpi_launcher)
    for name, commands in launch_lib.dry_run(env, args.stage, args.run):
        for argv in commands:
            print(f"{name}: {' '.join(argv)}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    env = _environment(_config(args.config), args.mpi_launcher)
    with LockedLedger(env.ledger_path) as ledger:
        launch_lib.check_launch(env, args.stage, args.run, ledger=ledger)
    print("check passed")
    return 0


def cmd_init_ledger(args: argparse.Namespace) -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ProtocolError("init-ledger: needs an interactive TTY")
    env = _environment(_config(args.config))
    init_ledger(env.ledger_path)
    print(f"created {env.ledger_path}")
    return 0


def cmd_summarize(args: argparse.Namespace) -> int:
    env = _environment(_config(args.config))
    entries = read_ledger(env.ledger_path)
    ends = {
        e["run_name"]: e["exit_code"] for e in entries if e["event"] == "launch_end"
    }
    for entry in entries:
        if entry["event"] == "launch_start":
            code = ends.get(entry["run_name"], "no launch_end")
            print(f"{entry['run_name']}\t{entry['date']}\texit={code}")
    return 0


def cmd_retain(args: argparse.Namespace) -> int:
    """Post-run retain and reseal (conventions C1/C2); offline, owner-invoked."""
    env = _environment(_config(args.config))
    for name in args.run:
        digest = retain_run(env.run_dir(args.stage, name))
        print(f"{name}\tsums_sha256 {digest}")
    return 0


def cmd_authorize(args: argparse.Namespace) -> int:
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    env = _environment(_config(args.config))
    plan, sha = launch_lib.load_plan(env)
    phrase = input("Type the authorization phrase: ") if interactive else ""
    write_authorization(
        env.plan_dir / "AUTHORIZATION.json", plan, sha, phrase, interactive=interactive
    )
    print("AUTHORIZATION.json written")
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    env = _environment(_config(args.config), args.mpi_launcher)
    for result in launch_lib.launch(env, args.stage, args.run, execute=args.execute):
        print(f"{result['run_name']}\texit={result['exit_code']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, *, config: bool = True) -> argparse.ArgumentParser:
        p = sub.add_parser(name)
        p.set_defaults(func=func)
        if config:
            p.add_argument("--config", required=True, help="owner config JSON")
        return p

    p = add("build-geometry", cmd_build_geometry, config=False)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--a0", required=True, help="canonical decimal string, angstrom")
    p.add_argument("--role", required=True)
    p.add_argument("--seed", type=int)
    p.add_argument("--out", required=True)
    p.add_argument("--defect-out")
    p = add("render", cmd_render)
    p.add_argument("--stage")
    p.add_argument("--requests", help="JSON list of run specs for --stage")
    for name, func in (
        ("dry-run", cmd_dry_run),
        ("check", cmd_check),
        ("launch", cmd_launch),
    ):
        p = add(name, func)
        p.add_argument("--stage", required=True)
        p.add_argument("--run", action="append", required=True)
        p.add_argument("--mpi-launcher")
        if name == "launch":
            p.add_argument("--execute", action="store_true")
    p = add("retain", cmd_retain)
    p.add_argument("--stage", required=True)
    p.add_argument("--run", action="append", required=True)
    add("init-ledger", cmd_init_ledger)
    add("summarize", cmd_summarize)
    add("authorize", cmd_authorize)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "render" and bool(args.stage) != bool(args.requests):
        print("render: --stage and --requests go together", file=sys.stderr)
        return 2
    try:
        return args.func(args)
    except (ProtocolError, OSError, ValueError, KeyError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
