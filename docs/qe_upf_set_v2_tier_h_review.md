# Tier H Review: Regenerated PSlibrary PAW/GIPAW UPF Set (v0.2)

- **Record ID:** QE-UPF-SET-REVIEW-v0.2
- **Date:** 2026-12-07
- **Supersedes:** the UPF portions (GP-05 to GP-07) of
  [QE-PILOT-SET-REVIEW-v0.1](qe_pilot_set_tier_h_review.md). GP-01 to GP-04
  there are unchanged.
- **Scope:** `$ESPRESSO_PSEUDO` (`$HOME/software/qe-pseudo`), the 154-file
  directory produced by the updated `scripts/bootstrap_dependencies.py`.
- **Method:** static reading of the UPF files, the QE 7.6 `ld1.x` source
  (`$HOME/software/q-e-qe-7.6/atomic/src`) and the pinned `gipaw.x` source
  (`$HOME/software/qe-gipaw`, commit `02e76b67`). No `ld1.x`, `pw.x` or
  `gipaw.x` was run (rule M-9).

> **Subsequent status:** UP-02/03/04 were implemented and tested, then the
> 154-file set was regenerated. The recorded result is partial: 88 files pass
> the structural gate, 66 fail it, and two Au inputs failed generation. Later,
> a separate GP-02 C/N smoke passed for non-production executable interchange
> only. Neither result approves this full set or validates GP-07. See the
> [current handoff](../HANDOFFS.md) and
> [current next steps](next_steps.md).

## Verdict

**Not approved for production use, and not approved for any hyperfine/EFG
pilot in its present form.** The set is a clear improvement on v0.1 (one
generator, all PBE/PAW/scalar-relativistic, all 154 files have `PP_GIPAW`,
including N, Si, B, H and P), but two generator defects invalidate the GIPAW
data. Both are reproducible from the bootstrap recipe and are fixable by
regeneration. The doctor currently reports `installed` for the whole set
because its gate checks only for the presence of `PP_GIPAW`.

## What passes

| Check | Result |
| --- | --- |
| Integrity | `sha256sum -c SHA256SUMS`: 154/154 OK, no unlisted UPF. |
| Provenance | One generator (`ld1.x` 7.6 = site QE 7.6), pslibrary commit `835dd647` (2022-09-16), UPF 2.0.1, inputs `psl.1.0.0` (one `psl.1.0.1`: W). |
| Physics class | 154/154 PAW, scalar-relativistic, no spin-orbit, `SLA PW PBX PBC` (PBE). Consistent with the PBE/HSE06 plan. |
| Coverage | H to Am (95 elements); no element missing. |
| Numerics | No NaN/Inf; all GIPAW arrays have `mesh_size` points and are finite. |
| Mixed generators | The v0.1 concern (mixed `psl` 0.1/0.3.0/1.0.0 for C/O/Mg) is resolved. |
| Build report | `PSLIBRARY_BUILD_REPORT.json`: two inputs failed (`Au.pbe-spfn-kjpaw_psl.1.0.0`: `ld1.x` "Errors in PS-KS equation"; `Au.pbe-spn-kjpaw_psl.1.0.1`: no output). Only `Au.pbe-n` exists. Irrelevant to the host list. |

## Blocking findings

### UPF-B1: every `PP_GIPAW_ORBITAL` has `cutoff_radius = 0` (154/154)

- `ld1.x` fills these from the test configuration (`rcuttsc`,
  `export_upf.f90:419-436`). The bootstrap inputs have no `&test` namelist, so
  `ld1_readin.f90:500-526` copies the states but never the radii.
- `gipaw.x` uses the value as the reconstruction radius. In `gipaw_setup.f90`
  only `rc < -0.99` selects the 1.6 bohr default; `0.0` is kept, and
  `init_gipaw_1.f90` then evaluates `nrc = COUNT(r <= rc) = 0` and calls
  `errore` on `nrc < 1`.
- **Expected effect:** `gipaw.x` aborts at start-up for every species in this
  set. This is a static reading and must be confirmed by the GP-02 smoke run.

### UPF-B2: the GIPAW core-orbital block is wrong in 110/154 files

- The block is written from the first `COUNT(core_state)` all-electron
  states, while `run_test.f90` has recomputed `core_state` from a test
  configuration that omits unbound projector states (for example `3d-1`). The
  count is then too large and the listed states are not the flagged ones. QE
  restores `core_state` only when `use_paw_as_gipaw` is true
  (`run_test.f90:155`).
- Verified numerically: the listed "core" orbital is bit-identical (pointwise
  difference 0.0 for r < 1 bohr) to a valence AE orbital in Si, P, Al, H, Na,
  Rb and Mg-`spnl`.
