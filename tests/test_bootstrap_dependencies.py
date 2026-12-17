from __future__ import annotations

import argparse
import importlib.metadata
import io
import json
import tarfile
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import bootstrap_dependencies as bootstrap
from spinham_ml import cli


def _args(**overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "qe_bin": None,
        "gipaw_bin": None,
        "pseudo_dir": None,
        "orca_bin": None,
        "vasp_bin": None,
        "qpod_db": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _write_upf(
    path: Path,
    *,
    element: str = "C",
    atomic_number: float = 6,
    z_valence: float = 4,
    core_orbitals: tuple[tuple[int, str], ...] = ((0, "1 0.5 0.1"),),
    cutoff_radius: float = 1.6,
    valence_ae_values: str = "2 1 0.2",
    paw_as_gipaw: bool = False,
) -> Path:
    core_xml = "".join(
        (
            f'<PP_GIPAW_CORE_ORBITAL.{index} n="1" l="{angular_momentum}">'
            f"{values}</PP_GIPAW_CORE_ORBITAL.{index}>"
        )
        for index, (angular_momentum, values) in enumerate(
            core_orbitals, start=1
        )
    )
    explicit_gipaw_orbitals = f"""\
    <PP_GIPAW_ORBITALS number_of_valence_orbitals="1">
      <PP_GIPAW_ORBITAL.1 cutoff_radius="{cutoff_radius}" l="0">
        <PP_GIPAW_WFS_AE>{valence_ae_values}</PP_GIPAW_WFS_AE>
      </PP_GIPAW_ORBITAL.1>
    </PP_GIPAW_ORBITALS>
"""
    paw_data = ""
    if paw_as_gipaw:
        explicit_gipaw_orbitals = ""
        paw_data = f"""\
  <PP_NONLOCAL>
    <PP_BETA.1 cutoff_radius="{cutoff_radius}">1 0.5</PP_BETA.1>
  </PP_NONLOCAL>
  <PP_FULL_WFC number_of_wfc="1">
    <PP_AEWFC.1>{valence_ae_values}</PP_AEWFC.1>
  </PP_FULL_WFC>
"""
    path.write_text(
        f"""\
<UPF version="2.0.1">
  <PP_HEADER element="{element}" pseudo_type="PAW" is_paw="true"
    has_gipaw="true" functional="SLA PW PBX PBC"
    paw_as_gipaw="{'true' if paw_as_gipaw else 'false'}"
    z_valence="{z_valence}"/>
  <PP_MESH zmesh="{atomic_number}"/>
  {paw_data}
  <PP_GIPAW>
    <PP_GIPAW_CORE_ORBITALS
      number_of_core_orbitals="{len(core_orbitals)}">
      {core_xml}
    </PP_GIPAW_CORE_ORBITALS>
    {explicit_gipaw_orbitals}
  </PP_GIPAW>
</UPF>
""",
        encoding="utf-8",
    )
    return path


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
def test_qe_check_finds_explicit_or_colocated_gipaw_without_pw_path_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: None)
    monkeypatch.delenv("QE_BIN", raising=False)
    monkeypatch.delenv("QUES_BIN", raising=False)
    monkeypatch.delenv("GIPAW_BIN", raising=False)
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
def test_qe_check_supports_separate_gipaw_path_and_path_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    qe_dir = tmp_path / "qe" / "bin"
    qe_dir.mkdir(parents=True)
    (qe_dir / "pw.x").write_bytes(b"pw")
    gipaw_dir = tmp_path / "gipaw" / "bin"
    gipaw_dir.mkdir(parents=True)
    gipaw_path = gipaw_dir / "gipaw.x"
    gipaw_path.write_bytes(b"gipaw")

    monkeypatch.setattr(
        bootstrap.shutil,
        "which",
        lambda name: str(gipaw_path) if name == "gipaw.x" else None,
    )
    monkeypatch.delenv("GIPAW_BIN", raising=False)

    discovered = bootstrap.check_quantum_espresso(
        str(qe_dir), str(gipaw_path)
    )
    assert discovered.status == "installed"
    assert discovered.resolved_paths == {
        "pw.x": str((qe_dir / "pw.x").resolve()),
        "gipaw.x": str(gipaw_path.resolve()),
    }

    path_fallback = bootstrap.check_quantum_espresso(str(qe_dir))
    assert path_fallback.status == "installed"
    assert path_fallback.resolved_paths == discovered.resolved_paths

    monkeypatch.setenv("GIPAW_BIN", str(gipaw_dir))
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: None)
    env_fallback = bootstrap.check_quantum_espresso(str(qe_dir))
    assert env_fallback.status == "installed"
    assert env_fallback.resolved_paths == discovered.resolved_paths


