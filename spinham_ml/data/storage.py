"""Atomic HDF5 storage and leakage-safe split manifests."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import h5py
import numpy as np

from spinham_ml.compatibility import require_exact_version
from spinham_ml.schema import SCHEMA_VERSION, SpinHamRecord

STORAGE_VERSION = 1
_SAFE_RECORD_ID = re.compile(r"^[A-Za-z0-9_.-]+$")
REFERENCE_VALIDATION_CORPUS_TYPE = "reference_validation_pilot"
HELD_OUT_SPLIT_NAMES = frozenset(
    {"validation", "val", "valid", "test", "testing", "holdout", "held_out"}
)


class StorageError(ValueError):
    """Raised when a dataset store or split manifest is invalid."""


def _validate_record(record: SpinHamRecord) -> SpinHamRecord:
    if not isinstance(record, SpinHamRecord):
        raise StorageError("storage accepts SpinHamRecord instances")
    validated = SpinHamRecord.from_numpy_dict(record.to_numpy_dict())
    if not _SAFE_RECORD_ID.fullmatch(validated.record_id):
        raise StorageError(
            "record_id must contain only letters, digits, '.', '_' and '-'"
        )
    return validated


def _store_schema_hint(stored: object) -> str:
    base = "Re-export the store from its source data."
    if (
        isinstance(stored, (int, np.integer))
        and not isinstance(stored, (bool, np.bool_))
        and int(stored) == 2
    ):
        return (
            f"{base} This is a schema 2 store: in-memory record mappings can be "
            "migrated explicitly with "
            "spinham_ml.schema.migrate_record_mapping_v2_to_v3, but the store "
            "file itself is not migrated."
        )
    return base


class RecordStore:
    """A versioned collection of canonical records in one HDF5 file."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)

    def __len__(self) -> int:
        return len(self.record_ids())

    def append(
        self,
        record: SpinHamRecord,
        *,
        group_id: str | None = None,
        overwrite: bool = False,
    ) -> str:
        """Atomically append a validated record and return its identifier."""
        validated = _validate_record(record)
        group_value = (
            group_id
            if group_id is not None
            else validated.provenance.get("group_id", validated.structure_id)
        )
        if not isinstance(group_value, str) or not group_value.strip():
            raise StorageError("group_id must be a non-empty string")

        self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = self.path.exists()
        descriptor, temporary_name = tempfile.mkstemp(
            dir=self.path.parent,
            prefix=f".{self.path.name}.",
            suffix=".tmp",
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        record_file: Path | None = None
        try:
            if existing:
                shutil.copyfile(self.path, temporary)
            else:
                with h5py.File(temporary, "w") as handle:
                    self._initialize(handle)

            descriptor, record_name = tempfile.mkstemp(
                dir=self.path.parent,
                prefix=f".{self.path.name}.record.",
                suffix=".h5",
            )
            os.close(descriptor)
            record_file = Path(record_name)
            validated.to_hdf5(record_file)

            with h5py.File(temporary, "r+") as destination, h5py.File(
                record_file, "r"
            ) as source:
                self._validate_store(destination)
                records = destination["records"]
                if validated.record_id in records:
                    if not overwrite:
                        raise StorageError(
                            f"record_id {validated.record_id!r} already exists"
                        )
                    del records[validated.record_id]
                source.copy(
                    "/",
                    records,
                    name=validated.record_id,
                    expand_soft=True,
                )
                stored = records[validated.record_id]
                stored.attrs["group_id"] = group_value
            os.replace(temporary, self.path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            if record_file is not None:
                record_file.unlink(missing_ok=True)
        return validated.record_id

    def extend(
        self,
        records: Iterable[SpinHamRecord],
        *,
        group_by: str = "structure_id",
        overwrite: bool = False,
    ) -> list[str]:
        """Atomically append a sequence of validated records."""
        validated = [_validate_record(record) for record in records]
        ids: list[str] = []
        if not validated:
            return ids
        counts = Counter(record.record_id for record in validated)
        duplicate_ids = {
            record_id for record_id, count in counts.items() if count > 1
        }
        if duplicate_ids:
            raise StorageError(
                f"input contains duplicate record IDs: {sorted(duplicate_ids)}"
            )

        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=self.path.parent,
            prefix=f".{self.path.name}.",
            suffix=".tmp",
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        record_files: list[Path] = []
        try:
            if self.path.exists():
                shutil.copyfile(self.path, temporary)
            else:
                with h5py.File(temporary, "w") as handle:
                    self._initialize(handle)

            with h5py.File(temporary, "r+") as destination:
                self._validate_store(destination)
                records_group = destination["records"]
                for record in validated:
                    if record.record_id in records_group and not overwrite:
                        raise StorageError(
                            f"record_id {record.record_id!r} already exists"
                        )
                    group_id = self._group_id(record, group_by)
                    descriptor, record_name = tempfile.mkstemp(
                        dir=self.path.parent,
                        prefix=f".{self.path.name}.record.",
                        suffix=".h5",
                    )
                    os.close(descriptor)
                    record_file = Path(record_name)
                    record_files.append(record_file)
                    record.to_hdf5(record_file)
                    if record.record_id in records_group:
                        del records_group[record.record_id]
                    with h5py.File(record_file, "r") as source:
                        source.copy(
                            "/",
                            records_group,
                            name=record.record_id,
                            expand_soft=True,
                        )
                    records_group[record.record_id].attrs["group_id"] = group_id
                    ids.append(record.record_id)
            os.replace(temporary, self.path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            for record_file in record_files:
                record_file.unlink(missing_ok=True)
        return ids

    def record_ids(self) -> tuple[str, ...]:
        """Return record identifiers in deterministic order."""
        with self._open("r") as handle:
            return tuple(sorted(str(key) for key in handle["records"]))

    def get(self, record_id: str) -> SpinHamRecord:
        """Load and validate one record."""
        with self._open("r") as handle:
            records = handle["records"]
            if record_id not in records:
                raise KeyError(record_id)
            return self._record_from_group(records[record_id])

    def get_group_id(self, record_id: str) -> str:
        """Return the leakage-prevention group assigned to a record."""
        with self._open("r") as handle:
            records = handle["records"]
            if record_id not in records:
                raise KeyError(record_id)
            return str(records[record_id].attrs["group_id"])

    def query(self, **criteria: object) -> tuple[str, ...]:
        """Return record IDs matching indexed scalar or group metadata."""
        supported = {
            "record_id",
            "structure_id",
            "source",
            "fidelity",
            "is_periodic",
            "charge",
            "spin_multiplicity",
            "group_id",
        }
        unsupported = set(criteria) - supported
        if unsupported:
            raise StorageError(f"unsupported query fields: {sorted(unsupported)}")
        result: list[str] = []
        with self._open("r") as handle:
            for record_id, group in handle["records"].items():
                if self._matches_index(group, criteria):
                    result.append(str(record_id))
        return tuple(sorted(result))

    def create_split_manifest(
        self,
        assignments: Mapping[str, Sequence[str]],
        *,
        group_by: str = "structure_id",
        allow_reference_validation: bool = False,
    ) -> SplitManifest:
        """Build a manifest from split-to-group assignments without leakage.

        Records whose ``provenance["corpus_type"]`` is
        ``"reference_validation_pilot"`` (the NV- pilot) are refused in any
        training split unless ``allow_reference_validation`` is true. A split
        counts as held-out only if its name is in ``HELD_OUT_SPLIT_NAMES``;
        every other split name is treated as training (conservative).
        """
        manifest_groups: dict[str, str] = {}
        split_records = {name: [] for name in assignments}
        with self._open("r") as handle:
            for record_id, group in handle["records"].items():
                if group_by == "group_id":
                    group_id = str(group.attrs["group_id"])
                else:
                    record = self._record_from_group(group)
                    group_id = self._group_id(record, group_by)
                manifest_groups[str(record_id)] = group_id
            assigned_groups: dict[str, str] = {}
            for split, group_ids in assignments.items():
                if not isinstance(split, str) or not split:
                    raise StorageError("split names must be non-empty strings")
                if isinstance(group_ids, str):
                    raise StorageError(
                        f"assignment for split {split!r} must be a sequence "
                        "of group IDs, not a string"
                    )
                for group_id in group_ids:
                    if not isinstance(group_id, str) or not group_id:
                        raise StorageError("group IDs must be non-empty strings")
                    if group_id in assigned_groups:
                        raise StorageError(
                            f"group {group_id!r} is assigned more than once"
                        )
                    assigned_groups[group_id] = split
            all_groups = set(manifest_groups.values())
            if set(assigned_groups) != all_groups:
                missing = sorted(all_groups - set(assigned_groups))
                extra = sorted(set(assigned_groups) - all_groups)
                raise StorageError(
                    f"split assignments do not cover groups; "
                    f"missing={missing}, extra={extra}"
                )
            for record_id, group_id in manifest_groups.items():
                split_records[assigned_groups[group_id]].append(record_id)
            if not allow_reference_validation:
                for split, ids in split_records.items():
                    if split.lower() in HELD_OUT_SPLIT_NAMES:
                        continue
                    flagged = sorted(
                        record_id
                        for record_id in ids
                        if json.loads(
                            str(handle["records"][record_id].attrs["provenance"])
                        ).get("corpus_type")
                        == REFERENCE_VALIDATION_CORPUS_TYPE
                    )
                    if flagged:
                        raise StorageError(
                            f"reference-validation records {flagged} cannot be "
                            f"placed in training split {split!r}; pass "
                            "allow_reference_validation=True to override"
                        )
        return SplitManifest(
            splits={name: tuple(sorted(ids)) for name, ids in split_records.items()},
            record_groups=manifest_groups,
            group_by=group_by,
            schema_version=SCHEMA_VERSION,
            storage_version=STORAGE_VERSION,
        )

    def _open(self, mode: str) -> h5py.File:
        if not self.path.exists():
            if mode == "r":
                raise StorageError(f"record store does not exist: {self.path}")
            self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = h5py.File(self.path, mode)
        try:
            self._validate_store(handle)
        except Exception:
            handle.close()
            raise
        return handle

    @staticmethod
    def _initialize(handle: h5py.File) -> None:
        handle.attrs["storage_version"] = STORAGE_VERSION
        handle.attrs["schema_version"] = SCHEMA_VERSION
        handle.create_group("records")

    @staticmethod
    def _validate_store(handle: h5py.File) -> None:
        try:
            require_exact_version(
                "storage_version",
                handle.attrs["storage_version"],
                STORAGE_VERSION,
                "Re-export the store with this spinham_ml release.",
            )
            require_exact_version(
                "storage schema_version",
                handle.attrs["schema_version"],
                SCHEMA_VERSION,
                _store_schema_hint(handle.attrs.get("schema_version")),
            )
        except (KeyError, ValueError) as exc:
            raise StorageError(
                str(exc) if isinstance(exc, ValueError) else (
                    "record store is missing required version metadata"
                )
            ) from exc
        records = handle.get("records")
        if not isinstance(records, h5py.Group):
            raise StorageError("record store is missing the records group")

    @staticmethod
    def _record_from_group(group: h5py.Group) -> SpinHamRecord:
        descriptor, temporary_name = tempfile.mkstemp(suffix=".h5")
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            with h5py.File(temporary, "w") as destination:
                for key, value in group.attrs.items():
                    destination.attrs[key] = value
                for name in group:
                    group.copy(name, destination, name=name)
            return SpinHamRecord.from_hdf5(temporary)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _matches_index(
        group: h5py.Group, criteria: Mapping[str, object]
    ) -> bool:
        for key, expected in criteria.items():
            value: object
            if key == "group_id":
                value = str(group.attrs["group_id"])
            elif key == "record_id":
                value = group.name.rsplit("/", maxsplit=1)[-1]
            elif key == "is_periodic":
                value = bool(group.attrs[key])
            elif key in {"charge", "spin_multiplicity"}:
                value = int(group.attrs[key])
            else:
                value = str(group.attrs[key])
            actual_expected = (
                expected.value if hasattr(expected, "value") else expected
            )
            if value != actual_expected:
                return False
        return True

    @staticmethod
    def _group_id(record: SpinHamRecord, group_by: str) -> str:
        if group_by == "structure_id":
            return record.structure_id
        if group_by.startswith("provenance."):
            key = group_by.removeprefix("provenance.")
            if key not in record.provenance:
                raise StorageError(
                    f"record {record.record_id!r} lacks provenance field {key!r}"
                )
            return record.provenance[key]
        if group_by == "record_id":
            return record.record_id
        if group_by == "group_id":
            return record.provenance.get("group_id", record.structure_id)
        raise StorageError(
            "group_by must be 'structure_id', 'group_id', 'record_id', or "
            "'provenance.<key>'"
        )


@dataclass(frozen=True)
class SplitManifest:
    """Explicit split membership whose groups are assigned exactly once."""

    splits: Mapping[str, tuple[str, ...]]
    record_groups: Mapping[str, str]
    group_by: str = "structure_id"
    schema_version: int = SCHEMA_VERSION
    storage_version: int = STORAGE_VERSION

    def __post_init__(self) -> None:
        try:
            require_exact_version(
                "split manifest schema_version",
                self.schema_version,
                SCHEMA_VERSION,
                "Regenerate the split manifest from a compatible store.",
            )
            require_exact_version(
                "split manifest storage_version",
                self.storage_version,
                STORAGE_VERSION,
                "Regenerate the split manifest from a compatible store.",
            )
        except ValueError as exc:
            raise StorageError(str(exc)) from exc
        if not self.splits:
            raise StorageError("split manifest must contain at least one split")
        seen: dict[str, str] = {}
        for split, record_ids in self.splits.items():
            for record_id in record_ids:
                if record_id in seen:
                    raise StorageError(
                        f"record {record_id!r} occurs in both "
                        f"{seen[record_id]!r} and {split!r}"
                    )
                seen[record_id] = split
        if set(seen) != set(self.record_groups):
            missing = sorted(set(self.record_groups) - set(seen))
            extra = sorted(set(seen) - set(self.record_groups))
            raise StorageError(
                f"manifest membership mismatch: missing={missing}, extra={extra}"
            )
        group_splits: dict[str, str] = {}
        for record_id, group_id in self.record_groups.items():
            split = seen[record_id]
            previous = group_splits.setdefault(group_id, split)
            if previous != split:
                raise StorageError(
                    f"group {group_id!r} leaks across {previous!r} and {split!r}"
                )

    def record_ids(self, split: str) -> tuple[str, ...]:
        """Return validated membership for a split."""
        try:
            return self.splits[split]
        except KeyError as exc:
            raise StorageError(f"unknown split {split!r}") from exc

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "schema_version": self.schema_version,
            "storage_version": self.storage_version,
            "group_by": self.group_by,
            "splits": {
                split: list(record_ids)
                for split, record_ids in self.splits.items()
            },
            "record_groups": dict(self.record_groups),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> SplitManifest:
        """Validate a manifest decoded from JSON."""
        try:
            schema_version = value["schema_version"]
            storage_version = value["storage_version"]
            splits = {
                str(split): tuple(record_ids)
                for split, record_ids in value["splits"].items()
            }
            return cls(
                splits=splits,
                record_groups=dict(value["record_groups"]),
                group_by=str(value["group_by"]),
                schema_version=schema_version,
                storage_version=storage_version,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError(f"invalid split manifest: {exc}") from exc

    def save(self, path: str | os.PathLike[str]) -> None:
        """Atomically persist a manifest as JSON."""
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".tmp",
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2, sort_keys=True)
                handle.write("\n")
            os.replace(temporary, output)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> SplitManifest:
        """Load and validate a JSON manifest."""
        try:
            with Path(path).open(encoding="utf-8") as handle:
                value = json.load(handle)
            return cls.from_dict(value)
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(f"could not load split manifest: {exc}") from exc

