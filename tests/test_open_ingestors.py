from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from spinham_ml import Fidelity, Source
from spinham_ml.data import (
    ADAQAdapter,
    OpenDBIngestError,
    RawOpenDBRecord,
    build_graph,
    ingest_adaq,
    ingest_jarvis_efg,
    ingest_materials_project,
    ingest_qpod,
    normalize_open_db_records,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.integration
def test_qpod_preserves_eigenvalues_without_fabricating_tensor() -> None:
    records = ingest_qpod(FIXTURES / "minimal_qpod.db")

    assert len(records) == 1
    record = records[0]
    assert record.source is Source.QPOD
    assert record.defect_center is None
    assert not np.any(build_graph(record).defect_offset)
    assert record.hyperfine_elec is None
    assert record.mask_hyperfine is False
    assert record.hyperfine_eigenvalues is not None
    assert record.mask_hyperfine_eigenvalues is True
    assert record.mask_hyperfine_eigenvalues_atoms.tolist() == [True, False]
    np.testing.assert_allclose(record.hyperfine_eigenvalues[0], [10.0, 10.0, 15.0])
    assert "eigenvalues only" in record.provenance["label_limitations"]
    assert (
        record.provenance["hyperfine_convention"]
        == "source_physical_principal_values"
    )


@pytest.mark.integration
def test_adaq_partial_atom_labels_and_provenance_are_preserved() -> None:
    records = ingest_adaq(FIXTURES / "adaq")

    assert len(records) == 1
    record = records[0]
    assert record.fidelity.value == "low"
    assert record.provenance["method"] == "VASP/PBE"
    assert record.provenance["source_record_id"] == "adaq-diamond-nv-001"
    assert record.provenance["source_adapter"] == "adaq-json-directory-v1"
    assert record.mask_hyperfine_atoms is not None
    assert record.mask_hyperfine_atoms.tolist() == [True, False]
    assert record.hyperfine_elec is not None
    assert np.count_nonzero(record.hyperfine_elec[1]) == 0


@pytest.mark.integration
def test_jarvis_efg_converts_explicit_units_atom_by_atom() -> None:
    record = ingest_jarvis_efg(FIXTURES / "jarvis_efg" / "records.json")[0]

    assert record.source is Source.JARVIS_EFG
    assert record.defect_center is None
    assert record.provenance["source_adapter"] == "jarvis-efg-json-v1"
    assert record.mask_efg_atoms is not None
    assert record.mask_efg_atoms.tolist() == [True, False]
    assert record.efg_V_matrix is not None
    np.testing.assert_allclose(
        record.efg_V_matrix[0],
        np.diag([1.0e20, 2.0e20, -3.0e20]),
    )
    assert record.mask_zfs is False
    assert record.mask_strain is False


@pytest.mark.unit
def test_ingestion_is_reproducible_and_rejects_duplicate_ids() -> None:
    first = ingest_adaq(FIXTURES / "adaq")
    second = ingest_adaq(FIXTURES / "adaq")

    assert [record.record_id for record in first] == [
        record.record_id for record in second
    ]
    assert first[0].equivalent(second[0])

    class DuplicateAdapter:
        name = "duplicate"

        def load(self, source: str | Path) -> list[dict[str, object]]:
            del source
            return [
                {
                    "source_id": "same",
                    "structure_id": "same",
                    "numbers": [6],
                    "positions": [[0.0, 0.0, 0.0]],
                    "cell": None,
                    "pbc": False,
                    "defect_center": [0.0, 0.0, 0.0],
                },
                {
                    "source_id": "same",
                    "structure_id": "same",
                    "numbers": [6],
                    "positions": [[0.0, 0.0, 0.0]],
                    "cell": None,
                    "pbc": False,
                    "defect_center": [0.0, 0.0, 0.0],
                },
            ]

    adapter: ADAQAdapter = DuplicateAdapter()
    with pytest.raises(OpenDBIngestError, match="duplicate record_id"):
        ingest_adaq("unused", adapter=adapter)


@pytest.mark.unit
def test_missing_required_source_fields_are_reported() -> None:
    class MissingGeometryAdapter:
        name = "missing"

        def load(self, source: str | Path) -> list[dict[str, object]]:
            del source
            return [{"source_id": "broken", "structure_id": "broken"}]

    adapter: ADAQAdapter = MissingGeometryAdapter()
    with pytest.raises(OpenDBIngestError, match="atomic_numbers"):
        ingest_adaq("unused", adapter=adapter)


@pytest.mark.unit
def test_full_hyperfine_requires_nuclear_decoupled_convention() -> None:
    raw = RawOpenDBRecord(
        source=Source.ADAQ,
        source_record_id="ambiguous-hyperfine",
        structure_id="ambiguous-hyperfine",
        atomic_numbers=np.array([7]),
        positions=np.zeros((1, 3)),
        cell=None,
        is_periodic=False,
        charge=0,
        spin_multiplicity=1,
        defect_center=None,
        method="fixture",
        fidelity=Fidelity.LOW,
        label_limitations="fixture",
        raw_uri="fixture",
        source_adapter="test-adapter",
        hyperfine_convention="physical_A",
        hyperfine_elec=[np.eye(3)],
    )

    with pytest.raises(OpenDBIngestError, match="nuclear_decoupled"):
        normalize_open_db_records([raw])


@pytest.mark.unit
def test_unsupported_units_and_deferred_materials_project_are_explicit() -> None:
    raw = RawOpenDBRecord(
        source=Source.JARVIS_EFG,
        source_record_id="bad-unit",
        structure_id="bad-unit",
        atomic_numbers=np.array([6]),
        positions=np.zeros((1, 3)),
        cell=np.eye(3),
        is_periodic=True,
        charge=0,
        spin_multiplicity=1,
        defect_center=np.zeros(3),
        method="fixture",
        fidelity=Fidelity.LOW,
        label_limitations="none",
        raw_uri="fixture",
        source_adapter="test-adapter",
        efg_V_matrix=[np.eye(3) - np.eye(3) / 3],
        efg_unit="mystery",
    )
    with pytest.raises(OpenDBIngestError, match="unsupported EFG unit"):
        normalize_open_db_records([raw])
    with pytest.raises(NotImplementedError, match="deferred"):
        ingest_materials_project("unused")


@pytest.mark.unit
def test_qpod_eigenvalue_target_survives_hdf5_round_trip(tmp_path: Path) -> None:
    record = ingest_qpod(FIXTURES / "minimal_qpod.db")[0]
    path = tmp_path / "qpod.h5"

    record.to_hdf5(path)
    restored = type(record).from_hdf5(path)

    assert restored.equivalent(record)
    assert restored.hyperfine_eigenvalues is not None
    assert restored.mask_hyperfine_eigenvalues_atoms is not None