@pytest.mark.unit
def test_qe_profile_does_not_invent_missing_gipaw_path(tmp_path: Path) -> None:
    pw_path = tmp_path / "pw.x"
    pw_path.write_bytes(b"pw")
    results = [
        bootstrap.CheckResult(
            "quantum-espresso",
            "dft-periodic",
            "partial",
            "gipaw missing",
            resolved_path=str(pw_path),
            sha256="pw-hash",
            digests={"pw.x": "pw-hash"},
            resolved_paths={"pw.x": str(pw_path)},
        ),
        bootstrap.CheckResult("orca", "dft-cluster", "missing_manual", "missing"),
        bootstrap.CheckResult("vasp", "dft-periodic", "missing_manual", "missing"),
    ]
    profile_path = tmp_path / "profile.yaml"

    bootstrap.write_profile_draft(str(profile_path), results)

    profile = profile_path.read_text(encoding="utf-8")
    assert '"gipaw.x": null' in profile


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
def test_data_install_uses_only_implemented_database_clients(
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

    bootstrap.install_python_dependencies("data", results)

    assert [command[-1] for command in commands] == ["jarvis-tools"]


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
        name="broken-package",
        group="data",
        status="failed",
        command=("python", "-m", "pip", "install", "broken-package"),
        exit_code=2,
        error_summary="metadata generation failed",
        remediation="Use Python 3.12 and retry with --no-build-isolation -v.",
    )

    bootstrap.print_install_summary([outcome])

    output = capsys.readouterr().out
    assert "Installation summary: 0 succeeded, 1 failed" in output
    assert "- broken-package: FAILED" in output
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
def test_bootstrap_cli_runs_per_element_resolution_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = tmp_path / "pseudo"
    output = tmp_path / "selected"
    backup = tmp_path / "backup"
    audits: list[str | None] = []
    calls: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
    selected = bootstrap.ResolvedUpfCandidate(
        element="C",
        status="valid_gipaw",
        file_path=str(output / "C.UPF"),
        sha256="digest",
        source=bootstrap.PSLIBRARY_REPO_URL,
        source_dir=str(output),
        gipaw_compatible=True,
    )

    def audit(args: argparse.Namespace) -> list[bootstrap.CheckResult]:
        audits.append(args.pseudo_dir)
        return [
            bootstrap.CheckResult(
                "qe-pseudopotentials",
                "dft-periodic",
                "installed",
                "valid",
            )
        ]

    def resolve(
        pseudo_dir: str,
        elements: Sequence[str],
        *,
        extra_dirs: Sequence[str],
        install_sources: Sequence[str],
        **kwargs: object,
    ) -> dict[str, bootstrap.ResolvedUpfCandidate]:
        assert Path(pseudo_dir) == primary
        calls.append((tuple(extra_dirs), tuple(install_sources)))
        return {"C": selected}

    monkeypatch.setattr(bootstrap, "audit_dependencies", audit)
    monkeypatch.setattr(
        bootstrap, "install_python_dependencies", lambda *args, **kwargs: []
    )
    monkeypatch.setattr(
        bootstrap, "install_resolved_pseudopotentials", resolve
    )
    monkeypatch.setattr(bootstrap, "probe_hpc_modules", lambda: [])

    status = bootstrap.main(
        [
            "--install",
            "--pseudo-resolve",
            "--pseudo-dir",
            str(primary),
            "--pseudo-output-dir",
            str(output),
            "--pseudo-elements",
            "C",
            "--pseudo-extra-dir",
            str(backup),
            "--pseudo-install-source",
            "sssp",
            "--pseudo-install-source",
            "pslibrary",
        ]
    )

    assert status == 0
    assert calls == [((str(backup),), ("sssp", "pslibrary"))]
    assert audits[-1] == str(output)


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
        resolved_paths={
            "pw.x": str(tmp_path / "pw.x"),
            "gipaw.x": str(tmp_path / "separate" / "gipaw.x"),
        },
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
    assert str(tmp_path / "separate" / "gipaw.x") in profile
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
            "--gipaw-bin",
            "/site/gipaw/bin/gipaw.x",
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
            "--gipaw-bin",
            "/site/gipaw/bin/gipaw.x",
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

    manifest = bootstrap.install_pseudopotentials(
        str(target), source="sssp"
    )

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


