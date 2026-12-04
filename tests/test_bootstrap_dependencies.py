from __future__ import annotations

import argparse
import importlib.metadata
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import bootstrap_dependencies as bootstrap
from spinham_ml import cli


def _args(**overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "qe_bin": None,
        "pseudo_dir": None,
        "orca_bin": None,
        "vasp_bin": None,
        "qpod_db": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


@pytest.mark.unit
def test_python_dependency_check_reports_missing_without_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(distribution: str) -> str:
        raise importlib.metadata.PackageNotFoundError(distribution)

    imported: list[str] = []
    monkeypatch.setattr(bootstrap.importlib.metadata, "version", missing)
    monkeypatch.setattr(
        bootstrap.importlib.util, "find_spec", lambda module: imported.append(module)
    )

    result = bootstrap.check_python_dependency(bootstrap.PYTHON_SPECS[0])

    assert result.status == "missing_auto"
    assert result.remediation.startswith("Run `")
    assert imported == []


@pytest.mark.unit
def test_python_dependency_check_rejects_import_and_version_mismatches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = bootstrap.PYTHON_SPECS[0]
    monkeypatch.setattr(bootstrap.importlib.metadata, "version", lambda name: "1.20")
    monkeypatch.setattr(
        bootstrap.importlib.util, "find_spec", lambda name: object()
    )
    assert bootstrap.check_python_dependency(spec).status == "version_mismatch"

    monkeypatch.setattr(bootstrap.importlib.metadata, "version", lambda name: "1.24")
    monkeypatch.setattr(bootstrap.importlib.util, "find_spec", lambda name: None)
    assert bootstrap.check_python_dependency(spec).status == "partial"


@pytest.mark.unit
def test_qe_check_requires_colocated_gipaw_without_path_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: tmp_path / "pw.x")
    result = bootstrap.check_quantum_espresso(None)
    assert result.status == "missing_manual"

    bin_dir = tmp_path / "qe" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "pw.x").write_bytes(b"pw")
    partial = bootstrap.check_quantum_espresso(str(bin_dir))
    assert partial.status == "partial"
    assert partial.resolved_path == str((bin_dir / "pw.x").resolve())
    assert partial.sha256 == bootstrap._sha256_file(bin_dir / "pw.x")

    (bin_dir / "gipaw.x").write_bytes(b"gipaw")
    complete = bootstrap.check_quantum_espresso(str(bin_dir / "pw.x"))
    assert complete.status == "installed"
    assert complete.digests == {
        "gipaw.x": bootstrap._sha256_file(bin_dir / "gipaw.x"),
        "pw.x": bootstrap._sha256_file(bin_dir / "pw.x"),
    }


@pytest.mark.unit
def test_manual_backends_never_attempt_installation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_calls: list[list[str]] = []

    def run(command: list[str], **kwargs: object) -> SimpleNamespace:
        run_calls.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(bootstrap.subprocess, "run", run)
    monkeypatch.setattr(
        bootstrap,
        "PYTHON_SPECS",
        (
            bootstrap.DependencySpec(
                "test-package",
                "base",
                "auto_pip",
                "test",
                "test-package",
                "test_package",
                "test-package",
            ),
        ),
    )
    results = [
        bootstrap.CheckResult(
            "test-package", "base", "missing_auto", "missing"
        )
    ]

    outcomes = bootstrap.install_python_dependencies("base", results)
    command = list(outcomes[0].command)

    assert outcomes[0].status == "installed"
    assert command == [
        bootstrap.sys.executable,
        "-m",
        "pip",
        "install",
        "test-package",
    ]
    assert run_calls == [command]
    assert not any("orca" in part.lower() or "vasp" in part.lower() for part in command)


@pytest.mark.unit
def test_qe_addon_install_includes_h5py_prerequisite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[list[str]] = []
    def run(command: list[str], **kwargs: object) -> SimpleNamespace:
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(bootstrap.subprocess, "run", run)
    results = [
        bootstrap.CheckResult(
            spec.name,
            spec.group,
            "missing_auto",
            "missing",
        )
        for spec in bootstrap.PYTHON_SPECS
    ]

    bootstrap.install_python_dependencies("qe-addons", results)

    targets = [command[-1] for command in commands]
    assert targets.count("h5py>=3.10") == 1
    assert "mpi4py" in targets
    assert "git+https://github.com/MICCoMpy/pyzfs.git" in targets


