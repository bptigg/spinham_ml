from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from spinham_ml.dft_backends import (
    BackendCapabilityStatus,
    DFTConfigError,
    DFTParseError,
    ORCABackend,
    ParserFixtureArtifact,
    ParserFixtureManifest,
    QEBackend,
    QEPseudopotential,
    QEStaticSettings,
    StructureData,
    VASPBackend,
)
from spinham_ml.schema import Fidelity, Source


def _periodic_structure() -> StructureData:
    return StructureData(
        structure_id="contract-diamond",
        atomic_numbers=np.array([6], dtype=np.int64),
        positions=np.zeros((1, 3)),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=0,
        spin_multiplicity=3,
        defect_center=np.zeros(3),
    )


def _orca_structure() -> StructureData:
    return StructureData(
        structure_id="contract-cluster",
        atomic_numbers=np.array([6], dtype=np.int64),
        positions=np.zeros((1, 3)),
        cell=None,
        is_periodic=False,
        charge=0,
        spin_multiplicity=2,
        defect_center=np.zeros(3),
    )


def _copy_fixture(tmp_path: Path, name: str, destination: str) -> Path:
    fixture = Path(__file__).parent / "fixtures" / name
    target = tmp_path / destination
    shutil.copyfile(fixture, target)
    return target


def _qe_backend(
    *,
    gipaw_compatible: bool = True,
    tool_probe=None,
    mpi_command: tuple[str, ...] = (),
    scheduler: str = "none",
    pseudopotential_probe=None,
    scheduler_probe=None,
) -> QEBackend:
    checksum = "0" * 64
    return QEBackend(
        settings=QEStaticSettings(
            pseudo_dir="/mock/pseudos",
            ecutwfc_rydberg=60.0,
            ecutrho_rydberg=240.0,
            k_grid=(1, 1, 1),
        ),
        pseudopotentials={
            6: QEPseudopotential(
                atomic_number=6,
                atomic_mass_amu=12.011,
                filename="C.UPF",
                family="mock-family",
                functional="mock-functional",
                sha256=checksum,
                gipaw_compatible=gipaw_compatible,
            )
        },
        tool_probe=tool_probe or (lambda command: True),
        pseudopotential_probe=pseudopotential_probe or (lambda path: True),
        mpi_command=mpi_command,
        scheduler=scheduler,
        scheduler_probe=scheduler_probe,
    )


@pytest.mark.unit
def test_capability_matrix_distinguishes_implemented_and_prepared_targets() -> None:
    vasp = VASPBackend()
    orca = ORCABackend()
    qe = _qe_backend()

    assert vasp.capability("hyperfine").status is BackendCapabilityStatus.IMPLEMENTED
    assert vasp.capability("zfs").status is (
        BackendCapabilityStatus.PREPARED_UNSUPPORTED
    )
    assert orca.capability("efg").status is BackendCapabilityStatus.IMPLEMENTED
    assert orca.capability("hyperfine").status is (
        BackendCapabilityStatus.PREPARED_UNSUPPORTED
    )
    assert qe.capability("zfs").status is (
        BackendCapabilityStatus.PREPARED_UNSUPPORTED
    )
    assert vasp.capability("efg").retained_output_requirements
    assert qe.capability("zfs").independent_reference_requirements


@pytest.mark.unit
@pytest.mark.parametrize("backend", [VASPBackend(), ORCABackend()])
def test_prepared_only_targets_fail_before_writing(backend, tmp_path: Path) -> None:
    target = "zfs" if isinstance(backend, VASPBackend) else "hyperfine"

    with pytest.raises(DFTConfigError, match="prepared_unsupported"):
        backend.prepare_calculation(
            _periodic_structure()
            if isinstance(backend, VASPBackend)
            else _orca_structure(),
            0,
            3 if isinstance(backend, VASPBackend) else 2,
            Fidelity.HIGH,
            (target,),
            tmp_path / "blocked",
        )

    assert not (tmp_path / "blocked").exists()


