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
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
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
    resolved_paths: dict[str, str] | None = None


@dataclass(frozen=True)
class InstallOutcome:
    name: str
    group: str
    status: Literal["installed", "already_satisfied", "failed"]
    command: tuple[str, ...]
    exit_code: int | None = None
    error_summary: str = ""
    remediation: str = ""


@dataclass(frozen=True)
class ResolvedUpfCandidate:
    element: str
    status: Literal["valid_gipaw", "valid_baseline_only", "unavailable"]
    file_path: str | None
    sha256: str | None
    source: str | None
    source_dir: str | None
    gipaw_compatible: bool
    reasons: tuple[str, ...] = ()

    @property
    def failure_reasons(self) -> tuple[str, ...]:
        return self.reasons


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
PSLIBRARY_REPO_URL = "https://github.com/dalcorso/pslibrary.git"
PSLIBRARY_DOCS_URL = "https://dalcorso.github.io/pslibrary/"
SSSP_PORTAL_URL = "https://sssp.materialscloud.org/"
CERESOLI_GIPAW_REPO_URL = (
    "https://github.com/dceresoli/gipaw-pseudopotentials"
)
CERESOLI_GIPAW_COLLECTION_URL = (
    "https://sites.google.com/site/dceresoli/pseudopotentials"
)
PSEUDODOJO_URL = "https://www.pseudo-dojo.org/"
GBRV_URL = "https://www.physics.rutgers.edu/gbrv/"
PSEUDODOJO_UPF_ARCHIVE_URL = (
    PSEUDODOJO_URL + "pseudos/paw-sr-11_pbe_standard_upf.tgz"
)
GBRV_UPF_ARCHIVE_URL = GBRV_URL + "all_pbe_UPF_v1.5.tar.gz"
TRUSTED_UPF_SOURCES = {
    "pslibrary_repo": PSLIBRARY_REPO_URL,
    "pslibrary_docs": PSLIBRARY_DOCS_URL,
    "sssp_portal": SSSP_PORTAL_URL,
    "sssp_archive": PSEUDO_ARCHIVE_URL,
    "ceresoli_gipaw_repo": CERESOLI_GIPAW_REPO_URL,
    "ceresoli_gipaw_collection": CERESOLI_GIPAW_COLLECTION_URL,
    "pseudodojo": PSEUDODOJO_URL,
    "pseudodojo_upf_archive": PSEUDODOJO_UPF_ARCHIVE_URL,
    "gbrv": GBRV_URL,
    "gbrv_upf_archive": GBRV_UPF_ARCHIVE_URL,
}
PSLIBRARY_DEFAULT_ELEMENTS = ("all",)
PERIODIC_ELEMENTS = (
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne",
    "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar", "K", "Ca",
    "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
    "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr",
    "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn",
    "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd",
    "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb",
    "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg",
    "Tl", "Pb", "Bi", "Po", "At", "Rn", "Fr", "Ra", "Ac", "Th",
    "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf", "Es", "Fm",
    "Md", "No", "Lr", "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds",
    "Rg", "Cn", "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
)
PSLIBRARY_SUPPORTED_ELEMENTS = PERIODIC_ELEMENTS[:95]
UPF_HEADER_PATTERN = re.compile(r"<PP_HEADER\b[^>]*>", re.IGNORECASE)
UPF_VERSION_PATTERN = re.compile(
    r"<UPF\b[^>]*\bversion\s*=\s*[\"']([^\"']+)", re.IGNORECASE
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def element_from_upf_name(path: Path) -> str | None:
    match = re.match(r"^([A-Za-z]{1,2})[._-]", path.name)
    return match.group(1).title() if match else None


def variant_priority(path: Path) -> tuple[int, str]:
    """Rank passing PSlibrary variants consistently, then by filename."""
    name = path.name.lower()
    if "-n-kjpaw_psl." in name:
        rank = 0
    elif "-dn-kjpaw_psl." in name:
        rank = 1
    elif "-spn-kjpaw_psl." in name:
        rank = 2
    elif "-spdfn-kjpaw_psl." in name:
        rank = 3
    elif "-kjpaw_psl." in name:
        rank = 4
    elif "_paw" in name or "-paw" in name:
        rank = 5
    else:
        rank = 6
    return rank, path.name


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


def check_quantum_espresso(
    explicit_bin: str | None, explicit_gipaw_bin: str | None = None
) -> CheckResult:
    """Check explicitly selected pw.x and independently discover gipaw.x."""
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
    gipaw_candidate = _candidate_path(explicit_gipaw_bin, ("GIPAW_BIN",))
    if gipaw_candidate is not None:
        gipaw_path = (
            gipaw_candidate
            if gipaw_candidate.is_file() or gipaw_candidate.name == "gipaw.x"
            else gipaw_candidate / "gipaw.x"
        )
    elif (directory / "gipaw.x").is_file():
        gipaw_path = directory / "gipaw.x"
    else:
        ambient_gipaw = shutil.which("gipaw.x")
        gipaw_path = (
            Path(ambient_gipaw).expanduser().resolve()
            if ambient_gipaw is not None
            else directory / "gipaw.x"
        )
    present = [path for path in (pw_path, gipaw_path) if path.is_file()]
    resolved_paths = {
        path.name: str(path.resolve()) for path in present
    } or None
    if len(present) == 2:
        digests = {path.name: _sha256_file(path) for path in present}
        detail = (
            f"Found pw.x and gipaw.x in {directory}."
            if pw_path.parent == gipaw_path.parent
            else f"Found pw.x at {pw_path} and gipaw.x at {gipaw_path}."
        )
        return CheckResult(
            name="quantum-espresso",
            group="dft-periodic",
            status="installed",
            detail=detail,
            resolved_path=str(pw_path),
            sha256=digests["pw.x"],
            digests=digests,
            resolved_paths=resolved_paths,
        )
    if pw_path.is_file():
        detail = f"Found pw.x at {pw_path}, but no gipaw.x was discovered."
    elif gipaw_path.is_file():
        detail = f"Found gipaw.x at {gipaw_path}, but no pw.x in {directory}."
    else:
        detail = (
            f"No pw.x found in explicit QE candidate {directory}, and no "
            "gipaw.x was discovered."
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
        resolved_paths=resolved_paths,
        remediation=_qe_remediation(),
    )


def _qe_remediation() -> str:
    return (
        "Pass the pw.x location with --qe-bin and the separately installed "
        "gipaw.x location with --gipaw-bin or GIPAW_BIN. If GIPAW is on PATH, "
        "the bootstrap will discover it there. The QE and QE-GIPAW builds must "
        "still be operator-verified as compatible. See "
        "https://github.com/dceresoli/qe-gipaw."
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
    metadata = [_inspect_upf(path) for path in upfs]
    versions = {item["version"] for item in metadata if item["version"]}
    gipaw_count = sum(item["has_gipaw"] for item in metadata)
    paw_count = sum(item["is_paw"] for item in metadata)
    pbe_count = sum(item["is_pbe"] for item in metadata)
    compatibility_issues: list[str] = []
    if len(versions) != 1:
        compatibility_issues.append(
            "multiple or unrecognized UPF versions"
            if versions
            else "unrecognized UPF version"
        )
    if gipaw_count != len(upfs):
        compatibility_issues.append(
            f"{len(upfs) - gipaw_count} file(s) lack PP_GIPAW data"
        )
    if paw_count != len(upfs):
        compatibility_issues.append(
            f"{len(upfs) - paw_count} file(s) are not PAW datasets"
        )
    if pbe_count != len(upfs):
        compatibility_issues.append(
            f"{len(upfs) - pbe_count} file(s) are not PBE datasets"
        )
    for path, item in zip(upfs, metadata, strict=True):
        issues = item["issues"]
        if issues:
            compatibility_issues.append(
                f"{path.relative_to(directory)}: "
                + ", ".join(str(issue) for issue in issues)
            )
    compatibility_issues.extend(_inspect_pslibrary_build_report(directory))
    if not manifest.is_file():
        lines = [
            f"{_sha256_file(path)}  {path.relative_to(directory)}" for path in upfs
        ]
        detail = (
            f"Found {len(upfs)} UPF file(s); no SHA256SUMS manifest exists. "
            f"Computed digests: {len(lines)}."
        )
    else:
        manifest_issues, manifest_count = _verify_checksum_manifest(
            manifest, directory
        )
        compatibility_issues.extend(
            f"{manifest.name}: {issue}" for issue in manifest_issues
        )
        detail = (
            f"Found {len(upfs)} UPF file(s) and {manifest.name} "
            f"({manifest_count} entries checked)."
        )
    if compatibility_issues:
        detail += " Compatibility audit failed: " + "; ".join(
            compatibility_issues
        ) + "."
        return CheckResult(
            name="qe-pseudopotentials",
            group="dft-periodic",
            status="partial",
            detail=detail,
            resolved_path=str(directory),
            digests={
                str(path.relative_to(directory)): _sha256_file(path)
                for path in upfs
            },
            remediation=_pseudo_remediation(),
        )
    return CheckResult(
        name="qe-pseudopotentials",
        group="dft-periodic",
        status="installed",
        detail=detail,
        resolved_path=str(directory),
        digests={str(path.relative_to(directory)): _sha256_file(path) for path in upfs},
        remediation="Confirm Tier H scientific approval before production use.",
    )


def _verify_checksum_manifest(
    manifest: Path, directory: Path
) -> tuple[list[str], int]:
    """Verify GNU-style SHA-256 entries without allowing paths outside a root."""
    issues: list[str] = []
    seen: set[str] = set()
    root = directory.resolve()
    count = 0
    try:
        lines = manifest.read_text(encoding="utf-8", errors="strict").splitlines()
    except (OSError, UnicodeError) as exc:
        return [f"cannot read manifest: {exc}"], 0
    for line_number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})[\s]+[*]?(.+)", line)
        if match is None:
            issues.append(f"line {line_number} is not a SHA-256 entry")
            continue
        expected, raw_name = match.groups()
        name = raw_name.strip()
        relative = Path(name)
        if relative.is_absolute():
            issues.append(f"line {line_number} uses an absolute path")
            continue
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            issues.append(f"line {line_number} escapes the manifest directory")
            continue
        normalized = candidate.relative_to(root).as_posix()
        if normalized in seen:
            issues.append(f"line {line_number} duplicates {normalized}")
            continue
        seen.add(normalized)
        count += 1
        if not candidate.is_file():
            issues.append(f"{normalized} is missing")
            continue
        actual = _sha256_file(candidate)
        if actual != expected.lower():
            issues.append(f"{normalized} SHA-256 differs")
    if not count:
        issues.append("contains no valid entries")
    return issues, count


