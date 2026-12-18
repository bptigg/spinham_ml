"""NV- record builder tests (M6a): fixture lock graph and run root under tmp."""

from __future__ import annotations

import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from spinham_ml.data import RecordStore
from spinham_ml.dft_backends import qe_nv_records as records
from spinham_ml.dft_backends.qe_nv_records import (
    DssResult,
    NVRecordError,
    build_nv_record,
    write_nv_record_file,
)
from spinham_ml.dft_backends.qe_protocol import decimal_string
from spinham_ml.physics import EFG_AU_TO_V_PER_M2, nv_frame_matrix
from spinham_ml.schema import SpinHamRecord
from tests.nv_record_fixture import (
    EFG,
    G_N,
    HYPERFINE,
    N_FERMI,
    N_T_DIP,
    PROTOCOL_PATH,
    REP,
    SCF,
    ZFS,
    World,
    make_world,
)


def _build(
    world: World,
    stage: str = "A",
    *,
    dss: DssResult | None | str = "default",
    **kw: Any,
) -> SpinHamRecord:
    resolved = world.dss() if isinstance(dss, str) else dss
    return build_nv_record(
        PROTOCOL_PATH, world.lock_dir, world.root, stage=stage, dss=resolved, **kw
    )


def _code(world: World, stage: str = "A", **kw: Any) -> str:
    with pytest.raises(NVRecordError) as caught:
        _build(world, stage, **kw)
    return caught.value.code


@pytest.fixture(scope="module")
def good(tmp_path_factory: pytest.TempPathFactory) -> tuple[World, SpinHamRecord]:
    world = make_world(tmp_path_factory.mktemp("good"))
    return world, _build(world)


@pytest.fixture()
def world(tmp_path: Path) -> World:
    return make_world(tmp_path)


# -- stage A happy path ---------------------------------------------------


def test_stage_a_record_fields(good: tuple[World, SpinHamRecord]) -> None:
    world, record = good
    assert record.fidelity.value == "low" and record.source.value == "qe"
    assert record.atomic_numbers.shape == (511,)
    assert int((record.atomic_numbers == 7).sum()) == 1
    assert record.charge == -1 and record.spin_multiplicity == 3
    assert record.zfs_D_matrix is None and not record.mask_zfs
    assert record.mask_zfs_ss and record.zfs_D_ss is not None
    assert record.mask_hyperfine and record.mask_efg and not record.mask_strain
    assert record.spin_strain_M is None
    assert record.mass_numbers[0] == 14 and not record.mass_numbers[1:].any()
    for mask in (record.mask_hyperfine_atoms, record.mask_efg_atoms):
        assert mask[0] and mask.sum() == 1
    expected = (N_FERMI[3] * np.eye(3) + N_T_DIP) / G_N
    np.testing.assert_allclose(record.hyperfine_elec[0], expected, rtol=1e-12)
    assert not record.hyperfine_elec[1:].any() and not record.efg_V_matrix[1:].any()
    half = -0.15 * EFG_AU_TO_V_PER_M2
    np.testing.assert_allclose(
        record.efg_V_matrix[0],
        np.array([[0, half, half], [half, 0, half], [half, half, 0]]),
        atol=1e-6 * EFG_AU_TO_V_PER_M2,
    )
    np.testing.assert_allclose(np.trace(record.efg_V_matrix[0]), 0.0, atol=1e-6)
    assert record.provenance["record_stage"] == "A"
    assert record.provenance["corpus_type"] == "reference_validation_pilot"
    assert record.provenance["reference_geometry_source"] == "label_run_input"
    assert record.provenance["efg_sign_convention"] == "gipaw_as_printed_unverified"
    assert record.structure_id == "diamond-NV-1.n4." + world.reference_id
    assert record.provenance["codes"].endswith("pyzfs 0.0-fixture")
    assert all(isinstance(v, str) for v in record.provenance.values())
    assert "lock_s7b_sha256" not in record.provenance


def test_rep_runs_are_never_read(good: tuple[World, SpinHamRecord]) -> None:
    world, _record = good
    assert REP in world.s4_evidence  # cited, with garbage output and another geometry


