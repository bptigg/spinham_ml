"""Offline tests for the NV- pilot protocol tooling (Tier M items 1, 2, 4, 8)."""

from __future__ import annotations

import copy
import math
from decimal import Decimal
from pathlib import Path

import pytest

from spinham_ml.dft_backends import nv_spin_strain as ss
from spinham_ml.dft_backends import qe_nv_render as render
from spinham_ml.dft_backends import qe_protocol as qp

PROTOCOL = Path(__file__).resolve().parents[1] / "configs" / "qe_nv_pilot_protocol.yaml"
PINS = {"C": {"file": "C.upf"}, "N": {"file": "N.upf"}}
H64 = "a" * 64


@pytest.fixture(scope="module")
def protocol() -> qp.Protocol:
    return qp.load_protocol(PROTOCOL)


# -- canonical JSON ----------------------------------------------------------


def test_canonical_json_golden_bytes():
    value = {"b": [1, "x"], "a": {"z": True, "y": "0.5"}}
    assert qp.canonical_json(value) == b'{"a":{"y":"0.5","z":true},"b":[1,"x"]}'
    assert qp.canonical_sha256({}) == (
        "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    )


@pytest.mark.parametrize("bad", [None, 1.5, float("nan"), {"a": None}, [0.1], {1: 2}])
def test_canonical_json_rejects_null_float_and_bad_keys(bad):
    with pytest.raises(qp.ProtocolError):
        qp.canonical_json(bad)


@pytest.mark.parametrize("good", ["0", "1", "-3", "0.25", "-0.5", "10.001"])
def test_decimal_string_accepts(good):
    assert qp.is_decimal_string(good)


@pytest.mark.parametrize(
    "bad", ["-0", "00", "1.0", "1e-3", "0.250", "+1", "1\n", "", ".5"]
)
def test_decimal_string_rejects(bad):
    assert not qp.is_decimal_string(bad)


def test_decimal_string_rounds_half_even_and_strips():
    assert qp.decimal_string(Decimal("0.2500000004")) == "0.25"
    assert qp.decimal_string(Decimal("-0.0000000001")) == "0"
    assert qp.decimal_string(Decimal("0.0000000025")) == "0.000000002"
    assert qp.decimal_string(Decimal("0.0000000035")) == "0.000000004"
    assert qp.decimal_string(7) == "7"


# -- loader ------------------------------------------------------------------


def test_loader_reads_accepted_protocol(protocol):
    assert protocol.status == qp.RENDERABLE_STATUS
    assert len(protocol.yaml_sha256) == 64


def test_loader_refuses_wrong_status_unknown_key_and_data_slot(tmp_path, protocol):
    import yaml

    data = copy.deepcopy(dict(protocol.data))
    data["status"] = "tier_h_proposed"
    path = tmp_path / "p.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(qp.ProtocolRefusal, match="status"):
        qp.load_protocol(path)
    qp.load_protocol(path, require_renderable=False)
    data["status"] = qp.RENDERABLE_STATUS
    data["surprise"] = 1
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(qp.ProtocolError, match="unknown top-level"):
        qp.load_protocol(path)
    with pytest.raises(
        qp.ProtocolRefusal, match="defect_level_lowdin_weight_threshold"
    ):
        protocol.get(
            "state_check.unstrained_criteria.defect_level_lowdin_weight_threshold"
        )
    with pytest.raises(qp.ProtocolRefusal, match="no.such.field"):
        protocol.get("no.such.field")


# -- lock records and matrix object -----------------------------------------


def _lock(name="LOCK-S0.A"):
    return {
        "schema_version": 1,
        "record": qp.LOCK_RECORD,
        "lock_name": name,
        "protocol_record": qp.PROTOCOL_RECORD,
        "protocol_yaml_sha256": H64,
        "prerequisites": [],
        "locked_values": {"ecutwfc": {"value": 65, "unit": "Ry"}},
        "geometries": [],
        "evidence": [],
        "lock_rule_report_sha256": H64,
        "state_check_outcomes": [],
        "decided_by": "Tier H",
        "decision_date": "2026-12-17",
        "verdict": "locked",
    }


def test_lock_record_valid_and_digest_checked():
    record = _lock()
    digest = qp.validate_lock_record(record)
    qp.verify_lock(record, digest)
    with pytest.raises(qp.ProtocolError, match="mismatch"):
        qp.verify_lock(record, "b" * 64)
    record["locked_values"]["ecutwfc"]["value"] = 70
    with pytest.raises(qp.ProtocolError, match="mismatch"):
        qp.verify_lock(record, digest)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda r: r.update(extra=1), "unknown field"),
        (lambda r: r.pop("verdict"), "missing field"),
        (lambda r: r.update(decided_by="Tier M"), "decided_by"),
        (lambda r: r.update(verdict="relax_not_converged"), "relax_not_converged"),
        (lambda r: r.update(decision_date="17-12-2026"), "decision_date"),
        (
            lambda r: r.update(locked_values={"k": {"value": 0.5, "unit": "x"}}),
            "decimal",
        ),
        (
            lambda r: r.update(
                prerequisites=[
                    {"lock_name": "LOCK-S1", "lock_sha256": H64},
                    {"lock_name": "LOCK-S0", "lock_sha256": H64},
                ]
            ),
            "sorted",
        ),
    ],
)
def test_lock_record_refusals(mutate, message):
    record = _lock()
    mutate(record)
    with pytest.raises(qp.ProtocolError, match=message):
        qp.validate_lock_record(record)


