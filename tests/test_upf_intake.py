from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from scripts import qe_species_smoke as smoke
from scripts import upf_intake as intake
from tests.test_bootstrap_dependencies import _write_upf

C_NAME = "C.pbe-n-kjpaw_psl.1.0.0.UPF"
N_NAME = "N.pbe-n-kjpaw_psl.1.0.0.UPF"


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "mine"
    (source / "nested").mkdir(parents=True)
    _write_upf(source / C_NAME)
    _write_upf(
        source / "nested" / N_NAME,
        element="N",
        atomic_number=7,
        z_valence=5,
        core_orbitals=((0, "1 0.5 0.1"),),
    )
    (source / "bad.UPF").write_text("<UPF", encoding="utf-8")
    return source


def test_stage_local_folder_hashes_gates_and_proposes_unapproved_pins(tmp_path) -> None:
    source = _source(tmp_path)
    staging = tmp_path / "staging"
    record = intake.stage_upfs(intake.parse_source(str(source)), staging, label="mine")

    target = Path(record["staging_dir"])
    assert target.parent == staging.resolve()
    by_name = {item["file"]: item for item in record["files"]}
    assert by_name[C_NAME]["up03_passes"] is True
    assert by_name["bad.UPF"]["up03_passes"] is False
    assert by_name["bad.UPF"]["element"] is None
    assert intake.verify_staged(target) == []
    assert record["scientific_acceptance"] is False

    proposal = target / "proposed_pins.yaml"
    with pytest.raises(smoke.SmokeError, match="proposal"):
        smoke.load_pins(proposal)
    pins = smoke.load_pins(proposal, allow_proposal=True)
    assert set(pins) == {"C"} or set(pins) == {"C", "N"}
    assert smoke.verify_pins(pins, target) == []

    (target / C_NAME).write_text("tampered", encoding="utf-8")
    assert any("differs" in problem for problem in intake.verify_staged(target))


def test_staging_must_stay_clear_of_the_standard_directory(tmp_path) -> None:
    standard = tmp_path / "pseudo"
    standard.mkdir()
    spec = intake.parse_source(str(_source(tmp_path)))
    for staging in (standard, standard / "user", tmp_path):
        with pytest.raises(intake.IntakeError, match="separate"):
            intake.stage_upfs(spec, staging, pseudo_dir=standard)
    assert list(standard.iterdir()) == []


def test_duplicate_names_and_subdir_escape_fail_closed(tmp_path) -> None:
    source = _source(tmp_path)
    shutil.copyfile(source / C_NAME, source / "nested" / C_NAME)
    with pytest.raises(intake.IntakeError, match="duplicate"):
        intake.stage_upfs(intake.parse_source(str(source)), tmp_path / "s")
    with pytest.raises(intake.IntakeError, match="escapes"):
        intake.collect_upfs(source, "..")


def test_symlinks_are_not_followed(tmp_path) -> None:
    source = _source(tmp_path)
    outside = _write_upf(tmp_path / "O.pbe-n-kjpaw_psl.1.0.0.UPF", element="O")
    (source / "link.UPF").symlink_to(outside)
    assert "link.UPF" not in {p.name for p in intake.collect_upfs(source)}


@pytest.mark.parametrize(
    ("url", "ref", "subdir"),
    [
        ("https://github.com/o/r", None, None),
        ("https://github.com/o/r.git", None, None),
        ("https://github.com/o/r/tree/v1/pseudos/pbe", "v1", "pseudos/pbe"),
        ("https://github.com/o/r/blob/abc123/pseudos/C.upf", "abc123", "pseudos/C.upf"),
        (
            "https://raw.githubusercontent.com/o/r/main/pseudos/C.upf",
            "main",
            "pseudos/C.upf",
        ),
    ],
)
def test_github_links_resolve_to_clone_ref_and_subdir(url, ref, subdir) -> None:
    spec = intake.parse_source(url)
    assert spec == intake.SourceSpec(
        "github", "https://github.com/o/r.git", ref, subdir
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/o/r",
        "https://gitlab.com/o/r",
        "https://user:tok@github.com/o/r",
        "https://github.com/o",
        "https://github.com/o/r/issues/3",
        "git@github.com:o/r.git",
        "https://github.com/o/r;rm",
    ],
)
def test_non_github_or_unsafe_sources_are_rejected(url) -> None:
    with pytest.raises(intake.IntakeError):
        intake.parse_source(url)


def test_ref_option_cannot_inject_git_flags() -> None:
    with pytest.raises(intake.IntakeError, match="ref"):
        intake.parse_source("https://github.com/o/r", ref="--upload-pack=x")


@pytest.mark.skipif(shutil.which("git") is None, reason="git is required")
def test_git_intake_records_the_resolved_commit(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _write_upf(repo / C_NAME)
    (repo / "LICENSE").write_text("GPL", encoding="utf-8")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-qm", "x"], cwd=repo, check=True)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    spec = intake.SourceSpec("github", str(repo), None, None)
    record = intake.stage_upfs(spec, tmp_path / "staging", label="gh")

    assert record["source"]["commit"] == commit
    assert record["source"]["license_files"] == ["LICENSE"]
    assert [item["file"] for item in record["files"]] == [C_NAME]


def test_cli_stage_and_verify(tmp_path, capsys) -> None:
    source = _source(tmp_path)
    code = intake.main(
        [
            "stage",
            "--source",
            str(source),
            "--staging-dir",
            str(tmp_path / "st"),
            "--pseudo-dir",
            str(tmp_path / "standard"),
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == 0
    assert C_NAME in report["up03_passing"]
    assert intake.main(["verify", "--staged-dir", report["staging_dir"]]) == 0


def test_mixed_origin_pin_table_is_rejected(tmp_path) -> None:
    entry = {
        "file": C_NAME,
        "sha256": "0" * 64,
        "status": "pinned_pending_smoke",
        "origin": "user_supplied",
    }
    path = tmp_path / "pins.yaml"
    path.write_text(
        yaml.safe_dump({"schema_version": 1, "species": {"C": entry}}),
        encoding="utf-8",
    )
    with pytest.raises(smoke.SmokeError, match="mixes origins"):
        smoke.load_pins(path)


def test_legacy_fortran_boolean_header_flags_pass_the_structural_gate(tmp_path) -> None:
    path = _write_upf(tmp_path / C_NAME, paw_as_gipaw=True)
    text = path.read_text(encoding="utf-8")
    for name in ("is_paw", "has_gipaw", "paw_as_gipaw"):
        text = text.replace(f'{name}="true"', f'{name}="T"')
    path.write_text(text, encoding="utf-8")
    record = intake._assess(path, C_NAME)
    assert record["issues"] == []


def test_file_name_must_match_the_element_stored_in_the_upf(tmp_path) -> None:
    mislabelled = _write_upf(tmp_path / N_NAME)  # carbon content, nitrogen name
    record = intake._assess(mislabelled, N_NAME)
    assert record["up03_passes"] is False
    assert any("PP_HEADER element is C" in issue for issue in record["issues"])
    assert any("zmesh" in issue for issue in record["issues"])


def test_staging_inside_the_source_folder_is_refused(tmp_path) -> None:
    source = _source(tmp_path)
    with pytest.raises(intake.IntakeError, match="inside the source"):
        intake.stage_upfs(intake.parse_source(str(source)), source / "quarantine")