def _pseudo_remediation() -> str:
    return (
        "Run --install --pseudo-dir DIR to generate one coherent PSlibrary PBE "
        "PAW family with PP_GIPAW reconstruction data. The matching QE module "
        "must provide ld1.x, or pass --ld1-bin explicitly. HSE06 uses these "
        "PBE datasets with input_dft='HSE'; separate HSE06 UPFs are not needed."
    )


def _inspect_upf(path: Path) -> dict[str, object]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {
            "version": None,
            "has_gipaw": False,
            "is_paw": False,
            "is_pbe": False,
            "issues": [f"UPF inspection failed: {exc}"],
            "paw_as_gipaw": False,
        }
    header_match = UPF_HEADER_PATTERN.search(text)
    version_match = UPF_VERSION_PATTERN.search(text)
    header = header_match.group(0) if header_match else ""
    functional = (
        re.search(
            r"\bfunctional\s*=\s*[\"']([^\"']*)",
            header,
            re.IGNORECASE,
        )
    )
    functional_text = functional.group(1).upper() if functional else ""
    issues: list[str] = []
    try:
        root = ET.fromstring(text)
        mesh = root.find("PP_MESH")
        header_xml = root.find("PP_HEADER")
        gipaw = root.find("PP_GIPAW")
        atomic_number = _upf_float(mesh, "zmesh")
        z_valence = _upf_float(header_xml, "z_valence")
        if atomic_number is None:
            issues.append("PP_MESH zmesh is missing or invalid")
        if z_valence is None:
            issues.append("PP_HEADER z_valence is missing or invalid")
        elif z_valence <= 0:
            issues.append(f"z_valence must be > 0 (found {z_valence:g})")
        if gipaw is None:
            issues.append("PP_GIPAW block is missing")
        else:
            issues.extend(
                _inspect_gipaw_block(
                    root,
                    gipaw=gipaw,
                    atomic_number=atomic_number,
                    z_valence=z_valence,
                )
            )
    except ET.ParseError as exc:
        issues.append(f"UPF XML is malformed ({exc})")
    return {
        "version": version_match.group(1) if version_match else None,
        "has_gipaw": "<PP_GIPAW" in text.upper()
        or _upf_header_flag(header, "has_gipaw"),
        "is_paw": _upf_header_flag(header, "is_paw")
        or 'pseudo_type="paw"' in header.lower(),
        "is_pbe": "PBE" in functional_text
        or all(code in functional_text.split() for code in ("PW", "PBX", "PBC")),
        "issues": issues,
        "paw_as_gipaw": _upf_header_flag(header, "paw_as_gipaw"),
    }


