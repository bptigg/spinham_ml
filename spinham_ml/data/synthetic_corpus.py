"""Deterministic synthetic records for the offline end-to-end test path."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from spinham_ml.schema import Fidelity, Source, SpinHamRecord, make_record_id

SYNTHETIC_CORPUS_VERSION = 2
DEFAULT_SYNTHETIC_SEED = 20261202


@dataclass(frozen=True)
class SyntheticCorpus:
    """A reproducible corpus plus its explicit provenance manifest."""

    records: tuple[SpinHamRecord, ...]
    manifest: dict[str, Any]

    @property
    def fingerprint(self) -> str:
        """Return the digest covering all records and corpus metadata."""
        return str(self.manifest["corpus_fingerprint"])


def generate_synthetic_corpus(
    seed: int = DEFAULT_SYNTHETIC_SEED,
) -> SyntheticCorpus:
    """Generate a compact, labelled-synthetic canonical corpus."""
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    rng = np.random.default_rng(seed)
    records = tuple(_record(rng, index) for index in range(8))
    entries = [_manifest_entry(record) for record in records]
    manifest_body = {
        "corpus_type": "synthetic-software-validation-only",
        "corpus_version": SYNTHETIC_CORPUS_VERSION,
        "seed": seed,
        "record_count": len(records),
        "records": entries,
    }
    manifest = {
        **manifest_body,
        "corpus_fingerprint": _sha256(_canonical_json(manifest_body)),
    }
    return SyntheticCorpus(records=records, manifest=manifest)


def write_synthetic_manifest(
    corpus: SyntheticCorpus, path: str | Path
) -> Path:
    """Persist a corpus manifest as deterministic JSON."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        _canonical_json(corpus.manifest, indent=2) + "\n", encoding="utf-8"
    )
    return output


