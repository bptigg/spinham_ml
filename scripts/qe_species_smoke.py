"""Pin verification and species-level QE/GIPAW interchange smoke harness.

The pin table (``configs/qe_species_pins.yaml``) and smoke cases
(``configs/qe_smoke_cases/*.yaml``) are data; adding a species or case needs no
code change. Nothing here approves scientific accuracy: a passing smoke is
executable interchange evidence only (QE-01-SPECIES-POLICY-v0.1).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from scripts import bootstrap_dependencies as bootstrap
from spinham_ml.dft_backends.run_records import (
    build_gipaw_run_status,
    inspect_gipaw_log,
)
from spinham_ml.physics import IsotopeProperties, load_isotopes

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PINS = ROOT / "configs" / "qe_species_pins.yaml"
DEFAULT_ISOTOPES = ROOT / "configs" / "isotopes.yaml"
PIN_ORIGINS = {"standard", "user_supplied"}
PIN_STATUSES = {"interchange_evidenced", "interchange_failed", "pinned_pending_smoke"}
GIPAW_JOBS = ("hyperfine", "efg")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
WARNING_PATTERN = re.compile(r"warning", re.IGNORECASE)
NONFINITE_PATTERN = re.compile(r"\b(nan|inf|infinity)\b", re.IGNORECASE)


class SmokeError(ValueError):
    """Raised when a pin table or smoke case is invalid."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_pins(
    path: str | Path = DEFAULT_PINS, *, allow_proposal: bool = False
) -> dict[str, dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, Mapping) or data.get("schema_version") != 1:
        raise SmokeError("pin table must be a mapping with schema_version 1")
    if data.get("proposal") and not allow_proposal:
        raise SmokeError(
            "pin table is an unapproved intake proposal (QE01-12); a Tier H/owner "
            "amendment must remove 'proposal: true'"
        )
    species = data.get("species")
    if not isinstance(species, Mapping) or not species:
        raise SmokeError("pin table must define species")
    pins: dict[str, dict[str, Any]] = {}
    table_origin = data.get("origin", "standard")
    if table_origin not in PIN_ORIGINS:
        raise SmokeError(f"unknown pin origin {table_origin!r}")
    for element, entry in species.items():
        if not isinstance(entry, Mapping):
            raise SmokeError(f"pin for {element} must be a mapping")
        filename = entry.get("file")
        digest = entry.get("sha256")
        status = entry.get("status")
        if (
            not isinstance(filename, str)
            or Path(filename).name != filename
            or bootstrap.element_from_upf_name(Path(filename)) != element
        ):
            raise SmokeError(f"pin for {element} needs a matching UPF basename")
        if not isinstance(digest, str) or not SHA256_PATTERN.match(digest):
            raise SmokeError(f"pin for {element} needs a lowercase SHA-256")
        if status not in PIN_STATUSES:
            raise SmokeError(f"pin for {element} has unknown status {status!r}")
        if (status != "pinned_pending_smoke") != bool(entry.get("evidence")):
            raise SmokeError(
                f"pin for {element}: evidence is required exactly when a "
                "smoke result exists"
            )
        if entry.get("origin", table_origin) != table_origin:
            raise SmokeError(
                f"pin for {element} mixes origins; one table holds one family (QE01-1)"
            )
        pins[str(element)] = dict(entry)
    return pins


def verify_pins(
    pins: Mapping[str, Mapping[str, Any]], pseudo_dir: str | Path
) -> list[str]:
    """Return problems; an empty list means every pin matches and passes UP-03."""
    directory = Path(pseudo_dir)
    problems: list[str] = []
    for element, entry in pins.items():
        path = directory / entry["file"]
        if not path.is_file():
            problems.append(f"{element}: {entry['file']} is missing")
            continue
        if sha256_file(path) != entry["sha256"]:
            problems.append(f"{element}: SHA-256 differs from the pin")
        issues = bootstrap._upf_candidate_issues(
            bootstrap._inspect_upf(path), require_gipaw=True
        )
        problems.extend(f"{element}: {issue}" for issue in issues)
    return problems