def _is_upf_true(value: str | None) -> bool:
    """Accept both ``true`` and the legacy Fortran ``T`` / ``.true.`` spellings."""
    return (value or "").strip().lower() in {"true", "t", ".true."}


def _upf_header_flag(header: str, name: str) -> bool:
    match = re.search(
        rf"\b{name}\s*=\s*[\"']([^\"']*)", header, re.IGNORECASE
    )
    return _is_upf_true(match.group(1) if match else None)


def _upf_float(element: ET.Element | None, attribute: str) -> float | None:
    if element is None:
        return None
    try:
        value = float(element.attrib[attribute])
    except (KeyError, TypeError, ValueError):
        return None
    return value if value == value and abs(value) != float("inf") else None


def _inspect_gipaw_block(
    root: ET.Element,
    *,
    gipaw: ET.Element,
    atomic_number: float | None,
    z_valence: float | None,
) -> list[str]:
    issues: list[str] = []
    header = root.find("PP_HEADER")
    paw_as_gipaw = header is not None and _is_upf_true(
        header.get("paw_as_gipaw")
    )
    core_container = gipaw.find("PP_GIPAW_CORE_ORBITALS")
    orbitals_container = gipaw.find("PP_GIPAW_ORBITALS")
    core_orbitals = (
        list(core_container)
        if core_container is not None
        else []
    )
    valence_orbitals = (
        list(orbitals_container)
        if orbitals_container is not None
        else []
    )
    if (orbitals_container is None or not valence_orbitals) and not paw_as_gipaw:
        issues.append("PP_GIPAW_ORBITALS is missing or empty")
    for index, orbital in enumerate(valence_orbitals, start=1):
        radius = _upf_float(orbital, "cutoff_radius")
        if radius is None or radius <= 0:
            issues.append(
                f"PP_GIPAW_ORBITAL {index} cutoff_radius must be > 0 "
                f"(found {radius!r})"
            )

    if core_container is None:
        issues.append("PP_GIPAW_CORE_ORBITALS is missing")
        return issues

    declared_core_count = _upf_float(
        core_container, "number_of_core_orbitals"
    )
    if (
        declared_core_count is None
        or not declared_core_count.is_integer()
        or int(declared_core_count) != len(core_orbitals)
    ):
        issues.append(
            "PP_GIPAW core orbital count does not match "
            "number_of_core_orbitals"
        )

    occupancy = 0
    core_values: list[tuple[float, ...]] = []
    for index, orbital in enumerate(core_orbitals, start=1):
        angular_momentum = _upf_float(orbital, "l")
        if (
            angular_momentum is None
            or not angular_momentum.is_integer()
            or angular_momentum < 0
        ):
            issues.append(
                f"PP_GIPAW core orbital {index} has invalid l="
                f"{orbital.get('l')!r}"
            )
        else:
            occupancy += 2 * (2 * int(angular_momentum) + 1)
        values = _upf_array(orbital)
        if values is None:
            issues.append(f"PP_GIPAW core orbital {index} is not numeric")
        elif not any(values):
            issues.append(f"PP_GIPAW core orbital {index} is all zero")
        core_values.append(values or ())

    valence_ae_values: list[tuple[float, ...]] = []
    for index, orbital in enumerate(valence_orbitals, start=1):
        ae = orbital.find("PP_GIPAW_WFS_AE")
        values = _upf_array(ae)
        if values is None:
            issues.append(
                f"PP_GIPAW valence orbital {index} AE wavefunction is "
                "missing or not numeric"
            )
        else:
            valence_ae_values.append(values)
    if paw_as_gipaw:
        beta_orbitals = [
            element
            for element in root.iter()
            if element.tag.startswith("PP_BETA.")
        ]
        if not beta_orbitals:
            issues.append(
                "paw_as_gipaw data has no PP_BETA reconstruction projectors"
            )
        for index, beta in enumerate(beta_orbitals, start=1):
            radius = _upf_float(beta, "cutoff_radius")
            if radius is None or radius <= 0:
                issues.append(
                    f"PAW projector {index} cutoff_radius must be > 0 "
                    f"(found {radius!r})"
                )
        full_wfc = root.find("PP_FULL_WFC")
        paw_ae_orbitals = (
            [
                element
                for element in full_wfc
                if element.tag.startswith("PP_AEWFC.")
            ]
            if full_wfc is not None
            else []
        )
        if not paw_ae_orbitals:
            issues.append("paw_as_gipaw data has no PAW AE wavefunctions")
        for index, orbital in enumerate(paw_ae_orbitals, start=1):
            values = _upf_array(orbital)
            if values is None:
                issues.append(
                    f"PAW AE wavefunction {index} is missing or not numeric"
                )
            else:
                valence_ae_values.append(values)
    for index, values in enumerate(core_values, start=1):
        if values and values in valence_ae_values:
            issues.append(
                f"PP_GIPAW core orbital {index} duplicates a valence AE "
                "orbital"
            )

    if (
        atomic_number is not None
        and z_valence is not None
        and z_valence > 0
    ):
        expected = atomic_number - z_valence
        if float(occupancy) != expected:
            issues.append(
                "core orbital occupancy does not equal Z - z_valence "
                f"({occupancy} != {expected:g})"
            )
    return issues


