from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from spinham_ml.dft_backends.gipaw_parse import GipawParseError
from spinham_ml.dft_backends.qe_scf_xml import read_scf_xml

XML = (
    Path(__file__).parents[1]
    / "evidence"
    / "gp02-c-n-smoke"
    / "out"
    / ("gp02_c_n_smoke.xml")
)


def test_gp02_scf_xml_values() -> None:
    result = read_scf_xml(XML)
    assert result.symbols == ("N",) + ("C",) * 7
    assert result.positions_bohr.shape == (8, 3)
    np.testing.assert_allclose(result.positions_bohr[1], [0.0, 3.370161, 3.370161])
    np.testing.assert_allclose(result.cell_bohr, np.eye(3) * 6.740322)
    assert result.tot_charge == 0.0
    assert result.tot_magnetization_input == 1.0
    assert result.total_magnetization == pytest.approx(1.0, abs=1e-12)
    assert result.absolute_magnetization == pytest.approx(1.090216696556152)
    assert len(result.provenance["scf_xml_sha256"]) == 64


@pytest.mark.parametrize(
    ("old", "new", "code"),
    (
        (
            '<atom name="C" index="3">',
            '<atom name="C" index="9">',
            "E08",
        ),
        (
            "<tot_charge>0.000000000000000E+000</tot_charge>",
            "<tot_charge>x</tot_charge>",
            "E12",
        ),
        ("<a2>", "<b2>", "E12"),
    ),
)
def test_malformed_xml_is_refused(
    tmp_path: Path, old: str, new: str, code: str
) -> None:
    text = XML.read_text(encoding="utf-8")
    assert old in text
    # the output section is the second structure; edit the last occurrence
    position = text.rindex(old) if old.startswith("<atom") else text.index(old)
    path = tmp_path / "pw.xml"
    path.write_text(
        text[:position] + new + text[position + len(old) :], encoding="utf-8"
    )
    with pytest.raises(GipawParseError) as caught:
        read_scf_xml(path)
    assert caught.value.code == code


def test_unreadable_and_truncated_xml(tmp_path: Path) -> None:
    with pytest.raises(GipawParseError) as caught:
        read_scf_xml(tmp_path / "absent.xml")
    assert caught.value.code == "E12"
    bad = tmp_path / "bad.xml"
    bad.write_text("<qes:espresso>", encoding="utf-8")
    with pytest.raises(GipawParseError):
        read_scf_xml(bad)