@pytest.mark.unit
def test_install_continues_after_one_package_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    specs = (
        bootstrap.DependencySpec(
            "first", "data", "auto_pip", "first", "first", "first", "first"
        ),
        bootstrap.DependencySpec(
            "broken", "data", "auto_pip", "broken", "broken", "broken", "broken"
        ),
        bootstrap.DependencySpec(
            "last", "data", "auto_pip", "last", "last", "last", "last"
        ),
    )
    monkeypatch.setattr(bootstrap, "PYTHON_SPECS", specs)
    calls: list[str] = []

    def run(command: list[str], **kwargs: object) -> SimpleNamespace:
        target = command[-1]
        calls.append(target)
        if target == "broken":
            return SimpleNamespace(
                returncode=1,
                stdout="Preparing metadata (pyproject.toml): failed",
                stderr="ERROR: Failed building wheel for broken",
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(bootstrap.subprocess, "run", run)
    results = [
        bootstrap.CheckResult(spec.name, spec.group, "missing_auto", "missing")
        for spec in specs
    ]

    outcomes = bootstrap.install_python_dependencies("data", results)

    assert calls == ["first", "broken", "last"]
    assert [outcome.status for outcome in outcomes] == [
        "installed",
        "failed",
        "installed",
    ]
    failure = outcomes[1]
    assert failure.exit_code == 1
    assert "metadata" in failure.error_summary
    assert "--no-build-isolation -v" in failure.remediation


@pytest.mark.unit
def test_install_reports_already_satisfied_and_all_successes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    specs = (
        bootstrap.DependencySpec(
            "ready", "data", "auto_pip", "ready", "ready", "ready", "ready"
        ),
        bootstrap.DependencySpec(
            "missing", "data", "auto_pip", "missing", "missing", "missing", "missing"
        ),
    )
    monkeypatch.setattr(bootstrap, "PYTHON_SPECS", specs)
    calls: list[str] = []
    monkeypatch.setattr(
        bootstrap.subprocess,
        "run",
        lambda command, **kwargs: (
            calls.append(command[-1])
            or SimpleNamespace(returncode=0, stdout="", stderr="")
        ),
    )
    results = [
        bootstrap.CheckResult("ready", "data", "installed", "ready"),
        bootstrap.CheckResult("missing", "data", "missing_auto", "missing"),
    ]

    outcomes = bootstrap.install_python_dependencies("data", results)

    assert calls == ["missing"]
    assert [outcome.status for outcome in outcomes] == [
        "already_satisfied",
        "installed",
    ]


@pytest.mark.unit
def test_install_summary_formats_failure_and_remediation(
    capsys: pytest.CaptureFixture[str],
) -> None:
    outcome = bootstrap.InstallOutcome(
        name="httk",
        group="data",
        status="failed",
        command=("python", "-m", "pip", "install", "httk"),
        exit_code=2,
        error_summary="metadata generation failed",
        remediation="Use Python 3.12 and retry with --no-build-isolation -v.",
    )

    bootstrap.print_install_summary([outcome])

    output = capsys.readouterr().out
    assert "Installation summary: 0 succeeded, 1 failed" in output
    assert "- httk: FAILED" in output
    assert "ERROR (exit 2): metadata generation failed" in output
    assert "NEXT: Use Python 3.12" in output


@pytest.mark.unit
def test_install_main_returns_nonzero_after_reporting_all_outcomes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    outcomes = [
        bootstrap.InstallOutcome(
            "first",
            "data",
            "installed",
            ("python", "-m", "pip", "install", "first"),
            0,
        ),
        bootstrap.InstallOutcome(
            "broken",
            "data",
            "failed",
            ("python", "-m", "pip", "install", "broken"),
            1,
            "wheel build failed",
            "Use a supported Python environment.",
        ),
        bootstrap.InstallOutcome(
            "last",
            "data",
            "installed",
            ("python", "-m", "pip", "install", "last"),
            0,
        ),
    ]
    audits = [
        bootstrap.CheckResult("broken", "data", "missing_auto", "still missing")
    ]
    monkeypatch.setattr(
        bootstrap, "audit_dependencies", lambda args: list(audits)
    )
    monkeypatch.setattr(
        bootstrap,
        "install_python_dependencies",
        lambda group, results, *, fail_fast: outcomes,
    )
    monkeypatch.setattr(bootstrap, "probe_hpc_modules", lambda: [])

    status = bootstrap.main(["--install", "--group", "data"])

    captured = capsys.readouterr()
    assert status == 1
    assert "MISSING_AUTO" in captured.out
    assert "Installation summary: 2 succeeded, 1 failed" in captured.out
    assert "- broken: FAILED" in captured.out
    assert "WARNING: broken installation failed" in captured.err
    assert "Use a supported Python environment" in captured.err


@pytest.mark.unit
def test_hpc_module_probe_is_read_only_and_filtered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    def run(command: object, **kwargs: object) -> SimpleNamespace:
        calls.append(command)
        return SimpleNamespace(
            stdout="quantum-espresso/7.6/test\nother/module\norca/6.1.1\n",
            stderr="vasp/6.4.3\n",
        )

    monkeypatch.setattr(bootstrap.subprocess, "run", run)

    modules = bootstrap.probe_hpc_modules()

    assert modules == [
        "orca/6.1.1",
        "quantum-espresso/7.6/test",
        "vasp/6.4.3",
    ]
    assert calls == [
        ["bash", "-lc", "command -v module >/dev/null 2>&1 && module -t avail"]
    ]


@pytest.mark.unit
def test_json_and_profile_outputs_record_only_discovered_facts(
    tmp_path: Path,
) -> None:
    executable = tmp_path / "orca"
    executable.write_bytes(b"orca")
    qe = bootstrap.CheckResult(
        "quantum-espresso",
        "dft-periodic",
        "installed",
        "complete",
        str(tmp_path / "pw.x"),
        "pw-hash",
        digests={"pw.x": "pw-hash", "gipaw.x": "gipaw-hash"},
    )
    results = [
        qe,
        bootstrap.CheckResult(
            "orca",
            "dft-cluster",
            "installed",
            "complete",
            str(executable),
            "orca-hash",
        ),
        bootstrap.CheckResult("vasp", "dft-periodic", "missing_manual", "missing"),
    ]
    report_path = tmp_path / "report.json"
    profile_path = tmp_path / "profile.yaml"

    bootstrap.write_json_report(str(report_path), results, ["orca/6.1.1"])
    bootstrap.write_profile_draft(str(profile_path), results)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["results"][0]["digests"]["gipaw.x"] == "gipaw-hash"
    assert report["hpc_modules"] == ["orca/6.1.1"]
    profile = profile_path.read_text(encoding="utf-8")
    assert "NON-PRODUCTION" in profile
    assert str(tmp_path / "pw.x") in profile
    assert "# sha256: pw-hash" in profile
    assert "production_enabled: false" in profile
    assert 'orca_basis_method: "awaiting_tier_h"' in profile


@pytest.mark.unit
def test_exit_code_only_fails_required_base_unless_strict() -> None:
    results = [
        bootstrap.CheckResult("numpy", "base", "installed", "ok"),
        bootstrap.CheckResult("orca", "dft-cluster", "missing_manual", "missing"),
    ]
    assert bootstrap.exit_code(results, strict=False) == 0
    assert bootstrap.exit_code(results, strict=True) == 1

    results.append(
        bootstrap.CheckResult("h5py", "base", "version_mismatch", "old")
    )
    assert bootstrap.exit_code(results, strict=False) == 1


@pytest.mark.unit
def test_doctor_cli_delegates_to_read_only_bootstrap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        "scripts.bootstrap_dependencies.main",
        lambda argv: calls.append(list(argv)) or 3,
    )

    status = cli.main(
        [
            "doctor",
            "--strict",
            "--qe-bin",
            "/site/qe/bin",
            "--probe-modules",
            "--json-report",
            "doctor.json",
        ]
    )

    assert status == 3
    assert calls == [
        [
            "--check",
            "--strict",
            "--probe-modules",
            "--qe-bin",
            "/site/qe/bin",
            "--json-report",
            "doctor.json",
        ]
    ]