def _upf_array(element: ET.Element | None) -> tuple[float, ...] | None:
    if element is None or not (element.text or "").strip():
        return None
    try:
        values = tuple(float(value) for value in (element.text or "").split())
    except ValueError:
        return None
    if any(value != value or abs(value) == float("inf") for value in values):
        return None
    return values


def _inspect_pslibrary_build_report(directory: Path) -> list[str]:
    report = directory / "PSLIBRARY_BUILD_REPORT.json"
    if not report.is_file():
        return []
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{report.name} is unreadable or invalid JSON ({exc})"]
    if not isinstance(payload, dict):
        return [f"{report.name} does not contain a JSON object"]
    failed_inputs = payload.get("failed_inputs", [])
    if not isinstance(failed_inputs, list):
        return [f"{report.name} failed_inputs is not a list"]
    if not failed_inputs:
        return []
    affected: list[str] = []
    for failure in failed_inputs:
        if isinstance(failure, dict):
            input_name = str(failure.get("input", "") or "unknown input")
        else:
            input_name = str(failure)
        element = input_name.split(".", 1)[0]
        affected.append(f"{element}: {input_name}")
    return [
        f"{report.name} reports partial generation for "
        + "; ".join(affected)
    ]


def _upf_common_issues(metadata: dict[str, object]) -> list[str]:
    issues: list[str] = []
    if metadata.get("version") != "2.0.1":
        issues.append(
            "UPF version is not the approved 2.0.1 structural representation"
        )
    if not metadata.get("is_paw"):
        issues.append("UPF is not a PAW dataset")
    if not metadata.get("is_pbe"):
        issues.append("UPF is not PBE")
    return issues


def _upf_candidate_issues(
    metadata: dict[str, object], *, require_gipaw: bool
) -> list[str]:
    common = _upf_common_issues(metadata)
    inspection = [str(issue) for issue in metadata.get("issues", ())]
    if require_gipaw:
        if (
            not metadata.get("has_gipaw")
            and "PP_GIPAW block is missing" not in inspection
        ):
            inspection.append("PP_GIPAW block is missing")
        return common + inspection
    if metadata.get("has_gipaw"):
        return common + inspection
    return common + [
        issue for issue in inspection if issue != "PP_GIPAW block is missing"
    ]


def _upf_source(path: Path) -> str:
    text = f"{path} {path.name}".lower()
    if "_psl." in text or "-psl." in text or "pslibrary" in text:
        return PSLIBRARY_REPO_URL
    if "sssp" in text:
        return SSSP_PORTAL_URL
    if "ceresoli" in text or "gipaw-pseudopotentials" in text:
        return CERESOLI_GIPAW_REPO_URL
    if "pseudodojo" in text or "pseudo-dojo" in text:
        return PSEUDODOJO_URL
    if "gbrv" in text:
        return GBRV_URL
    return f"local:{path.parent}"


def _resolve_install_error(
    exc: Exception, source: str, elements: Sequence[str]
) -> str:
    return (
        f"{source} fallback installation for {', '.join(elements)} failed: {exc}"
    )


