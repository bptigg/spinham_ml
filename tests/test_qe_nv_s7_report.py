"""LOCK-S7b rule-report writer/validator tests (conventions C6)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from spinham_ml.dft_backends import nv_spin_strain as ss
from spinham_ml.dft_backends.qe_nv_s7_report import (
    S7_REPORT_FILENAME,
    S7ReportError,
    build_s7_report,
    load_s7_report,
    validate_s7_report,
    write_s7_report,
)
from spinham_ml.dft_backends.qe_protocol import canonical_json, sha256_file

H64 = "c" * 64
RUNS = {
    series: [f"S7b.scf.{series}-m0p01", f"S7b.scf.{series}-p0p01"]
    for series in ss.SERIES
}


def _inputs(
    *, scale: float = 1.0, size: bool = True
) -> tuple[dict[str, float], dict[str, float], dict[str, dict[str, object]]]:
    h = {name: ss.PAPER_H[name][0] * scale for name in ss.COUPLINGS}
    stderr = {name: abs(value) * 0.001 for name, value in h.items()}
    verdicts = {
        name: ss.coupling_verdict(
            name,
            h[name],
            stderr[name],
            size_uncertainty=(0.001 * abs(h[name]) if size else None),
        )
        for name in ss.COUPLINGS
    }
    return h, stderr, verdicts


def _report(**kwargs: Any) -> dict[str, Any]:
    h, stderr, verdicts = _inputs(**kwargs)
    return build_s7_report(
        protocol_yaml_sha256=H64,
        h_mhz_per_strain=h,
        fit_stderr_mhz_per_strain=stderr,
        verdicts=verdicts,
        series_run_names=RUNS,
    )


def test_build_write_load_round_trip(tmp_path: Path) -> None:
    report = _report()
    assert report["overall_verdict"] == "pass_size_not_assessed"
    assert report["couplings"]["h43"]["size_uncertainty"] == "assessed"
    for name in ("h41", "h25", "h15"):
        assert report["couplings"][name]["size_uncertainty"] == "not_assessed"
        assert report["couplings"][name]["outcome"] == "pass_size_not_assessed"
    assert report["couplings"]["h41"]["value_mhz_per_strain"] == "-6420"
    path, digest = write_s7_report(report, tmp_path)
    assert path.name == S7_REPORT_FILENAME
    assert digest == sha256_file(path)
    assert path.read_bytes() == canonical_json(report)  # no trailing newline
    assert load_s7_report(path, digest) == report
    # writing never creates a lock record and never overwrites
    assert [p.name for p in tmp_path.iterdir()] == [S7_REPORT_FILENAME]
    with pytest.raises(S7ReportError, match="never overwritten"):
        write_s7_report(report, tmp_path)


def test_failing_and_inconclusive_verdicts_are_recorded() -> None:
    assert _report(scale=1.5)["overall_verdict"] == "fail"
    assert _report(size=False)["overall_verdict"] == "inconclusive"
    assert _report(size=False)["couplings"]["h43"]["size_uncertainty"] == "not_assessed"


def test_hash_mismatch_and_noncanonical_file_refuse(tmp_path: Path) -> None:
    path, digest = write_s7_report(_report(), tmp_path)
    with pytest.raises(S7ReportError) as caught:
        load_s7_report(path, "0" * 64)
    assert caught.value.code == "E02"
    pretty = tmp_path / "pretty.json"
    pretty.write_text(json.dumps(_report(), indent=1), encoding="utf-8")
    with pytest.raises(S7ReportError, match="canonical"):
        load_s7_report(pretty, sha256_file(pretty))
    with pytest.raises(S7ReportError, match="unreadable"):
        load_s7_report(tmp_path / "absent.json", digest)


def _mutate(path: tuple[str, ...], value: Any) -> dict[str, Any]:
    report = _report()
    node = report
    for key in path[:-1]:
        node = node[key]
    if value is KeyError:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return report


@pytest.mark.parametrize(
    "report",
    (
        {"schema_version": 1},
        _mutate(("schema_version",), 2),
        _mutate(("schema_version",), True),
        _mutate(("record",), "other"),
        _mutate(("lock_name",), "LOCK-S7"),
        _mutate(("protocol_yaml_sha256",), "XYZ"),
        _mutate(("overall_verdict",), "great"),
        _mutate(("overall_verdict",), "fail"),  # disagrees with the couplings
        _mutate(("couplings", "h41"), KeyError),
        _mutate(("couplings", "h41", "value_mhz_per_strain"), "-6420.0"),
        _mutate(("couplings", "h41", "value_mhz_per_strain"), -6420.0),
        _mutate(("couplings", "h41", "outcome"), "maybe"),
        _mutate(("couplings", "h41", "size_uncertainty"), "assessed"),
        _mutate(("couplings", "h43", "size_uncertainty"), "not_assessed"),
        _mutate(("couplings", "h43", "extra"), "x"),
        _mutate(("series_run_names", "xx"), []),
        _mutate(("series_run_names", "xx"), ["bad name"]),
        _mutate(("series_run_names", "qq"), ["S7b.scf.a"]),
        _mutate(("series_run_names", "xy"), KeyError),
    ),
)
def test_schema_refusals(report: dict[str, Any]) -> None:
    with pytest.raises(S7ReportError) as caught:
        validate_s7_report(report)
    assert caught.value.code == "E02"


def test_extra_top_level_key_refused(tmp_path: Path) -> None:
    report = _report()
    report["extra"] = 1
    with pytest.raises(S7ReportError):
        write_s7_report(report, tmp_path)
    assert not list(tmp_path.iterdir())


def test_build_rejects_missing_coupling() -> None:
    h, stderr, verdicts = _inputs()
    del h["h16"]
    with pytest.raises(S7ReportError):
        build_s7_report(
            protocol_yaml_sha256=H64,
            h_mhz_per_strain=h,
            fit_stderr_mhz_per_strain=stderr,
            verdicts=verdicts,
            series_run_names=RUNS,
        )