def test_stage_a_round_trips_through_hdf5_store_and_dataset(
    good: tuple[World, SpinHamRecord], tmp_path: Path
) -> None:
    _world, record = good
    path = write_nv_record_file(record, tmp_path / "nv_pilot_record.h5")
    assert SpinHamRecord.from_hdf5(path).equivalent(record)
    store = RecordStore(tmp_path / "store.h5")
    store.append(record)
    assert store.get(record.record_id).equivalent(record)
    torch = pytest.importorskip("torch")
    from spinham_ml.data import SpinHamDataset

    item = SpinHamDataset([record])[0]
    assert tuple(item["zfs_D_ss"].shape) == (3, 3)
    assert bool(item["mask_zfs_ss"]) and not bool(item["mask_zfs"])
    assert item["corpus_type"] == "reference_validation_pilot"
    assert int(item["mask_efg_atoms"].sum()) == 1
    assert torch.isfinite(item["efg_V_matrix"]).all()


def test_defect_center_vacancy_at_origin_minimum_image(tmp_path: Path) -> None:
    world = make_world(tmp_path, perturb=False)
    record = _build(world)
    length = float(world.lattice[0, 0])
    centre = record.defect_center
    assert np.all(centre >= 0.0) and np.all(centre < length)
    # Hand-computed: the four neighbours of an ideal vacancy at the origin have
    # offsets (+-1,+-1,+-1)*a0/4 summing to zero, so the centroid is the origin,
    # which the wrap maps to a point at (or a rounding error below) a cell corner.
    wrapped = centre - length * np.round(centre / length)
    np.testing.assert_allclose(wrapped, 0.0, atol=1e-9)


# -- reference geometry (C3) ------------------------------------------------


def test_relax_output_geometry_is_used_and_must_agree(tmp_path: Path) -> None:
    world = make_world(tmp_path, relaxed_output=True)
    assert _build(world).provenance["reference_geometry_source"] == "relax_output"


def test_relaxed_geometry_with_wrong_hash_is_e05(tmp_path: Path) -> None:
    world = make_world(tmp_path, relaxed_output=True)
    other = world.unrelaxed
    run = next((world.root / "runs").glob("*/S4.n4.relax.relax.base"))
    (run / "relaxed_geometry.json").write_text(
        __import__("json").dumps(other), encoding="utf-8"
    )
    world.mutate_file(
        "S4.n4.relax.relax.base", "relaxed_geometry.json", lambda text: text
    )
    assert _code(world) == "E05"


# -- stage B and replacement ----------------------------------------------


def test_stage_b_record_and_replacement_rules(
    good: tuple[World, SpinHamRecord], tmp_path: Path
) -> None:
    world, record_a = good
    world.write_s7b()
    record_b = _build(world, "B")
    assert record_b.mask_strain and record_b.spin_strain_M.shape == (3, 3, 3, 3)
    prov = record_b.provenance
    assert prov["record_stage"] == "B"
    assert prov["strain_overall_verdict"] == "pass_size_not_assessed"
    assert prov["strain_size_uncertainty_h41"] == "not_assessed"
    assert prov["strain_size_uncertainty_h43"] == "assessed"
    assert prov["calculation_id"].count(":") == 3
    assert record_b.record_id != record_a.record_id

    path = tmp_path / "nv_pilot_record.h5"
    write_nv_record_file(record_a, path)
    write_nv_record_file(record_b, path)  # B replaces A
    assert SpinHamRecord.from_hdf5(path).provenance["record_stage"] == "B"
    before = path.read_bytes()
    with pytest.raises(NVRecordError) as caught:
        write_nv_record_file(record_a, path)  # B is never replaced by A
    assert caught.value.code == "E24"
    assert path.read_bytes() == before
    write_nv_record_file(record_b, path)  # identical rebuild is a no-op


def test_replacement_with_different_geometry_refuses(
    good: tuple[World, SpinHamRecord], tmp_path: Path
) -> None:
    _world, record = good
    path = tmp_path / "nv_pilot_record.h5"
    other = SpinHamRecord.from_numpy_dict(
        {
            **record.to_numpy_dict(),
            "provenance": {**record.provenance, "geometry_id": "f" * 64},
        }
    )
    write_nv_record_file(other, path)
    with pytest.raises(NVRecordError) as caught:
        write_nv_record_file(record, path)
    assert caught.value.code == "E24"
    path.write_bytes(b"not hdf5")
    with pytest.raises(NVRecordError) as caught:
        write_nv_record_file(record, path)
    assert caught.value.code == "E24"


def test_different_stage_a_record_cannot_replace_stage_a(
    good: tuple[World, SpinHamRecord], tmp_path: Path
) -> None:
    _world, record = good
    path = tmp_path / "nv_pilot_record.h5"
    write_nv_record_file(record, path)
    changed = record.to_numpy_dict()
    changed["provenance"] = {**record.provenance, "hyperfine_core_relax_mhz_N": "9.0"}
    with pytest.raises(NVRecordError) as caught:
        write_nv_record_file(SpinHamRecord.from_numpy_dict(changed), path)
    assert caught.value.code == "E24"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    (({"scale": 1.5}, "E24"), ({"size": False}, "E24")),
)
def test_stage_b_refuses_failing_or_inconclusive_verdict(
    world: World, kwargs: dict[str, Any], code: str
) -> None:
    world.write_s7b(**kwargs)
    assert _code(world, "B") == code