def _record(rng: np.random.Generator, index: int) -> SpinHamRecord:
    periodic = index in {0, 2, 4, 6}
    atom_count = 3 if index % 2 == 0 else 2
    structure_id = f"synthetic-structure-{index // 2}"
    fidelity = Fidelity.LOW if index in {1, 6} else Fidelity.HIGH
    positions = rng.normal(size=(atom_count, 3)) * 0.08
    positions += np.arange(atom_count, dtype=np.float64)[:, None] * np.array(
        [1.4, 0.3, 0.15]
    )
    if periodic:
        cell = np.diag([4.8 + 0.1 * index, 5.2, 5.6])
    else:
        cell = None

    zfs = _symmetric_traceless(rng, scale=0.8 + index * 0.05)
    # Deterministic spin-spin-only label derived from ``zfs`` (no extra RNG
    # draws, so the existing corpus values are unchanged).
    zfs_ss = 0.4 * zfs[np.ix_([1, 2, 0], [1, 2, 0])]
    hyperfine = np.stack(
        [_symmetric_general(rng, scale=10.0 + atom) for atom in range(atom_count)]
    )
    eigenvalues = np.sort(
        np.stack([np.linalg.eigvalsh(tensor) for tensor in hyperfine]), axis=1
    )
    efg = np.stack(
        [
            _symmetric_traceless(rng, scale=(2.0 + atom) * 1.0e20)
            for atom in range(atom_count)
        ]
    )
    spin_strain = np.einsum("ij,kl->ijkl", _symmetric_traceless(rng), efg[0] * 1e-15)

    fields: dict[str, Any] = {}
    if index in {0, 2, 3, 5}:
        fields.update(zfs_D_matrix=zfs, mask_zfs=True)
    if index in {0, 3, 5}:
        fields.update(zfs_D_ss=zfs_ss, mask_zfs_ss=True)
    if index in {0, 1, 3}:
        atom_mask = np.ones(atom_count, dtype=np.bool_)
        if index == 3:
            atom_mask[::2] = False
        fields.update(
            hyperfine_elec=hyperfine,
            mask_hyperfine=True,
            mask_hyperfine_atoms=atom_mask,
            hyperfine_eigenvalues=eigenvalues,
            mask_hyperfine_eigenvalues=True,
            mask_hyperfine_eigenvalues_atoms=atom_mask.copy(),
        )
    if index in {0, 1, 3, 5}:
        atom_mask = np.ones(atom_count, dtype=np.bool_)
        if index == 3:
            atom_mask[::2] = False
        fields.update(
            efg_V_matrix=efg,
            mask_efg=True,
            mask_efg_atoms=atom_mask,
        )
    if index in {0, 4, 5}:
        fields.update(spin_strain_M=spin_strain, mask_strain=True)
    if index in {1, 3, 5}:
        fields.update(
            magmoms_low=rng.normal(size=atom_count),
            zfs_D_matrix_low=zfs * 0.75,
            zfs_D_ss_low=zfs_ss * 0.8,
            hyperfine_elec_low=hyperfine * 0.8,
            efg_V_matrix_low=efg * 0.9,
        )

    calculation_id = f"synthetic-calculation-{index:02d}"
    record_id = make_record_id(
        structure_id=structure_id,
        source=Source.SYNTHETIC,
        fidelity=fidelity,
        charge=index % 2 - 1,
        spin_multiplicity=3 if index % 2 == 0 else 1,
        calculation_id=calculation_id,
    )
    return SpinHamRecord(
        record_id=record_id,
        structure_id=structure_id,
        source=Source.SYNTHETIC,
        fidelity=fidelity,
        is_periodic=periodic,
        atomic_numbers=np.asarray(
            [6, 7, 6] if atom_count == 3 else [14, 6], dtype=np.int64
        ),
        positions=positions,
        cell=cell,
        charge=index % 2 - 1,
        spin_multiplicity=3 if index % 2 == 0 else 1,
        defect_center=np.mean(positions, axis=0),
        provenance={
            "calculation_id": calculation_id,
            "calculation_family": f"synthetic-family-{index // 2}",
            "corpus_type": "synthetic-software-validation-only",
            "group_id": f"synthetic-family-{index // 2}",
            "host": ("diamond", "4h-sic", "hbn", "mgo")[index // 2],
            "inference_mode": (
                "prior-assisted" if index in {1, 3, 5} else "geometry-only"
            ),
            "label_scope": (
                "fully-masked"
                if index == 7
                else "partial-atoms"
                if index == 3
                else "mixed"
            ),
        },
        **fields,
    )


def _symmetric_general(
    rng: np.random.Generator, *, scale: float = 1.0
) -> np.ndarray:
    value = rng.normal(size=(3, 3))
    return scale * (value + value.T) / 2.0


def _symmetric_traceless(
    rng: np.random.Generator, *, scale: float = 1.0
) -> np.ndarray:
    value = _symmetric_general(rng)
    value -= np.trace(value) * np.eye(3) / 3.0
    return value * scale


def _manifest_entry(record: SpinHamRecord) -> dict[str, Any]:
    values = record.to_numpy_dict()
    targets = [
        name
        for name in (
            "zfs_D_matrix",
            "zfs_D_ss",
            "hyperfine_elec",
            "hyperfine_eigenvalues",
            "efg_V_matrix",
            "spin_strain_M",
        )
        if values[name] is not None
    ]
    priors = any(
        values[name] is not None
        for name in (
            "magmoms_low",
            "zfs_D_matrix_low",
            "zfs_D_ss_low",
            "hyperfine_elec_low",
            "efg_V_matrix_low",
        )
    )
    return {
        "record_id": record.record_id,
        "structure_id": record.structure_id,
        "fidelity": record.fidelity.value,
        "is_periodic": record.is_periodic,
        "calculation_family": record.provenance["calculation_family"],
        "inference_mode": record.provenance["inference_mode"],
        "has_priors": priors,
        "targets": targets,
        "atom_count": int(record.atomic_numbers.size),
        "record_fingerprint": _sha256(_record_bytes(values)),
    }


def _record_bytes(value: dict[str, Any]) -> bytes:
    encoded: dict[str, Any] = {}
    for key in sorted(value):
        item = value[key]
        if isinstance(item, np.ndarray):
            encoded[key] = {
                "dtype": item.dtype.str,
                "shape": list(item.shape),
                "data": item.tobytes().hex(),
            }
        else:
            encoded[key] = item
    return json.dumps(
        encoded, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _canonical_json(value: object, *, indent: int | None = None) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":") if indent is None else None,
        indent=indent, allow_nan=False
    )


def _sha256(value: bytes | str) -> str:
    payload = value.encode() if isinstance(value, str) else value
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"