def test_lock_record_protocol_identity_checked(protocol):
    with pytest.raises(qp.ProtocolError, match="protocol_yaml_sha256"):
        qp.validate_lock_record(_lock(), protocol)


def _matrix():
    return {
        "schema_version": 1,
        "protocol_record": qp.PROTOCOL_RECORD,
        "protocol_yaml_sha256": H64,
        "stage_plan_sha256": H64,
        "stage": "S2.ecutwfc",
        "prerequisites": [{"lock_name": "LOCK-S1", "lock_sha256": H64}],
        "runs": [
            {
                "name": "S2.ecutwfc.scf.ecutwfc65",
                "geometry_id": H64,
                "supercell_n": 2,
                "rendered_inputs": {"pw.in": H64},
                "upf_sha256": {"C": H64},
                "executables": {"pw_x": {"path": "/opt/qe/pw.x", "sha256": H64}},
                "resources": {
                    "mpi_ranks": 4,
                    "omp_threads": 1,
                    "scratch_dir": "/scratch/x",
                    "wall_time_seconds": 3600,
                },
            }
        ],
    }


def test_matrix_object_valid_and_closed():
    digest = qp.validate_matrix_object(_matrix())
    assert len(digest) == 64
    for mutate, message in [
        (lambda m: m.update(extra=1), "unknown field"),
        (lambda m: m["runs"][0].pop("resources"), "missing field"),
        (lambda m: m["runs"][0]["resources"].pop("mpi_ranks"), "missing field"),
        (lambda m: m["runs"][0]["executables"].update(foo={}), "unknown role"),
        (lambda m: m["runs"][0].update(name="S9.x.scf.y"), "does not start with stage"),
        (lambda m: m["runs"].append(copy.deepcopy(m["runs"][0])), "duplicate"),
        (lambda m: m["runs"][0]["resources"].update(scratch_dir="rel/dir"), "absolute"),
    ]:
        matrix = _matrix()
        mutate(matrix)
        with pytest.raises(qp.ProtocolError, match=message):
            qp.validate_matrix_object(matrix)


def test_run_name_parse_rule_does_not_split_on_first_dot():
    assert qp.parse_run_name("S2.ecutwfc", "S2.ecutwfc.scf.ecutwfc65") == (
        "scf",
        "ecutwfc65",
    )
    assert qp.parse_run_name("S4.n2.relax", "S4.n2.relax.relax.n2") == ("relax", "n2")
    for bad in (
        "S2.ecutwfc.scf",
        "S2.ecutwfc.nope.x",
        "S2.ecutwfc.scf.a b",
        "S3.scf.x",
    ):
        with pytest.raises(qp.ProtocolError):
            qp.parse_run_name("S2.ecutwfc", bad)


# -- geometry ----------------------------------------------------------------