def test_stage_b_zero_strain_geometry_must_match_reference(world: World) -> None:
    world.write_s7b(zero_geometry_id="e" * 64)
    assert _code(world, "B") == "E07"


def test_stage_b_corrupt_report_is_e02(world: World) -> None:
    world.write_s7b(corrupt_report=True)
    assert _code(world, "B") == "E02"


def test_stage_b_needs_lock_s7b_e01(world: World) -> None:
    assert _code(world, "B") == "E01"


# -- one test per refusal code ----------------------------------------------


def test_e01_missing_lock(world: World) -> None:
    (world.lock_dir / "LOCK-S5.json").unlink()
    assert _code(world) == "E01"


def test_e02_lock_graph_failure(world: World) -> None:
    (world.lock_dir / "LOCK-S2S3.sha256").write_text("0" * 64 + "\n", encoding="utf-8")
    assert _code(world) == "E02"


def test_e03_lock_not_locked(tmp_path: Path) -> None:
    world = make_world(tmp_path)
    world.extras["LOCK-S1.relax"] = {"verdict": "relax_not_converged"}
    world.write_locks()
    assert _code(world) == "E03"


def test_e04_protocol_hash_mismatch(world: World) -> None:
    world.extras["LOCK-S4"] = {"protocol_yaml_sha256": "1" * 64}
    world.write_locks()
    assert _code(world) == "E04"


def test_e05_reference_geometry_not_unique_or_absent(world: World) -> None:
    world.extras["LOCK-S4"] = {"geometries": []}
    world.write_locks()
    assert _code(world) == "E05"


def test_e06_label_run_not_cited(world: World) -> None:
    world.write_locks(s4_evidence=[n for n in world.s4_evidence if n != HYPERFINE])
    assert _code(world) == "E06"


def test_e06_run_file_differs_from_sums(world: World) -> None:
    run = next((world.root / "runs").glob(f"*/{EFG}"))
    (run / "efg.magres").write_text("tampered\n", encoding="utf-8")
    assert _code(world) == "E06"


def test_e06_required_output_not_sealed(world: World) -> None:
    run = next((world.root / "runs").glob(f"*/{EFG}"))
    (run / "SHA256SUMS").write_text(
        "".join(
            line + "\n"
            for line in (run / "SHA256SUMS").read_text().splitlines()
            if not line.endswith("efg.magres")
        ),
        encoding="utf-8",
    )
    world.run_hashes[EFG] = {
        **world.run_hashes[EFG],
        "sums_sha256": __import__("hashlib")
        .sha256((run / "SHA256SUMS").read_bytes())
        .hexdigest(),
    }
    world.write_locks()
    assert _code(world) == "E06"


def test_e06_evidence_hash_differs(world: World) -> None:
    world.run_hashes[EFG] = {**world.run_hashes[EFG], "sums_sha256": "2" * 64}
    world.write_locks()
    assert _code(world) == "E06"


def test_e07_label_run_geometry_differs(tmp_path: Path) -> None:
    world = make_world(tmp_path)
    shutil.rmtree(next((world.root / "runs").glob(f"*/{EFG}")))
    world.make_run(
        EFG,
        "S4.n4.gipaw",
        input_kind="gipaw",
        job="efg",
        geometry=world.unrelaxed,
        files={"gipaw.in.out": "x\n", "efg.magres": "x\n"},
    )
    world.write_locks()
    assert _code(world) == "E07"


def test_e07_s5_run_geometry_differs(tmp_path: Path) -> None:
    world = make_world(tmp_path)
    shutil.rmtree(next((world.root / "runs").glob(f"*/{ZFS}")))
    world.make_run(ZFS, "S5.n4", input_kind="state", geometry=world.unrelaxed)
    world.write_locks()
    assert _code(world) == "E07"


def test_e08_scf_xml_atom_order(world: World) -> None:
    world.mutate_file(
        SCF,
        "pw.xml",
        lambda t: t.replace('name="N" index="1"', 'name="C" index="1"', 1),
    )
    assert _code(world) == "E08"


def test_e08_gipaw_log_order(world: World) -> None:
    world.mutate_file(
        HYPERFINE,
        "gipaw.in.out",
        lambda t: t.replace("     C     2 ", "     C     9 "),
    )
    assert _code(world) == "E08"


