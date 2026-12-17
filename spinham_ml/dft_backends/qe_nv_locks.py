"""Lock-record store, prerequisite-graph walking and pin verification (offline).

Tier M work package item 1 (``docs/qe04_nv_pilot_tier_h_protocol.md``): every
prerequisite lock record is read, validated against the closed ``LockRecord``
schema, compared with its stored ``<lock_name>.sha256`` and walked
transitively; executables go through the existing resolver and UPF files
through the species pin table. Nothing here writes a lock record.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from spinham_ml.dft_backends.base import DFTConfigError
from spinham_ml.dft_backends.qe_protocol import (
    EXECUTABLE_ROLES,
    Protocol,
    ProtocolError,
    ProtocolRefusal,
    sha256_file,
    validate_lock_record,
    verify_lock,
)
from spinham_ml.dft_backends.resolver import resolve_executable

LockGraph = dict[str, tuple[dict[str, Any], str]]


def load_lock(lock_dir: str | Path, name: str) -> tuple[dict[str, Any], str]:
    """Read ``<name>.json`` and its stored ``<name>.sha256`` (no validation)."""
    base = Path(lock_dir)
    if not name.startswith("LOCK-") or "/" in name or ".." in name:
        raise ProtocolError(f"{name!r}: not a lock record name")
    record_path, sha_path = base / f"{name}.json", base / f"{name}.sha256"
    if not record_path.is_file() or not sha_path.is_file():
        raise ProtocolRefusal(f"{name}: lock record or its .sha256 is missing")
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProtocolError(f"{name}: unreadable lock record") from error
    stored = sha_path.read_text(encoding="utf-8").strip()
    return record, stored


def verify_lock_graph(
    protocol: Protocol,
    lock_dir: str | Path,
    names: Sequence[str],
    *,
    expected_hashes: Mapping[str, str] | None = None,
) -> LockGraph:
    """Validate ``names`` and every transitive prerequisite.

    Each record must validate, equal its stored hash, carry its own name, list
    prerequisites equal to the YAML ``lock_records.prerequisites`` entry when
    the YAML has one, and each listed prerequisite's hash must equal the
    dependency's actual hash. ``expected_hashes`` (from a plan or matrix) must
    equal the actual hashes. Cycles refuse. Returns ``{name: (record, sha)}``.
    """
    table = protocol.get("lock_records.prerequisites")
    graph: LockGraph = {}

    def walk(name: str, trail: tuple[str, ...]) -> str:
        if name in trail:
            raise ProtocolRefusal(
                f"lock prerequisite cycle: {' -> '.join((*trail, name))}"
            )
        if name in graph:
            return graph[name][1]
        record, stored = load_lock(lock_dir, name)
        verify_lock(record, stored, protocol)
        if record["lock_name"] != name:
            raise ProtocolError(f"{name}: record names itself {record['lock_name']!r}")
        listed = [p["lock_name"] for p in record["prerequisites"]]
        if len(set(listed)) != len(listed):
            raise ProtocolError(f"{name}: duplicate prerequisite names")
        if name in table and sorted(table[name]) != listed:
            raise ProtocolRefusal(
                f"{name}: prerequisites {listed} differ from the protocol "
                f"{sorted(table[name])}"
            )
        for item in record["prerequisites"]:
            actual = walk(item["lock_name"], (*trail, name))
            if actual != item["lock_sha256"]:
                raise ProtocolRefusal(
                    f"{name}: prerequisite {item['lock_name']} hash "
                    f"{item['lock_sha256']} differs from the stored record {actual}"
                )
        graph[name] = (record, stored)
        return stored

    for name in names:
        actual = walk(name, ())
        if (
            expected_hashes
            and name in expected_hashes
            and expected_hashes[name] != actual
        ):
            raise ProtocolRefusal(
                f"{name}: hash {actual} differs from the hash named by the plan "
                f"or matrix ({expected_hashes.get(name)})"
            )
    return graph


def record_hashes(
    graph: Mapping[str, tuple[dict[str, Any], str]], names: Sequence[str]
):
    return [{"lock_name": n, "lock_sha256": graph[n][1]} for n in sorted(names)]


# ---------------------------------------------------------------------------
# Executable and UPF pins
# ---------------------------------------------------------------------------


def resolve_pinned_executables(
    paths: Mapping[str, str], *, is_executable: Any = None
) -> dict[str, dict[str, str]]:
    """Hash owner-named executables through the existing resolver.

    ``paths`` maps a role (``pw_x``, ...) to an absolute path; no ambient PATH
    lookup, no profile fallback.
    """
    result: dict[str, dict[str, str]] = {}
    for role, raw in paths.items():
        if role not in EXECUTABLE_ROLES:
            raise ProtocolError(f"executables: unknown role {role!r}")
        if not isinstance(raw, str) or not os.path.isabs(raw):
            raise ProtocolError(f"executables.{role}: absolute path required")
        try:
            resolved = resolve_executable(
                role, explicit_path=raw, is_executable=is_executable
            )
        except DFTConfigError as error:
            raise ProtocolRefusal(f"executables.{role}: {error}") from error
        if resolved.sha256 is None:
            raise ProtocolRefusal(f"executables.{role}: no hash computed")
        result[role] = {"path": str(resolved.path), "sha256": resolved.sha256}
    return result


def load_species_pins(path: str | Path) -> dict[str, dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    species = data.get("species") if isinstance(data, Mapping) else None
    if not isinstance(species, Mapping) or not species:
        raise ProtocolError(f"{path}: no species pin table")
    return {str(k): dict(v) for k, v in species.items()}


def verify_upf_pins(
    pins: Mapping[str, Mapping[str, Any]],
    pseudo_dir: str | Path,
    elements: Sequence[str],
) -> dict[str, str]:
    """UPF file hash must equal the pin; ``interchange_failed`` pins refuse."""
    result: dict[str, str] = {}
    for element in sorted(set(elements)):
        pin = pins.get(element)
        if pin is None:
            raise ProtocolRefusal(f"pins.{element}: no pinned UPF")
        if pin.get("status") == "interchange_failed":
            raise ProtocolRefusal(f"pins.{element}: pin status is interchange_failed")
        path = Path(pseudo_dir) / str(pin["file"])
        if not path.is_file():
            raise ProtocolRefusal(f"pins.{element}: {path} is missing")
        actual = sha256_file(path)
        if actual != str(pin["sha256"]).lower():
            raise ProtocolRefusal(
                f"pins.{element}: UPF hash {actual} differs from the pin "
                f"{pin['sha256']}"
            )
        result[element] = actual
    return result


__all__ = [
    "LockGraph",
    "load_lock",
    "load_species_pins",
    "record_hashes",
    "resolve_pinned_executables",
    "validate_lock_record",
    "verify_lock_graph",
    "verify_upf_pins",
]
