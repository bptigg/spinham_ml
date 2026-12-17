"""Key-for-key input renderers for the NV- pilot (Tier M work-package item 4).

Every emitted key is listed in "S0 input specification" or "Defect-stage input
specification" of ``docs/qe04_nv_pilot_tier_h_protocol.md``. Fixed values are read
from the loaded protocol (``Protocol.get``), so a missing value or an unfilled
``DATA_SLOT`` refuses by field name instead of defaulting. Only the values a
ladder rung varies are arguments. Renderers return text and never write files,
run anything, or choose resources.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .qe_protocol import (
    Protocol,
    ProtocolError,
    ProtocolRefusal,
    validate_geometry,
)

S0 = "stages.S0_pristine_lattice"
DEFECT = "defect_stage_fixed"
STATE = "state_check"


def _num(value: float | int) -> str:
    """Fortran-safe number: ints as-is, floats with ``g`` so ``1e-10`` stays short."""
    if isinstance(value, bool):
        raise ProtocolError("booleans are not numbers")
    if isinstance(value, int):
        return str(value)
    return format(float(value), ".10g")


def _bool(value: bool) -> str:
    return ".true." if value else ".false."


def _q(text: str) -> str:
    if "'" in text or "\n" in text:
        raise ProtocolError(f"unsafe character in input string {text!r}")
    return f"'{text}'"


def _namelist(name: str, items: Sequence[tuple[str, str]]) -> list[str]:
    return [f"&{name}", *(f"    {key} = {value}" for key, value in items), "/"]


def _kgrid(n: int) -> str:
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ProtocolError("k-grid size must be a positive integer")
    return f"K_POINTS automatic\n{n} {n} {n} 0 0 0"


def _common_paths(
    prefix: str, pseudo_dir: str, outdir: str, title: str
) -> list[tuple[str, str]]:
    for label, text in (
        ("prefix", prefix),
        ("pseudo_dir", pseudo_dir),
        ("outdir", outdir),
    ):
        if not text:
            raise ProtocolRefusal(f"{label}: owner-supplied value required")
    return [
        ("prefix", _q(prefix)),
        ("pseudo_dir", _q(pseudo_dir)),
        ("outdir", _q(outdir)),
        ("title", _q(title)),
    ]


def _pin_file(pins: Mapping[str, Mapping[str, Any]], element: str) -> str:
    try:
        return str(pins[element]["file"])
    except KeyError as error:
        raise ProtocolRefusal(
            f"pins.{element}.file: no pinned UPF for {element}"
        ) from error


def render_s0_input(
    protocol: Protocol,
    *,
    calculation: str,
    a_angstrom: float | None = None,
    ecutwfc_ry: int | float,
    k_grid_n: int,
    pins: Mapping[str, Mapping[str, Any]],
    pseudo_dir: str,
    outdir: str,
    prefix: str,
    title: str,
    cell_rows_angstrom: Sequence[Sequence[float]] | None = None,
) -> str:
    """Pristine 2-atom FCC input (``vc-relax`` rungs, ``scf`` final SCF).

    The ``scf`` form (relaxed cell via ``cell_rows_angstrom``) omits ``&ions``/``&cell``
    namelists and the relax-only thresholds; those have no meaning for ``scf`` and the
    other keys are unchanged.
    """
    protocol.require_renderable()
    if calculation not in ("vc-relax", "scf"):
        raise ProtocolError("S0 calculation must be 'vc-relax' or 'scf'")
    g = protocol.get
    ratio = g(f"{S0}.ecutrho_over_ecutwfc")
    ecutwfc = _num(ecutwfc_ry)
    ecutrho = _num(ratio * ecutwfc_ry)
    if cell_rows_angstrom is None:
        a = (
            a_angstrom
            if a_angstrom is not None
            else g(f"{S0}.starting_lattice_angstrom")
        )
        factors = g(f"{S0}.cell_primitive_fcc_angstrom_factors")
        cell_rows_angstrom = [[a * f for f in row] for row in factors]
    outputs = g(f"{S0}.outputs_requested")
    control = [
        ("calculation", _q(calculation)),
        ("restart_mode", _q(g(f"{S0}.technical_keys.restart_mode"))),
        *_common_paths(prefix, pseudo_dir, outdir, title),
        ("verbosity", _q(outputs["verbosity"])),
        ("disk_io", _q(outputs["disk_io"])),
        ("tprnfor", _bool(outputs["tprnfor"])),
        ("tstress", _bool(outputs["tstress"])),
    ]
    if calculation == "vc-relax":
        control += [
            ("nstep", _num(g(f"{S0}.nstep"))),
            ("etot_conv_thr", _num(g(f"{S0}.etot_conv_thr_ry"))),
            ("forc_conv_thr", _num(g(f"{S0}.forc_conv_thr_ry_per_bohr"))),
        ]
    atoms = g(f"{S0}.atoms_crystal")
    system = [
        ("ibrav", _num(g(f"{S0}.ibrav"))),
        ("nat", _num(len(atoms))),
        ("ntyp", "1"),
        ("ecutwfc", ecutwfc),
        ("ecutrho", ecutrho),
        ("nspin", "1"),
        ("tot_charge", _num(g(f"{S0}.tot_charge"))),
        ("occupations", _q(g(f"{S0}.occupations"))),
    ]
    electrons = [
        ("conv_thr", _num(g(f"{S0}.conv_thr_ry"))),
        ("electron_maxstep", _num(g(f"{S0}.electron_maxstep"))),
        ("mixing_mode", _q(g(f"{S0}.mixing_mode"))),
        ("mixing_beta", _num(g(f"{S0}.mixing_beta"))),
        ("diagonalization", _q(g(f"{S0}.diagonalization"))),
        ("startingpot", _q(g(f"{S0}.startingpot"))),
        ("startingwfc", _q(g(f"{S0}.startingwfc"))),
    ]
    lines = [
        *_namelist("control", control),
        *_namelist("system", system),
        *_namelist("electrons", electrons),
    ]
    if calculation == "vc-relax":
        lines += _namelist("ions", [("ion_dynamics", _q(g(f"{S0}.ion_dynamics")))])
        lines += _namelist(
            "cell",
            [
                ("cell_dynamics", _q(g(f"{S0}.cell_dynamics"))),
                ("cell_dofree", _q(g(f"{S0}.cell_dofree"))),
                ("press", _num(g(f"{S0}.press"))),
                ("press_conv_thr", _num(g(f"{S0}.press_conv_thr_kbar"))),
                ("cell_factor", _num(g(f"{S0}.cell_factor"))),
            ],
        )
    carbon_mass = g(f"{S0}.technical_keys.atomic_species_mass_amu")
    lines += ["", "ATOMIC_SPECIES"]
    lines.append(
        f"C {_num(carbon_mass)} {_pin_file(pins, 'C')}"
    )
    lines += ["", "CELL_PARAMETERS angstrom"]
    lines += [
        " ".join(format(float(x), ".12f") for x in row) for row in cell_rows_angstrom
    ]
    lines += ["", "ATOMIC_POSITIONS crystal"]
    lines += ["C " + " ".join(format(float(x), ".12f") for x in atom) for atom in atoms]
    lines += ["", _kgrid(k_grid_n), ""]
    return "\n".join(lines)


def _defect_species(
    protocol: Protocol, pins: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    masses = protocol.get(f"{DEFECT}.technical_keys.atomic_species_mass_amu")
    order = protocol.get(f"{DEFECT}.geometry_keys.species_order")
    lines = ["ATOMIC_SPECIES"]
    for element in order:
        lines.append(f"{element} {_num(masses[element])} {_pin_file(pins, element)}")
    return lines


def _defect_geometry_lines(geometry: Mapping[str, Any]) -> tuple[list[str], int]:
    validate_geometry(geometry)
    atoms = geometry["atoms"]
    lines = ["", "CELL_PARAMETERS angstrom"]
    lines += [" ".join(row) for row in geometry["lattice_vectors_angstrom"]]
    lines += ["", "ATOMIC_POSITIONS crystal"]
    lines += [f"{a['element']} " + " ".join(a["position_crystal"]) for a in atoms]
    return lines, len(atoms)


def _defect_input(
    protocol: Protocol,
    geometry: Mapping[str, Any],
    *,
    calculation: str,
    ecutwfc_ry: int | float,
    ecutrho_ry: int | float,
    conv_thr_ry: float,
    k_grid_n: int,
    pins: Mapping[str, Mapping[str, Any]],
    pseudo_dir: str,
    outdir: str,
    prefix: str,
    title: str,
    symmetry_check: bool,
    state_check: bool,
    nbnd: int | None,
    degauss_ry: float | None,
) -> str:
    g = protocol.get
    outputs = g(f"{DEFECT}.outputs_requested")
    control = [
        ("calculation", _q(calculation)),
        ("restart_mode", _q(g(f"{DEFECT}.technical_keys.restart_mode"))),
        *_common_paths(prefix, pseudo_dir, outdir, title),
        ("verbosity", _q(outputs["verbosity"])),
        ("disk_io", _q(outputs["disk_io"])),
        ("tprnfor", _bool(outputs["tprnfor"])),
    ]
    if calculation == "relax":
        control += [
            ("nstep", _num(g(f"{DEFECT}.nstep"))),
            ("etot_conv_thr", _num(g(f"{DEFECT}.etot_conv_thr_ry"))),
            ("forc_conv_thr", _num(g(f"{DEFECT}.forc_conv_thr_ry_per_bohr"))),
        ]
    geometry_lines, nat = _defect_geometry_lines(geometry)
    system: list[tuple[str, str]] = [
        ("ibrav", _num(g(f"{DEFECT}.geometry_keys.ibrav"))),
        ("nat", _num(nat)),
        ("ntyp", _num(g(f"{DEFECT}.geometry_keys.ntyp"))),
        ("ecutwfc", _num(ecutwfc_ry)),
        ("ecutrho", _num(ecutrho_ry)),
        ("nspin", _num(g(f"{DEFECT}.nspin"))),
        ("tot_charge", _num(g(f"{DEFECT}.tot_charge"))),
        ("assume_isolated", _q(g(f"{DEFECT}.assume_isolated"))),
    ]
    if state_check:
        if nbnd is None or degauss_ry is None:
            raise ProtocolRefusal("state check: nbnd and degauss are required")
        start = g(f"{STATE}.starting_magnetization")
        system += [
            ("occupations", _q("smearing")),
            ("smearing", _q(g(f"{STATE}.smearing"))),
            ("degauss", _num(degauss_ry)),
            ("nbnd", _num(nbnd)),
        ]
        order = g(f"{DEFECT}.geometry_keys.species_order")
        system += [
            (f"starting_magnetization({index})", _num(start[element]))
            for index, element in enumerate(order, start=1)
        ]
    else:
        system += [
            ("occupations", _q(g(f"{DEFECT}.occupations"))),
            ("tot_magnetization", _num(g(f"{DEFECT}.tot_magnetization"))),
        ]
    if symmetry_check:
        system += [("nosym", ".true."), ("noinv", ".true.")]
    electrons = [
        ("conv_thr", _num(conv_thr_ry)),
        ("electron_maxstep", _num(g(f"{DEFECT}.electron_maxstep"))),
        ("mixing_mode", _q(g(f"{DEFECT}.mixing_mode"))),
        ("mixing_beta", _num(g(f"{DEFECT}.mixing_beta"))),
        ("diagonalization", _q(g(f"{DEFECT}.diagonalization"))),
        ("startingpot", _q(g(f"{DEFECT}.startingpot"))),
        ("startingwfc", _q(g(f"{DEFECT}.startingwfc"))),
    ]
    lines = [
        *_namelist("control", control),
        *_namelist("system", system),
        *_namelist("electrons", electrons),
    ]
    if calculation == "relax":
        lines += _namelist("ions", [("ion_dynamics", _q(g(f"{DEFECT}.ion_dynamics")))])
    lines += [
        "",
        *_defect_species(protocol, pins),
        *geometry_lines,
        "",
        _kgrid(k_grid_n),
        "",
    ]
    return "\n".join(lines)


def render_defect_input(
    protocol: Protocol,
    geometry: Mapping[str, Any],
    *,
    calculation: str,
    ecutwfc_ry: int | float,
    ecutrho_ry: int | float,
    conv_thr_ry: float,
    k_grid_n: int,
    pins: Mapping[str, Mapping[str, Any]],
    pseudo_dir: str,
    outdir: str,
    prefix: str,
    title: str,
    symmetry_check: bool = False,
) -> str:
    """Production ``scf``/``relax`` input: fixed occupations, ``tot_magnetization = 2``.

    ``nbnd`` and ``nosym``/``noinv`` are deliberately absent unless ``symmetry_check``.
    """
    protocol.require_renderable()
    if calculation not in ("scf", "relax"):
        raise ProtocolError("defect calculation must be 'scf' or 'relax'")
    if symmetry_check and calculation != "scf":
        raise ProtocolError("the NV-10 symmetry-check run is an scf run")
    return _defect_input(
        protocol,
        geometry,
        calculation=calculation,
        ecutwfc_ry=ecutwfc_ry,
        ecutrho_ry=ecutrho_ry,
        conv_thr_ry=conv_thr_ry,
        k_grid_n=k_grid_n,
        pins=pins,
        pseudo_dir=pseudo_dir,
        outdir=outdir,
        prefix=prefix,
        title=title,
        symmetry_check=symmetry_check,
        state_check=False,
        nbnd=None,
        degauss_ry=None,
    )


def state_check_nbnd(supercell_n: int) -> int:
    """``N_up + 10`` with ``N_el = 32 n^3 - 2`` and ``N_up = N_el/2 + 1``."""
    n_el = 32 * supercell_n**3 - 2
    return n_el // 2 + 1 + 10


def render_state_check_input(
    protocol: Protocol,
    geometry: Mapping[str, Any],
    *,
    ecutwfc_ry: int | float,
    ecutrho_ry: int | float,
    conv_thr_ry: float,
    k_grid_n: int,
    pins: Mapping[str, Mapping[str, Any]],
    pseudo_dir: str,
    outdir: str,
    prefix: str,
    title: str,
) -> str:
    """NV-09 state-check ``scf`` (Gaussian smearing, free magnetization)."""
    protocol.require_renderable()
    return _defect_input(
        protocol,
        geometry,
        calculation="scf",
        ecutwfc_ry=ecutwfc_ry,
        ecutrho_ry=ecutrho_ry,
        conv_thr_ry=conv_thr_ry,
        k_grid_n=k_grid_n,
        pins=pins,
        pseudo_dir=pseudo_dir,
        outdir=outdir,
        prefix=prefix,
        title=title,
        symmetry_check=False,
        state_check=True,
        nbnd=state_check_nbnd(geometry["supercell_n"]),
        degauss_ry=protocol.get(f"{STATE}.degauss_ry"),
    )


def render_projwfc_input(protocol: Protocol, *, prefix: str, outdir: str) -> str:
    """``&PROJWFC`` with exactly the keys of the protocol; no other key."""
    protocol.require_renderable()
    keys = protocol.get(f"{STATE}.projwfc_input.keys")
    items = [
        ("prefix", _q(prefix)),
        ("outdir", _q(outdir)),
        ("lsym", _bool(keys["lsym"])),
        ("kresolveddos", _bool(keys["kresolveddos"])),
        ("filpdos", _q(keys["filpdos"])),
        ("filproj", _q(keys["filproj"])),
    ]
    return "\n".join([*_namelist("PROJWFC", items), ""])


def render_gipaw_input(
    protocol: Protocol,
    *,
    job: str,
    prefix: str,
    tmp_dir: str,
    species_constants: Mapping[str, Mapping[str, float]],
) -> str:
    """``&inputgipaw`` as in the retained GP-02/gp02b inputs (species order N, C).

    ``species_constants[element]`` carries ``nuclear_g_factor`` and
    ``quadrupole_moment_mb`` from the repository isotope table. No ``spline_ps``.
    """
    protocol.require_renderable()
    if job not in ("hyperfine", "efg"):
        raise ProtocolError("gipaw job must be 'hyperfine' or 'efg'")
    common = protocol.get(f"{STATE}.gipaw_input.common_keys")
    order = protocol.get(f"{DEFECT}.geometry_keys.species_order")
    items = [
        ("job", _q(job)),
        ("prefix", _q(prefix)),
        ("tmp_dir", _q(tmp_dir)),
        ("restart_mode", _q(common["restart_mode"])),
        ("verbosity", _q(common["verbosity"])),
    ]
    if job == "hyperfine":
        items.append(
            (
                "hfi_output_unit",
                _q(protocol.get(f"{STATE}.gipaw_input.hyperfine_keys.hfi_output_unit")),
            )
        )
    for index, element in enumerate(order, start=1):
        try:
            constants = species_constants[element]
        except KeyError as error:
            raise ProtocolRefusal(
                f"species_constants.{element}: missing isotope constants"
            ) from error
        if job == "hyperfine":
            items.append(
                (
                    f"hfi_nuclear_g_factor({index})",
                    repr(float(constants["nuclear_g_factor"])),
                )
            )
        else:
            items.append(
                (f"Q_efg({index})", repr(float(constants["quadrupole_moment_mb"])))
            )
    return "\n".join([*_namelist("inputgipaw", items), ""])