@pytest.mark.parametrize("n, atoms", [(2, 63), (3, 215), (4, 511)])
def test_geometry_counts_neighbours_and_order(n, atoms):
    geometry = qp.build_nv_geometry(n, "3.5668", role="G_ref")
    assert len(geometry["atoms"]) == atoms
    assert geometry["atoms"][0]["element"] == "N"
    assert {a["element"] for a in geometry["atoms"][1:]} == {"C"}
    assert [a["index"] for a in geometry["atoms"]] == list(range(atoms))
    defect = qp.nv_defect_info(geometry, "3.5668")
    assert len(defect["vacancy_neighbour_indices"]) == 3
    assert len(defect["nitrogen_neighbour_indices"]) == 3
    assert not set(defect["vacancy_neighbour_indices"]) & set(
        defect["nitrogen_neighbour_indices"]
    )
    assert qp.c3v_bond_spread(geometry, defect) == 0
    assert (
        defect["defect_shell_indices"][0] == 0
        and len(defect["defect_shell_indices"]) == 7
    )


def test_geometry_id_stable_and_detects_mutation():
    a = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    b = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    assert qp.geometry_id(a) == qp.geometry_id(b)
    b["atoms"][5]["position_crystal"][0] = "0.2500001"
    assert qp.geometry_id(a) != qp.geometry_id(b)
    assert qp.geometry_id(a) != qp.geometry_id(
        qp.build_nv_geometry(2, "3.5669", role="G_ref")
    )
    c = copy.deepcopy(a)
    c["atoms"][3]["index"] = 99
    with pytest.raises(qp.ProtocolError, match="index"):
        qp.geometry_id(c)
    d = copy.deepcopy(a)
    d["extra"] = 1
    with pytest.raises(qp.ProtocolError, match="unknown"):
        qp.geometry_id(d)


def test_frame_is_orthonormal_right_handed_and_matches_defect_axis():
    rotation = ss.frame_matrix()
    for i in range(3):
        for j in range(3):
            dot = sum(rotation[k][i] * rotation[k][j] for k in range(3))
            assert dot == pytest.approx(1.0 if i == j else 0.0, abs=1e-12)
    cross = [
        ss.E_Y[1] * ss.E_Z[2] - ss.E_Y[2] * ss.E_Z[1],
        ss.E_Y[2] * ss.E_Z[0] - ss.E_Y[0] * ss.E_Z[2],
        ss.E_Y[0] * ss.E_Z[1] - ss.E_Y[1] * ss.E_Z[0],
    ]
    assert cross == pytest.approx(list(ss.E_X))
    geometry = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    defect = qp.nv_defect_info(geometry, "3.5668")
    assert [float(x) for x in defect["axis_cubic"]] == pytest.approx(
        list(ss.E_Z), abs=1e-9
    )
    # N sits at (a/4, a/4, a/4) from the vacancy: unit(r_N - r_V) is e_z.
    n_pos = geometry["atoms"][0]["position_crystal"]
    assert [float(x) for x in n_pos] == [0.125, 0.125, 0.125]


def test_seeded_perturbation_reproducible_and_linked():
    base = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    first = qp.perturb_geometry(base, 20261216, role="G_seed1")
    again = qp.perturb_geometry(base, 20261216, role="G_seed1")
    other = qp.perturb_geometry(base, 20261217, role="G_seed2")
    assert qp.geometry_id(first) == qp.geometry_id(again) != qp.geometry_id(other)
    assert first["parent_geometry_id"] == qp.geometry_id(base)
    length = 2 * 3.5668
    for old, new in zip(base["atoms"], first["atoms"], strict=False):
        shift = math.sqrt(
            sum(
                ((float(n) - float(o)) * length) ** 2
                for o, n in zip(
                    old["position_crystal"], new["position_crystal"], strict=False
                )
            )
        )
        assert shift == pytest.approx(0.03, abs=1e-6)


# -- renderers -----------------------------------------------------------------


def _keys(text):
    return {line.split("=")[0].strip() for line in text.splitlines() if "=" in line}


