# Tier H Decisions: NV- S5 `D_SS` Route via PyZFS

- **Record ID:** NV-S5-PYZFS-DECISIONS-v0.1 (2026-12-17)
- **Status:** `accepted` (owner, 2026-12-17). Z1, Z3 and Z4 as recommended;
  Z2 chose the converter after a feasibility probe. To be folded into NV
  protocol revision 13 (S2D/S5), together with the launch rulings. It refines
  [tier_h_nv_m6_conventions.md](tier_h_nv_m6_conventions.md) C5 (M6b).
- **Input:** the owner's research,
  [pyzfs_outcar_research.md](pyzfs_outcar_research.md). It is web research, so
  the claims marked "verify" below must be confirmed from the installed
  `MICCoMpy/pyzfs` source before use.
- **Repo facts checked on 2026-12-17:**
  - All pinned species are PAW (`pslibrary-1.0.0-pbe-paw-scalar-relativistic`,
    `configs/qe_species_pins.yaml:9`).
  - The QE 7.6 build writes `wfcup1.dat`/`wfcdw1.dat`, not HDF5
    (`evidence/gp02-c-n-smoke/out/*.save/`).
  - GIPAW refuses `gamma_only` (`evidence/gp02-c-n-smoke/gipaw-hyperfine-gamma-only-rejected.log:70-71`).
  - S2D has a k-ladder `k_grid_n: [1,2,3,4]` and
    `pyzfs_non_gamma_k_support: unverified`
    (`configs/qe_nv_pilot_protocol.yaml:264,:273`).

## Common design: a dedicated `D` SCF run

`D` comes from its own **D-SCF run** on the locked geometry, separate from the
GIPAW SCF runs. It uses the same pinned `pw.x` (Z2), a Γ-only grid (Z3), and
pseudopotentials chosen by Z1. Its wavefunctions are converted (Z2) and
passed to PyZFS through a wrapper (Z4). The GIPAW runs and their GP-02
interchange evidence are unchanged.

## Z1. PAW pseudo-wavefunctions: measure, then decide

PyZFS evaluates `D_SS` from normalized pseudo-wavefunctions **without PAW
augmentation** (research section 2; verify). The probe below confirmed that
PAW pseudo-wavefunctions are not unit-normalized: GP-02 band 1 has
`<psi|psi> = 1.067`.

- **Ruling:** one comparison at n = 2 on the same geometry: a D-SCF with the
  pinned PAW C/N, and one with norm-conserving C/N (ONCV or SG15; the file
  choice goes to Tier H with its pins). The rule is fixed in advance: if
  **every `D` element agrees within 1% of |Dzz|** (the protocol's
  `d_element_relative_of_abs_dzz: 0.01`), PAW is accepted for all D runs.
  Otherwise all D runs use norm-conserving C/N.
- **Prerequisite:** a separate Tier H record allowing norm-conserving UPFs
  **for D-SCF runs only**. The QE01 UP-03 gate is PAW-only, and GIPAW cells
  keep PAW. Without that record the comparison cannot be rendered.
- Provenance records `zfs_pseudopotential_type` (`paw_no_augmentation` or
  `norm_conserving`) on every `D_SS` value. The contract's provenance table
  gains this key in the next revision.

## Z2. Wavefunction format: offline `.dat` to HDF5 converter

- **Probe (2026-12-17, scratch only).** `scipy.io.FortranFile` read GP-02
  `wfcup1.dat` cleanly:
  - header `(ik, xk, ispin, gamma_only, scalef)`;
  - `(ngw, igwx, npol, nbnd) = (1503, 1503, 1, 17)`;
  - reciprocal vectors;
  - Miller indices `(1503,3)`;
  - 17 complex band records;
  - a clean end of file.

  This is the same content QE writes to HDF5, in a different container.
