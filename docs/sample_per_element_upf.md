"""Sample reference implementation for per-element UPF resolution."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

TRUSTED_UPF_SOURCES: dict[str, str] = {
    "pslibrary_repo": "https://github.com/dalcorso/pslibrary.git",
    "pslibrary_docs": "https://dalcorso.github.io/pslibrary/",
    "sssp_portal": "https://sssp.materialscloud.org/",
    "ceresoli_gipaw_repo": "https://github.com/dceresoli/gipaw-pseudopotentials",
    "ceresoli_gipaw_site": "https://sites.google.com/site/dceresoli/pseudopotentials",
    "pseudodojo": "https://www.pseudo-dojo.org/",
    "gbrv": "https://www.physics.rutgers.edu/gbrv/",
}


@dataclass(frozen=True)
class ResolvedUpfCandidate:
    element: str
    status: Literal["valid_gipaw", "valid_baseline_only", "unavailable"]
    file_path: str | None
    sha256: str | None
    source_dir: str | None
    gipaw_compatible: bool
    reasons: tuple[str, ...] = ()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def element_from_upf_name(path: Path) -> str | None:
    match = re.match(r"^([A-Z][a-z]?)[._-]", path.name)
    return match.group(1) if match else None


def variant_priority(path: Path) -> tuple[int, str]:
    """Deterministic preference order among UP-03-passing PSlibrary/GIPAW variants."""
    name = path.name.lower()
    if "-n-kjpaw_psl." in name or name.startswith("h.pbe-kjpaw_psl."):
        rank = 0
    elif "-dn-kjpaw_psl." in name:
        rank = 1
    elif "-spn-kjpaw_psl." in name:
        rank = 2
    elif "-spdfn-kjpaw_psl." in name:
        rank = 3
    elif "-kjpaw_psl." in name:
        rank = 4
    else:
        rank = 5
    return (rank, path.name)


def load_failed_inputs(directory: Path) -> set[str]:
    report = directory / "PSLIBRARY_BUILD_REPORT.json"
    if not report.is_file():
        return set()
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    failed: set[str] = set()
    for item in payload.get("failed_inputs", []):
        raw = item.get("input", "") if isinstance(item, dict) else str(item)
        if raw:
            failed.add(raw.removesuffix(".in") + ".UPF")
    return failed


def resolve_element_upfs(
    pseudo_dir: str | Path,
    elements: list[str] | tuple[str, ...],
    *,
    inspect_upf: Callable[[Path], dict[str, Any]],
    extra_dirs: tuple[str | Path, ...] = (),
    gipaw_required: bool = True,
    fallback_installer: Callable[[list[str]], None] | None = None,
) -> dict[str, ResolvedUpfCandidate]:
    """Resolve the best valid UPF per element without ever accepting UP-03 failures."""
    primary = Path(pseudo_dir).expanduser().resolve()
    search_dirs = [primary, *(Path(d).expanduser().resolve() for d in extra_dirs)]

    def _scan() -> dict[str, list[tuple[Path, dict[str, Any], bool]]]:
        by_element: dict[str, list[tuple[Path, dict[str, Any], bool]]] = {
            el: [] for el in elements
        }
        for directory in search_dirs:
            if not directory.is_dir():
                continue
            failed_outputs = load_failed_inputs(directory)
            upfs = sorted(
                {p for pat in ("*.UPF", "*.upf") for p in directory.rglob(pat)}
            )
            for upf in upfs:
                el = element_from_upf_name(upf)
                if el not in by_element or upf.name in failed_outputs:
                    continue
                meta = inspect_upf(upf)
                issues = list(meta.get("issues", ()))
                base_ok = (
                    bool(meta.get("is_paw"))
                    and bool(meta.get("is_pbe"))
                    and not any(
                        "z_valence" in str(msg) or "XML" in str(msg) for msg in issues
                    )
                )
                gipaw_ok = base_ok and bool(meta.get("has_gipaw")) and len(issues) == 0
                by_element[el].append((upf, meta, gipaw_ok))
        return by_element

    candidates_by_el = _scan()

    if fallback_installer is not None:
        unresolved = [
            el
            for el in elements
            if not any(
                gipaw_ok if gipaw_required else True
                for _, _, gipaw_ok in candidates_by_el[el]
            )
        ]
        if unresolved:
            fallback_installer(unresolved)
            candidates_by_el = _scan()

    resolved: dict[str, ResolvedUpfCandidate] = {}
    for el in elements:
        entries = candidates_by_el[el]
        gipaw_passing = [
            (upf, meta) for upf, meta, gipaw_ok in entries if gipaw_ok
        ]
        if gipaw_passing:
            gipaw_passing.sort(key=lambda item: variant_priority(item[0]))
            chosen, _ = gipaw_passing[0]
            resolved[el] = ResolvedUpfCandidate(
                element=el,
                status="valid_gipaw",
                file_path=str(chosen),
                sha256=sha256_file(chosen),
                source_dir=str(chosen.parent),
                gipaw_compatible=True,
                reasons=(),
            )
            continue

        if not gipaw_required and entries:
            baseline_passing = [
                upf
                for upf, meta, _ in entries
                if bool(meta.get("is_paw")) and bool(meta.get("is_pbe"))
            ]
            if baseline_passing:
                baseline_passing.sort(key=variant_priority)
                chosen = baseline_passing[0]
                resolved[el] = ResolvedUpfCandidate(
                    element=el,
                    status="valid_baseline_only",
                    file_path=str(chosen),
                    sha256=sha256_file(chosen),
                    source_dir=str(chosen.parent),
                    gipaw_compatible=False,
                    reasons=("Eligible for non-GIPAW baseline only.",),
                )
                continue

        failure_reasons: list[str] = [
            f"{upf.name}: "
            + ", ".join(str(msg) for msg in (meta.get("issues") or ["failed GIPAW check"]))
            for upf, meta, _ in entries
        ]
        if not failure_reasons:
            failure_reasons.append(
                f"No candidate PBE PAW UPF found for {el} across configured directories."
            )
        resolved[el] = ResolvedUpfCandidate(
            element=el,
            status="unavailable",
            file_path=None,
            sha256=None,
            source_dir=None,
            gipaw_compatible=False,
            reasons=tuple(failure_reasons),
        )

    return resolved