@pytest.mark.unit
def test_parser_fixture_manifest_requires_versioned_provenance_and_references() -> None:
    checksum = "a" * 64
    artifact = ParserFixtureArtifact(
        path="retained/vasp.OUTCAR", sha256=checksum, role="output"
    )
    manifest = ParserFixtureManifest(
        schema_version=1,
        backend="vasp",
        backend_version="reviewed-version-label",
        target="hyperfine",
        outputs=(artifact,),
        independent_references=(
            ParserFixtureArtifact(
                path="reference/tensor.json",
                sha256=checksum,
                role="independent tensor",
            ),
        ),
        provenance={
            "origin": "retained local corpus",
            "authorization": "review required",
            "review_status": "pending",
        },
    )

    assert ParserFixtureManifest.from_dict(manifest.to_dict()) == manifest
    with pytest.raises(DFTConfigError, match="provenance"):
        ParserFixtureManifest.from_dict(
            {**manifest.to_dict(), "provenance": {"origin": "local"}}
        )
    with pytest.raises(DFTConfigError, match="schema_version"):
        ParserFixtureManifest.from_dict(
            {**manifest.to_dict(), "schema_version": 2}
        )
    invalid_manifests = [
        {**manifest.to_dict(), "schema_version": True},
        {**manifest.to_dict(), "backend": 7},
        {
            **manifest.to_dict(),
            "provenance": {**manifest.provenance, "origin": None},
        },
        {
            **manifest.to_dict(),
            "outputs": [{**manifest.outputs[0].to_dict(), "path": False}],
        },
    ]
    for invalid in invalid_manifests:
        with pytest.raises(DFTConfigError, match="manifest|artifact"):
            ParserFixtureManifest.from_dict(invalid)