def test_s0_input_has_no_forbidden_keys_and_fixed_values(protocol):
    text = render.render_s0_input(
        protocol,
        calculation="vc-relax",
        ecutwfc_ry=45,
        k_grid_n=10,
        pins=PINS,
        pseudo_dir="/p",
        outdir="/o",
        prefix="x",
        title="t",
    )
    assert "tot_charge = 0" in text and "nspin = 1" in text and "ecutrho = 360" in text
    assert (
        "occupations = 'fixed'" in text and "K_POINTS automatic\n10 10 10 0 0 0" in text
    )
    for forbidden in (
        "tot_magnetization",
        "starting_magnetization",
        "nbnd",
        "smearing",
        "input_dft",
        "nosym",
        "spline_ps",
        "K_POINTS gamma",
    ):
        assert forbidden not in text
    assert "cell_dofree = 'all'" in text and "C 12.011 C.upf" in text
    scf = render.render_s0_input(
        protocol,
        calculation="scf",
        ecutwfc_ry=45,
        k_grid_n=10,
        pins=PINS,
        pseudo_dir="/p",
        outdir="/o",
        prefix="x",
        title="t",
        cell_rows_angstrom=[[0, 1.78, 1.78], [1.78, 0, 1.78], [1.78, 1.78, 0]],
    )
    assert "&cell" not in scf and "&ions" not in scf and "calculation = 'scf'" in scf


def test_defect_input_key_for_key(protocol):
    geometry = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    kwargs = dict(
        ecutwfc_ry=65,
        ecutrho_ry=520,
        conv_thr_ry=1e-9,
        k_grid_n=1,
        pins=PINS,
        pseudo_dir="/p",
        outdir="/o",
        prefix="x",
        title="t",
    )
    text = render.render_defect_input(protocol, geometry, calculation="relax", **kwargs)
    assert _keys(text) == {
        "calculation",
        "restart_mode",
        "prefix",
        "pseudo_dir",
        "outdir",
        "title",
        "verbosity",
        "disk_io",
        "tprnfor",
        "nstep",
        "etot_conv_thr",
        "forc_conv_thr",
        "ibrav",
        "nat",
        "ntyp",
        "ecutwfc",
        "ecutrho",
        "nspin",
        "tot_charge",
        "assume_isolated",
        "occupations",
        "tot_magnetization",
        "conv_thr",
        "electron_maxstep",
        "mixing_mode",
        "mixing_beta",
        "diagonalization",
        "startingpot",
        "startingwfc",
        "ion_dynamics",
    }
    assert "tot_charge = -1" in text and "tot_magnetization = 2" in text
    assert "nat = 63" in text and "N 14.003074 N.upf\nC 13.00335484 C.upf" in text
    assert "nbnd" not in text and "nosym" not in text and "noinv" not in text
    scf = render.render_defect_input(protocol, geometry, calculation="scf", **kwargs)
    assert "ion_dynamics" not in scf and "nstep" not in scf
    sym = render.render_defect_input(
        protocol, geometry, calculation="scf", symmetry_check=True, **kwargs
    )
    assert "nosym = .true." in sym and "noinv = .true." in sym and "nbnd" not in sym
    with pytest.raises(qp.ProtocolError):
        render.render_defect_input(
            protocol, geometry, calculation="relax", symmetry_check=True, **kwargs
        )
    with pytest.raises(qp.ProtocolRefusal, match="pins.N"):
        render.render_defect_input(
            protocol,
            geometry,
            calculation="scf",
            **{**kwargs, "pins": {"C": PINS["C"]}},
        )


def test_state_check_input_and_projwfc(protocol):
    assert [render.state_check_nbnd(n) for n in (2, 3, 4)] == [138, 442, 1034]
    geometry = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    text = render.render_state_check_input(
        protocol,
        geometry,
        ecutwfc_ry=65,
        ecutrho_ry=520,
        conv_thr_ry=1e-9,
        k_grid_n=1,
        pins=PINS,
        pseudo_dir="/p",
        outdir="/o",
        prefix="x",
        title="t",
    )
    assert "nbnd = 138" in text and "occupations = 'smearing'" in text
    assert "smearing = 'gaussian'" in text and "degauss = 0.005" in text
    assert (
        "starting_magnetization(1) = 0.5" in text
        and "starting_magnetization(2) = 0.1" in text
    )
    assert "tot_magnetization" not in text and "nosym" not in text
    proj = render.render_projwfc_input(protocol, prefix="x", outdir="/o")
    assert _keys(proj) == {
        "prefix",
        "outdir",
        "lsym",
        "kresolveddos",
        "filpdos",
        "filproj",
    }
    assert "lsym = .false." in proj and "kresolveddos = .true." in proj


