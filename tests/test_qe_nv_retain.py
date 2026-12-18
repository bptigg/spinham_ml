"""Retain-and-reseal tests (conventions C1/C2); fake outputs under tmp paths."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import qe_nv_pilot
from spinham_ml.dft_backends.qe_nv_launch import verify_sums, write_sums
from spinham_ml.dft_backends.qe_nv_retain import retain_run, retained_outputs
from spinham_ml.dft_backends.qe_protocol import ProtocolRefusal, sha256_file


def _make_run(tmp_path: Path, kind: str, job: str | None = None) -> tuple[Path, Path]:
    outdir = tmp_path / "scratch"
    outdir.mkdir(parents=True)
    run = tmp_path / "R" / "runs" / "S" / f"S.{kind}.x"
    run.mkdir(parents=True)
    spec = {
        "name": f"S.{kind}.x",
        "input_kind": kind,
        "calculation": "scf",
        "settings": {},
        "geometry": {},
        "prefix": "pfx",
        "outdir": str(outdir),
        "title": "t",
    }
    if job:
        spec["job"] = job
    (run / "run_spec.json").write_text(json.dumps(spec), encoding="utf-8")
    (run / "manifest.json").write_text("{}\n", encoding="utf-8")
    (run / "pw.in").write_text("&control\n/\n", encoding="utf-8")
    write_sums(run)
    return run, outdir


def _fake_pw_outputs(run: Path, outdir: Path) -> None:
    (run / "pw.in.out").write_text("pw stdout\n", encoding="utf-8")
    (outdir / "pfx.xml").write_text("<qes/>\n", encoding="utf-8")


def test_outputs_table_matches_c2() -> None:
    def names(kind: str, job: str | None = None) -> list[str]:
        spec = {
            "name": "n",
            "input_kind": kind,
            "calculation": "scf",
            "settings": {},
            "geometry": {},
            "prefix": "p",
            "outdir": "/o",
            "title": "t",
        }
        if job:
            spec["job"] = job
        return [o.destination for o in retained_outputs(spec)]

    assert names("s0") == ["pw.in.out", "pw.xml"]
    assert names("defect") == ["pw.in.out", "pw.xml"]
    assert names("state") == ["pw.in.out", "projwfc.in.out", "pw.xml"]
    assert names("gipaw", "hyperfine") == ["gipaw.in.out"]
    assert names("gipaw", "efg") == ["gipaw.in.out", "efg.magres"]


def test_retain_copies_and_reseals_pw_run(tmp_path: Path) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    _fake_pw_outputs(run, outdir)
    before = {
        line.partition("  ")[2]: line.partition("  ")[0]
        for line in (run / "SHA256SUMS").read_text().splitlines()
    }
    digest = retain_run(run)
    assert digest == sha256_file(run / "SHA256SUMS")
    assert (run / "pw.xml").read_text() == "<qes/>\n"
    after = {
        line.partition("  ")[2]: line.partition("  ")[0]
        for line in (run / "SHA256SUMS").read_text().splitlines()
    }
    assert {"pw.in.out", "pw.xml"} <= set(after)
    for name, value in before.items():  # input hashes unchanged
        assert after[name] == value
    verify_sums(run)


def test_retain_refuses_to_reseal(tmp_path: Path) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    _fake_pw_outputs(run, outdir)
    retain_run(run)
    sums = (run / "SHA256SUMS").read_text()
    with pytest.raises(ProtocolRefusal, match="already sealed"):
        retain_run(run)
    assert (run / "SHA256SUMS").read_text() == sums


def test_retain_refuses_tampered_inputs(tmp_path: Path) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    _fake_pw_outputs(run, outdir)
    (run / "pw.in").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ProtocolRefusal):
        retain_run(run)
    assert not (run / "pw.xml").exists()


def test_retain_refuses_missing_output_and_leaves_directory_unchanged(
    tmp_path: Path,
) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    (run / "pw.in.out").write_text("stdout\n", encoding="utf-8")  # no xml
    sums = (run / "SHA256SUMS").read_text()
    with pytest.raises(ProtocolRefusal, match="pw.xml"):
        retain_run(run)
    assert (run / "SHA256SUMS").read_text() == sums
    assert not (run / "pw.xml").exists()


def test_retain_refuses_ambiguous_candidates(tmp_path: Path) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    _fake_pw_outputs(run, outdir)
    (run / "pfx.xml").write_text("<other/>\n", encoding="utf-8")
    with pytest.raises(ProtocolRefusal, match="exactly one candidate"):
        retain_run(run)


def test_retain_refuses_existing_destination_and_empty_output(
    tmp_path: Path,
) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    _fake_pw_outputs(run, outdir)
    (run / "pw.xml").write_text("<hand-placed/>\n", encoding="utf-8")
    with pytest.raises(ProtocolRefusal):
        retain_run(run)  # run-dir pw.xml and outdir xml: two candidates
    (run / "pw.xml").unlink()
    (outdir / "pfx.xml").write_text("", encoding="utf-8")
    with pytest.raises(ProtocolRefusal, match="empty"):
        retain_run(run)


def test_retain_gipaw_efg_looks_in_run_dir_then_outdir(tmp_path: Path) -> None:
    run, outdir = _make_run(tmp_path, "gipaw", "efg")
    (run / "gipaw.in.out").write_text("gipaw stdout\n", encoding="utf-8")
    (outdir / "pfx.efg.magres").write_text("[magres]\n", encoding="utf-8")
    retain_run(run)
    assert (run / "efg.magres").read_text() == "[magres]\n"
    # beside-the-logs location (as in GP-02) works too
    run2, outdir2 = _make_run(tmp_path / "second", "gipaw", "efg")
    (run2 / "gipaw.in.out").write_text("gipaw stdout\n", encoding="utf-8")
    (run2 / "pfx.efg.magres").write_text("[magres]\n", encoding="utf-8")
    retain_run(run2)
    assert (run2 / "efg.magres").is_file()


def test_retain_hyperfine_needs_only_stdout(tmp_path: Path) -> None:
    run, _outdir = _make_run(tmp_path, "gipaw", "hyperfine")
    (run / "gipaw.in.out").write_text("hyperfine stdout\n", encoding="utf-8")
    retain_run(run)
    assert "gipaw.in.out" in (run / "SHA256SUMS").read_text()


def test_retain_state_run_needs_projwfc_stdout(tmp_path: Path) -> None:
    run, outdir = _make_run(tmp_path, "state")
    _fake_pw_outputs(run, outdir)
    with pytest.raises(ProtocolRefusal, match="projwfc"):
        retain_run(run)
    (run / "projwfc.in.out").write_text("projwfc\n", encoding="utf-8")
    retain_run(run)


def test_retain_cli_subcommand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run, outdir = _make_run(tmp_path, "defect")
    _fake_pw_outputs(run, outdir)
    monkeypatch.setattr(
        qe_nv_pilot,
        "_environment",
        lambda config, mpi_launcher=None: SimpleNamespace(
            run_dir=lambda stage, name: run
        ),
    )
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    code = qe_nv_pilot.main(
        ["retain", "--config", str(config), "--stage", "S", "--run", "S.defect.x"]
    )
    assert code == 0
    assert "sums_sha256" in capsys.readouterr().out
    assert (
        qe_nv_pilot.main(
            ["retain", "--config", str(config), "--stage", "S", "--run", "S.defect.x"]
        )
        == 1
    )
