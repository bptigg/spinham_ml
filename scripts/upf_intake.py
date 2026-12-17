"""Quarantined intake of user-supplied UPF files (QE-01-SPECIES-POLICY-v0.3, QE01-12).

A local folder, a single file, or a GitHub link is copied into a content-addressed
staging directory that is never the standard ``$ESPRESSO_PSEUDO`` directory.
Every file is hashed and run through the UP-03 structural gate. The result is an
``INTAKE.json`` record and a *proposed* pin table. Staging approves nothing: the
proposal is rejected by ``qe_species_smoke`` until a Tier H/owner amendment
removes ``proposal: true``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from scripts import bootstrap_dependencies as bootstrap

STAGING_ENV = "SPINHAM_USER_UPF_DIR"
MAX_UPF_BYTES = 64 * 1024 * 1024
GITHUB_HOSTS = {"github.com", "www.github.com"}
RAW_HOST = "raw.githubusercontent.com"
NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
LICENSE_HINT = re.compile(r"^(licen[sc]e|copying|notice)", re.IGNORECASE)
SKIPPED_DIRECTORIES = {".git"}


class IntakeError(ValueError):
    """Raised when a source or staging request is unsafe or invalid."""


@dataclass(frozen=True)
class SourceSpec:
    kind: str  # "local" or "github"
    location: str  # resolved local path, or https clone URL
    ref: str | None = None
    subdir: str | None = None


def parse_source(
    source: str, ref: str | None = None, subdir: str | None = None
) -> SourceSpec:
    """Classify ``source``; only local paths and https GitHub links are accepted."""
    local = Path(source).expanduser()
    if "://" not in source and local.exists():
        if ref:
            raise IntakeError("--ref only applies to GitHub sources")
        return SourceSpec("local", str(local.resolve()), None, subdir)
    if "://" not in source:
        raise IntakeError(f"{source!r} is not an existing path or a GitHub URL")
    parsed = urlparse(source)
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise IntakeError("only plain https GitHub URLs are accepted")
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.hostname == RAW_HOST:
        if len(parts) < 4:
            raise IntakeError("raw URL must be /owner/repo/ref/path")
        owner, repo, url_ref, path = parts[0], parts[1], parts[2], parts[3:]
    elif parsed.hostname in GITHUB_HOSTS:
        if len(parts) < 2:
            raise IntakeError("GitHub URL must name owner and repository")
        owner, repo = parts[0], parts[1]
        url_ref, path = None, []
        if len(parts) >= 4 and parts[2] in {"tree", "blob"}:
            url_ref, path = parts[3], parts[4:]
        elif len(parts) > 2:
            raise IntakeError(
                "use a repository, /tree/<ref>/<dir> or /blob/<ref>/<file> link"
            )
    else:
        raise IntakeError(f"host {parsed.hostname!r} is not github.com")
    repo = repo.removesuffix(".git")
    if not (NAME_PATTERN.match(owner) and NAME_PATTERN.match(repo)):
        raise IntakeError("invalid GitHub owner or repository name")
    # A ref with slashes is ambiguous in a URL; --ref and --subdir override it.
    chosen_ref = ref or url_ref
    if chosen_ref is not None and (
        chosen_ref.startswith("-") or not chosen_ref.strip()
    ):
        raise IntakeError(f"invalid ref {chosen_ref!r}")
    chosen_subdir = subdir or ("/".join(path) or None)
    return SourceSpec(
        "github", f"https://github.com/{owner}/{repo}.git", chosen_ref, chosen_subdir
    )


def _git(args: Sequence[str], cwd: Path) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    proc = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env=env
    )
    if proc.returncode != 0:
        raise IntakeError(f"git {args[0]} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def fetch_git(clone_url: str, ref: str | None, dest: Path) -> str:
    """Shallow-fetch ``ref`` (branch, tag, SHA or default HEAD); return the commit."""
    dest.mkdir(parents=True, exist_ok=True)
    _git(["init", "--quiet"], dest)
    _git(["fetch", "--quiet", "--depth", "1", clone_url, ref or "HEAD"], dest)
    _git(["checkout", "--quiet", "--detach", "FETCH_HEAD"], dest)
    return _git(["rev-parse", "HEAD"], dest)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_upfs(root: Path, subdir: str | None = None) -> list[Path]:
    """Return regular UPF files under ``root``; symlinks and ``.git`` are skipped."""
    root = root.resolve()
    start = root
    if subdir:
        start = (root / subdir).resolve()
        if start != root and root not in start.parents:
            raise IntakeError(f"subdir {subdir!r} escapes the source")
        if not start.exists():
            raise IntakeError(f"subdir {subdir!r} does not exist in the source")
    if start.is_file():
        candidates = [start]
    else:
        candidates = []
        for current, dirs, names in os.walk(start, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in SKIPPED_DIRECTORIES)
            candidates += [Path(current) / name for name in sorted(names)]
    found = [
        path
        for path in candidates
        if path.suffix.lower() == ".upf" and path.is_file() and not path.is_symlink()
    ]
    for path in found:
        if path.stat().st_size > MAX_UPF_BYTES:
            raise IntakeError(f"{path.name} exceeds {MAX_UPF_BYTES} bytes")
    return found


def _ensure_outside(staging: Path, pseudo_dir: str | Path | None) -> None:
    if not pseudo_dir:
        return
    standard = Path(pseudo_dir).expanduser().resolve()
    staging = staging.resolve()
    if (
        staging == standard
        or standard in staging.parents
        or staging in standard.parents
    ):
        raise IntakeError(
            "staging must be separate from the standard pseudopotential directory"
        )


def _identity_issues(path: Path, element: str | None) -> list[str]:
    """Check the file-name element against the element and Z stored in the UPF."""
    if element is None:
        return ["element cannot be read from the file name"]
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return []  # structural failure is already reported by UP-03
    header = root.find("PP_HEADER")
    mesh = root.find("PP_MESH")
    issues: list[str] = []
    stored = (header.get("element", "") if header is not None else "").strip().title()
    if stored and stored != element:
        issues.append(f"file name says {element} but PP_HEADER element is {stored}")
    elements = bootstrap.PERIODIC_ELEMENTS
    zmesh = bootstrap._upf_float(mesh, "zmesh")
    if zmesh is not None and element in elements:
        if zmesh != elements.index(element) + 1:
            issues.append(f"PP_MESH zmesh {zmesh:g} does not match element {element}")
    return issues


def _assess(path: Path, relative: str) -> dict[str, Any]:
    element = bootstrap.element_from_upf_name(path)
    issues = [
        *bootstrap._upf_candidate_issues(
            bootstrap._inspect_upf(path), require_gipaw=True
        ),
        *_identity_issues(path, element),
    ]
    return {
        "file": path.name,
        "element": element,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "source_path": relative,
        "low_cutoff_variant": bool(re.search(r"-[a-z]*l-kjpaw", path.name.lower())),
        "up03_passes": not issues,
        "issues": issues,
    }


def stage_upfs(
    spec: SourceSpec,
    staging_dir: str | Path,
    *,
    pseudo_dir: str | Path | None = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Copy ``spec``'s UPFs into ``<staging_dir>/<intake_id>`` and write the records."""
    staging_root = Path(staging_dir).expanduser().resolve()
    _ensure_outside(staging_root, pseudo_dir)
    if label is not None and not NAME_PATTERN.match(label):
        raise IntakeError("label may contain only letters, digits, '.', '_' and '-'")
    with tempfile.TemporaryDirectory(prefix="upf-intake-") as temporary:
        commit: str | None = None
        if spec.kind == "github":
            checkout = Path(temporary) / "checkout"
            commit = fetch_git(spec.location, spec.ref, checkout)
            source_root = checkout
        else:
            source_root = Path(spec.location)
            origin = source_root if source_root.is_dir() else source_root.parent
            if staging_root == origin or origin in staging_root.parents:
                raise IntakeError("staging must not be inside the source folder")
            if source_root.is_file():
                source_root, spec = (
                    source_root.parent,
                    SourceSpec("local", spec.location, None, source_root.name),
                )
        upfs = collect_upfs(source_root, spec.subdir)
        if not upfs:
            raise IntakeError("no UPF files found in the source")
        names = [path.name for path in upfs]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise IntakeError(
                "duplicate UPF file names in the source: " + ", ".join(duplicates)
            )
        license_files = sorted(
            path.name
            for path in source_root.iterdir()
            if path.is_file() and LICENSE_HINT.match(path.name)
        )
        records = [
            _assess(path, path.relative_to(source_root.resolve()).as_posix())
            for path in upfs
        ]
        content_id = hashlib.sha256(
            "".join(f"{r['file']}:{r['sha256']}\n" for r in records).encode()
        ).hexdigest()[:12]
        intake_id = f"{label or 'upf'}-{content_id}"
        target = staging_root / intake_id
        target.mkdir(parents=True, exist_ok=True)
        for path, record in zip(upfs, records, strict=True):
            destination = target / path.name
            if destination.exists():
                if sha256_file(destination) != record["sha256"]:
                    raise IntakeError(f"{destination} exists with different content")
                continue
            shutil.copyfile(path, destination)
    intake = {
        "intake_id": intake_id,
        "staging_dir": str(target),
        "staged_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scientific_acceptance": False,
        "source": {**asdict(spec), "commit": commit, "license_files": license_files},
        "license_status": "unreviewed: no redistribution right is implied",
        "files": records,
    }
    _write_records(target, intake)
    return intake