def resolve_element_upfs(
    pseudo_dir: str | Path,
    elements: Sequence[str],
    *,
    extra_dirs: Sequence[str | Path] = (),
    gipaw_required: bool = True,
    allow_install: bool = False,
    install_source: str = "pslibrary",
    pslibrary_dir: str | None = None,
    ld1_bin: str | None = None,
    qe_bin: str | None = None,
    fallback_installer: Callable[[Sequence[str]], object] | None = None,
) -> dict[str, ResolvedUpfCandidate]:
    """Resolve one fail-closed, deterministic UPF for each requested element."""
    requested = _normalize_resolve_elements(
        (elements,) if isinstance(elements, str) else elements
    )
    primary = Path(pseudo_dir).expanduser().resolve()
    extra_dir_values = (
        (extra_dirs,)
        if isinstance(extra_dirs, (str, Path))
        else extra_dirs
    )
    search_dirs = [
        primary,
        *(
            Path(directory).expanduser().resolve()
            for directory in extra_dir_values
        ),
    ]
    unique_dirs = list(dict.fromkeys(search_dirs))

    def scan() -> dict[str, list[tuple[Path, dict[str, object]]]]:
        by_element: dict[str, list[tuple[Path, dict[str, object]]]] = {
            element: [] for element in requested
        }
        seen: set[Path] = set()
        for directory in unique_dirs:
            if not directory.is_dir():
                continue
            for path in _upf_files(directory):
                resolved = path.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                element = element_from_upf_name(path)
                if element not in by_element:
                    continue
                try:
                    metadata = _inspect_upf(path)
                except OSError as exc:
                    metadata = {
                        "version": None,
                        "has_gipaw": False,
                        "is_paw": False,
                        "is_pbe": False,
                        "issues": [f"UPF inspection failed: {exc}"],
                    }
                by_element[element].append((path, metadata))
        return by_element

    candidates = scan()
    install_reasons: dict[str, list[str]] = {}

    def has_passing_candidate(element: str) -> bool:
        return any(
            not _upf_candidate_issues(
                metadata, require_gipaw=gipaw_required
            )
            for _, metadata in candidates[element]
        )

    if allow_install:
        unresolved = [
            element for element in requested if not has_passing_candidate(element)
        ]
        if unresolved:
            try:
                if fallback_installer is not None:
                    fallback_installer(unresolved)
                else:
                    install_target = primary / ".resolved-upfs" / install_source
                    install_pseudopotentials(
                        str(install_target),
                        source=install_source,
                        elements=unresolved,
                        pslibrary_dir=pslibrary_dir,
                        ld1_bin=ld1_bin,
                        qe_bin=qe_bin,
                    )
            except (OSError, RuntimeError) as exc:
                reason = _resolve_install_error(
                    exc, install_source, unresolved
                )
                for element in unresolved:
                    install_reasons.setdefault(element, []).append(reason)
            else:
                candidates = scan()

    resolved: dict[str, ResolvedUpfCandidate] = {}
    for element in requested:
        entries = candidates[element]
        passing_gipaw = [
            (path, metadata)
            for path, metadata in entries
            if metadata.get("has_gipaw")
            and not _upf_candidate_issues(metadata, require_gipaw=True)
        ]
        passing_baseline = [
            (path, metadata)
            for path, metadata in entries
            if not _upf_candidate_issues(metadata, require_gipaw=False)
        ]
        selected: tuple[Path, dict[str, object]] | None = None
        status: Literal[
            "valid_gipaw", "valid_baseline_only", "unavailable"
        ] = "unavailable"
        if passing_gipaw and gipaw_required:
            selected = sorted(
                passing_gipaw, key=lambda item: variant_priority(item[0])
            )[0]
            status = "valid_gipaw"
        elif not gipaw_required and (passing_gipaw or passing_baseline):
            selected = sorted(
                passing_gipaw or passing_baseline,
                key=lambda item: variant_priority(item[0]),
            )[0]
            status = (
                "valid_gipaw" if passing_gipaw else "valid_baseline_only"
            )
        if selected is not None:
            path, _ = selected
            resolved[element] = ResolvedUpfCandidate(
                element=element,
                status=status,
                file_path=str(path.resolve()),
                sha256=_sha256_file(path),
                source=_upf_source(path),
                source_dir=str(path.parent.resolve()),
                gipaw_compatible=status == "valid_gipaw",
                reasons=(),
            )
            continue

        reasons: list[str] = install_reasons.get(element, [])[:]
        for path, metadata in entries:
            issues = _upf_candidate_issues(
                metadata, require_gipaw=gipaw_required
            )
            if issues:
                reasons.append(f"{path.name}: " + ", ".join(issues))
        if not reasons:
            reasons.append(
                f"No candidate PBE PAW UPF found for {element} across "
                f"{len(unique_dirs)} configured director"
                f"{'y' if len(unique_dirs) == 1 else 'ies'}"
            )
        resolved[element] = ResolvedUpfCandidate(
            element=element,
            status="unavailable",
            file_path=None,
            sha256=None,
            source=None,
            source_dir=None,
            gipaw_compatible=False,
            reasons=tuple(reasons),
        )
    return resolved