def test_gipaw_input_matches_retained_form(protocol):
    constants = {
        "N": {"nuclear_g_factor": 0.403761, "quadrupole_moment_mb": 20.44},
        "C": {"nuclear_g_factor": 1.4048236, "quadrupole_moment_mb": 0.0},
    }
    hyper = render.render_gipaw_input(
        protocol, job="hyperfine", prefix="x", tmp_dir="/o", species_constants=constants
    )
    assert (
        "hfi_output_unit = 'MHz'" in hyper
        and "hfi_nuclear_g_factor(1) = 0.403761" in hyper
    )
    assert "hfi_nuclear_g_factor(2) = 1.4048236" in hyper and "spline_ps" not in hyper
    efg = render.render_gipaw_input(
        protocol, job="efg", prefix="x", tmp_dir="/o", species_constants=constants
    )
    assert "Q_efg(1) = 20.44" in efg and "hfi" not in efg
    with pytest.raises(qp.ProtocolRefusal, match="species_constants.C"):
        render.render_gipaw_input(
            protocol,
            job="efg",
            prefix="x",
            tmp_dir="/o",
            species_constants={"N": constants["N"]},
        )


# -- spin-strain tooling -------------------------------------------------------

H_PAPER = {name: value for name, (value, _) in ss.PAPER_H.items()}


def _series_slopes(h, step=0.01):
    slopes = {}
    for series, _coupling, quantity, _k in ss.SERIES_TABLE:
        plus = ss.d_elements_from_h(h, ss.strain_tensor(series, step))[quantity]
        minus = ss.d_elements_from_h(h, ss.strain_tensor(series, -step))[quantity]
        slopes[(series, quantity)] = (plus - minus) / (2 * step)
    return slopes


def test_analytic_fixtures_per_row():
    h = {"h41": 1.0, "h43": 2.0, "h25": 3.0, "h26": 5.0, "h15": 7.0, "h16": 11.0}
    # Independent hand-derived rows (NV-15), not via SERIES_TABLE.
    assert ss.d_elements_from_h(h, ss.strain_tensor("yz", 1))["Dxy"] == pytest.approx(
        h["h16"] / 2
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("yz", 1))["Dyz"] == pytest.approx(
        h["h26"] / 2
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xy", 1))["Dxy"] == pytest.approx(
        h["h15"] / 2
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xy", 1))["Dyz"] == pytest.approx(
        h["h25"] / 2
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xz", 1))["Dxz"] == pytest.approx(
        h["h26"] / 2
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xz", 1))[
        "DyyMinusDxx"
    ] == pytest.approx(h["h16"])
    assert ss.d_elements_from_h(h, ss.strain_tensor("zz", 1))["Q"] == pytest.approx(
        h["h43"]
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xx", 1))["Q"] == pytest.approx(
        h["h41"]
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xx", 1))["Dxz"] == pytest.approx(
        -h["h25"] / 4
    )
    assert ss.d_elements_from_h(h, ss.strain_tensor("xx", 1))[
        "DyyMinusDxx"
    ] == pytest.approx(-h["h15"] / 2)


def test_round_trip_from_table_i_to_1e9():
    recovered, estimates = ss.couplings_from_slopes(_series_slopes(H_PAPER))
    for name, value in H_PAPER.items():
        assert recovered[name] == pytest.approx(value, rel=1e-9)
    assert all(
        report["outcome"] == "pass"
        for report in ss.redundancy_report(estimates).values()
    )


def test_redundancy_detects_disagreement():
    slopes = _series_slopes(H_PAPER)
    slopes[("xx", "Q")] *= 1.2
    _, estimates = ss.couplings_from_slopes(slopes)
    assert ss.redundancy_report(estimates)["h41"]["outcome"] == "fail"


def test_strain_rotation_and_cell_transform():
    # NV-frame uniaxial strain along e_z becomes the matching dyad in cubic axes.
    eps_cubic = ss.strain_nv_to_cubic(ss.strain_tensor("zz", 0.01))
    for i in range(3):
        for j in range(3):
            assert eps_cubic[i][j] == pytest.approx(0.01 * ss.E_Z[i] * ss.E_Z[j])
    # Trace and symmetry are frame-invariant; shear is tensor shear (symmetric).
    shear = ss.strain_nv_to_cubic(ss.strain_tensor("xy", 0.005))
    assert sum(shear[i][i] for i in range(3)) == pytest.approx(0.0, abs=1e-15)
    assert shear[0][1] == pytest.approx(shear[1][0])
    stretched = ss.strained_lattice([[7.0 * c for c in ss.E_Z]], eps_cubic)[0]
    assert stretched == pytest.approx([7.0 * 1.01 * c for c in ss.E_Z])
    # Compression along e_z shortens the (1,1,1) vector exactly by (1 - 0.01).
    pure_compression = ss.strained_lattice(
        [[1.0, 1.0, 1.0]], ss.strain_nv_to_cubic(ss.strain_tensor("zz", -0.01))
    )
    norm = math.sqrt(sum(x * x for x in pure_compression[0]))
    assert norm == pytest.approx(math.sqrt(3) * (1 - 0.01))