def propose_pins(intake: Mapping[str, Any]) -> dict[str, Any]:
    """Build an unapproved pin table for elements with exactly one passing file."""
    by_element: dict[str, list[Mapping[str, Any]]] = {}
    for record in intake["files"]:
        if record["up03_passes"]:
            by_element.setdefault(record["element"], []).append(record)
    species = {
        element: {
            "file": records[0]["file"],
            "sha256": records[0]["sha256"],
            "status": "pinned_pending_smoke",
            "origin": "user_supplied",
        }
        for element, records in sorted(by_element.items())
        if len(records) == 1
    }
    return {
        "schema_version": 1,
        "record": "USER-SUPPLIED-INTAKE-PROPOSAL",
        "proposal": True,
        "family": f"user-supplied:{intake['intake_id']}",
        "origin": "user_supplied",
        "intake": {
            "id": intake["intake_id"],
            "source": intake["source"],
            "staging_dir": intake["staging_dir"],
        },
        "ambiguous_elements": sorted(
            element for element, records in by_element.items() if len(records) > 1
        ),
        "species": species,
    }


def _write_records(target: Path, intake: Mapping[str, Any]) -> None:
    (target / "INTAKE.json").write_text(
        json.dumps(intake, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (target / "SHA256SUMS").write_text(
        "".join(
            f"{record['sha256']}  ./{record['file']}\n" for record in intake["files"]
        ),
        encoding="utf-8",
    )
    header = (
        "# PROPOSAL ONLY. Staging approves nothing. A Tier H/owner amendment must\n"
        "# choose one file per element (QE01-3/4) and remove 'proposal: true'.\n"
    )
    (target / "proposed_pins.yaml").write_text(
        header + yaml.safe_dump(propose_pins(intake), sort_keys=False),
        encoding="utf-8",
    )


def verify_staged(staged_dir: str | Path) -> list[str]:
    """Re-hash a staged directory against its INTAKE.json; empty means intact."""
    target = Path(staged_dir)
    try:
        intake = json.loads((target / "INTAKE.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"INTAKE.json unreadable: {exc}"]
    problems: list[str] = []
    recorded = {record["file"]: record["sha256"] for record in intake["files"]}
    for name, digest in recorded.items():
        path = target / name
        if not path.is_file():
            problems.append(f"{name} is missing")
        elif sha256_file(path) != digest:
            problems.append(f"{name} SHA-256 differs from INTAKE.json")
    present = {p.name for p in target.iterdir() if p.suffix.lower() == ".upf"}
    problems += [
        f"{name} is not in INTAKE.json" for name in sorted(present - set(recorded))
    ]
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    stage = sub.add_parser(
        "stage", help="copy a folder/file/GitHub link into quarantine"
    )
    stage.add_argument("--source", required=True, help="local path or https GitHub URL")
    stage.add_argument("--ref", help="GitHub branch, tag or commit (default: HEAD)")
    stage.add_argument("--subdir", help="directory or file inside the source")
    stage.add_argument("--label", help="short name used in the intake id")
    stage.add_argument(
        "--staging-dir",
        default=os.environ.get(STAGING_ENV),
        help=f"quarantine root (or set {STAGING_ENV}); never the standard directory",
    )
    stage.add_argument(
        "--pseudo-dir",
        default=os.environ.get("ESPRESSO_PSEUDO"),
        help="standard directory staging must stay clear of",
    )
    verify = sub.add_parser("verify", help="re-hash a staged intake directory")
    verify.add_argument("--staged-dir", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "verify":
            problems = verify_staged(args.staged_dir)
            print(json.dumps({"ok": not problems, "problems": problems}, indent=2))
            return 1 if problems else 0
        if not args.staging_dir:
            print(f"set --staging-dir or {STAGING_ENV}", file=sys.stderr)
            return 2
        spec = parse_source(args.source, args.ref, args.subdir)
        intake = stage_upfs(
            spec, args.staging_dir, pseudo_dir=args.pseudo_dir, label=args.label
        )
    except IntakeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    passing = [r["file"] for r in intake["files"] if r["up03_passes"]]
    print(
        json.dumps(
            {
                "intake_id": intake["intake_id"],
                "staging_dir": intake["staging_dir"],
                "files": len(intake["files"]),
                "up03_passing": passing,
                "up03_failing": {
                    r["file"]: r["issues"]
                    for r in intake["files"]
                    if not r["up03_passes"]
                },
                "next": "Tier H/owner amendment, then qe_species_smoke --pins "
                "<staging>/proposed_pins.yaml --pseudo-dir <staging>",
            },
            indent=2,
        )
    )
    return 0 if passing else 1


if __name__ == "__main__":
    raise SystemExit(main())