@pytest.mark.unit
def test_enable_gipaw_reconstruction_sets_both_qe_flags(tmp_path: Path) -> None:
    input_path = tmp_path / "C.in"
    input_path.write_text(
        """\
&input
  zed=6.
/
&inputp
  lgipaw_reconstruction=.false.,
  lpaw=.true.
/
""",
        encoding="utf-8",
    )

    bootstrap._enable_gipaw_reconstruction(input_path)
    bootstrap._enable_gipaw_reconstruction(input_path)

    text = input_path.read_text(encoding="utf-8")
    assert text.count("lgipaw_reconstruction=.true.") == 1
    assert text.count("use_paw_as_gipaw=.true.") == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    ("filename", "kwargs", "expected"),
    (
        (
            "C.zero-cutoff.UPF",
            {"cutoff_radius": 0},
            "cutoff_radius must be > 0",
        ),
        (
            "C.zero-paw-radius.UPF",
            {"cutoff_radius": 0, "paw_as_gipaw": True},
            "PAW projector 1 cutoff_radius must be > 0",
        ),
        (
            "Cs.negative-valence.UPF",
            {
                "element": "Cs",
                "atomic_number": 55,
                "z_valence": -5,
                "core_orbitals": ((3, "0 0 0"),),
            },
            "z_valence must be > 0",
        ),
        (
            "H.duplicate-core.UPF",
            {
                "element": "H",
                "atomic_number": 1,
                "z_valence": 1,
                "core_orbitals": ((0, "1 0.5 0.1"),),
                "valence_ae_values": "1 0.5 0.1",
            },
            "duplicates a valence AE orbital",
        ),
        (
            "Si.missing-shells.UPF",
            {
                "element": "Si",
                "atomic_number": 14,
                "z_valence": 4,
            },
            "core orbital occupancy does not equal Z - z_valence",
        ),
    ),
)
def test_pseudopotential_check_rejects_up03_defects(
    tmp_path: Path,
    filename: str,
    kwargs: dict[str, object],
    expected: str,
) -> None:
    _write_upf(tmp_path / filename, **kwargs)

    result = bootstrap.check_pseudopotentials(str(tmp_path))

    assert result.status == "partial"
    assert filename in result.detail
    assert expected in result.detail


@pytest.mark.unit
def test_pseudopotential_check_rejects_zero_core_orbital(tmp_path: Path) -> None:
    _write_upf(tmp_path / "C.UPF", core_orbitals=((0, "0 0 0"),))

    result = bootstrap.check_pseudopotentials(str(tmp_path))

    assert result.status == "partial"
    assert "core orbital 1 is all zero" in result.detail


@pytest.mark.unit
def test_pseudopotential_check_accepts_valid_gipaw_data(tmp_path: Path) -> None:
    upf = tmp_path / "C.UPF"
    _write_upf(upf)
    (tmp_path / "SHA256SUMS").write_text(
        f"{bootstrap._sha256_file(upf)}  C.UPF\n", encoding="utf-8"
    )
    (tmp_path / "PSLIBRARY_BUILD_REPORT.json").write_text(
        json.dumps({"failed_inputs": []}),
        encoding="utf-8",
    )

    result = bootstrap.check_pseudopotentials(str(tmp_path))

    assert result.status == "installed"
    assert "Compatibility audit failed" not in result.detail


@pytest.mark.unit
def test_pseudopotential_check_verifies_manifest_content(tmp_path: Path) -> None:
    upf = tmp_path / "C.UPF"
    _write_upf(upf)
    manifest = tmp_path / "SHA256SUMS"
    manifest.write_text(f"{'0' * 64}  C.UPF\n", encoding="utf-8")

    result = bootstrap.check_pseudopotentials(str(tmp_path))

    assert result.status == "partial"
    assert "C.UPF SHA-256 differs" in result.detail


@pytest.mark.unit
def test_pseudopotential_check_accepts_paw_as_gipaw_data(
    tmp_path: Path,
) -> None:
    _write_upf(tmp_path / "C.UPF", paw_as_gipaw=True)

    result = bootstrap.check_pseudopotentials(str(tmp_path))

    assert result.status == "installed"
    assert "Compatibility audit failed" not in result.detail