def test_appendix_c_conversions_match_tables():
    g = ss.h_to_g(H_PAPER)
    expected = {
        "g43": 2.4,
        "g41": -5.17,
        "g25": -2.17,
        "g26": -2.58,
        "g15": 3.6,
        "g16": 18.98,
    }
    for name, value in expected.items():
        assert g[name] == pytest.approx(value, abs=0.06), name
    assert g["g43"] == pytest.approx(
        2 * H_PAPER["h41"] * -4e-5 + H_PAPER["h43"] * 83e-5
    )
    back = ss.g_to_h(g)
    for name, value in H_PAPER.items():
        assert back[name] == pytest.approx(value, rel=1e-9)
    hybrid = ss.g_to_hybrid({k: v for k, v in expected.items()})
    for name, value in {
        "a1": -2.66,
        "a2": 2.51,
        "b": 1.94,
        "c": -2.83,
        "d": -0.12,
        "e": 0.66,
    }.items():
        assert hybrid[name] == pytest.approx(value, abs=0.05), name


def test_fit_noise_response_and_linearity():
    xs = [-0.01, -0.005, 0.0, 0.005, 0.01]
    fit = ss.fit_slope(xs, [2300.0 * x for x in xs])
    assert fit.slope == pytest.approx(2300.0) and fit.stderr == pytest.approx(
        0.0, abs=1e-9
    )
    assert ss.q_noise(
        {"Dzz": 1, "Dxx": -0.5},
        {"Dzz": 1.0, "Dxx": 2.0},
        {"Dzz": 1.0, "Dxx": 2.0},
        0.01,
    ) == pytest.approx(0.015)
    with pytest.raises(ValueError, match="strictly positive"):
        ss.q_noise({"Dzz": 1}, {"Dzz": 1.0}, {"Dzz": 1.0}, 0.0)
    linear = {s: 2300.0 * s for s in (-0.01, -0.005, 0.0, 0.005, 0.01)}
    assert ss.series_report(linear, 0.1)["outcome"] == "pass"
    assert ss.series_report(linear, 10.0)["reason"] == "below_noise"
    assert ss.series_report({0.0: 0.0}, 0.1)["reason"] == "missing_strain_point"
    curved = {s: 2300.0 * s + 5e5 * s * s for s in linear}
    assert ss.series_report(curved, 0.1)["reason"] == "nonlinear"


def test_coupling_verdicts_and_overall():
    ok = ss.coupling_verdict("h16", 19700.0, 50.0, size_uncertainty=100.0)
    assert ok["outcome"] == "pass"
    qualified = ss.coupling_verdict("h41", -6400.0, 20.0)
    assert (
        qualified["outcome"] == "pass_size_not_assessed"
        and qualified["uncertainty_is_lower_bound"]
    )
    assert ss.coupling_verdict("h16", 19700.0, 50.0)["outcome"] == "inconclusive"
    assert (
        ss.coupling_verdict("h43", 2300.0, 400.0, size_uncertainty=0.0)["outcome"]
        == "inconclusive"
    )
    assert ss.coupling_verdict("h15", -5700.0, 10.0)["outcome"] == "fail"
    assert ss.coupling_verdict("h15", 4000.0, 10.0)["outcome"] == "fail"
    verdicts = {
        name: ss.coupling_verdict(name, value, 1.0, size_uncertainty=1.0)
        for name, value in H_PAPER.items()
    }
    assert ss.overall_verdict(verdicts) == "pass_size_not_assessed"
    verdicts["h41"] = {"outcome": "fail"}
    assert ss.overall_verdict(verdicts) == "fail"
    assert ss.overall_verdict({}) == "inconclusive"