- **Ruling:** first, check the installed PyZFS source for direct QE 7.6
  `.dat` support. If it exists, no converter is needed. Otherwise build an
  offline converter `.dat` -> HDF5 whose layout (dataset names, attributes,
  gamma-trick storage) is taken from PyZFS's `qeh5` loader source. It is
  pinned by hash, tested on the GP-02 files, and never edits the original
  save directory: it writes a separate converted copy, which is hashed and
  retained.
- **One-time validation (owner run):** on a small system, `D` from PyZFS on
  the converted files must equal `D` from PyZFS's independent `cube-density`
  route (`pp.x`, `plot_num = 7`, `lsign = .true.`). The tolerance is set from
  the PyZFS print precision. No second QE build is required.

## Z3. k-points: Γ-only D runs

- **Ruling:** after confirming from the source that PyZFS's QE loaders are
  Gamma-only (research section 4.3; verify), D-SCF runs use a 1x1x1
  Γ-centred automatic grid. That is allowed, because the protocol forbids
  only `K_POINTS gamma` (`configs/qe_nv_pilot_protocol.yaml:87-88`). The S2D
  `k_grid_n` ladder step for `D` is **dropped**, and `LOCK-S2D.k` is
  replaced by a recorded `k_rule: gamma_only_pyzfs`. Convergence of `D` with
  Brillouin-zone sampling is covered by the existing n = 2 -> 3 -> 4
  finite-size series in S5.
- The S2D cutoff, dual and conv_thr ladders for `D` are unchanged.
- **If the source shows k-point support:** this ruling lapses, and Tier H
  reopens Z3.

## Z4. Capturing `D`: Python wrapper plus retained `zfs.xml`

- **Ruling:** a thin wrapper runs `ZFSCalculation` (constructor and
  attribute names to be verified in the source). It writes canonical JSON:
  `D` (3x3), eigenvalues, eigenvectors, `Dvalue`, `Evalue`, the PyZFS version
  and commit, the CLI-equivalent settings, the MPI rank count, and the
  **units and frame established from the source**. That JSON is the
  `DssResult` source for the M6 builder. `zfs.xml`, stdout and stderr are
  retained alongside, as C2-style fixed names defined in M6b, and
  cross-checked against the JSON once a real fixture exists.
- **Frame and units are not optional.** M6b may not start until they are
  established from the source and confirmed by the fixture. This is the
  `pyzfs_output_frame` of contract section 3.3.
- **Operational rules** from the research, binding for the D-run renderer:
  - install from `github.com/MICCoMpy/pyzfs`, never `pip install pyzfs`
    (that name is a ZFS-filesystem package);
  - MPI rank count must be a perfect square, otherwise refuse;
  - record the PyZFS commit.

## Owner evidence still needed (ED-02 PyZFS)

1. The installed PyZFS source (commit) with answers to:
   - `.dat` support (Z2);
   - Gamma-only (Z3);
   - the wrapper API (Z4);
   - output units and frame (Z4).

   These come from reading the source. No DFT is needed.
2. The small-system validation run: converter vs cube route (Z2).
3. The n = 2 PAW vs norm-conserving comparison (Z1). This is DFT, so it needs
   the Z1 prerequisite record and normal stage authorization.
4. The C5 fixture: one retained PyZFS run with JSON, `zfs.xml`, stdout and
   stderr, and versions.

## Consequences

- **Protocol revision 13:**
  - S2D: drop the `k` step for `D` and record `k_rule: gamma_only_pyzfs`;
  - add a new D-SCF run kind;
  - add the Z1 comparison as a gated step before S2D;
  - add the converter and wrapper as pinned tools.
- **Tier H record:** norm-conserving UPFs for D-SCF only (Z1).
- **Contract:** add the `zfs_pseudopotential_type` provenance key, and fill
  `pyzfs_output_frame` from Z4.
- **Tier M:** M6b becomes:
  - the D-SCF renderer;
  - the converter (after the source check);
  - the wrapper;
  - D-run retain names.

  It starts only after evidence item 1. M6a is unaffected.