@pytest.mark.unit
def test_vasp_parser_rejects_duplicate_mismatched_and_wrong_species_blocks(
    tmp_path: Path,
) -> None:
    fixture_path = _copy_fixture(tmp_path, "vasp_OUTCAR.txt", "OUTCAR")
    fixture = fixture_path.read_text()
    backend = VASPBackend()
    structure = _periodic_structure()

    fixture_path.write_text(
        fixture + "\nEFG tensor table (V/Angstrom^2)\n"
        " ion Vxx Vyy Vzz Vxy Vxz Vyz\n"
        " 1 0 0 0 0 0 0\n"
    )
    with pytest.raises(DFTParseError, match="duplicate blocks"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    fixture_path.write_text(
        fixture.replace(" 1    0.000000   0.000000", " 2    0.000000   0.000000", 1)
    )
    with pytest.raises(DFTParseError, match="atom sets do not match"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    fixture_path.write_text(fixture)
    (tmp_path / "spinham_ml_calculation.json").write_text(
        json.dumps(
            {
                "manifest_version": 1,
                "backend": "vasp",
                "targets": ["efg"],
                "target_contracts": {
                    "efg": "canonical-cartesian-V-per-m2",
                },
                "source_indices": [0],
                "output_atomic_numbers": [7],
            }
        )
    )
    with pytest.raises(DFTParseError, match="species-order mismatch"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    fixture_path.write_text(fixture)
    (tmp_path / "spinham_ml_calculation.json").unlink()
    two_atom_structure = StructureData(
        structure_id="contract-two-atom",
        atomic_numbers=np.array([6, 7], dtype=np.int64),
        positions=np.zeros((2, 3)),
        cell=np.eye(3) * 10.0,
        is_periodic=True,
        charge=0,
        spin_multiplicity=4,
        defect_center=np.zeros(3),
    )
    with pytest.raises(DFTParseError, match="cover every output ion"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, two_atom_structure)


@pytest.mark.unit
def test_parsers_reject_unit_contract_mismatches(tmp_path: Path) -> None:
    _copy_fixture(tmp_path, "vasp_OUTCAR.txt", "OUTCAR")
    (tmp_path / "spinham_ml_calculation.json").write_text(
        json.dumps(
            {
                "manifest_version": 1,
                "backend": "vasp",
                "targets": ["efg"],
                "target_contracts": {"efg": "V-per-angstrom2"},
                "source_indices": [0],
                "output_atomic_numbers": [6],
            }
        )
    )
    with pytest.raises(DFTParseError, match="unit/convention mismatch"):
        VASPBackend().parse_outputs(
            tmp_path, Fidelity.HIGH, _periodic_structure()
        )


@pytest.mark.unit
def test_orca_parser_rejects_truncated_duplicate_nonfinite_and_mapping_errors(
    tmp_path: Path,
) -> None:
    backend = ORCABackend()
    structure = _orca_structure()
    metadata = {
        "manifest_version": 1,
        "backend": "orca",
        "targets": ["efg"],
        "target_contracts": {"efg": "canonical-cartesian-V-per-m2"},
        "source_atom_indices": [0],
        "output_atomic_numbers": [6],
    }
    (tmp_path / "spinham_ml_calculation.json").write_text(json.dumps(metadata))
    output = tmp_path / "orca.out"

    output.write_text(
        "Nucleus 0\nEFG\n1 0 0\n0 1 0\n"
    )
    with pytest.raises(DFTParseError, match="truncated EFG"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    valid = (
        "Nucleus 0\nEFG\n"
        "1 0 0\n0 1 0\n0 0 -2\n"
    )
    output.write_text(valid + valid)
    with pytest.raises(DFTParseError, match="duplicate EFG output"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    output.write_text(valid.replace("0 1 0", "0 nan 0"))
    with pytest.raises(DFTParseError, match="non-finite"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)

    output.write_text(valid)
    (tmp_path / "spinham_ml_calculation.json").write_text(
        json.dumps(
            {
                **metadata,
                "source_atom_indices": [0, 0],
                "output_atomic_numbers": [6, 6],
            }
        )
    )
    with pytest.raises(DFTParseError, match="unique atoms"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)


@pytest.mark.unit
def test_qe_prepares_only_blocked_offline_layout_and_cleans_for_retry(
    tmp_path: Path,
) -> None:
    probes: list[str] = []
    backend = _qe_backend(tool_probe=lambda command: probes.append(command) or True)
    work_dir = tmp_path / "qe"

    result = backend.prepare_calculation(
        _periodic_structure(),
        0,
        3,
        Fidelity.HIGH,
        ("hyperfine", "efg", "zfs"),
        work_dir,
    )

    assert result == work_dir
    assert {"pw.x", "gipaw.x", "pyzfs"}.issubset(probes)
    metadata = json.loads((work_dir / "spinham_ml_calculation.json").read_text())
    commands = json.loads((work_dir / "commands.json").read_text())
    assert metadata["offline_plan"] is True
    assert metadata["execution"] == "blocked"
    assert metadata["provenance"]["parser_status"] == "blocked"
    assert commands["execution"] == "blocked"
    assert all(command["execution"] == "blocked" for command in commands["commands"])
    with pytest.raises(DFTConfigError, match="not empty"):
        backend.prepare_calculation(
            _periodic_structure(),
            0,
            3,
            Fidelity.HIGH,
            ("efg",),
            work_dir,
        )

    backend.cleanup_generated_layout(work_dir)
    assert not work_dir.exists()
    assert backend.prepare_calculation(
        _periodic_structure(),
        0,
        3,
        Fidelity.HIGH,
        ("efg",),
        work_dir,
    ).is_dir()
    (work_dir / ".commands.json.tmp").write_text("{")
    backend.cleanup_generated_layout(work_dir)
    assert not work_dir.exists()

    unsafe_dir = tmp_path / "not-a-qe-plan"
    unsafe_dir.mkdir()
    (unsafe_dir / "spinham_ml_calculation.json").write_text(
        '{"backend": "vasp", "execution": "complete"}'
    )
    sentinel = unsafe_dir / "pw.scf.in"
    sentinel.write_text("keep")
    with pytest.raises(DFTConfigError, match="does not identify a blocked QE plan"):
        backend.cleanup_generated_layout(unsafe_dir)
    assert sentinel.exists()


@pytest.mark.unit
def test_qe_fails_closed_for_missing_tools_pseudos_scheduler_and_parser(
    tmp_path: Path,
) -> None:
    structure = _periodic_structure()
    with pytest.raises(DFTConfigError, match="pw.x.*unavailable"):
        _qe_backend(tool_probe=lambda command: command != "pw.x").prepare_calculation(
            structure, 0, 3, Fidelity.HIGH, ("efg",), tmp_path / "missing-tool"
        )
    assert not (tmp_path / "missing-tool").exists()

    with pytest.raises(DFTConfigError, match="GIPAW-incompatible"):
        _qe_backend(gipaw_compatible=False).prepare_calculation(
            structure, 0, 3, Fidelity.HIGH, ("efg",), tmp_path / "bad-pseudo"
        )
    with pytest.raises(DFTConfigError, match="pseudopotential files.*unavailable"):
        _qe_backend(
            pseudopotential_probe=lambda path: False,
        ).prepare_calculation(
            structure, 0, 3, Fidelity.HIGH, (), tmp_path / "missing-pseudo"
        )
    with pytest.raises(DFTConfigError, match="MPI launcher"):
        _qe_backend(
            tool_probe=lambda command: command != "mock-mpi",
            mpi_command=("mock-mpi", "-n", "1"),
        ).prepare_calculation(
            structure, 0, 3, Fidelity.HIGH, (), tmp_path / "bad-mpi"
        )
    with pytest.raises(DFTConfigError, match="scheduler"):
        _qe_backend(
            scheduler="dry-run",
            scheduler_probe=lambda: False,
        ).prepare_calculation(
            structure, 0, 3, Fidelity.HIGH, (), tmp_path / "bad-scheduler"
        )

    backend = _qe_backend()
    with pytest.raises(DFTParseError, match="QE parsing is blocked"):
        backend.parse_outputs(tmp_path, Fidelity.HIGH, structure)
    assert Source.QE.value == "qe"
