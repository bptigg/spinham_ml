"""Offline loader, canonical serialization and geometry builder for the NV- pilot.

Implements items 1 and 2 of the Tier M work package in
``docs/qe04_nv_pilot_tier_h_protocol.md`` (QE-04-NV-PILOT-PROTOCOL-v0.2).
Nothing here runs DFT, touches the network, writes a lock record, or fills a
``DATA_SLOT``. Every refusal names the offending field.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from math import sqrt
from pathlib import Path
from typing import Any

import yaml

PROTOCOL_RECORD = "QE-04-NV-PILOT-PROTOCOL-v0.2"
RENDERABLE_STATUS = "tier_h_accepted_offline_render"
LOCK_RECORD = "QE-04-NV-PILOT-LOCK"
STAGE_PLAN_RECORD = "QE-04-NV-PILOT-STAGE-PLAN"
DATA_SLOT = "DATA_SLOT"

DECIMAL_STRING = re.compile(r"(0|-?[1-9][0-9]*|-?(0|[1-9][0-9]*)\.[0-9]*[1-9])")
HASH = re.compile(r"[0-9a-f]{64}")
RUN_NAME = re.compile(r"[A-Za-z0-9._+-]+")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

TOP_LEVEL_KEYS = frozenset(
    {
        "schema_version",
        "record",
        "status",
        "approves_production",
        "owner_confirmation",
        "tier_r_review",
        "system",
        "defect_stage_fixed",
        "state_check",
        "stages",
        "lock_records",
        "canonical_json",
        "s7_units",
        "lock_rule",
        "tolerances",
        "authorization",
    }
)
LOCK_VERDICTS = ("locked", "relax_not_converged")
STATE_OUTCOMES = (
    "triplet_consistent",
    "not_triplet_consistent",
    "unverified",
    "incomplete",
)
EXECUTABLE_ROLES = ("pw_x", "gipaw_x", "projwfc_x", "pyzfs_python")
RUN_KINDS = ("relax", "scf", "gipaw", "zfs", "state", "sym", "rep")
RESOURCE_FIELDS = {
    "mpi_ranks": int,
    "omp_threads": int,
    "scratch_dir": str,
    "wall_time_seconds": int,
}


class ProtocolError(ValueError):
    """The protocol record or an artifact derived from it is invalid."""


class ProtocolRefusal(ProtocolError):
    """A stage may not render; the message names the missing field."""


# ---------------------------------------------------------------------------
# Canonical serialization
# ---------------------------------------------------------------------------


def is_decimal_string(value: object) -> bool:
    return isinstance(value, str) and DECIMAL_STRING.fullmatch(value) is not None


def decimal_string(value: Decimal | str | int, quantum: str = "1e-9") -> str:
    """Round half-even to ``quantum`` and write the canonical decimal string."""
    number = Decimal(value).quantize(Decimal(quantum), rounding=ROUND_HALF_EVEN)
    if number == 0:
        return "0"
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if not is_decimal_string(text):  # pragma: no cover - defensive
        raise ProtocolError(f"cannot canonicalize decimal {value!r}")
    return text


def _check_canonical(value: Any, path: str) -> None:
    if value is None:
        raise ProtocolError(f"{path}: null is forbidden in canonical JSON")
    if isinstance(value, bool) or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        raise ProtocolError(f"{path}: floats are forbidden; use a decimal string")
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProtocolError(f"{path}: object keys must be strings")
            _check_canonical(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _check_canonical(item, f"{path}[{index}]")
        return
    raise ProtocolError(f"{path}: unsupported type {type(value).__name__}")


def canonical_json(value: Any) -> bytes:
    """Canonical bytes: sorted keys, no whitespace, UTF-8, ints/strings only."""
    _check_canonical(value, "$")
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Closed-schema checking
# ---------------------------------------------------------------------------


def _closed(obj: Any, fields: Sequence[str], path: str) -> Mapping[str, Any]:
    if not isinstance(obj, Mapping):
        raise ProtocolError(f"{path}: must be an object")
    missing = [name for name in fields if name not in obj]
    extra = sorted(set(obj) - set(fields))
    if missing:
        raise ProtocolError(f"{path}: missing field(s) {missing}")
    if extra:
        raise ProtocolError(f"{path}: unknown field(s) {extra}")
    return obj


def _int(value: Any, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProtocolError(f"{path}: must be an integer")
    return value


def _str(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value:
        raise ProtocolError(f"{path}: must be a non-empty string")
    return value


def _hash(value: Any, path: str) -> str:
    if not isinstance(value, str) or HASH.fullmatch(value) is None:
        raise ProtocolError(f"{path}: must be 64 lowercase hex characters")
    return value


def _sorted_by(
    items: Sequence[Mapping[str, Any]], keys: Sequence[str], path: str
) -> None:
    ordered = sorted(items, key=lambda item: tuple(item[k] for k in keys))
    if list(items) != ordered:
        raise ProtocolError(f"{path}: must be sorted by {list(keys)}")


def _abs_posix(value: Any, path: str) -> str:
    text = _str(value, path)
    if (
        not text.startswith("/")
        or text != text.rstrip("/")
        and text != "/"
        or "//" in text
        or "/./" in text
        or "/../" in text
        or text.endswith(("/.", "/.."))
    ):
        raise ProtocolError(f"{path}: must be an absolute normalized POSIX path")
    return text


def parse_run_name(stage: str, name: str) -> tuple[str, str]:
    """Strip the exact matrix ``stage`` plus one dot; return ``(kind, tag)``."""
    if RUN_NAME.fullmatch(name) is None:
        raise ProtocolError(f"run name {name!r} has characters outside [A-Za-z0-9._+-]")
    prefix = stage + "."
    if not name.startswith(prefix):
        raise ProtocolError(f"run name {name!r} does not start with stage {stage!r}")
    rest = name[len(prefix) :]
    kind, dot, tag = rest.partition(".")
    if kind not in RUN_KINDS or not dot or not tag:
        raise ProtocolError(f"run name {name!r}: expected <stage>.<kind>.<tag>")
    return kind, tag


_CHAIN_RECORD = re.compile(r"LOCK-(.+)\.(?:relax|restart([0-9]+))")


def _check_chain_run_names(
    lock_name: str, geometries: Sequence[Any], evidence: Sequence[Any]
) -> None:
    """R12-8: a step record may carry entries produced in an earlier sub-matrix.

    For ``LOCK-<chain>.relax`` / ``.restart<k>`` every ``geometries`` and
    ``evidence`` ``run_name`` must belong to the same chain's ``relax`` or a
    restart ``j <= k`` sub-matrix. Other records are not checked here.
    """
    match = _CHAIN_RECORD.fullmatch(lock_name)
    if match is None:
        return
    chain, index = match.group(1), int(match.group(2) or 0)
    pattern = re.compile(re.escape(chain) + r"\.(?:relax|restart([0-9]+))\..+")
    for item in (*geometries, *evidence):
        found = pattern.fullmatch(item["run_name"])
        if found is None or int(found.group(1) or 0) > index:
            raise ProtocolError(
                f"lock {lock_name}: run_name {item['run_name']!r} is not from "
                "this chain's relax or an earlier restart sub-matrix"
            )


def validate_lock_record(record: Any, protocol: Protocol | None = None) -> str:
    """Validate the closed ``LockRecord`` schema; return its ``lock_sha256``.

    Never writes a lock; Tier H owns that.
    """
    fields = (
        "schema_version",
        "record",
        "lock_name",
        "protocol_record",
        "protocol_yaml_sha256",
        "prerequisites",
        "locked_values",
        "geometries",
        "evidence",
        "lock_rule_report_sha256",
        "state_check_outcomes",
        "decided_by",
        "decision_date",
        "verdict",
    )
    _closed(record, fields, "lock")
    if _int(record["schema_version"], "lock.schema_version") != 1:
        raise ProtocolError("lock.schema_version must be 1")
    if record["record"] != LOCK_RECORD:
        raise ProtocolError(f"lock.record must be {LOCK_RECORD!r}")
    name = _str(record["lock_name"], "lock.lock_name")
    if not name.startswith("LOCK-"):
        raise ProtocolError("lock.lock_name must start with 'LOCK-'")
    _str(record["protocol_record"], "lock.protocol_record")
    _hash(record["protocol_yaml_sha256"], "lock.protocol_yaml_sha256")
    if protocol is not None:
        if record["protocol_record"] != protocol.record:
            raise ProtocolError("lock.protocol_record differs from the loaded protocol")
        if record["protocol_yaml_sha256"] != protocol.yaml_sha256:
            raise ProtocolError(
                "lock.protocol_yaml_sha256 differs from the protocol file"
            )
    prerequisites = record["prerequisites"]
    if not isinstance(prerequisites, list):
        raise ProtocolError("lock.prerequisites: must be an array")
    for index, item in enumerate(prerequisites):
        _closed(item, ("lock_name", "lock_sha256"), f"lock.prerequisites[{index}]")
        _str(item["lock_name"], f"lock.prerequisites[{index}].lock_name")
        _hash(item["lock_sha256"], f"lock.prerequisites[{index}].lock_sha256")
    _sorted_by(prerequisites, ("lock_name",), "lock.prerequisites")
    values = record["locked_values"]
    if not isinstance(values, Mapping):
        raise ProtocolError("lock.locked_values: must be an object")
    for key, entry in values.items():
        _closed(entry, ("value", "unit"), f"lock.locked_values.{key}")
        value = entry["value"]
        if not (
            (isinstance(value, int) and not isinstance(value, bool))
            or is_decimal_string(value)
        ):
            raise ProtocolError(
                f"lock.locked_values.{key}.value: integer or canonical decimal string"
            )
        _str(entry["unit"], f"lock.locked_values.{key}.unit")
    geometries = record["geometries"]
    if not isinstance(geometries, list):
        raise ProtocolError("lock.geometries: must be an array")
    for index, item in enumerate(geometries):
        path = f"lock.geometries[{index}]"
        _closed(item, ("role", "supercell_n", "geometry_id", "run_name"), path)
        _str(item["role"], f"{path}.role")
        _int(item["supercell_n"], f"{path}.supercell_n")
        _hash(item["geometry_id"], f"{path}.geometry_id")
        _str(item["run_name"], f"{path}.run_name")
    _sorted_by(geometries, ("role", "run_name", "geometry_id"), "lock.geometries")
    evidence = record["evidence"]
    if not isinstance(evidence, list):
        raise ProtocolError("lock.evidence: must be an array")
    for index, item in enumerate(evidence):
        path = f"lock.evidence[{index}]"
        _closed(item, ("run_name", "manifest_sha256", "sums_sha256"), path)
        _str(item["run_name"], f"{path}.run_name")
        _hash(item["manifest_sha256"], f"{path}.manifest_sha256")
        _hash(item["sums_sha256"], f"{path}.sums_sha256")
    _sorted_by(evidence, ("run_name",), "lock.evidence")
    _hash(record["lock_rule_report_sha256"], "lock.lock_rule_report_sha256")
    outcomes = record["state_check_outcomes"]
    if not isinstance(outcomes, list):
        raise ProtocolError("lock.state_check_outcomes: must be an array")
    for index, item in enumerate(outcomes):
        path = f"lock.state_check_outcomes[{index}]"
        _closed(item, ("run_name", "outcome"), path)
        _str(item["run_name"], f"{path}.run_name")
        if item["outcome"] not in STATE_OUTCOMES:
            raise ProtocolError(f"{path}.outcome: one of {list(STATE_OUTCOMES)}")
    _sorted_by(outcomes, ("run_name",), "lock.state_check_outcomes")
    if record["decided_by"] != "Tier H":
        raise ProtocolError("lock.decided_by must be 'Tier H'")
    if not isinstance(record["decision_date"], str) or not DATE.fullmatch(
        record["decision_date"]
    ):
        raise ProtocolError("lock.decision_date must be YYYY-MM-DD")
    verdict = record["verdict"]
    if verdict not in LOCK_VERDICTS:
        raise ProtocolError(f"lock.verdict must be one of {list(LOCK_VERDICTS)}")
    _check_chain_run_names(name, record["geometries"], record["evidence"])
    if verdict == "relax_not_converged" and not (
        name.endswith(".relax") or ".restart" in name
    ):
        raise ProtocolError(
            "lock.verdict 'relax_not_converged' is only for .relax/.restart<k> records"
        )
    return canonical_sha256(record)


def verify_lock(
    record: Any, expected_sha256: str, protocol: Protocol | None = None
) -> None:
    """Validate a lock record and compare its digest to the stored ``.sha256``."""
    actual = validate_lock_record(record, protocol)
    if actual != _hash(expected_sha256, "expected lock_sha256"):
        raise ProtocolError(
            f"lock {record.get('lock_name')!r}: lock_sha256 mismatch "
            f"(computed {actual}, stored {expected_sha256})"
        )


def validate_matrix_object(matrix: Any, protocol: Protocol | None = None) -> str:
    """Validate the closed ``matrix_sha256`` object; return ``matrix_sha256``."""
    fields = (
        "schema_version",
        "protocol_record",
        "protocol_yaml_sha256",
        "stage_plan_sha256",
        "stage",
        "prerequisites",
        "runs",
    )
    _closed(matrix, fields, "matrix")
    if _int(matrix["schema_version"], "matrix.schema_version") != 1:
        raise ProtocolError("matrix.schema_version must be 1")
    _str(matrix["protocol_record"], "matrix.protocol_record")
    _hash(matrix["protocol_yaml_sha256"], "matrix.protocol_yaml_sha256")
    _hash(matrix["stage_plan_sha256"], "matrix.stage_plan_sha256")
    stage = _str(matrix["stage"], "matrix.stage")
    if protocol is not None and (
        matrix["protocol_record"] != protocol.record
        or matrix["protocol_yaml_sha256"] != protocol.yaml_sha256
    ):
        raise ProtocolError("matrix protocol identity differs from the loaded protocol")
    prerequisites = matrix["prerequisites"]
    if not isinstance(prerequisites, list):
        raise ProtocolError("matrix.prerequisites: must be an array")
    for index, item in enumerate(prerequisites):
        _closed(item, ("lock_name", "lock_sha256"), f"matrix.prerequisites[{index}]")
        _str(item["lock_name"], f"matrix.prerequisites[{index}].lock_name")
        _hash(item["lock_sha256"], f"matrix.prerequisites[{index}].lock_sha256")
    _sorted_by(prerequisites, ("lock_name",), "matrix.prerequisites")
    runs = matrix["runs"]
    if not isinstance(runs, list) or not runs:
        raise ProtocolError("matrix.runs: must be a non-empty array")
    run_fields = (
        "name",
        "geometry_id",
        "supercell_n",
        "rendered_inputs",
        "upf_sha256",
        "executables",
        "resources",
    )
    for index, run in enumerate(runs):
        path = f"matrix.runs[{index}]"
        _closed(run, run_fields, path)
        parse_run_name(stage, _str(run["name"], f"{path}.name"))
        _hash(run["geometry_id"], f"{path}.geometry_id")
        _int(run["supercell_n"], f"{path}.supercell_n")
        for section in ("rendered_inputs", "upf_sha256"):
            mapping = run[section]
            if not isinstance(mapping, Mapping) or not mapping:
                raise ProtocolError(f"{path}.{section}: must be a non-empty object")
            for key, digest in mapping.items():
                _hash(digest, f"{path}.{section}.{key}")
        executables = run["executables"]
        if not isinstance(executables, Mapping) or not executables:
            raise ProtocolError(f"{path}.executables: must be a non-empty object")
        for role, entry in executables.items():
            if role not in EXECUTABLE_ROLES:
                raise ProtocolError(f"{path}.executables: unknown role {role!r}")
            _closed(entry, ("path", "sha256"), f"{path}.executables.{role}")
            _abs_posix(entry["path"], f"{path}.executables.{role}.path")
            _hash(entry["sha256"], f"{path}.executables.{role}.sha256")
        resources = _closed(
            run["resources"], tuple(RESOURCE_FIELDS), f"{path}.resources"
        )
        for key, kind in RESOURCE_FIELDS.items():
            if kind is int:
                _int(resources[key], f"{path}.resources.{key}")
            else:
                _abs_posix(resources[key], f"{path}.resources.{key}")
    _sorted_by(runs, ("name",), "matrix.runs")
    names = [run["name"] for run in runs]
    if len(set(names)) != len(names):
        raise ProtocolError("matrix.runs: duplicate run names")
    return canonical_sha256(matrix)


# ---------------------------------------------------------------------------
# Protocol loader
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Protocol:
    """The parsed protocol YAML and the digest of its exact bytes."""

    data: Mapping[str, Any]
    yaml_sha256: str
    path: Path

    @property
    def record(self) -> str:
        return str(self.data["record"])

    @property
    def status(self) -> str:
        return str(self.data["status"])

    def require_renderable(self) -> None:
        if self.status != RENDERABLE_STATUS:
            raise ProtocolRefusal(
                f"status: {self.status!r}; rendering needs {RENDERABLE_STATUS!r}"
            )
        if self.data.get("approves_production") is not False:
            raise ProtocolRefusal(
                "approves_production: must be false for offline rendering"
            )

    def get(self, dotted: str) -> Any:
        """Return a required field; refuse and name it if missing or a data slot."""
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, Mapping) or part not in node:
                raise ProtocolRefusal(f"{dotted}: field is missing from the protocol")
            node = node[part]
        if node is None or (isinstance(node, str) and node == DATA_SLOT):
            raise ProtocolRefusal(
                f"{dotted}: unfilled {DATA_SLOT}; Tier H must supply it"
            )
        return node


def load_protocol(path: str | Path, *, require_renderable: bool = True) -> Protocol:
    """Strict loader: unknown top-level keys, wrong record, or wrong status refuse."""
    source = Path(path)
    raw = source.read_bytes()
    data = yaml.safe_load(raw)
    if not isinstance(data, Mapping):
        raise ProtocolError(f"{source}: protocol must be a mapping")
    unknown = sorted(set(data) - TOP_LEVEL_KEYS)
    missing = sorted(TOP_LEVEL_KEYS - set(data))
    if unknown:
        raise ProtocolError(f"{source}: unknown top-level key(s) {unknown}")
    if missing:
        raise ProtocolError(f"{source}: missing top-level key(s) {missing}")
    if data["schema_version"] != 1:
        raise ProtocolError("schema_version must be 1")
    if data["record"] != PROTOCOL_RECORD:
        raise ProtocolError(f"record must be {PROTOCOL_RECORD!r}")
    protocol = Protocol(data=data, yaml_sha256=sha256_bytes(raw), path=source)
    if require_renderable:
        protocol.require_renderable()
    return protocol


# ---------------------------------------------------------------------------
# Geometry builder (NV-05, NV-10)
# ---------------------------------------------------------------------------

BASIS = (
    (0, 0, 0),
    (0, 2, 2),
    (2, 0, 2),
    (2, 2, 0),
    (1, 1, 1),
    (1, 3, 3),
    (3, 1, 3),
    (3, 3, 1),
)  # quarters of the conventional cell
VACANCY_SITE = (0, 0, 0, 0)
NITROGEN_SITE = (0, 0, 0, 4)
HOST_MASS_NUMBER = 13  # NV-11 technical binding
LABEL_MASS_NUMBER = 14
PERTURBATION_ANGSTROM = Decimal("0.03")
GEOMETRY_FIELDS = (
    "schema_version",
    "role",
    "supercell_n",
    "parent_geometry_id",
    "lattice_vectors_angstrom",
    "atoms",
)


def _site_index(i: int, j: int, k: int, b: int) -> tuple[int, int, int, int]:
    return (i, j, k, b)


def enumerate_sites(n: int) -> list[tuple[int, int, int, int]]:
    """All ``8 n^3`` sites, ``i`` slowest and ``b`` fastest."""
    if n < 1:
        raise ProtocolError("supercell_n must be >= 1")
    return [
        (i, j, k, b)
        for i in range(n)
        for j in range(n)
        for k in range(n)
        for b in range(8)
    ]


def _site_crystal(
    site: tuple[int, int, int, int], n: int
) -> tuple[Decimal, Decimal, Decimal]:
    i, j, k, b = site
    qx, qy, qz = BASIS[b]
    return (
        (Decimal(i) + Decimal(qx) / 4) / n,
        (Decimal(j) + Decimal(qy) / 4) / n,
        (Decimal(k) + Decimal(qz) / 4) / n,
    )


def build_nv_geometry(
    n: int,
    a0_angstrom: str,
    *,
    role: str,
    parent_geometry_id: str = "none",
) -> dict[str, Any]:
    """Unrelaxed ``n x n x n`` NV- geometry object: N first, then carbon by site."""
    if not is_decimal_string(a0_angstrom) or Decimal(a0_angstrom) <= 0:
        raise ProtocolError("a0_angstrom: positive canonical decimal string required")
    if parent_geometry_id != "none":
        _hash(parent_geometry_id, "parent_geometry_id")
    length = decimal_string(Decimal(a0_angstrom) * n)
    zero = "0"
    lattice = [
        [length, zero, zero],
        [zero, length, zero],
        [zero, zero, length],
    ]
    atoms: list[dict[str, Any]] = []
    sites = [s for s in enumerate_sites(n) if s != VACANCY_SITE and s != NITROGEN_SITE]
    order = [(NITROGEN_SITE, "N", LABEL_MASS_NUMBER)] + [
        (site, "C", HOST_MASS_NUMBER) for site in sites
    ]
    for index, (site, element, mass_number) in enumerate(order):
        atoms.append(
            {
                "index": index,
                "element": element,
                "mass_number": mass_number,
                "position_crystal": [decimal_string(c) for c in _site_crystal(site, n)],
            }
        )
    geometry = {
        "schema_version": 1,
        "role": role,
        "supercell_n": n,
        "parent_geometry_id": parent_geometry_id,
        "lattice_vectors_angstrom": lattice,
        "atoms": atoms,
    }
    validate_geometry(geometry)
    return geometry


def validate_geometry(geometry: Any) -> str:
    """Validate the closed geometry object; return its ``geometry_id``."""
    _closed(geometry, GEOMETRY_FIELDS, "geometry")
    if _int(geometry["schema_version"], "geometry.schema_version") != 1:
        raise ProtocolError("geometry.schema_version must be 1")
    _str(geometry["role"], "geometry.role")
    _int(geometry["supercell_n"], "geometry.supercell_n")
    parent = geometry["parent_geometry_id"]
    if parent != "none":
        _hash(parent, "geometry.parent_geometry_id")
    lattice = geometry["lattice_vectors_angstrom"]
    if (
        not isinstance(lattice, list)
        or len(lattice) != 3
        or any(not isinstance(row, list) or len(row) != 3 for row in lattice)
        or any(not is_decimal_string(x) for row in lattice for x in row)
    ):
        raise ProtocolError("geometry.lattice_vectors_angstrom: 3x3 canonical decimals")
    atoms = geometry["atoms"]
    if not isinstance(atoms, list) or not atoms:
        raise ProtocolError("geometry.atoms: must be a non-empty array")
    for index, atom in enumerate(atoms):
        path = f"geometry.atoms[{index}]"
        _closed(atom, ("index", "element", "mass_number", "position_crystal"), path)
        if atom["index"] != index:
            raise ProtocolError(f"{path}.index: must equal its position {index}")
        _str(atom["element"], f"{path}.element")
        _int(atom["mass_number"], f"{path}.mass_number")
        position = atom["position_crystal"]
        if (
            not isinstance(position, list)
            or len(position) != 3
            or any(not is_decimal_string(x) for x in position)
        ):
            raise ProtocolError(f"{path}.position_crystal: three canonical decimals")
    return canonical_sha256(geometry)


def geometry_id(geometry: Mapping[str, Any]) -> str:
    return validate_geometry(geometry)


def _cell_length(geometry: Mapping[str, Any]) -> Decimal:
    lattice = geometry["lattice_vectors_angstrom"]
    for i in range(3):
        for j in range(3):
            if i != j and Decimal(lattice[i][j]) != 0:
                raise ProtocolError("geometry builders require a cubic (diagonal) cell")
    lengths = {Decimal(lattice[i][i]) for i in range(3)}
    if len(lengths) != 1:
        raise ProtocolError("geometry builders require equal cell edges")
    return lengths.pop()


def perturb_geometry(
    geometry: Mapping[str, Any], seed: int, *, role: str
) -> dict[str, Any]:
    """Seeded 0.03 A perturbation (S3): ``random.Random(seed)``, index order."""
    parent = validate_geometry(geometry)
    length = _cell_length(geometry)
    rng = random.Random(seed)
    atoms = []
    for atom in geometry["atoms"]:
        while True:
            x = 2 * rng.random() - 1
            y = 2 * rng.random() - 1
            z = 2 * rng.random() - 1
            norm2 = x * x + y * y + z * z
            if 0 < norm2 <= 1:
                break
        norm = sqrt(norm2)
        direction = (x / norm, y / norm, z / norm)
        moved = []
        for coord, component in zip(atom["position_crystal"], direction, strict=False):
            shift = PERTURBATION_ANGSTROM * Decimal(repr(component)) / length
            moved.append(decimal_string(Decimal(coord) + shift))
        atoms.append({**atom, "position_crystal": moved})
    perturbed = {
        **geometry,
        "role": role,
        "parent_geometry_id": parent,
        "atoms": atoms,
    }
    validate_geometry(perturbed)
    return perturbed


def _min_image_distance(
    p: Sequence[Decimal], q: Sequence[Decimal], length: Decimal
) -> Decimal:
    total = Decimal(0)
    for a, b in zip(p, q, strict=False):
        d = a - b
        d -= d.to_integral_value(rounding="ROUND_HALF_EVEN")
        total += (d * length) ** 2
    return total.sqrt()


def nv_defect_info(geometry: Mapping[str, Any], a0_angstrom: str) -> dict[str, Any]:
    """``defect.json`` content: N index, V site, shells and frame (unrelaxed NV)."""
    validate_geometry(geometry)
    length = _cell_length(geometry)
    n = geometry["supercell_n"]
    atoms = geometry["atoms"]
    if atoms[0]["element"] != "N":
        raise ProtocolError("atom 0 must be the nitrogen label atom (NV-05)")
    bond = Decimal(a0_angstrom) * Decimal(3).sqrt() / 4
    tolerance = bond * Decimal("0.05")
    vacancy = _site_crystal(VACANCY_SITE, n)
    nitrogen = [Decimal(x) for x in atoms[0]["position_crystal"]]

    def neighbours(center: Sequence[Decimal]) -> list[int]:
        found = []
        for atom in atoms[1:]:
            pos = [Decimal(x) for x in atom["position_crystal"]]
            if abs(_min_image_distance(center, pos, length) - bond) <= tolerance:
                found.append(atom["index"])
        return found

    vacancy_shell = neighbours(vacancy)
    nitrogen_shell = neighbours(nitrogen)
    if len(vacancy_shell) != 3 or len(nitrogen_shell) != 3:
        raise ProtocolError(
            "unexpected neighbour counts "
            f"(vacancy {len(vacancy_shell)}, nitrogen {len(nitrogen_shell)}); "
            "the geometry is not an unrelaxed NV construction"
        )
    e_z = [Decimal(1) / Decimal(3).sqrt()] * 3
    e_y = [Decimal(1) / Decimal(2).sqrt(), -Decimal(1) / Decimal(2).sqrt(), Decimal(0)]
    e_x = [
        e_y[1] * e_z[2] - e_y[2] * e_z[1],
        e_y[2] * e_z[0] - e_y[0] * e_z[2],
        e_y[0] * e_z[1] - e_y[1] * e_z[0],
    ]
    return {
        "schema_version": 1,
        "geometry_id": geometry_id(geometry),
        "supercell_n": n,
        "nitrogen_index": 0,
        "vacancy_site_crystal": [decimal_string(c) for c in vacancy],
        "vacancy_neighbour_indices": vacancy_shell,
        "nitrogen_neighbour_indices": nitrogen_shell,
        "defect_shell_indices": [0, *vacancy_shell, *nitrogen_shell],
        "axis_cubic": [decimal_string(c) for c in e_z],
        "frame_cubic_columns": {
            "e_x": [decimal_string(c) for c in e_x],
            "e_y": [decimal_string(c) for c in e_y],
            "e_z": [decimal_string(c) for c in e_z],
        },
    }


def c3v_bond_spread(geometry: Mapping[str, Any], defect: Mapping[str, Any]) -> Decimal:
    """Max bond-length spread (A) within the vacancy and N neighbour triples."""
    length = _cell_length(geometry)
    atoms = geometry["atoms"]
    vacancy = [Decimal(x) for x in defect["vacancy_site_crystal"]]
    nitrogen = [Decimal(x) for x in atoms[0]["position_crystal"]]

    def bonds(center: Sequence[Decimal], indices: Sequence[int]) -> list[Decimal]:
        return [
            _min_image_distance(
                center, [Decimal(x) for x in atoms[i]["position_crystal"]], length
            )
            for i in indices
        ]

    spreads = []
    for center, key in (
        (vacancy, "vacancy_neighbour_indices"),
        (nitrogen, "nitrogen_neighbour_indices"),
    ):
        values = bonds(center, defect[key])
        spreads.append(max(values) - min(values))
    return max(spreads)