def install_resolved_pseudopotentials(
    pseudo_dir: str | Path,
    elements: Sequence[str],
    *,
    output_dir: str | Path | None = None,
    extra_dirs: Sequence[str | Path] = (),
    install_sources: Sequence[str] = (
        "pslibrary",
        "sssp",
        "ceresoli",
        "pseudodojo",
        "gbrv",
    ),
    pslibrary_dir: str | None = None,
    ld1_bin: str | None = None,
    qe_bin: str | None = None,
) -> dict[str, ResolvedUpfCandidate]:
    """Resolve UPFs through local backups and isolated source fallbacks."""
    requested = _normalize_resolve_elements(elements)
    primary = Path(pseudo_dir).expanduser().resolve()
    output = (
        Path(output_dir).expanduser().resolve()
        if output_dir is not None
        else primary / "resolved"
    )
    staging_root = primary / ".resolved-upfs"
    search_dirs = [
        *(Path(directory).expanduser().resolve() for directory in extra_dirs),
        primary,
    ]
    results = resolve_element_upfs(
        primary,
        requested,
        extra_dirs=search_dirs[:-1],
    )
    source_attempts: list[dict[str, object]] = []
    for source in install_sources:
        unresolved = [
            element
            for element, result in results.items()
            if not result.gipaw_compatible
        ]
        if not unresolved:
            break
        staging = staging_root / source
        try:
            source_elements = (
                tuple(
                    element
                    for element in unresolved
                    if element in PSLIBRARY_SUPPORTED_ELEMENTS
                )
                if source == "pslibrary"
                else unresolved
            )
            if not source_elements:
                source_attempts.append(
                    {
                        "elements": unresolved,
                        "source": source,
                        "status": "skipped_no_supported_elements",
                    }
                )
                continue
            install_pseudopotentials(
                str(staging),
                source=source,
                elements=source_elements,
                pslibrary_dir=pslibrary_dir,
                ld1_bin=ld1_bin,
                qe_bin=qe_bin,
            )
        except (OSError, RuntimeError) as exc:
            source_attempts.append(
                {
                    "elements": unresolved,
                    "error": str(exc),
                    "source": source,
                    "status": "failed",
                }
            )
        else:
            source_attempts.append(
                {
                    "elements": unresolved,
                    "source": source,
                    "status": "completed",
                }
            )
        search_dirs.append(staging)
        results = resolve_element_upfs(
            primary,
            requested,
            extra_dirs=search_dirs,
        )

    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".assembled-upfs-", dir=output.parent
    ) as temporary:
        assembled = Path(temporary)
        selected_names: set[str] = set()
        for result in results.values():
            if result.file_path is None:
                continue
            source_path = Path(result.file_path)
            if source_path.name in selected_names:
                raise RuntimeError(
                    f"Resolved filenames collide at {source_path.name}; "
                    "rename one staged candidate and retry."
                )
            selected_names.add(source_path.name)
            shutil.copy2(source_path, assembled / source_path.name)
        for old_upf in _upf_files(output):
            old_upf.unlink()
        selected_paths = [
            Path(shutil.copy2(path, output / path.name))
            for path in sorted(assembled.iterdir())
        ]
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{_sha256_file(path)}  {path.name}\n"
            for path in sorted(selected_paths)
        ),
        encoding="utf-8",
    )
    report = {
        "elements": {
            element: asdict(result) for element, result in results.items()
        },
        "extra_dirs": [str(Path(path).expanduser().resolve()) for path in extra_dirs],
        "install_sources": list(install_sources),
        "output_dir": str(output),
        "source_attempts": source_attempts,
        "unavailable_elements": sorted(
            element
            for element, result in results.items()
            if not result.gipaw_compatible
        ),
    }
    (output / "UPF_RESOLUTION_REPORT.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return results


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
            check_quantum_espresso(
                args.qe_bin, getattr(args, "gipaw_bin", None)
            ),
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
    return base


def install_pseudopotentials(
    pseudo_dir: str,
    *,
    source: str = "pslibrary",
    elements: Sequence[str] = PSLIBRARY_DEFAULT_ELEMENTS,
    pslibrary_dir: str | None = None,
    ld1_bin: str | None = None,
    qe_bin: str | None = None,
) -> Path:
    if source in {"ceresoli", "pseudodojo", "gbrv"}:
        return _install_downloaded_pseudopotentials(pseudo_dir, source)
    if source == "sssp":
        return _install_sssp_pseudopotentials(pseudo_dir)
    if source != "pslibrary":
        raise RuntimeError(f"Unsupported pseudopotential source: {source}")
    return _install_pslibrary_pseudopotentials(
        pseudo_dir,
        elements=elements,
        pslibrary_dir=pslibrary_dir,
        ld1_bin=ld1_bin,
        qe_bin=qe_bin,
    )


def _write_upf_manifest(directory: Path) -> Path:
    upfs = _upf_files(directory)
    if not upfs:
        raise RuntimeError(f"No UPF files were downloaded into {directory}.")
    manifest = directory / "SHA256SUMS"
    manifest.write_text(
        "".join(
            f"{_sha256_file(path)}  {path.relative_to(directory)}\n"
            for path in upfs
        ),
        encoding="utf-8",
    )
    return manifest


def _install_downloaded_pseudopotentials(
    pseudo_dir: str, source: str
) -> Path:
    target = Path(pseudo_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    if source == "ceresoli":
        with tempfile.TemporaryDirectory(prefix="ceresoli-gipaw-") as temporary:
            checkout = Path(temporary) / "gipaw-pseudopotentials"
            proc = subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    CERESOLI_GIPAW_REPO_URL,
                    str(checkout),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    "Ceresoli source download failed: "
                    + (proc.stderr.strip() or "git clone failed")
                )
            for old_upf in _upf_files(target):
                old_upf.unlink()
            for downloaded in _upf_files(checkout):
                destination = target / downloaded.name
                if destination.exists():
                    raise RuntimeError(
                        "Downloaded Ceresoli collection contains duplicate "
                        f"filename {downloaded.name}."
                    )
                shutil.copy2(downloaded, destination)
        return _write_upf_manifest(target)

    archive_url = {
        "pseudodojo": PSEUDODOJO_UPF_ARCHIVE_URL,
        "gbrv": GBRV_UPF_ARCHIVE_URL,
    }[source]
    archive = target / f"{source}-pseudopotentials.archive"
    with urllib.request.urlopen(archive_url, timeout=120) as response:
        with archive.open("wb") as handle:
            shutil.copyfileobj(response, handle)
    try:
        with tarfile.open(archive, "r:*") as bundle:
            with tempfile.TemporaryDirectory(
                prefix=f"{source}-upfs-"
            ) as temporary:
                extracted = Path(temporary)
                _extract_archive_safely(bundle, extracted)
                for old_upf in _upf_files(target):
                    old_upf.unlink()
                for downloaded in _upf_files(extracted):
                    destination = target / downloaded.name
                    if destination.exists():
                        raise RuntimeError(
                            f"Downloaded {source} collection contains duplicate "
                            f"filename {downloaded.name}."
                        )
                    shutil.copy2(downloaded, destination)
    finally:
        archive.unlink(missing_ok=True)
    return _write_upf_manifest(target)


def _install_sssp_pseudopotentials(pseudo_dir: str) -> Path:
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


def _install_pslibrary_pseudopotentials(
    pseudo_dir: str,
    *,
    elements: Sequence[str],
    pslibrary_dir: str | None,
    ld1_bin: str | None,
    qe_bin: str | None,
) -> Path:
    target = Path(pseudo_dir).expanduser().resolve()
    selected = _normalize_pseudo_elements(elements)
    ld1 = _resolve_ld1(ld1_bin, qe_bin)
    checkout = (
        Path(pslibrary_dir).expanduser().resolve()
        if pslibrary_dir
        else Path.home() / "software" / "pslibrary-build" / "pslibrary"
    )
    _ensure_pslibrary_checkout(checkout)
    generated, failed_inputs = _generate_pslibrary_upfs(checkout, ld1, selected)
    try:
        invalid: list[str] = []
        for path in generated:
            metadata = _inspect_upf(path)
            if not all(
                (
                    metadata["version"] == "2.0.1",
                    metadata["is_paw"],
                    metadata["is_pbe"],
                    metadata["has_gipaw"],
                )
            ):
                invalid.append(path.name)
        if invalid:
            raise RuntimeError(
                "Generated files failed the coherent PBE PAW/GIPAW UPF 2.0.1 "
                f"audit: {', '.join(invalid[:10])}"
            )
        target.mkdir(parents=True, exist_ok=True)
        manifest = target / "SHA256SUMS"
        for old_upf in _upf_files(target):
            old_upf.unlink()
        manifest.unlink(missing_ok=True)
        installed = sorted(
            Path(shutil.copy2(path, target / path.name)) for path in generated
        )
        manifest.write_text(
            "".join(
                f"{_sha256_file(path)}  {path.name}\n" for path in installed
            ),
            encoding="utf-8",
        )
        if failed_inputs:
            (target / "PSLIBRARY_BUILD_REPORT.json").write_text(
                json.dumps(
                    {
                        "requested_elements": list(selected),
                        "generated_upfs": len(installed),
                        "failed_inputs": [
                            {"input": name, "error": error}
                            for name, error in failed_inputs
                        ],
                    },
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
        else:
            (target / "PSLIBRARY_BUILD_REPORT.json").unlink(missing_ok=True)
        return manifest
    finally:
        if generated:
            shutil.rmtree(generated[0].parent, ignore_errors=True)


def _normalize_pseudo_elements(elements: Sequence[str]) -> tuple[str, ...]:
    values: list[str] = []
    for value in elements:
        values.extend(part.strip() for part in value.split(",") if part.strip())
    if not values:
        values = list(PSLIBRARY_DEFAULT_ELEMENTS)
    if "all" in values:
        return PSLIBRARY_DEFAULT_ELEMENTS
    invalid = [
        value for value in values if re.fullmatch(r"[A-Z][a-z]?", value) is None
    ]
    if invalid:
        raise RuntimeError(
            "Invalid element symbol(s): "
            + ", ".join(invalid)
            + ". Use chemical symbols such as C Si Mg or 'all'."
        )
    return tuple(dict.fromkeys(values))


def _normalize_resolve_elements(elements: Sequence[str]) -> tuple[str, ...]:
    requested = _normalize_pseudo_elements(elements)
    return PERIODIC_ELEMENTS if requested == PSLIBRARY_DEFAULT_ELEMENTS else requested


def _resolve_ld1(ld1_bin: str | None, qe_bin: str | None) -> Path:
    raw = ld1_bin or os.environ.get("LD1_BIN")
    if raw:
        discovered = (
            shutil.which(raw)
            if Path(raw).name == raw and "/" not in raw
            else None
        )
        explicit = (
            Path(discovered)
            if discovered
            else Path(raw).expanduser().resolve()
        )
        candidate = explicit / "ld1.x" if explicit.is_dir() else explicit
    else:
        qe = _candidate_path(qe_bin, ("QUES_BIN", "QE_BIN"))
        if qe is not None:
            candidate = (
                qe.parent / "ld1.x" if qe.is_file() else qe / "ld1.x"
            )
        else:
            discovered = shutil.which("ld1.x")
            candidate = Path(discovered) if discovered else Path("ld1.x")
    if not candidate.is_file():
        raise RuntimeError(
            f"ld1.x is unavailable at {candidate}. Load the matching QE "
            "module or pass --ld1-bin."
        )
    if not os.access(candidate, os.X_OK):
        raise RuntimeError(f"ld1.x is not executable: {candidate}")
    return candidate.resolve()


def _ensure_pslibrary_checkout(checkout: Path) -> None:
    if (checkout / ".git").is_dir():
        return
    if checkout.exists() and any(checkout.iterdir()):
        raise RuntimeError(f"{checkout} exists but is not a PSlibrary checkout")
    checkout.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            PSLIBRARY_REPO_URL,
            str(checkout),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(_pip_error_summary(proc.stdout, proc.stderr))


def _generate_pslibrary_upfs(
    checkout: Path, ld1: Path, elements: Sequence[str]
) -> tuple[list[Path], list[tuple[str, str]]]:
    required = (
        checkout / "pbe" / "environment.job",
        checkout / "paw_ps_high.job",
        checkout / "paw_ps_low.job",
    )
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise RuntimeError(
            "PSlibrary checkout is incomplete; missing: " + ", ".join(missing)
        )
    with tempfile.TemporaryDirectory(prefix="spinham-pslibrary-") as raw_dir:
        work = Path(raw_dir)
        shutil.copy2(required[0], work / "environment.job")
        proc = subprocess.run(
            [
                "bash",
                "-c",
                'source "$1" && source "$2"',
                "pslibrary-generate",
                str(required[1]),
                str(required[2]),
            ],
            cwd=work,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "PSlibrary input generation failed: "
                + _pip_error_summary(proc.stdout, proc.stderr)
            )
        candidates = _select_pslibrary_inputs(work, elements)
        if not candidates:
            raise RuntimeError(
                "PSlibrary contains no KJPAW inputs for the requested "
                f"element selection: {' '.join(elements)}"
            )
        generated: list[Path] = []
        failed_inputs: list[tuple[str, str]] = []
        for input_path in candidates:
            _enable_gipaw_reconstruction(input_path)
            proc = subprocess.run(
                [str(ld1)],
                input=input_path.read_text(encoding="utf-8"),
                cwd=work,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                failed_inputs.append(
                    (
                        input_path.name,
                        _pip_error_summary(proc.stdout, proc.stderr),
                    )
                )
                continue
            upf_name = input_path.name.removesuffix(".in") + ".UPF"
            output = work / upf_name
            if not output.is_file():
                failed_inputs.append(
                    (
                        input_path.name,
                        f"ld1.x exited successfully but did not produce {upf_name}",
                    )
                )
                continue
            generated.append(output)
        surviving = list(generated)
        if elements != PSLIBRARY_DEFAULT_ELEMENTS:
            found = {path.name.split(".", 1)[0] for path in surviving}
            missing_elements = sorted(set(elements) - found)
            if missing_elements:
                raise RuntimeError(
                    "No PSlibrary KJPAW outputs found for: "
                    + ", ".join(missing_elements)
                )
        persisted = tempfile.mkdtemp(prefix="spinham-pslibrary-output-")
        output_dir = Path(persisted)
        return [
            Path(shutil.copy2(path, output_dir / path.name)) for path in surviving
        ], failed_inputs


def _select_pslibrary_inputs(work: Path, elements: Sequence[str]) -> list[Path]:
    selected = set(elements)
    candidates: list[Path] = []
    for path in sorted(work.glob("*.in")):
        element = path.name.split(".", 1)[0]
        if "-kjpaw_psl." not in path.name:
            continue
        if elements == PSLIBRARY_DEFAULT_ELEMENTS or element in selected:
            candidates.append(path)
    return candidates


def _enable_gipaw_reconstruction(input_path: Path) -> None:
    text = input_path.read_text(encoding="utf-8")
    marker = "&inputp"
    missing: list[str] = []
    for setting in ("lgipaw_reconstruction", "use_paw_as_gipaw"):
        pattern = rf"(?im)^\s*{setting}\s*=\s*\.[^. \t]+\.?\s*,?\s*$"
        if re.search(pattern, text):
            text = re.sub(
                pattern,
                f"   {setting}=.true.,",
                text,
                count=1,
            )
        else:
            missing.append(f"   {setting}=.true.,")
    if missing:
        if marker not in text:
            raise RuntimeError(f"No &inputp block in {input_path.name}")
        text = text.replace(
            marker,
            f"{marker}\n" + "\n".join(missing),
            1,
        )
    input_path.write_text(text, encoding="utf-8")


def _upf_files(directory: Path) -> list[Path]:
    return sorted(
        {
            path
            for pattern in ("*.UPF", "*.upf")
            for path in directory.rglob(pattern)
        }
    )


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
    qe_paths = qe.resolved_paths
    qe_dir = Path(qe.resolved_path).parent if qe.resolved_path else None
    if qe_paths is not None:
        qe_tools = {
            tool: Path(qe_paths[tool]) if tool in qe_paths else None
            for tool in ("pw.x", "gipaw.x")
        }
    else:
        qe_tools = {
            tool: qe_dir / tool if qe_dir else None
            for tool in ("pw.x", "gipaw.x")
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
    parser.add_argument("--gipaw-bin")
    parser.add_argument("--orca-bin")
    parser.add_argument("--vasp-bin")
    parser.add_argument("--pseudo-dir")
    parser.add_argument(
        "--pseudo-source",
        choices=("pslibrary", "sssp", "ceresoli", "pseudodojo", "gbrv"),
        default="pslibrary",
        help=(
            "direct installation source; resolution mode uses ordered "
            "--pseudo-install-source fallbacks"
        ),
    )
    parser.add_argument(
        "--pseudo-elements",
        nargs="+",
        default=list(PSLIBRARY_DEFAULT_ELEMENTS),
        help=(
        "element symbols to resolve; 'all' expands to H through Og in "
        "resolution mode and to the full PSlibrary set otherwise"
        ),
    )
    parser.add_argument(
        "--pseudo-resolve",
        action="store_true",
        help=(
            "resolve explicit elements through local backups and ordered "
            "source fallbacks, then assemble only UP-03-passing files"
        ),
    )
    parser.add_argument(
        "--pseudo-extra-dir",
        action="append",
        default=[],
        help=(
            "local backup/staging directory to inspect; repeat for SSSP, "
            "Ceresoli, PseudoDojo, or GBRV collections"
        ),
    )
    parser.add_argument(
        "--pseudo-install-source",
        action="append",
        choices=("pslibrary", "sssp", "ceresoli", "pseudodojo", "gbrv"),
        help=(
            "automatic fallback source in retry order; repeatable and "
            "defaults to pslibrary, sssp, ceresoli, pseudodojo, and gbrv"
        ),
    )
    parser.add_argument(
        "--pseudo-output-dir",
        help=(
            "assembled per-element UPF output directory; defaults to "
            "<pseudo-dir>/resolved"
        ),
    )
    parser.add_argument(
        "--pslibrary-dir",
        help="existing or new local PSlibrary checkout",
    )
    parser.add_argument(
        "--ld1-bin",
        help="path to ld1.x or its bin directory (also reads LD1_BIN)",
    )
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
                if args.pseudo_resolve:
                    resolved = install_resolved_pseudopotentials(
                        args.pseudo_dir,
                        args.pseudo_elements,
                        output_dir=args.pseudo_output_dir,
                        extra_dirs=args.pseudo_extra_dir,
                        install_sources=(
                            args.pseudo_install_source
                            or (
                                "pslibrary",
                                "sssp",
                                "ceresoli",
                                "pseudodojo",
                                "gbrv",
                            )
                        ),
                        pslibrary_dir=args.pslibrary_dir,
                        ld1_bin=args.ld1_bin,
                        qe_bin=args.qe_bin,
                    )
                    resolved_output = (
                        Path(
                            args.pseudo_output_dir
                            or Path(args.pseudo_dir) / "resolved"
                        )
                        .expanduser()
                        .resolve()
                    )
                    args.pseudo_dir = str(resolved_output)
                    unavailable = [
                        element
                        for element, result in resolved.items()
                        if not result.gipaw_compatible
                    ]
                    if unavailable:
                        raise RuntimeError(
                            "No valid GIPAW UPF was resolved for: "
                            + ", ".join(unavailable)
                        )
                else:
                    install_pseudopotentials(
                        args.pseudo_dir,
                        source=args.pseudo_source,
                        elements=args.pseudo_elements,
                        pslibrary_dir=args.pslibrary_dir,
                        ld1_bin=args.ld1_bin,
                        qe_bin=args.qe_bin,
                    )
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