def test_e09_scf_xml_positions_differ(world: World) -> None:
    def shift(text: str) -> str:
        tag = '<atom name="C" index="2">'
        start = text.index(tag) + len(tag)
        end = text.index("  ", start)
        value = float(text[start:end])
        return text[:start] + f"{value + 1e-4:.15E}" + text[end:]

    world.mutate_file(SCF, "pw.xml", shift)
    assert _code(world) == "E09"


def test_e10_charge_and_magnetization(tmp_path: Path) -> None:
    assert _code(make_world(tmp_path / "a", scf_kwargs={"charge": 0.0})) == "E10"
    assert _code(make_world(tmp_path / "b", scf_kwargs={"total": 1.5})) == "E10"
    assert (
        _code(make_world(tmp_path / "c", scf_kwargs={"tot_magnetization": 1.0}))
        == "E10"
    )


@pytest.mark.parametrize(
    ("code", "run", "filename", "old", "new"),
    (
        ("E11", HYPERFINE, "gipaw.in.out", "    hfi_output_unit = 'MHz'\n", ""),
        (
            "E12",
            HYPERFINE,
            "gipaw.in.out",
            "total dipolar (symmetrized)",
            "total dipolar",
        ),
        ("E13", HYPERFINE, "gipaw.in.out", "640.895385", "641.000000"),
        (
            "E15",
            HYPERFINE,
            "gipaw.in.out",
            "hfi_nuclear_g_factor(1) = 0.403761",
            "hfi_nuclear_g_factor(1) = 0.403900",
        ),
        ("E11", EFG, "efg.magres", "units efg au", "units efg Ha"),
        ("E18", EFG, "efg.magres", "-0.1500", "-0.1600"),
        ("E20", EFG, "gipaw.in.out", "Q=        20.4400", "Q=        21.4400"),
    ),
)
def test_gipaw_codes_propagate(
    world: World, code: str, run: str, filename: str, old: str, new: str
) -> None:
    world.mutate_file(run, filename, lambda t: t.replace(old, new, 1))
    assert _code(world) == code


def test_e14_t_dip_traceless(world: World) -> None:
    # raise the (1,1) component of the N tensor by 5e-5 MHz
    world.mutate_file(
        HYPERFINE,
        "gipaw.in.out",
        lambda t: t.replace("-1.250000", "-1.249950", 1),
    )
    assert _code(world) == "E14"


def test_e19_efg_not_symmetric(world: World) -> None:
    world.mutate_file(
        EFG,
        "gipaw.in.out",
        lambda t: t.replace("-0.150000", "-0.150050", 1),
    )
    assert _code(world) == "E19"


def test_e16_isotope_table_missing_or_pending(world: World, tmp_path: Path) -> None:
    assert _code(world, isotope_path=tmp_path / "absent.yaml") == "E16"
    pending = tmp_path / "pending.yaml"
    pending.write_text(
        "schema_version: 1\nstatus: pending_tier_h_validation\n", encoding="utf-8"
    )
    assert _code(world, isotope_path=pending) == "E16"


def test_e17_isotope_binding_and_counts(tmp_path: Path) -> None:
    def wrong_mass(geometry: dict[str, Any]) -> None:
        geometry["atoms"][5]["mass_number"] = 12

    assert _code(make_world(tmp_path / "a", mutate=wrong_mass)) == "E17"

    def second_nitrogen(geometry: dict[str, Any]) -> None:
        geometry["atoms"][5]["element"] = "N"
        geometry["atoms"][5]["mass_number"] = 14

    assert _code(make_world(tmp_path / "b", mutate=second_nitrogen)) == "E17"


def test_e21_real_build_without_pyzfs_refuses(world: World) -> None:
    assert _code(world, dss=None) == "E21"


@pytest.mark.parametrize(
    "overrides",
    ({"frame": "bogus"}, {"floor": None}, {"floor": 0.0}, {"units": "cm-1"}),
)
def test_e21_dss_evidence_gaps(world: World, overrides: dict[str, Any]) -> None:
    frame = overrides.get("frame", "cell")
    dss = world.dss(
        frame="cell", **{k: v for k, v in overrides.items() if k != "frame"}
    )
    if frame == "bogus":
        dss = DssResult(
            dss.d_ss,
            "bogus",
            dss.units,
            dss.printed_precision_floor_mhz,
            dss.run_name,
            dss.provenance,
        )
    assert _code(world, dss=dss) == "E21"


