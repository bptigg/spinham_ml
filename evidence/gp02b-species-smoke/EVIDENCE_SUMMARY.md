# GP-02 species-level smoke evidence (QE-01-SPECIES-POLICY-v0.1)

Date: 2026-12-10. Authorized by the project owner for the six pinned species
that lacked interchange evidence (B, O, Mg, Si, P, H). Run serially on one
process with the pinned site `pw.x` (SHA-256 `ccd7ece5…78e3a`) and the pinned
`gipaw.x` (SHA-256 `12ef40a9…20d35`, commit `02e76b67`), inputs rendered by
`python -m scripts.qe_species_smoke smoke … --run` from
[`configs/qe_smoke_cases/`](../../configs/qe_smoke_cases/).

**Scope: non-production executable interchange only.** Cutoffs are UPF header
minima rounded up, the cells are unrelaxed, one Gamma k-point is used, and the
cells are fully enriched in NMR-active isotopes so every species has a non-zero
g-factor. Nothing here validates tensor accuracy, convergence, defect models,
reconstruction quality, GP-07, or production support.

Pass criteria (per case): `pw.x` converged and finished; both `gipaw.x` jobs
(hyperfine, EFG) finished; no non-finite tokens in any log; saved XML species
and atom order match the input; per-atom g-factors printed by `gipaw.x` match
the isotope table; no `CRASH` file; payload hashes in each `SHA256SUMS`.
Inputs avoid `K_POINTS gamma` and `spline_ps`.

| Case | Species tested | SCF iterations | Result |
| --- | --- | --- | --- |
| `diamond_b` | B (+C) | 17 | PASS |
| `diamond_p` | P (+C) | 46 | PASS |
| `sic_n` | Si (+C, N) | 14 | PASS |
| `mgo_n` | Mg, O (+N) | 32 | PASS |
| `diamond_h` | H (+C) | 32 | **FAIL** |

`gipaw.x` warns in every run that core-relaxation is experimental; the warning
is retained in each `manifest.json`.

## H failure

In `diamond_h/gipaw-hyperfine.log` the H Fermi-contact GIPAW term, total, and
the Knight shift are `NaN`; dipolar and EFG blocks are finite. The log shows
`the computed rT is 0.000053` and `the number of points inside rT is 0`.
`hyperfine.f90` (pinned commit) averages the spin density over the Thomson
radius `Z·α²` as `mavac / nrt`, which is 0/0 when no radial mesh point lies
inside it. The H UPF mesh starts at `r ≈ e^-7/Z ≈ 9.1e-4` bohr, outside
`5.3e-5` bohr. B (Z=5) and heavier hosts have points inside the radius.

A scratch diagnostic (not retained) with `use_rt_avg = .false.` gave a finite H
contact (first-point value) but that changes the numerical definition and is not
adopted. By the same formula Z ≤ 4 species may be affected; that is an
inference, not tested.
