#!/usr/bin/env python3
"""Audit and explicitly bootstrap external dependencies for spinham_ml."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

InstallMode = Literal[
    "auto_pip", "auto_archive", "hpc_manual", "licensed_manual"
]
CheckStatus = Literal[
    "installed", "missing_auto", "missing_manual", "version_mismatch", "partial"
]


@dataclass(frozen=True)
class DependencySpec:
    name: str
    group: str
    install_mode: InstallMode
    required_for: str
    distribution: str
    module: str
    pip_target: str
    minimum_version: str | None = None
    required: bool = False


@dataclass
class CheckResult:
    name: str
    group: str
    status: CheckStatus
    detail: str
    resolved_path: str | None = None
    sha256: str | None = None
    remediation: str = ""
    digests: dict[str, str] | None = None


@dataclass(frozen=True)
class InstallOutcome:
    name: str
    group: str
    status: Literal["installed", "already_satisfied", "failed"]
    command: tuple[str, ...]
    exit_code: int | None = None
    error_summary: str = ""
    remediation: str = ""


PYTHON_SPECS: tuple[DependencySpec, ...] = (
    DependencySpec(
        "numpy",
        "base",
        "auto_pip",
        "Core array and tensor math",
        "numpy",
        "numpy",
        "numpy>=1.24",
        "1.24",
        True,
    ),
    DependencySpec(
        "h5py",
        "base",
        "auto_pip",
        "Canonical HDF5 RecordStore",
        "h5py",
        "h5py",
        "h5py>=3.10",
        "3.10",
        True,
    ),
    DependencySpec(
        "PyYAML",
        "base",
        "auto_pip",
        "Isotope and configuration loading",
        "PyYAML",
        "yaml",
        "PyYAML>=6.0",
        "6.0",
        True,
    ),
    DependencySpec(
        "pytest",
        "dev",
        "auto_pip",
        "Offline unit and integration tests",
        "pytest",
        "pytest",
        "pytest>=8.0",
        "8.0",
    ),
    DependencySpec(
        "ruff",
        "dev",
        "auto_pip",
        "Linting gate",
        "ruff",
        "ruff",
        "ruff>=0.8",
        "0.8",
    ),
    DependencySpec(
        "torch",
        "ml",
        "auto_pip",
        "Equivariant GNN training and inference",
        "torch",
        "torch",
        "torch>=2.2",
        "2.2",
    ),
    DependencySpec(
        "e3nn",
        "ml",
        "auto_pip",
        "O(3) irreps and tensor products",
        "e3nn",
        "e3nn",
        "e3nn>=0.5",
        "0.5",
    ),
    DependencySpec(
        "torch_geometric",
        "ml",
        "auto_pip",
        "Graph batching",
        "torch-geometric",
        "torch_geometric",
        "torch-geometric>=2.5",
        "2.5",
    ),
    DependencySpec(
        "ase",
        "ml",
        "auto_pip",
        "Structure and QPOD SQLite handling",
        "ase",
        "ase",
        "ase>=3.23",
        "3.23",
    ),
    DependencySpec(
        "pymatgen",
        "ml",
        "auto_pip",
        "Periodic structure interoperability",
        "pymatgen",
        "pymatgen",
        "pymatgen>=2024.1.1",
        "2024.1.1",
    ),
    DependencySpec(
        "mpi4py",
        "qe-addons",
        "auto_pip",
        "PyZFS MPI build prerequisite",
        "mpi4py",
        "mpi4py",
        "mpi4py",
    ),
    DependencySpec(
        "pyzfs",
        "qe-addons",
        "auto_pip",
        "Periodic QE spin-spin ZFS",
        "pyzfs",
        "pyzfs",
        "git+https://github.com/MICCoMpy/pyzfs.git",
    ),
    DependencySpec(
        "jarvis-tools",
        "data",
        "auto_pip",
        "Optional JARVIS open-database access",
        "jarvis-tools",
        "jarvis",
        "jarvis-tools",
    ),
    DependencySpec(
        "httk",
        "data",
        "auto_pip",
        "Optional HTTK open-database access",
        "httk",
        "httk",
        "httk",
    ),
    DependencySpec(
        "pycce",
        "dynamics",
        "auto_pip",
        "Optional PyCCE spin-dynamics export",
        "pycce",
        "pycce",
        "pycce",
    ),
    DependencySpec(
        "qutip",
        "dynamics",
        "auto_pip",
        "Optional quantum spin dynamics",
        "qutip",
        "qutip",
        "qutip",
    ),
)

REQUIRED_GROUPS = {"base"}
PSEUDO_ARCHIVE_URL = (
    "https://raw.githubusercontent.com/materialscloud-org/"
    "discover-sssp-react/refs/heads/main/data/v1.3.0/"
    "SSSP_1.3.0_PBE_efficiency.tar.gz"
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _release_tuple(version: str) -> tuple[int, ...] | None:
    match = re.match(r"^\s*(\d+(?:\.\d+)*)", version)
    if match is None:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def _version_at_least(actual: str, minimum: str) -> bool | None:
    actual_tuple = _release_tuple(actual)
    minimum_tuple = _release_tuple(minimum)
    if actual_tuple is None or minimum_tuple is None:
        return None
    width = max(len(actual_tuple), len(minimum_tuple))
    return actual_tuple + (0,) * (width - len(actual_tuple)) >= (
        minimum_tuple + (0,) * (width - len(minimum_tuple))
    )


def check_python_dependency(spec: DependencySpec) -> CheckResult:
    """Inspect one distribution without importing or probing its implementation."""
    try:
        version = importlib.metadata.version(spec.distribution)
    except importlib.metadata.PackageNotFoundError:
        return CheckResult(
            name=spec.name,
            group=spec.group,
            status="missing_auto",
            detail=f"{spec.distribution} is not installed.",
            remediation=f"Run `{_pip_command((spec.pip_target,))}`.",
        )

    if importlib.util.find_spec(spec.module) is None:
        return CheckResult(
            name=spec.name,
            group=spec.group,
            status="partial",
            detail=(
                f"{spec.distribution} metadata reports {version}, but module "
                f"{spec.module!r} cannot be resolved."
            ),
            remediation=(
                "Repair the selected Python environment; reinstall with "
                f"`{_pip_command((spec.pip_target,))}`."
            ),
        )

    version_ok = (
        True
        if spec.minimum_version is None
        else _version_at_least(version, spec.minimum_version)
    )
    if version_ok is not True:
        detail = (
            f"Found {version}; minimum is {spec.minimum_version}."
            if version_ok is False
            else f"Cannot compare installed version {version!r} to "
            f"{spec.minimum_version!r}."
        )
        return CheckResult(
            name=spec.name,
            group=spec.group,
            status="version_mismatch",
            detail=detail,
            remediation=f"Upgrade with `{_pip_command((spec.pip_target,))}`.",
        )
    return CheckResult(
        name=spec.name,
        group=spec.group,
        status="installed",
        detail=f"{spec.distribution} {version}; import name {spec.module!r} found.",
    )


def _candidate_path(
    explicit: str | None, environment_keys: tuple[str, ...]
) -> Path | None:
    raw = explicit
    if raw is None:
        raw = next(
            (os.environ[key] for key in environment_keys if os.environ.get(key)),
            "",
        )
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def check_quantum_espresso(explicit_bin: str | None) -> CheckResult:
    """Check pw.x and matching gipaw.x without ambient PATH fallback."""
    candidate = _candidate_path(explicit_bin, ("QUES_BIN", "QE_BIN"))
    if candidate is None:
        return CheckResult(
            name="quantum-espresso",
            group="dft-periodic",
            status="missing_manual",
            detail="No --qe-bin, QUES_BIN, or QE_BIN candidate is configured.",
            remediation=_qe_remediation(),
        )
    directory = candidate.parent if candidate.is_file() else candidate
    pw_path = directory / "pw.x"
    gipaw_path = directory / "gipaw.x"
    present = [path for path in (pw_path, gipaw_path) if path.is_file()]
    if len(present) == 2:
        digests = {path.name: _sha256_file(path) for path in present}
        return CheckResult(
            name="quantum-espresso",
            group="dft-periodic",
            status="installed",
            detail=f"Found pw.x and gipaw.x in {directory}.",
            resolved_path=str(pw_path),
            sha256=digests["pw.x"],
            digests=digests,
        )
    detail = (
        f"Found pw.x but no co-located gipaw.x in {directory}."
        if pw_path.is_file()
        else f"No pw.x found in explicit QE candidate {directory}."
    )
    digests = {path.name: _sha256_file(path) for path in present}
    return CheckResult(
        name="quantum-espresso",
        group="dft-periodic",
        status="partial" if present else "missing_manual",
        detail=detail,
        resolved_path=str(pw_path) if pw_path.is_file() else None,
        sha256=digests.get("pw.x"),
        digests=digests or None,
        remediation=_qe_remediation(),
    )


def _qe_remediation() -> str:
    return (
        "Load a site module and pass its absolute --qe-bin path, then install "
        "QE-GIPAW built against the same QE 7.6 source so gipaw.x is beside "
        "pw.x. See https://github.com/dceresoli/qe-gipaw."
    )


def check_orca(explicit_bin: str | None) -> CheckResult:
    candidate = _candidate_path(explicit_bin, ("ORCA_BIN",))
    if candidate is not None:
        candidate = candidate / "orca" if candidate.is_dir() else candidate
    if candidate is not None and candidate.is_file():
        return CheckResult(
            name="orca",
            group="dft-cluster",
            status="installed",
            detail=(
                f"ORCA binary found at {candidate}; OpenMPI compatibility is not "
                "inferred and must be operator-verified."
            ),
            resolved_path=str(candidate),
            sha256=_sha256_file(candidate),
        )
    return CheckResult(
        name="orca",
        group="dft-cluster",
        status="missing_manual",
        detail="ORCA is not configured via --orca-bin or ORCA_BIN.",
        remediation=(
            "Load an approved site module (for example, orca/6.1.1_openmpi), or "
            "register at https://orcaforum.kofo.mpg.de and download the Linux "
            "x86_64 archive matching the approved OpenMPI version. Do not "
            "download ORCA through this script."
        ),
    )


def check_vasp(explicit_bin: str | None) -> CheckResult:
    candidate = _candidate_path(explicit_bin, ("VASP_BIN",))
    if candidate is None:
        return CheckResult(
            name="vasp",
            group="dft-periodic",
            status="missing_manual",
            detail="VASP is not configured via --vasp-bin or VASP_BIN.",
            remediation=(
                "VASP is licensed and deferred by DFT-PROTOCOL-DECISION-v0.3. "
                "Use a site module or the VASP Portal only after owner approval."
            ),
        )
    directory = candidate.parent if candidate.is_file() else candidate
    standard = directory / "vasp_std"
    gamma = directory / "vasp_gam"
    present = [path for path in (standard, gamma) if path.is_file()]
    if len(present) == 2:
        digests = {path.name: _sha256_file(path) for path in present}
        return CheckResult(
            name="vasp",
            group="dft-periodic",
            status="installed",
            detail=f"Found vasp_std and vasp_gam in {directory}.",
            resolved_path=str(standard),
            sha256=digests["vasp_std"],
            digests=digests,
        )
    return CheckResult(
        name="vasp",
        group="dft-periodic",
        status="partial" if present else "missing_manual",
        detail=(
            f"VASP candidate {directory} contains "
            f"{', '.join(path.name for path in present) or 'no required binaries'}."
        ),
        resolved_path=str(present[0]) if present else None,
        sha256=_sha256_file(present[0]) if present else None,
        remediation=(
            "Obtain both vasp_std and vasp_gam through an approved site license."
        ),
    )


def check_pseudopotentials(pseudo_dir: str | None) -> CheckResult:
    target = pseudo_dir or os.environ.get("ESPRESSO_PSEUDO")
    if not target:
        return CheckResult(
            name="qe-pseudopotentials",
            group="dft-periodic",
            status="missing_manual",
            detail="Neither --pseudo-dir nor ESPRESSO_PSEUDO is configured.",
            remediation=_pseudo_remediation(),
        )
    directory = Path(target).expanduser().resolve()
    upfs = (
        sorted(
            {
                path
                for pattern in ("*.UPF", "*.upf")
                for path in directory.rglob(pattern)
            }
        )
        if directory.is_dir()
        else []
    )
    if not upfs:
        return CheckResult(
            name="qe-pseudopotentials",
            group="dft-periodic",
            status="missing_manual",
            detail=f"No UPF files found beneath {directory}.",
            remediation=_pseudo_remediation(),
        )
    manifest = directory / "SHA256SUMS"
    if not manifest.is_file():
        lines = [
            f"{_sha256_file(path)}  {path.relative_to(directory)}" for path in upfs
        ]
        detail = (
            f"Found {len(upfs)} UPF file(s); no SHA256SUMS manifest exists. "
            f"Computed digests: {len(lines)}."
        )
    else:
        detail = f"Found {len(upfs)} UPF file(s) and {manifest.name}."
    return CheckResult(
        name="qe-pseudopotentials",
        group="dft-periodic",
        status="installed",
        detail=detail,
        resolved_path=str(directory),
        digests={str(path.relative_to(directory)): _sha256_file(path) for path in upfs},
        remediation="Confirm GIPAW PP_GIPAW blocks and Tier H approval separately.",
    )


def _pseudo_remediation() -> str:
    return (
        "Create an UPF directory and install an approved SSSP PBE library with "
        "--install --pseudo-dir DIR. Obtain GIPAW-enabled PAW UPFs with "
        "PP_GIPAW blocks through owner-approved PSlibrary/Ceresoli sources. "
        "HSE06 uses PBE UPFs with input_dft='HSE'; do not seek separate HSE06 UPFs."
    )


def check_molspin() -> CheckResult:
    raw = os.environ.get("MOLSPIN_BIN")
    candidate = Path(raw).expanduser() if raw else None
    resolved = (
        candidate
        if candidate and candidate.is_file()
        else shutil.which("molspin")
    )
    if resolved is None:
        return CheckResult(
            name="molspin",
            group="dynamics",
            status="missing_manual",
            detail="No MOLSPIN_BIN or PATH-resolved MolSpin executable was found.",
            remediation=(
                "Build MolSpin from the project-approved repository using the "
                "big_merge-1 branch, then set MOLSPIN_BIN to the absolute binary path."
            ),
        )
    path = Path(resolved).resolve()
    return CheckResult(
        name="molspin",
        group="dynamics",
        status="installed",
        detail=f"MolSpin executable found at {path}.",
        resolved_path=str(path),
        sha256=_sha256_file(path),
    )


def check_local_qpod(explicit_path: str | None) -> CheckResult:
    raw = explicit_path or os.environ.get("QPOD_DB")
    if not raw:
        return CheckResult(
            name="local-qpod.db",
            group="data",
            status="missing_manual",
            detail="No --qpod-db or QPOD_DB path is configured.",
            remediation=(
                "Place an approved qpod.db locally and pass --qpod-db. "
                "QuantumDefects.com has no supported bulk API."
            ),
        )
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        return CheckResult(
            name="local-qpod.db",
            group="data",
            status="missing_manual",
            detail=f"Configured qpod.db path does not exist: {path}.",
            remediation="Copy an approved qpod.db to the configured local path.",
        )
    return CheckResult(
        name="local-qpod.db",
        group="data",
        status="installed",
        detail=f"Local database found at {path}.",
        resolved_path=str(path),
        sha256=_sha256_file(path),
    )


def probe_hpc_modules(
    prefixes: tuple[str, ...] = ("quantum-espresso", "orca", "vasp"),
) -> list[str]:
    """Read-only Linux Environment Modules/Lmod availability query."""
    try:
        proc = subprocess.run(
            ["bash", "-lc", "command -v module >/dev/null 2>&1 && module -t avail"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    matches: list[str] = []
    for raw_line in f"{proc.stdout}\n{proc.stderr}".splitlines():
        line = raw_line.strip().rstrip(":")
        if any(line.lower().startswith(prefix) for prefix in prefixes):
            matches.append(line)
    return sorted(set(matches))


def audit_dependencies(args: argparse.Namespace) -> list[CheckResult]:
    results = [check_python_dependency(spec) for spec in PYTHON_SPECS]
    results.extend(
        (
            check_quantum_espresso(args.qe_bin),
            check_pseudopotentials(args.pseudo_dir),
            check_orca(args.orca_bin),
            check_vasp(args.vasp_bin),
            check_molspin(),
            check_local_qpod(args.qpod_db),
        )
    )
    return results


def _selected_groups(group: str) -> set[str]:
    return (
        {"base", "dev", "ml", "qe-addons", "data", "dynamics"}
        if group == "all"
        else {group}
    )


def install_python_dependencies(
    group: str,
    results: Sequence[CheckResult],
    *,
    fail_fast: bool = False,
) -> list[InstallOutcome]:
    selected = _selected_groups(group)
    results_by_name = {result.name: result for result in results}
    outcomes: list[InstallOutcome] = []
    for spec in PYTHON_SPECS:
        base_for_development = group in {"dev", "ml"} and spec.group == "base"
        h5py_for_pyzfs = "qe-addons" in selected and spec.name == "h5py"
        if (
            spec.group not in selected
            and not base_for_development
            and not h5py_for_pyzfs
        ):
            continue
        result = results_by_name[spec.name]
        command = (
            sys.executable,
            "-m",
            "pip",
            "install",
            spec.pip_target,
        )
        if result.status == "installed":
            outcomes.append(
                InstallOutcome(
                    name=spec.name,
                    group=spec.group,
                    status="already_satisfied",
                    command=command,
                )
            )
            continue
        try:
            proc = subprocess.run(
                list(command),
                cwd=_repository_root(),
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            outcomes.append(
                InstallOutcome(
                    name=spec.name,
                    group=spec.group,
                    status="failed",
                    command=command,
                    error_summary=str(exc),
                    remediation=_install_remediation(spec),
                )
            )
        else:
            if proc.returncode == 0:
                outcomes.append(
                    InstallOutcome(
                        name=spec.name,
                        group=spec.group,
                        status="installed",
                        command=command,
                        exit_code=0,
                    )
                )
            else:
                outcomes.append(
                    InstallOutcome(
                        name=spec.name,
                        group=spec.group,
                        status="failed",
                        command=command,
                        exit_code=proc.returncode,
                        error_summary=_pip_error_summary(proc.stdout, proc.stderr),
                        remediation=_install_remediation(spec),
                    )
                )
        if fail_fast and outcomes[-1].status == "failed":
            break
    return outcomes


def _pip_error_summary(stdout: str, stderr: str) -> str:
    lines = [
        line.strip()
        for line in f"{stderr}\n{stdout}".splitlines()
        if line.strip()
    ]
    if not lines:
        return "pip failed without diagnostic output"
    return " | ".join(lines[-6:])[-1200:]


def _install_remediation(spec: DependencySpec) -> str:
    base = (
        f"Retry `{_pip_command((spec.pip_target, '--no-build-isolation', '-v'))}` "
        f"for verbose output; if this legacy package lacks a compatible Python "
        f"{sys.version_info.major}.{sys.version_info.minor} wheel, use a separate "
        "Python 3.11 or 3.12 environment."
    )
    if spec.name == "pyzfs":
        return (
            f"{base} PyZFS also requires a working MPI/compiler toolchain and "
            "compatible mpi4py/h5py; ask site operations to provide these if "
            "the local build cannot be completed."
        )
    if spec.name == "httk":
        return (
            f"{base} If HTTK still cannot build, install it in its own supported "
            "environment or configure it externally; continue without HTTK."
        )
    return base


def install_pseudopotentials(pseudo_dir: str) -> Path:
    target = Path(pseudo_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    archive = target / "SSSP_1.3.0_PBE_efficiency.tar.gz"
    with urllib.request.urlopen(PSEUDO_ARCHIVE_URL, timeout=60) as response:
        with archive.open("wb") as handle:
            shutil.copyfileobj(response, handle)
    try:
        with tarfile.open(archive, "r:gz") as bundle:
            _extract_archive_safely(bundle, target)
    finally:
        archive.unlink(missing_ok=True)
    upfs = sorted(
        {
            path
            for pattern in ("*.UPF", "*.upf")
            for path in target.rglob(pattern)
        }
    )
    if not upfs:
        raise RuntimeError(
            f"Downloaded archive contained no UPF files: {PSEUDO_ARCHIVE_URL}"
        )
    manifest = target / "SHA256SUMS"
    manifest.write_text(
        "".join(
            f"{_sha256_file(path)}  {path.relative_to(target)}\n" for path in upfs
        ),
        encoding="utf-8",
    )
    return manifest


def _extract_archive_safely(bundle: tarfile.TarFile, target: Path) -> None:
    root = target.resolve()
    for member in bundle.getmembers():
        destination = (target / member.name).resolve()
        if destination != root and root not in destination.parents:
            raise RuntimeError(f"Archive path escapes target directory: {member.name}")
        if member.issym() or member.islnk():
            raise RuntimeError(f"Archive contains an unsafe link: {member.name}")
    bundle.extractall(target)


def _status_label(status: CheckStatus) -> str:
    return {
        "installed": "OK",
        "missing_auto": "MISSING_AUTO",
        "missing_manual": "MISSING_MANUAL",
        "version_mismatch": "VERSION_MISMATCH",
        "partial": "PARTIAL",
    }[status]


def print_audit(results: Sequence[CheckResult]) -> None:
    name_width = max(18, *(len(result.name) for result in results))
    print(f"{'STATUS':16} {'COMPONENT':{name_width}} DETAIL")
    for result in results:
        print(
            f"{_status_label(result.status):16} "
            f"{result.name:{name_width}} {result.detail}"
        )
        if result.remediation:
            print(f"{'':16} {'':{name_width}} ACTION: {result.remediation}")


def print_install_summary(outcomes: Sequence[InstallOutcome]) -> None:
    if not outcomes:
        print("\nInstallation summary: no auto-installable packages were selected.")
        return
    successes = sum(outcome.status != "failed" for outcome in outcomes)
    failures = len(outcomes) - successes
    print(f"\nInstallation summary: {successes} succeeded, {failures} failed")
    for outcome in outcomes:
        status = {
            "installed": "INSTALLED",
            "already_satisfied": "ALREADY_SATISFIED",
            "failed": "FAILED",
        }[outcome.status]
        print(f"- {outcome.name}: {status}")
        if outcome.status == "failed":
            command = " ".join(outcome.command)
            code = (
                f" (exit {outcome.exit_code})"
                if outcome.exit_code is not None
                else ""
            )
            print(f"  ERROR{code}: {outcome.error_summary}")
            print(f"  COMMAND: {command}")
            print(f"  NEXT: {outcome.remediation}")


def write_json_report(
    path: str,
    results: Sequence[CheckResult],
    modules: Sequence[str],
    install_outcomes: Sequence[InstallOutcome] = (),
) -> None:
    payload = {
        "schema_version": 1,
        "python_executable": str(Path(sys.executable).resolve()),
        "results": [asdict(result) for result in results],
        "hpc_modules": list(modules),
        "install_outcomes": [asdict(outcome) for outcome in install_outcomes],
    }
    output = Path(path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_profile_draft(path: str, results: Sequence[CheckResult]) -> None:
    by_name = {result.name: result for result in results}
    lines = [
        "# NON-PRODUCTION dependency discovery draft",
        (
            "# Do not copy into spinham_ml/resources/dft_backends.yaml "
            "without Tier H approval."
        ),
        "schema_version: 1",
        "profiles:",
    ]
    qe = by_name["quantum-espresso"]
    qe_dir = Path(qe.resolved_path).parent if qe.resolved_path else None
    qe_tools = {
        "pw.x": qe_dir / "pw.x" if qe_dir else None,
        "gipaw.x": qe_dir / "gipaw.x" if qe_dir else None,
    }
    _append_profile(
        lines,
        "qe-discovered-draft",
        "quantum_espresso",
        qe_tools,
        qe.digests,
    )
    for profile_name, backend, result_name, tool in (
        ("orca-discovered-draft", "orca", "orca", "orca"),
        ("vasp-discovered-draft", "vasp", "vasp", "vasp_std"),
    ):
        result = by_name[result_name]
        if backend == "vasp" and result.resolved_path:
            vasp_dir = Path(result.resolved_path).parent
            paths = {
                "vasp_std": vasp_dir / "vasp_std",
                "vasp_gam": vasp_dir / "vasp_gam",
            }
        else:
            paths = (
                {tool: Path(result.resolved_path)}
                if result.resolved_path
                else {tool: None}
            )
        digests = result.digests or (
            {Path(result.resolved_path).name: result.sha256}
            if result.resolved_path and result.sha256
            else None
        )
        _append_profile(lines, profile_name, backend, paths, digests)
    lines.extend(
        (
            "# Tier H data slots intentionally remain unresolved.",
            "production_enabled: false",
            "tier_h_data:",
            '  qe_01_upf_manifest: "awaiting_tier_h"',
            '  qe_04_cutoffs_kmesh: "awaiting_tier_h"',
            '  orca_basis_method: "awaiting_tier_h"',
            "",
        )
    )
    output = Path(path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")


def _append_profile(
    lines: list[str],
    name: str,
    backend: str,
    tools: dict[str, Path | None],
    digests: dict[str, str] | None,
) -> None:
    lines.extend(
        (
            f"  {name}:",
            f"    backend: {json.dumps(backend)}",
            '    version: "awaiting_tier_h"',
            "    tools:",
        )
    )
    for tool, path in tools.items():
        value = "null" if path is None else json.dumps(str(path))
        digest = (digests or {}).get(tool)
        suffix = f"  # sha256: {digest}" if digest else ""
        lines.append(f"      {json.dumps(tool)}: {value}{suffix}")
    lines.extend(("    module: null", "    pseudopotentials: null"))


def _pip_command(targets: Sequence[str]) -> str:
    values = [sys.executable, "-m", "pip", "install", *targets]
    return " ".join(values)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def exit_code(results: Sequence[CheckResult], strict: bool) -> int:
    if strict:
        failing = [result for result in results if result.status != "installed"]
    else:
        failing = [
            result
            for result in results
            if result.group in REQUIRED_GROUPS and result.status != "installed"
        ]
    return 1 if failing else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit spinham_ml external dependencies without heavy imports."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="read-only dependency audit (default)",
    )
    mode.add_argument(
        "--install",
        action="store_true",
        help="opt in to approved open-source Python/data installation",
    )
    parser.add_argument(
        "--group",
        choices=("base", "dev", "ml", "qe-addons", "data", "dynamics", "all"),
        default="base",
        help="installation scope; ignored during a pure audit",
    )
    parser.add_argument("--strict", action="store_true")
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="stop package installation after the first failure",
    )
    parser.add_argument("--qe-bin")
    parser.add_argument("--orca-bin")
    parser.add_argument("--vasp-bin")
    parser.add_argument("--pseudo-dir")
    parser.add_argument("--qpod-db")
    parser.add_argument("--probe-modules", action="store_true")
    parser.add_argument("--json-report")
    parser.add_argument("--emit-profile-draft")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    results = audit_dependencies(args)
    install_outcomes: list[InstallOutcome] = []
    pseudo_error: Exception | None = None
    if args.install:
        install_outcomes = install_python_dependencies(
            args.group, results, fail_fast=args.fail_fast
        )
        python_failed_fast = args.fail_fast and any(
            outcome.status == "failed" for outcome in install_outcomes
        )
        if args.pseudo_dir and not python_failed_fast:
            try:
                install_pseudopotentials(args.pseudo_dir)
            except (OSError, RuntimeError) as exc:
                pseudo_error = exc
        results = audit_dependencies(args)
    modules = probe_hpc_modules() if args.probe_modules else []
    print_audit(results)
    if args.install:
        for outcome in install_outcomes:
            if outcome.status == "failed":
                print(
                    f"WARNING: {outcome.name} installation failed: "
                    f"{outcome.error_summary}",
                    file=sys.stderr,
                )
                print(
                    f"WARNING: next steps for {outcome.name}: "
                    f"{outcome.remediation}",
                    file=sys.stderr,
                )
        if pseudo_error is not None:
            print(
                f"WARNING: pseudopotential installation failed: {pseudo_error}",
                file=sys.stderr,
            )
        print_install_summary(install_outcomes)
    if modules:
        print("Available HPC modules:")
        for module in modules:
            print(f"- {module}")
    if args.json_report:
        write_json_report(
            args.json_report, results, modules, install_outcomes=install_outcomes
        )
    if args.emit_profile_draft:
        write_profile_draft(args.emit_profile_draft, results)
    install_failed = any(
        outcome.status == "failed" for outcome in install_outcomes
    ) or pseudo_error is not None
    return 1 if install_failed else exit_code(results, args.strict)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