def test_starting_magnetization_follows_species_order(protocol, tmp_path):
    geometry = qp.build_nv_geometry(2, "3.5668", role="G_ref")
    kwargs = dict(
        ecutwfc_ry=65,
        ecutrho_ry=520,
        conv_thr_ry=1e-9,
        k_grid_n=1,
        pins=PINS,
        pseudo_dir="/p",
        outdir="/o",
        prefix="x",
        title="t",
    )
    text = render.render_state_check_input(protocol, geometry, **kwargs)
    assert "starting_magnetization(1) = 0.5" in text  # N first
    swapped = tmp_path / "swapped.yaml"
    swapped.write_text(
        PROTOCOL.read_text().replace("species_order: [N, C]", "species_order: [C, N]")
    )
    text = render.render_state_check_input(
        qp.load_protocol(swapped), geometry, **kwargs
    )
    assert "starting_magnetization(1) = 0.1" in text
    assert "starting_magnetization(2) = 0.5" in text


# -- strain rotation fixture (Appendix C compliances from cubic diamond) ----------


def _diamond_nv_compliance():
    """Rotate cubic ``C11, C12, C44`` (GPa) into the NV frame; ``S`` in 1e-5/GPa."""
    import itertools

    import numpy as np

    c11, c12, c44 = 1076.0, 125.0, 577.0
    cubic = np.zeros((3, 3, 3, 3))
    for i, j, k, m in itertools.product(range(3), repeat=4):
        if i == j == k == m:
            cubic[i, j, k, m] = c11
        elif i == j and k == m:
            cubic[i, j, k, m] = c12
        elif i != j and ((i == k and j == m) or (i == m and j == k)):
            cubic[i, j, k, m] = c44
    rows = np.array([ss.E_X, ss.E_Y, ss.E_Z])  # NV axes in cubic coordinates
    rotated = np.einsum("ai,bj,ck,dl,ijkl->abcd", rows, rows, rows, rows, cubic)
    voigt = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]
    matrix = np.array(
        [[rotated[a + b] for b in voigt] for a in voigt]  # a, b are index pairs
    )
    return np.linalg.inv(matrix) * 1e5, rows


def test_rotated_diamond_reproduces_appendix_c_compliances():
    s, _rows = _diamond_nv_compliance()
    expected = {
        (0, 0): 86.0,  # S11
        (0, 1): -6.8,  # S12
        (0, 2): -3.7,  # S13
        (2, 2): 82.9,  # S33
        (3, 3): 198.0,  # S44
        (5, 5): 185.6,  # S66
        (0, 4): 8.7,  # S15, positive
        (3, 5): -17.4,  # S46, negative
    }
    for (i, j), value in expected.items():
        assert s[i, j] == pytest.approx(value, abs=0.05), (i, j)
    assert s[0, 4] > 0 > s[3, 5]
    assert s[1, 1] == pytest.approx(s[0, 0]) and s[4, 4] == pytest.approx(s[3, 3])
    assert s[1, 4] == pytest.approx(-s[0, 4])  # S25 = -S15 (C3v)
    # the module's rounded Appendix C table agrees to its own rounding
    table = ss.COMPLIANCE_1E5_PER_GPA
    for key, (i, j) in {
        "S11": (0, 0),
        "S33": (2, 2),
        "S44": (3, 3),
        "S66": (5, 5),
        "S12": (0, 1),
        "S13": (0, 2),
        "S15": (0, 4),
        "S46": (3, 5),
    }.items():
        assert abs(table[key] - s[i, j]) <= 0.5 + 1e-9, key


def test_s46_is_minus_twice_s15_so_s15_is_unused():
    s, _rows = _diamond_nv_compliance()
    assert abs(s[3, 5] + 2 * s[0, 4]) < 1e-9  # exact in the rotated tensor
    table = ss.COMPLIANCE_1E5_PER_GPA
    # the paper's rounded 9 and -17 differ by one unit (about 6 percent)
    assert abs(table["S46"] + 2 * table["S15"]) <= 1.0
    # h_to_g is independent of S15 and uses S46
    h = {name: value for name, (value, _) in ss.PAPER_H.items()}
    base = ss.h_to_g(h)
    assert ss.h_to_g(h, {**table, "S15": 123.0}) == base
    assert ss.h_to_g(h, {**table, "S46": -20.0}) != base


