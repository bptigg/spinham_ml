"""Hash-chained append-only ledger, review and authorization records.

Implements "Ledger" and "Review and authorization" of
``docs/qe04_nv_pilot_tier_h_protocol.md``. ``write_authorization`` is the only
writer of an authorization record; it needs an interactive TTY and the exact
typed phrase, and it is never called by library code on its own.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from spinham_ml.dft_backends.qe_protocol import (
    DATE,
    ProtocolError,
    ProtocolRefusal,
    _closed,
    _hash,
    _int,
    _str,
    canonical_json,
    sha256_bytes,
)

LEDGER_RECORD = "QE-04-NV-PILOT-LEDGER"
REVIEW_RECORD = "QE-04-NV-PILOT-REVIEW"
AUTHORIZATION_RECORD = "QE-04-NV-PILOT-AUTHORIZATION"
LEDGER_FILE = "LEDGER.jsonl"
EMPTY_SHA256 = sha256_bytes(b"")
_COMMON = (
    "schema_version",
    "record",
    "event",
    "seq",
    "previous_line_sha256",
    "stage_plan_sha256",
    "matrix_sha256",
    "run_name",
)
START_FIELDS = (*_COMMON, "prerequisites", "date")
END_FIELDS = (*_COMMON, "exit_code", "date")
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).strftime(_TIME_FORMAT)


def _check_time(value: Any, path: str) -> str:
    text = _str(value, path)
    try:
        dt.datetime.strptime(text, _TIME_FORMAT)
    except ValueError as error:
        raise ProtocolError(f"{path}: must be YYYY-MM-DDTHH:MM:SSZ") from error
    return text


def _validate_entry(entry: Any, index: int) -> None:
    path = f"ledger[{index}]"
    if not isinstance(entry, Mapping):
        raise ProtocolError(f"{path}: must be an object")
    event = entry.get("event")
    if event == "launch_start":
        _closed(entry, START_FIELDS, path)
        items = entry["prerequisites"]
        if not isinstance(items, list):
            raise ProtocolError(f"{path}.prerequisites: must be an array")
        for item in items:
            _closed(item, ("lock_name", "lock_sha256"), f"{path}.prerequisites")
            _str(item["lock_name"], f"{path}.prerequisites.lock_name")
            _hash(item["lock_sha256"], f"{path}.prerequisites.lock_sha256")
        if items != sorted(items, key=lambda p: p["lock_name"]):
            raise ProtocolError(f"{path}.prerequisites: must be sorted")
    elif event == "launch_end":
        _closed(entry, END_FIELDS, path)
        _int(entry["exit_code"], f"{path}.exit_code")
    else:
        raise ProtocolError(f"{path}: unknown event {event!r}")
    if _int(entry["schema_version"], f"{path}.schema_version") != 1:
        raise ProtocolError(f"{path}.schema_version must be 1")
    if entry["record"] != LEDGER_RECORD:
        raise ProtocolError(f"{path}.record must be {LEDGER_RECORD!r}")
    if _int(entry["seq"], f"{path}.seq") != index:
        raise ProtocolError(f"{path}: seq {entry['seq']} is not contiguous")
    _hash(entry["previous_line_sha256"], f"{path}.previous_line_sha256")
    _hash(entry["stage_plan_sha256"], f"{path}.stage_plan_sha256")
    _hash(entry["matrix_sha256"], f"{path}.matrix_sha256")
    _str(entry["run_name"], f"{path}.run_name")
    _check_time(entry["date"], f"{path}.date")


def validate_chain(data: bytes) -> list[dict[str, Any]]:
    """Validate the whole ledger bytes; refuse on any defect."""
    if data and not data.endswith(b"\n"):
        raise ProtocolRefusal("ledger: last line has no LF")
    lines = data.split(b"\n")[:-1] if data else []
    entries: list[dict[str, Any]] = []
    previous = EMPTY_SHA256
    started: dict[str, dict[str, Any]] = {}
    ended: set[str] = set()
    for index, line in enumerate(lines):
        try:
            entry = json.loads(line)
        except ValueError as error:
            raise ProtocolRefusal(f"ledger line {index}: malformed JSON") from error
        _validate_entry(entry, index)
        if canonical_json(entry) != line:
            raise ProtocolRefusal(f"ledger line {index}: not canonical JSON bytes")
        if entry["previous_line_sha256"] != previous:
            raise ProtocolRefusal(f"ledger line {index}: broken hash chain")
        name = entry["run_name"]
        if entry["event"] == "launch_start":
            if name in started:
                raise ProtocolRefusal(f"ledger line {index}: {name!r} started twice")
            started[name] = entry
        else:
            first = started.get(name)
            if first is None or first["matrix_sha256"] != entry["matrix_sha256"]:
                raise ProtocolRefusal(
                    f"ledger line {index}: orphan launch_end for {name!r}"
                )
            if name in ended:
                raise ProtocolRefusal(
                    f"ledger line {index}: duplicate launch_end for {name!r}"
                )
            ended.add(name)
        previous = sha256_bytes(line)
        entries.append(entry)
    return entries


def init_ledger(path: str | Path) -> None:
    """Create the empty ledger; refuse if it exists. (TTY check: caller.)"""
    target = Path(path)
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as error:
        raise ProtocolRefusal(f"{target}: ledger already exists") from error
    os.close(fd)


def read_ledger(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path)
    if not target.is_file():
        raise ProtocolRefusal(f"{target}: ledger is missing (run init-ledger)")
    return validate_chain(target.read_bytes())


class LockedLedger:
    """Context manager: ``flock`` the ledger, validate it, append fsynced lines."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._handle: Any = None
        self.entries: list[dict[str, Any]] = []

    def __enter__(self) -> LockedLedger:
        if not self.path.is_file():
            raise ProtocolRefusal(f"{self.path}: ledger is missing (run init-ledger)")
        self._handle = self.path.open("r+b")
        try:
            fcntl.flock(self._handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.entries = validate_chain(self._handle.read())
        except BlockingIOError as error:
            self._handle.close()
            raise ProtocolRefusal("ledger is locked by another launch") from error
        except Exception:
            self._handle.close()
            raise
        return self

    def __exit__(self, *exc: object) -> None:
        if self._handle is not None:
            fcntl.flock(self._handle, fcntl.LOCK_UN)
            self._handle.close()

    def started_names(self) -> set[str]:
        return {e["run_name"] for e in self.entries if e["event"] == "launch_start"}

    def starts_for_plan(self, plan_sha256: str) -> int:
        return sum(
            1
            for e in self.entries
            if e["event"] == "launch_start" and e["stage_plan_sha256"] == plan_sha256
        )

    def _append(self, fields: dict[str, Any]) -> dict[str, Any]:
        previous = (
            sha256_bytes(canonical_json(self.entries[-1]))
            if self.entries
            else EMPTY_SHA256
        )
        entry = {
            "schema_version": 1,
            "record": LEDGER_RECORD,
            "seq": len(self.entries),
            "previous_line_sha256": previous,
            **fields,
        }
        _validate_entry(entry, len(self.entries))
        self._handle.seek(0, os.SEEK_END)
        self._handle.write(canonical_json(entry) + b"\n")
        self._handle.flush()
        os.fsync(self._handle.fileno())
        self.entries.append(entry)
        return entry

    def append_start(
        self,
        *,
        stage_plan_sha256: str,
        matrix_sha256: str,
        prerequisites: list[dict[str, str]],
        run_name: str,
        date: str | None = None,
    ) -> dict[str, Any]:
        if run_name in self.started_names():
            raise ProtocolRefusal(f"{run_name}: already launched (replay)")
        return self._append(
            {
                "event": "launch_start",
                "stage_plan_sha256": stage_plan_sha256,
                "matrix_sha256": matrix_sha256,
                "prerequisites": sorted(prerequisites, key=lambda p: p["lock_name"]),
                "run_name": run_name,
                "date": date or utc_now(),
            }
        )

    def append_end(
        self,
        *,
        stage_plan_sha256: str,
        matrix_sha256: str,
        run_name: str,
        exit_code: int,
        date: str | None = None,
    ) -> dict[str, Any]:
        return self._append(
            {
                "event": "launch_end",
                "stage_plan_sha256": stage_plan_sha256,
                "matrix_sha256": matrix_sha256,
                "run_name": run_name,
                "exit_code": exit_code,
                "date": date or utc_now(),
            }
        )


# ---------------------------------------------------------------------------
# REVIEW.json and AUTHORIZATION.json
# ---------------------------------------------------------------------------

REVIEW_FIELDS = (
    "schema_version",
    "record",
    "plan_unit",
    "stage_plan_sha256",
    "reviewer",
    "date",
    "verdict",
)
AUTHORIZATION_FIELDS = (
    "schema_version",
    "record",
    "plan_unit",
    "stage_plan_sha256",
    "max_total_runs",
    "phrase",
    "date",
)


def authorize_phrase(
    plan_unit: str, max_total_runs: int, stage_plan_sha256: str
) -> str:
    return f"AUTHORIZE {plan_unit} {max_total_runs} {stage_plan_sha256[:12]}"


def validate_review(review: Any) -> None:
    """Closed ``REVIEW.json`` schema (Tier R writes it; never this code)."""
    _closed(review, REVIEW_FIELDS, "review")
    if review["schema_version"] != 1 or review["record"] != REVIEW_RECORD:
        raise ProtocolError(f"review: schema_version 1 and record {REVIEW_RECORD!r}")
    _str(review["plan_unit"], "review.plan_unit")
    _hash(review["stage_plan_sha256"], "review.stage_plan_sha256")
    _str(review["reviewer"], "review.reviewer")
    if not review["reviewer"].strip():
        raise ProtocolError("review.reviewer: must be non-empty")
    if not isinstance(review["date"], str) or not DATE.fullmatch(review["date"]):
        raise ProtocolError("review.date must be YYYY-MM-DD")
    if review["verdict"] != "accept":
        raise ProtocolRefusal("review.verdict must be 'accept'")


def validate_authorization(auth: Any) -> None:
    _closed(auth, AUTHORIZATION_FIELDS, "authorization")
    if auth["schema_version"] != 1 or auth["record"] != AUTHORIZATION_RECORD:
        raise ProtocolError(
            f"authorization: schema_version 1 and record {AUTHORIZATION_RECORD!r}"
        )
    _str(auth["plan_unit"], "authorization.plan_unit")
    _hash(auth["stage_plan_sha256"], "authorization.stage_plan_sha256")
    cap = _int(auth["max_total_runs"], "authorization.max_total_runs")
    if cap < 1:
        raise ProtocolError("authorization.max_total_runs must be positive")
    _check_time(auth["date"], "authorization.date")
    expected = authorize_phrase(auth["plan_unit"], cap, auth["stage_plan_sha256"])
    if auth["phrase"] != expected:
        raise ProtocolRefusal("authorization.phrase does not match its fields")


def load_json_record(path: str | Path, label: str) -> Any:
    target = Path(path)
    if not target.is_file():
        raise ProtocolRefusal(f"{label}: {target} is missing")
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ProtocolRefusal(f"{label}: {target} is not valid JSON") from error


def check_review_and_authorization(
    plan: Mapping[str, Any],
    plan_sha256: str,
    review: Any,
    authorization: Any,
) -> None:
    """Both records valid, for this plan unit, bound to ``plan_sha256``."""
    validate_review(review)
    validate_authorization(authorization)
    for label, record in (("review", review), ("authorization", authorization)):
        if record["plan_unit"] != plan["plan_unit"]:
            raise ProtocolRefusal(f"{label}: is for plan unit {record['plan_unit']!r}")
        if record["stage_plan_sha256"] != plan_sha256:
            raise ProtocolRefusal(f"{label}: is bound to a different stage plan")
    if authorization["max_total_runs"] != plan["max_total_runs"]:
        raise ProtocolRefusal("authorization: max_total_runs differs from the plan")


def write_authorization(
    path: str | Path,
    plan: Mapping[str, Any],
    plan_sha256: str,
    typed_phrase: str,
    *,
    interactive: bool,
    date: str | None = None,
) -> dict[str, Any]:
    """Write ``AUTHORIZATION.json`` after the exact phrase at an interactive TTY.

    ``interactive`` must be the caller's real ``isatty`` result for stdin and
    stdout. Agents must never invoke this.
    """
    if not interactive:
        raise ProtocolRefusal("authorize: needs an interactive TTY")
    expected = authorize_phrase(plan["plan_unit"], plan["max_total_runs"], plan_sha256)
    if typed_phrase != expected:
        raise ProtocolRefusal("authorize: the typed phrase does not match")
    target = Path(path)
    if target.exists():
        raise ProtocolRefusal(f"{target}: authorization already exists")
    record = {
        "schema_version": 1,
        "record": AUTHORIZATION_RECORD,
        "plan_unit": plan["plan_unit"],
        "stage_plan_sha256": plan_sha256,
        "max_total_runs": plan["max_total_runs"],
        "phrase": expected,
        "date": date or utc_now(),
    }
    validate_authorization(record)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(canonical_json(record) + b"\n")
    return record