@pytest.mark.unit
def test_pseudopotential_check_surfaces_failed_build_inputs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _write_upf(tmp_path / "C.UPF")
    (tmp_path / "PSLIBRARY_BUILD_REPORT.json").write_text(
        json.dumps(
            {
                "failed_inputs": [
                    {
                        "input": "Au.pbe-spfn-kjpaw_psl.1.0.0.in",
                        "error": "Errors in PS-KS equation",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = bootstrap.check_pseudopotentials(str(tmp_path))
    bootstrap.print_audit([result])

    assert result.status == "partial"
    assert "partial generation for Au" in result.detail
    output = capsys.readouterr().out
    assert "PARTIAL" in output
    assert "Au.pbe-spfn-kjpaw_psl.1.0.0.in" in output


@pytest.mark.unit
def test_resolve_element_upfs_prefers_passing_deterministic_variant(
    tmp_path: Path,
) -> None:
    bad = _write_upf(
        tmp_path / "C.pbe-n-kjpaw_psl.1.0.0.UPF",
        cutoff_radius=0,
    )
    expected = _write_upf(
        tmp_path / "C.pbe-spn-kjpaw_psl.1.0.0.UPF",
    )
    _write_upf(tmp_path / "C.pbe-dn-kjpaw_psl.1.0.0.UPF")

    resolved = bootstrap.resolve_element_upfs(tmp_path, ["C"])

    candidate = resolved["C"]
    assert candidate.status == "valid_gipaw"
    assert candidate.gipaw_compatible is True
    assert candidate.file_path == str(
        (tmp_path / "C.pbe-dn-kjpaw_psl.1.0.0.UPF").resolve()
    )
    assert candidate.file_path != str(bad.resolve())
    assert candidate.file_path != str(expected.resolve())
    assert candidate.sha256 == bootstrap._sha256_file(Path(candidate.file_path))
    assert candidate.source == bootstrap.PSLIBRARY_REPO_URL


@pytest.mark.unit
def test_resolve_element_upfs_searches_and_revalidates_extra_dirs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    staging = tmp_path / "trusted-staging"
    staging.mkdir()
    upf = _write_upf(staging / "Si.pbe-kjpaw_psl.1.0.0.UPF")
    inspected: list[Path] = []
    inspect = bootstrap._inspect_upf

    def recording_inspect(path: Path) -> dict[str, object]:
        inspected.append(path)
        return inspect(path)

    monkeypatch.setattr(bootstrap, "_inspect_upf", recording_inspect)

    candidate = bootstrap.resolve_element_upfs(
        tmp_path / "empty",
        ["Si"],
        extra_dirs=(staging,),
    )["Si"]

    assert candidate.status == "valid_gipaw"
    assert candidate.file_path == str(upf.resolve())
    assert inspected == [upf]


@pytest.mark.unit
def test_resolve_element_upfs_rejects_bad_candidate_with_reasons(
    tmp_path: Path,
) -> None:
    _write_upf(
        tmp_path / "C.pbe-n-kjpaw_psl.1.0.0.UPF",
        cutoff_radius=0,
    )

    candidate = bootstrap.resolve_element_upfs(tmp_path, ["C"])["C"]

    assert candidate.status == "unavailable"
    assert candidate.file_path is None
    assert candidate.sha256 is None
    assert candidate.gipaw_compatible is False
    assert candidate.failure_reasons
    assert "cutoff_radius must be > 0" in " ".join(candidate.reasons)


@pytest.mark.unit
def test_resolve_element_upfs_reports_no_valid_gipaw_upf(
    tmp_path: Path,
) -> None:
    candidate = bootstrap.resolve_element_upfs(tmp_path, ["Mg"])["Mg"]

    assert candidate.status == "unavailable"
    assert candidate.gipaw_compatible is False
    assert candidate.file_path is None
    assert "No candidate PBE PAW UPF found for Mg" in " ".join(candidate.reasons)


@pytest.mark.unit
def test_resolve_element_upfs_rechecks_install_fallback(tmp_path: Path) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []

    def install(elements: Sequence[str]) -> Path:
        calls.append(("pslibrary", tuple(elements)))
        target = tmp_path / "installed"
        target.mkdir(parents=True, exist_ok=True)
        return _write_upf(target / "C.pbe-n-kjpaw_psl.1.0.0.UPF")

    candidate = bootstrap.resolve_element_upfs(
        tmp_path / "installed",
        ["C"],
        allow_install=True,
        fallback_installer=install,
    )["C"]

    assert calls == [("pslibrary", ("C",))]
    assert candidate.status == "valid_gipaw"
    assert candidate.gipaw_compatible is True


@pytest.mark.unit
def test_install_resolved_pseudopotentials_uses_source_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = tmp_path / "primary"
    backup = tmp_path / "ceresoli-backup"
    output = tmp_path / "assembled"
    backup.mkdir()
    _write_upf(backup / "C.pbe-n-kjpaw_psl.1.0.0.UPF")
    calls: list[tuple[str, tuple[str, ...], Path]] = []

    def install(
        pseudo_dir: str,
        *,
        source: str,
        elements: Sequence[str],
        **kwargs: object,
    ) -> Path:
        staging = Path(pseudo_dir)
        calls.append((source, tuple(elements), staging))
        if source == "pslibrary":
            staging.mkdir(parents=True, exist_ok=True)
            for element in elements:
                _write_upf(
                    staging / f"{element}.pbe-n-kjpaw_psl.1.0.0.UPF",
                    cutoff_radius=0,
                )
        elif source == "sssp":
            staging.mkdir(parents=True, exist_ok=True)
            _write_upf(
                staging / "N.pbe-kjpaw_psl.1.0.0.UPF",
                element="N",
                atomic_number=7,
                z_valence=5,
                core_orbitals=((0, "1 0.5 0.1"),),
            )
        return staging / "SHA256SUMS"

    monkeypatch.setattr(bootstrap, "install_pseudopotentials", install)

    resolved = bootstrap.install_resolved_pseudopotentials(
        primary,
        ["C", "N"],
        output_dir=output,
        extra_dirs=(backup,),
        install_sources=("pslibrary", "sssp"),
    )

    assert calls[0][0:2] == ("pslibrary", ("N",))
    assert calls[1][0:2] == ("sssp", ("N",))
    assert resolved["C"].gipaw_compatible is True
    assert resolved["N"].gipaw_compatible is True
    assert sorted(path.name for path in output.glob("*.UPF")) == [
        "C.pbe-n-kjpaw_psl.1.0.0.UPF",
        "N.pbe-kjpaw_psl.1.0.0.UPF",
    ]
    assert (output / "SHA256SUMS").is_file()
    report = json.loads(
        (output / "UPF_RESOLUTION_REPORT.json").read_text(encoding="utf-8")
    )
    assert report["unavailable_elements"] == []


@pytest.mark.unit
def test_downloaded_pseudopotential_archive_is_installed_safely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        content = b"<UPF version=\"2.0.1\"><PP_HEADER/></UPF>"
        info = tarfile.TarInfo("pseudos/C.UPF")
        info.size = len(content)
        archive.addfile(info, io.BytesIO(content))
    payload.seek(0)
    monkeypatch.setattr(
        bootstrap.urllib.request,
        "urlopen",
        lambda url, timeout: io.BytesIO(payload.getvalue()),
    )

    manifest = bootstrap.install_pseudopotentials(
        str(tmp_path / "pseudodojo"),
        source="pseudodojo",
    )

    assert (manifest.parent / "C.UPF").is_file()
    assert "C.UPF" in manifest.read_text(encoding="utf-8")


@pytest.mark.unit
def test_resolution_expands_all_to_every_periodic_table_element(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, tuple[str, ...]]] = []

    def install(
        pseudo_dir: str,
        *,
        source: str,
        elements: Sequence[str],
        **kwargs: object,
    ) -> Path:
        calls.append((source, tuple(elements)))
        raise RuntimeError("mock source unavailable")

    monkeypatch.setattr(bootstrap, "install_pseudopotentials", install)

    resolved = bootstrap.install_resolved_pseudopotentials(
        tmp_path,
        ["all"],
        output_dir=tmp_path / "resolved",
        install_sources=("pslibrary",),
    )

    assert tuple(resolved) == bootstrap.PERIODIC_ELEMENTS
    assert calls == [
        ("pslibrary", bootstrap.PSLIBRARY_SUPPORTED_ELEMENTS),
    ]


@pytest.mark.unit
def test_resolution_parser_defaults_to_all_trusted_download_sources() -> None:
    args = bootstrap.build_parser().parse_args(["--pseudo-resolve"])

    assert args.pseudo_install_source is None
    assert args.pseudo_output_dir is None