def test_exz_strain_maps_to_its_cubic_matrix():
    """eps_xz = e (NV frame) is e (e_x e_z^T + e_z e_x^T) in cubic axes."""
    eps = 1e-3
    cubic = ss.strain_nv_to_cubic(ss.strain_tensor("xz", eps))
    # e_x = (-1, -1, 2)/sqrt 6, e_z = (1, 1, 1)/sqrt 3: entries (a_i + a_j)/sqrt 18
    scale = eps / math.sqrt(18.0)
    expected = [[-2, -2, 1], [-2, -2, 1], [1, 1, 4]]
    for i in range(3):
        for j in range(3):
            assert cubic[i][j] == pytest.approx(scale * expected[i][j], abs=1e-15)
    assert sum(cubic[i][i] for i in range(3)) == pytest.approx(0.0, abs=1e-15)


# -- S0 final SCF key set (R12-3) and carried lock entries (R12-8) ----------------


def test_s0_final_scf_key_set_golden(protocol):
    kwargs = dict(
        ecutwfc_ry=45,
        k_grid_n=10,
        pins=PINS,
        pseudo_dir="/p",
        outdir="/o",
        prefix="x",
        title="t",
    )
    rows = [[0, 1.78, 1.78], [1.78, 0, 1.78], [1.78, 1.78, 0]]
    relax = render.render_s0_input(protocol, calculation="vc-relax", **kwargs)
    scf = render.render_s0_input(
        protocol, calculation="scf", cell_rows_angstrom=rows, **kwargs
    )
    not_emitted = {
        "nstep",
        "etot_conv_thr",
        "forc_conv_thr",
        "ion_dynamics",
        "cell_dynamics",
        "cell_dofree",
        "press",
        "press_conv_thr",
        "cell_factor",
    }
    assert not_emitted <= _keys(relax)
    assert not (not_emitted & _keys(scf))
    assert "&ions" not in scf and "&cell" not in scf
    assert "&control" in scf and "&system" in scf and "&electrons" in scf
    # everything else is kept, including tstress, and nothing is added
    assert _keys(relax) - not_emitted == _keys(scf)
    assert "tstress = .true." in scf and "tprnfor = .true." in scf
    assert "calculation = 'scf'" in scf
    assert "ecutwfc = 45" in scf and "ecutrho = 360" in scf  # relaxation's cutoffs


def _chain_lock(name, geometries=(), evidence=()):
    record = _lock(name)
    record["geometries"] = sorted(
        (
            {
                "role": "pristine",
                "supercell_n": 2,
                "geometry_id": H64,
                "run_name": run,
            }
            for run in geometries
        ),
        key=lambda g: (g["role"], g["run_name"], g["geometry_id"]),
    )
    record["evidence"] = sorted(
        (
            {"run_name": run, "manifest_sha256": H64, "sums_sha256": H64}
            for run in evidence
        ),
        key=lambda e: e["run_name"],
    )
    return record


def test_lock_record_accepts_carried_entries_from_earlier_sub_matrices():
    carried = ["S4.n2.relax.relax.n2", "S4.n2.restart1.relax.n2"]
    record = _chain_lock(
        "LOCK-S4.n2.restart2",
        geometries=[*carried, "S4.n2.restart2.relax.n2"],
        evidence=carried,
    )
    qp.validate_lock_record(record)
    qp.validate_lock_record(
        _chain_lock("LOCK-S4.n2.restart1", geometries=carried[:1], evidence=carried)
    )
    qp.validate_lock_record(
        _chain_lock("LOCK-S4.n2.relax", geometries=["S4.n2.relax.rep.relax_n2"])
    )


@pytest.mark.parametrize(
    "lock_name, run",
    [
        ("LOCK-S4.n2.relax", "S4.n2.restart1.relax.n2"),  # a later sub-matrix
        ("LOCK-S4.n2.restart1", "S4.n2.restart2.relax.n2"),
        ("LOCK-S4.n2.restart2", "S4.n3.relax.relax.n3"),  # another chain
        ("LOCK-S4.n2.restart1", "S4.n2.scf.scf.n2"),  # not a relaxation sub-matrix
        ("LOCK-S4.n2.relax", "S4.n2x.relax.relax.n2"),
    ],
)
def test_lock_record_refuses_entries_outside_the_chain(lock_name, run):
    for field in ("geometries", "evidence"):
        record = _chain_lock(lock_name, **{field: [run]})
        with pytest.raises(qp.ProtocolError, match="chain"):
            qp.validate_lock_record(record)