def test_e22_axis_check_cell_and_nv_frames_and_double_rotation(world: World) -> None:
    _build(world, dss=world.dss(frame="cell"))
    _build(world, dss=world.dss(frame="nv"))
    cell_tensor = world.dss(frame="cell")
    # a cell-frame tensor declared "nv" is rotated twice and must fail
    doubled = DssResult(
        cell_tensor.d_ss, "nv", "MHz", 1e-4, ZFS, {"pyzfs_version": "x"}
    )
    assert _code(world, dss=doubled) == "E22"
    # an nv-frame tensor declared "cell" is not rotated at all and must fail
    nv_tensor = world.dss(frame="nv")
    missing = DssResult(
        nv_tensor.d_ss, "cell", "MHz", 1e-4, ZFS, {"pyzfs_version": "x"}
    )
    assert _code(world, dss=missing) == "E22"
    # the rotation is exactly the NV frame matrix
    rotation = nv_frame_matrix()
    np.testing.assert_allclose(
        _build(world, dss=world.dss(frame="nv")).zfs_D_ss,
        rotation @ nv_tensor.d_ss @ rotation.T,
        atol=1e-9,
    )


def test_e22_projection_exceeds_bound(world: World) -> None:
    good = world.dss()
    bad = DssResult(
        good.d_ss + 0.5 * np.eye(3), "cell", "MHz", 1e-4, ZFS, {"pyzfs_version": "x"}
    )
    assert _code(world, dss=bad) == "E22"
    skew = good.d_ss.copy()
    skew[0, 1] += 1.0
    bad = DssResult(skew, "cell", "MHz", 1e-4, ZFS, {"pyzfs_version": "x"})
    assert _code(world, dss=bad) == "E22"


def test_e22_s5_run_must_be_a_primary_zfs_run(world: World) -> None:
    dss = world.dss(run_name=SCF)
    with pytest.raises(NVRecordError) as caught:
        _build(world, dss=dss)
    assert caught.value.code == "E06"


def test_e23_vacancy_neighbours(tmp_path: Path) -> None:
    def lose_neighbour(geometry: dict[str, Any]) -> None:
        for atom in geometry["atoms"][1:]:
            if atom["element"] == "C":
                x, y, z = (float(c) for c in atom["position_crystal"])
                # a carbon whose minimum-image distance from the origin is the bond
                if (
                    min(x, 1 - x) < 0.07
                    and min(y, 1 - y) < 0.07
                    and min(z, 1 - z) < 0.07
                ):
                    atom["position_crystal"] = ["0.5", "0.5", "0.5"]
                    return

    assert _code(make_world(tmp_path / "a", mutate=lose_neighbour)) == "E23"

    def drift(geometry: dict[str, Any]) -> None:
        length = 14.268
        shift = 0.25 / length
        for atom in geometry["atoms"]:
            x, y, z = (float(c) for c in atom["position_crystal"])
            near = [min(v, 1 - v) < 0.07 for v in (x, y, z)]
            if atom["index"] == 0 or all(near):
                atom["position_crystal"] = [
                    decimal_string(
                        Decimal(atom["position_crystal"][0]) + Decimal(repr(shift))
                    ),
                    atom["position_crystal"][1],
                    atom["position_crystal"][2],
                ]

    with pytest.raises(NVRecordError) as caught:
        _build(make_world(tmp_path / "b", mutate=drift))
    assert caught.value.code == "E23" and "from the origin" in caught.value.detail


def test_e25_missing_provenance(world: World, tmp_path: Path) -> None:
    assert _code(world, dss=world.dss(provenance={})) == "E25"
    assert _code(world, species_pins_path=tmp_path / "absent.yaml") == "E25"


def test_e26_non_finite_tensor(world: World) -> None:
    dss = world.dss()
    bad = DssResult(
        np.full((3, 3), np.nan), "cell", "MHz", 1e-4, ZFS, {"pyzfs_version": "x"}
    )
    assert dss is not bad
    assert _code(world, dss=bad) == "E26"


def test_e27_constructor_backstop(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from spinham_ml.schema import SchemaValidationError

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise SchemaValidationError("simulated rule the contract does not mirror")

    monkeypatch.setattr(records, "SpinHamRecord", refuse)
    with pytest.raises(NVRecordError) as caught:
        _build(world)
    assert caught.value.code == "E27"
    assert "diamond-NV-1.n4." in caught.value.input


def test_invalid_stage_is_a_programming_error(world: World) -> None:
    with pytest.raises(ValueError):
        build_nv_record(PROTOCOL_PATH, world.lock_dir, world.root, stage="C")