@pytest.mark.unit
def test_pseudopotential_install_writes_manifest_and_hardens_extraction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = tmp_path / "source.tar.gz"
    source = tmp_path / "source"
    source.mkdir()
    (source / "C.UPF").write_text("UPF")
    with bootstrap.tarfile.open(archive, "w:gz") as bundle:
        bundle.add(source / "C.UPF", arcname="sssp/C.UPF")

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, size: int = -1) -> bytes:
            with archive.open("rb") as handle:
                handle.seek(getattr(self, "_offset", 0))
                value = handle.read(size)
                self._offset = getattr(self, "_offset", 0) + len(value)
                return value

    monkeypatch.setattr(
        bootstrap.urllib.request, "urlopen", lambda url, timeout: Response()
    )
    target = tmp_path / "installed"

    manifest = bootstrap.install_pseudopotentials(str(target))

    assert (target / "sssp" / "C.UPF").read_text(encoding="utf-8") == "UPF"
    assert bootstrap._sha256_file(target / "sssp" / "C.UPF") in manifest.read_text()

    malicious = tmp_path / "malicious.tar.gz"
    with bootstrap.tarfile.open(malicious, "w:gz") as bundle:
        info = bootstrap.tarfile.TarInfo("../escape")
        info.size = 1
        bundle.addfile(info, fileobj=io.BytesIO(b"x"))
    with bootstrap.tarfile.open(malicious, "r:gz") as bundle:
        with pytest.raises(RuntimeError, match="escapes target"):
            bootstrap._extract_archive_safely(bundle, tmp_path / "safe")