- Invariant used: Σ 2(2l+1) over the listed core orbitals must equal
  `Z - z_valence`, with no zero or duplicated-valence orbital. 44 files pass.
- Other symptoms: `Cs.pbe-spnl` has `z_valence = -5` and an all-zero `4F` core
  orbital, and heavy `spn` files omit real core shells (for example Ag lacks
  `3D`).
- **Consumers in `gipaw.x`:** NMR core shielding (`nmr_shift_core`) and the
  EPR Fermi-contact core relaxation. The latter is always computed in
  `hyperfine.f90:94` and added to the headline total
  (`hfi_fc_tot = bare + gipaw + core`, line 194), so affected species give a
  wrong total isotropic hyperfine value.

### Root cause and fix

`_enable_gipaw_reconstruction` in `scripts/bootstrap_dependencies.py` sets only
`lgipaw_reconstruction=.true.`. The QE-shipped PAW+GIPAW reference
(`PP/simple_transport/examples/scf/As.pbe-n-kjpaw_psl.0.2.upf`) also sets
`use_paw_as_gipaw=.true.`, which implies `lgipaw_reconstruction`, restores
`core_state`, and takes the reconstruction radii from the PAW projector radii
(`read_upf_new.f90:873-874`). Its core block is the clean As core, 1S to 3D.

## Rulings

| ID | Ruling | Binding rule |
| --- | --- | --- |
| UP-01 | Rejected as built | The current 154-file set must not be used for any `gipaw.x` run. |
| UP-02 | Required fix | Generate with `lgipaw_reconstruction=.true.` and `use_paw_as_gipaw=.true.`. Regenerate the full set (or at least the pilot hosts) and recompute `SHA256SUMS`. |
| UP-03 | Required gate | `check_pseudopotentials` must fail closed unless, per file: every GIPAW radius is > 0; Σ 2(2l+1) of core orbitals equals `Z - z_valence`; `z_valence > 0`; no core orbital is zero or duplicates a valence AE orbital. A missing `PP_GIPAW` is no longer sufficient. |
| UP-04 | Required gate | A non-empty `failed_inputs` list in the build report must be surfaced by the doctor as a partial result for the affected elements. |
| UP-05 | Approved in principle | After UP-02 and UP-03 pass, the PBE `psl.1.0.0` family is an acceptable pilot candidate set, per species. Reconstruction quality is still unvalidated (GP-07). The later GP-02 C/N smoke passed for non-production interchange only; it does not approve the full family or set. |
| UP-06 | Approved | One-variant-per-element rule: the profile must pin the exact file and SHA-256 per species (several elements have `n`/`nl`, `spn`/`spnl` variants). |

## Host-relevant status

| Element | Variant (candidate) | Core block now | Suggested cutoffs (wfc / rho, Ry) | After UP-02 |
| --- | --- | --- | --- | --- |
| C | `C.pbe-n-kjpaw_psl.1.0.0` | clean | 40 / 326 | candidate |
| N | `N.pbe-n-kjpaw_psl.1.0.0` | clean | 44 / 320 | candidate |
| O | `O.pbe-n-kjpaw_psl.1.0.0` | clean | 47 / 323 | candidate |
| B | `B.pbe-n-kjpaw_psl.1.0.0` | clean | 43 / 325 | candidate |
| Mg | `Mg.pbe-spn-kjpaw_psl.1.0.0` | clean | 97 / 398 | candidate (`spnl` is defective) |
| Si | `Si.pbe-n-kjpaw_psl.1.0.0` | **defective** (3S as core) | 44 / 175 | candidate |
| P | `P.pbe-n-kjpaw_psl.1.0.0` | **defective** (3S as core) | 34 / 171 | candidate |
| H | `H.pbe-kjpaw_psl.1.0.0` | **defective** (1S as core) | 46 / 221 | candidate |

A clean core block does not make the file usable, because UPF-B1 affects all
files. The suggested cutoffs come from the pseudopotential headers; they are
generator minima, not converged values, and no QE-04 value is chosen here.
Use the same family for every species in a cell. Hosts again become
pilot-eligible, subject to UP-02, UP-03 and GP-02: diamond/NV (C, N), SiC/SiV
(Si, C), hBN (B, N), MgO.

## Follow-ups

| Owner | Action |
| --- | --- |
| Tier M | Add `use_paw_as_gipaw=.true.` to `_enable_gipaw_reconstruction`; add the UP-03 and UP-04 gates and regression tests (the 154-file defects make good fixtures); regenerate the set. |
| Tier M | Rerun the doctor after regeneration and retain the artifacts. |
| Owner | Authorize the GP-02 smoke run, preferably on a C-only or C/N cell, to confirm UPF-B1 empirically. |
| Tier R | Review this record and the regenerated set. |