def propose_pin(
    element: str, pseudo_dir: str | Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """List UP-03-passing candidates and rejected ones for one element."""
    passing: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for path in sorted(Path(pseudo_dir).glob("*.UPF")):
        if bootstrap.element_from_upf_name(path) != element:
            continue
        issues = bootstrap._upf_candidate_issues(
            bootstrap._inspect_upf(path), require_gipaw=True
        )
        record = {
            "file": path.name,
            "sha256": sha256_file(path),
            "low_cutoff_variant": bool(re.search(r"-[a-z]*l-kjpaw", path.name.lower())),
            "issues": issues,
        }
        (rejected if issues else passing).append(record)
    return passing, rejected


def load_case(
    path: str | Path,
    pins: Mapping[str, Mapping[str, Any]],
    isotopes: Mapping[tuple[str, int], IsotopeProperties],
) -> dict[str, Any]:
    case = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(case, dict):
        raise SmokeError("smoke case must be a mapping")
    for key in (
        "name",
        "cell_celldm1_bohr",
        "ecutwfc_rydberg",
        "ecutrho_rydberg",
        "tot_magnetization",
        "species",
        "atoms",
    ):
        if key not in case:
            raise SmokeError(f"smoke case is missing {key}")
    labels: list[str] = []
    for species in case["species"]:
        element = species.get("element")
        if element not in pins:
            raise SmokeError(f"species {element!r} is not in the pin table")
        if element in labels:
            raise SmokeError(f"species {element} is listed twice")
        mass = species.get("atomic_mass_amu")
        if not isinstance(mass, (int, float)) or not math.isfinite(mass) or mass <= 0:
            raise SmokeError(f"species {element} needs a positive atomic mass")
        key = (element, species.get("mass_number"))
        if key not in isotopes:
            raise SmokeError(
                f"{element}-{species.get('mass_number')} is not in the isotope "
                "table; a default g-factor is never substituted"
            )
        labels.append(element)
    if not case["atoms"]:
        raise SmokeError("smoke case needs at least one atom")
    for atom in case["atoms"]:
        if atom[0] not in labels or len(atom) != 4:
            raise SmokeError(f"atom {atom!r} must be [species, x, y, z]")
    return case


def render_pw_input(
    case: Mapping[str, Any], pseudo_dir: str, outdir: str, pins: Mapping[str, Any]
) -> str:
    species = case["species"]
    lines = [
        "&control",
        "    calculation = 'scf'",
        "    restart_mode = 'from_scratch'",
        f"    prefix = '{case['name']}'",
        f"    pseudo_dir = '{pseudo_dir}'",
        f"    outdir = '{outdir}'",
        "    verbosity = 'high'",
        "/",
        "&system",
        "    ibrav = 1",
        f"    celldm(1) = {case['cell_celldm1_bohr']}",
        f"    nat = {len(case['atoms'])}",
        f"    ntyp = {len(species)}",
        f"    ecutwfc = {case['ecutwfc_rydberg']}",
        f"    ecutrho = {case['ecutrho_rydberg']}",
        "    nspin = 2",
        f"    tot_magnetization = {case['tot_magnetization']}",
        "    nosym = .true.",
        "/",
        "&electrons",
        "    diagonalization = 'david'",
        "    conv_thr = 1.0d-8",
        "    mixing_mode = 'plain'",
        "    mixing_beta = 0.3",
        "    electron_maxstep = 100",
        "/",
        "",
        "ATOMIC_SPECIES",
    ]
    for item in species:
        lines.append(
            f"{item['element']}  {item['atomic_mass_amu']}  "
            f"{pins[item['element']]['file']}"
        )
    lines += ["", "ATOMIC_POSITIONS crystal"]
    for label, x, y, z in case["atoms"]:
        lines.append(f"{label}  {x:.6f}  {y:.6f}  {z:.6f}")
    # Explicit automatic grid; K_POINTS gamma selects gamma_only, which gipaw.x rejects.
    lines += ["", "K_POINTS automatic", "1 1 1  0 0 0", ""]
    return "\n".join(lines)


def render_gipaw_input(
    case: Mapping[str, Any],
    job: str,
    outdir: str,
    isotopes: Mapping[tuple[str, int], IsotopeProperties],
) -> str:
    if job not in GIPAW_JOBS:
        raise SmokeError(f"unsupported GIPAW job {job!r}")
    lines = [
        "&inputgipaw",
        f"    job = '{job}'",
        f"    prefix = '{case['name']}'",
        f"    tmp_dir = '{outdir}'",
        "    restart_mode = 'from_scratch'",
        "    verbosity = 'high'",
    ]
    if job == "hyperfine":
        lines.append("    hfi_output_unit = 'MHz'")
    for index, item in enumerate(case["species"], start=1):
        isotope = isotopes[(item["element"], item["mass_number"])]
        if job == "hyperfine":
            lines.append(
                f"    hfi_nuclear_g_factor({index}) = {isotope.nuclear_g_factor!r}"
            )
        else:
            lines.append(f"    Q_efg({index}) = {isotope.quadrupole_moment_mb!r}")
    lines += ["/", ""]
    return "\n".join(lines)


def _isotope(
    isotopes: Mapping[tuple[str, int], IsotopeProperties], species: Mapping[str, Any]
) -> IsotopeProperties:
    return isotopes[(species["element"], species["mass_number"])]


def _run(argv: Sequence[str], cwd: Path, log: Path) -> int:
    with log.open("w", encoding="utf-8") as handle:
        return subprocess.run(
            argv, cwd=cwd, stdout=handle, stderr=subprocess.STDOUT, check=False
        ).returncode


def _log_checks(log: Path) -> dict[str, Any]:
    text = log.read_text(encoding="utf-8", errors="replace")
    result = {
        "job_done": "JOB DONE." in text,
        "scf_converged": "convergence has been achieved" in text,
        "nonfinite_tokens": bool(NONFINITE_PATTERN.search(text)),
        "warnings": sorted(
            {line.strip() for line in text.splitlines() if WARNING_PATTERN.search(line)}
        ),
    }
    if log.name.startswith("gipaw-"):
        status = inspect_gipaw_log(log)
        result.update(
            {
                "nonfinite_blocks": status["nonfinite_blocks"],
                "nonfinite_occurrences": status["nonfinite_occurrences"],
                "warnings": status["warnings"],
            }
        )
    return result


def _saved_structure(save_xml: Path) -> tuple[list[str], list[str]]:
    root = ET.parse(save_xml).getroot()
    species = [item.attrib["name"] for item in root.iter("species")][
        : int(root.find(".//atomic_species").attrib["ntyp"])
    ]
    positions = root.find(".//atomic_structure/atomic_positions")
    atoms = [item.attrib["name"] for item in positions]
    return species, atoms


def _g_factors_in_log(log: Path) -> list[tuple[str, float]]:
    rows: list[tuple[str, float]] = []
    capture = False
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if "NUCLEAR G-TENSORS FROM INPUT" in line:
            capture = True
            continue
        parts = line.split()
        if capture and len(parts) == 3 and parts[1].isdigit():
            rows.append((parts[0], float(parts[2])))
        elif capture:
            break
    return rows


def run_case(
    case: Mapping[str, Any],
    pins: Mapping[str, Mapping[str, Any]],
    isotopes: Mapping[tuple[str, int], IsotopeProperties],
    *,
    pseudo_dir: Path,
    out_dir: Path,
    pw_x: Path,
    gipaw_x: Path,
    execute: bool,
) -> dict[str, Any]:
    problems = verify_pins(
        {item["element"]: pins[item["element"]] for item in case["species"]},
        pseudo_dir,
    )
    if problems:
        raise SmokeError("; ".join(problems))
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    scratch = out_dir / "out"
    inputs = {
        "scf": render_pw_input(case, str(pseudo_dir) + "/", str(scratch) + "/", pins),
        **{
            job: render_gipaw_input(case, job, str(scratch) + "/", isotopes)
            for job in GIPAW_JOBS
        },
    }
    paths = {
        "scf": out_dir / f"{case['name']}-scf.in",
        "hyperfine": out_dir / f"{case['name']}-hyperfine.in",
        "efg": out_dir / f"{case['name']}-efg.in",
    }
    for key, path in paths.items():
        path.write_text(inputs[key], encoding="utf-8")
    result: dict[str, Any] = {"case": case["name"], "executed": execute, "checks": {}}
    if not execute:
        return result

    stages = {
        "scf": ([str(pw_x), "-in", paths["scf"].name], out_dir / "pw-scf.log"),
        "hyperfine": (
            [str(gipaw_x), "-in", paths["hyperfine"].name],
            out_dir / "gipaw-hyperfine.log",
        ),
        "efg": ([str(gipaw_x), "-in", paths["efg"].name], out_dir / "gipaw-efg.log"),
    }
    checks: dict[str, Any] = {}
    for stage, (argv, log) in stages.items():
        code = _run(argv, out_dir, log)
        checks[stage] = {"returncode": code, **_log_checks(log)}
        if code != 0 or not checks[stage]["job_done"]:
            break
    result["checks"] = checks

    save_xml = scratch / f"{case['name']}.save" / "data-file-schema.xml"
    expected_species = [item["element"] for item in case["species"]]
    expected_atoms = [atom[0] for atom in case["atoms"]]
    if save_xml.is_file():
        saved_species, saved_atoms = _saved_structure(save_xml)
        result["checks"]["species_order_matches"] = saved_species == expected_species
        result["checks"]["atom_order_matches"] = saved_atoms == expected_atoms
    hyperfine_log = out_dir / "gipaw-hyperfine.log"
    if hyperfine_log.is_file():
        expected = {
            item["element"]: isotopes[(item["element"], item["mass_number"])]
            for item in case["species"]
        }
        rows = _g_factors_in_log(hyperfine_log)
        result["checks"]["g_factors_bound_per_atom"] = len(rows) == len(
            expected_atoms
        ) and all(
            symbol == label
            and math.isclose(g, expected[label].nuclear_g_factor, abs_tol=1e-5)
            for (symbol, g), label in zip(rows, expected_atoms, strict=True)
        )
    result["checks"]["no_crash_file"] = not any(out_dir.rglob("CRASH"))
    result["passed"] = bool(
        checks.get("scf", {}).get("scf_converged")
        and all(
            checks.get(stage, {}).get("job_done")
            and not checks.get(stage, {}).get("nonfinite_tokens", True)
            for stage in stages
        )
        and result["checks"].get("species_order_matches")
        and result["checks"].get("atom_order_matches")
        and result["checks"].get("g_factors_bound_per_atom")
        and result["checks"]["no_crash_file"]
    )
    manifest = {
        "gate": "GP-02 (species-level)",
        "purpose": "Retained non-production pw.x to gipaw.x interchange smoke only",
        "scientific_acceptance": False,
        "case": case["name"],
        "interchange_passed": result["passed"],
        "settings_status": "smoke-only values from UPF header minima, rounded up; "
        "not convergence or production approval",
        "executables": {
            "pw_x": str(pw_x),
            "pw_x_sha256": sha256_file(pw_x),
            "gipaw_x": str(gipaw_x),
            "gipaw_x_sha256": sha256_file(gipaw_x),
        },
        "pseudopotentials": {
            item["element"]: {
                "file": pins[item["element"]]["file"],
                "sha256": pins[item["element"]]["sha256"],
            }
            for item in case["species"]
        },
        "isotopes": {
            item["element"]: {
                "mass_number": item["mass_number"],
                "atomic_mass_amu": item["atomic_mass_amu"],
                "g_n": _isotope(isotopes, item).nuclear_g_factor,
                "Q_mb": _isotope(isotopes, item).quadrupole_moment_mb,
            }
            for item in case["species"]
        },
        "checks": result["checks"],
        **(
            {
                "calculation_status": build_gipaw_run_status(
                    {
                        stage: out_dir / f"gipaw-{stage}.log"
                        for stage in GIPAW_JOBS
                        if (out_dir / f"gipaw-{stage}.log").is_file()
                    }
                )
            }
            if execute
            else {}
        ),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    payload = sorted(
        path
        for path in out_dir.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    )
    (out_dir / "SHA256SUMS").write_text(
        "".join(
            f"{sha256_file(path)}  ./{path.relative_to(out_dir).as_posix()}\n"
            for path in payload
        ),
        encoding="utf-8",
    )
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pins", default=str(DEFAULT_PINS))
    parser.add_argument("--isotopes", default=str(DEFAULT_ISOTOPES))
    parser.add_argument("--pseudo-dir", default=os.environ.get("ESPRESSO_PSEUDO"))
    parser.add_argument(
        "--allow-proposal",
        action="store_true",
        help="inspect an unapproved intake proposal (verify-pins/propose-pin only)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify-pins", help="check pinned files, hashes and UP-03")
    propose = sub.add_parser("propose-pin", help="list candidates for a new species")
    propose.add_argument("--element", required=True)
    smoke = sub.add_parser("smoke", help="render (and optionally run) a smoke case")
    smoke.add_argument("--case", required=True)
    smoke.add_argument("--out", required=True)
    smoke.add_argument("--pw-x", default=shutil.which("pw.x"))
    smoke.add_argument("--gipaw-x", default=shutil.which("gipaw.x"))
    smoke.add_argument(
        "--run", action="store_true", help="execute (owner authorization required)"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.pseudo_dir:
        print("set --pseudo-dir or ESPRESSO_PSEUDO", file=sys.stderr)
        return 2
    if args.allow_proposal and args.command == "smoke":
        print("smoke needs an approved pin table, not a proposal", file=sys.stderr)
        return 2
    pins = load_pins(args.pins, allow_proposal=args.allow_proposal)
    if args.command == "verify-pins":
        problems = verify_pins(pins, args.pseudo_dir)
        print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
        return 1 if problems else 0
    if args.command == "propose-pin":
        passing, rejected = propose_pin(args.element, args.pseudo_dir)
        print(
            json.dumps(
                {
                    "element": args.element,
                    "already_pinned": args.element in pins,
                    "passing_candidates": passing,
                    "rejected_candidates": rejected,
                    "note": "Entry needs a Tier H/owner amendment; choose the "
                    "non-low-cutoff variant (QE01-4) and set status "
                    "pinned_pending_smoke.",
                },
                indent=2,
            )
        )
        return 0 if passing else 1
    isotopes = load_isotopes(args.isotopes)
    case = load_case(args.case, pins, isotopes)
    if args.run and not (args.pw_x and args.gipaw_x):
        print("--run needs explicit --pw-x and --gipaw-x paths", file=sys.stderr)
        return 2
    result = run_case(
        case,
        pins,
        isotopes,
        pseudo_dir=Path(args.pseudo_dir),
        out_dir=Path(args.out),
        pw_x=Path(args.pw_x) if args.pw_x else Path("pw.x"),
        gipaw_x=Path(args.gipaw_x) if args.gipaw_x else Path("gipaw.x"),
        execute=args.run,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if (not args.run or result.get("passed")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
