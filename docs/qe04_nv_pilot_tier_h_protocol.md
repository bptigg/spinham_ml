# Tier H Decision: QE-04 / Relaxation Protocol for the NV- Pilot

- **Record ID:** QE-04-NV-PILOT-PROTOCOL-v0.2 (revision 12, 2026-12-17:
  derived launch values, S4 force threshold, S0 final SCF, restarts of
  converged relaxations and new launch checks, see "Tier H rulings
  (revision 12)"; Tier R check of revisions 10 to 12 pending. Revision 11,
  2026-12-17: restart placement of the R10 runs and R10-2 run-name spelling, see "Tier H
  rulings on the Tier M third tranche (revision 11)"; Tier R check of
  revisions 10 and 11 pending. Revision 10, 2026-12-17:
  Tier H rulings on the two items Tier M left open, see "Tier H rulings on
  Tier M open items (revision 10)".
  Revision 9, 2026-12-17:
  revision 5 (Tier R round-6 fixes and round-7 required changes R7-1..R7-4),
  the owner decisions in "Owner confirmation (2026-12-17)" (revision 6, which
  amend NV-14 to stage-level authorization), and the Tier R required changes
  to that amendment (revisions 7 to 9); Tier R accepted the amendment on
  2026-12-17; Tier H set `status: tier_h_accepted_offline_render` the same
  day)
- **Date:** 2026-12-16
- **Amends:** [`DFT-PROTOCOL-DECISION-v0.3`](backend_protocol_decision.md) rows
  QE-04, TM-11 (draft only), TR-06 (pilot row) and GP-07 (acceptance ladder).
  Builds on [QE-01-SPECIES-POLICY-v0.3](qe01_species_policy_tier_h_decision.md)
  and the owner responses recorded in [HANDOFFS.md](../HANDOFFS.md).
- **Machine form:** [`configs/qe_nv_pilot_protocol.yaml`](../configs/qe_nv_pilot_protocol.yaml).
  This document wins on any disagreement.
- **Method:** document and repository reading only. No DFT, scheduler, or
  network access was used, and no UPF, backend profile, or code was changed.
- **Status:** `tier_h_accepted_offline_render` (2026-12-17; owner-confirmed
  NV-01..NV-17, Tier R accepted). This permits Tier M **offline rendering
  only**. It is a **rule-based** protocol: it
  fixes the procedure, ladders, tolerances, and lock rule, and it deliberately
  does **not** pre-declare the converged cutoffs, k-mesh, or SCF threshold.
  Those are produced by the retained ladder runs and recorded in a later Tier H
  lock record. It approves no tensor accuracy, no production capability, and no
  live execution. QE target capabilities stay `prepared_unsupported`.

## Scope and non-claims

The first pilot is diamond NV-: one substitutional 14N, one adjacent carbon
vacancy, charge `-1`, triplet (`S=1`), PBE, QE 7.6 `pw.x` and QE-GIPAW 7.6
`gipaw.x` with the C and N files pinned in
[`configs/qe_species_pins.yaml`](../configs/qe_species_pins.yaml). Targets are
14N hyperfine and EFG (GIPAW), `D_SS` (PyZFS, DSS-only) and spin-strain
(blocked, draft only).

## Reproduction target (owner-supplied reference)

The owner named Udvarhelyi, Shkolnikov, Gali, Burkard and Pályi, *Phys. Rev. B*
**98**, 075201 (2018) as the result to reproduce. A machine-readable
extraction is retained as
[`references/nv_udvarhelyi2018_extracted_parameters.md`](references/nv_udvarhelyi2018_extracted_parameters.md);
Tier H checked its frame, Eq. (3), Table I, Appendix B and Appendix C values
against the PDF (the `C15`/`C46` compliance entries match; the Table II
hybrid values were not re-derived). Facts that bind this protocol:

- **What the paper computed with DFT:** only the six spin-strain couplings
  `h41, h43, h25, h26, h15, h16` (Table I), from the full ZFS matrix `D`
  (`H = S^T D S`) of a 512-atom simple-cubic supercell, PBE, VASP PAW,
  `Gamma` only, 600 eV cutoff (1000 eV changed results by less than 0.6%;
  370 eV gave non-linear strain dependence), spin-spin only, **no spin-orbit**
  (estimated `dD/D ~ 1e-2`). Atoms beyond the second neighbour shell of the
  vacancy moved less than 0.001 Å under strain.
- **Method:** each `h` comes from the slope of a `D` matrix element against one
  strain component, e.g. `h16 = 2 dD_xy/d eps_yz` (Eq. B2); 11 equidistant
  strains in `[-0.01, 0.01]`; the cell vectors are transformed by `1 + eps`,
  ions relaxed; compressive strain is negative. `h41` averages the `eps_xx`
  and `eps_yy` series, `h26` and `h16` average the `eps_xz` and `eps_yz`
  series, `h25` and `h15` come from `eps_xy`; `h43` from `eps_zz`.
- **What is *not* a DFT result in the paper:** `D = 2870 MHz`,
  `A_par = -2.14 MHz`, `A_perp = -2.70 MHz`, and the 14N quadrupole term
  `-4.95 MHz` are literature/experimental inputs. They are plausibility
  notes (NV-12), not acceptance targets. The quadrupole term multiplies
  `I_z^2` (`P`), so a GIPAW `V_zz` may be compared only after Tier R verifies
  the conversion `P = 3 e Q V_zz / (4 h)` for `I = 1` and the 14N `Q`
  value; it is not `C_q`.
- **Acceptance target:** the six `h` values with the paper's frame and sign
  conventions (NV-10, NV-15, S7). The spin-stress `g` values and the
  hybrid `a1..e` are derived from `h` with the Appendix C compliances and are
  regression-tested offline, not computed.

Non-claims, binding on every artifact derived from this record:

- The charge state is **assumed, not computed**. No formation energy,
  transition level, Fermi-level, or finite-size *energy* correction is made or
  implied, so no dielectric or potential-alignment protocol is needed or
  adopted.
- `D_SS` is not the total zero-field splitting. `D_SO` is neither computed nor
  claimed negligible; any comparison with experiment is a plausibility note.
- Agreement with experiment is **never** an acceptance criterion (see NV-12).

## Rulings

| ID | Ruling |
| --- | --- |
| NV-01 | **Rule-based locking.** Cutoffs, k-grid, SCF threshold, relaxation threshold and supercell are locked only by the ladder/lock rule below, from retained hash-verified runs, in a versioned Tier H lock record. Smoke values (`44/326 Ry`, `1x1x1`, `conv_thr 1e-8`) are not defaults and are not reused except as ladder rungs where they coincide. |
| NV-02 | **Functional and pseudopotentials.** PBE. The pinned C and N files only. An alternate C/N hash may enter only through `propose-pin` plus a Tier H amendment and a retained comparison; a hybrid functional needs a separate amendment. H stays excluded. |
| NV-03 | **Stages are gates, in an acyclic order.** `S0 -> S1 -> S2 -> S3 -> S2/S3 closure -> S4 (geometry, hyperfine, EFG finite size) -> S5 (ZFS ladders and ZFS finite size) -> S7a (strain pre-checks) -> S7b (strain series)`; `S6 (GP-07)` depends on S2/S3 closure and runs in parallel with S4/S5. A later stage may not be rendered for execution until the lock record of every prerequisite exists. |
| NV-04 | **Lattice.** The diamond lattice parameter is computed in S0 (`vc-relax`, **neutral, non-magnetic** (`nspin = 1`, `tot_charge = 0`), pristine 2-atom FCC cell, pinned C file, starting `a = 3.567 Å`) and locked. All NV supercells use that fixed `a0`; the cell does **not** relax in the defect calculations (ions only). The paper's own `a0` is not available, so a different PBE lattice constant is an expected, not an erroneous, difference. |
| NV-05 | **Defect construction.** Conventional-cell supercells of `n x n x n` (`8 n^3` sites; `n = 2, 3, 4` give 64, 216, 512 sites and 63, 215, 511 atoms). Vacancy at the origin site (that site is removed) and N at the `(a/4, a/4, a/4)` site, matching the paper's cubic frame. Atom order: N first, then carbon in ascending site order (enumeration and serialization in "Geometry construction and canonical geometry serialization" below). **The same index is the same atom in every derived run.** Each geometry is immutable and addressed by the SHA-256 of a canonical serialization; a relaxation produces a *new* geometry that records its parent hash. |
| NV-06 | **Spin state.** Production runs: `nspin = 2`, `occupations = 'fixed'`, `tot_magnetization = 2`, default `nbnd` (the GIPAW-validated path). Fixed occupations with constrained magnetization is a starting choice, **not** proof of the triplet; NV-09 decides. |
| NV-07 | **Charged cell.** `tot_charge = -1` with QE's uniform compensating background and `assume_isolated = 'none'`. No Makov-Payne, ESM, or post-hoc correction. Finite-size error of the tensors is measured by the supercell series (S4), not corrected. |
| NV-08 | **Relaxation.** `calculation = 'relax'`, ions only, `bfgs`, `nstep = 100`, `forc_conv_thr = 1e-4 Ry/bohr`, `etot_conv_thr = 1e-6 Ry`, no fixed atoms, QE symmetry on. If unconverged at `nstep`, restart from the last geometry as a new immutable geometry (parent linked), at most twice, then fail closed to Tier H. Tensors are computed from a **fresh** `scf` at the final extracted geometry with the ladder-locked electronic settings, never from the last relaxation step. The `forc_conv_thr` itself is checked by ladder S3. |
| NV-09 | **State identity (necessary, not sufficient; fail closed).** Two tiers. **Unstrained runs** are *rejected* unless the S1/S2 **state-check run** passes and the geometry is C3v: the state-check run is a separate from-scratch `scf` on the same geometry, fully specified in "State-identification procedure" below (smearing, free magnetization, explicit spin-resolved band-index and occupation criteria, `projwfc.x` Löwdin weights). Its passing outcome is named `triplet_consistent`, **never** "proof of `3A2`": no irreducible-representation assignment is made, and the criteria are an explicit observable proxy. The Löwdin weight threshold is a **data slot** that Tier H fills from the first retained S1 run before it is used; until filled, the outcome is `unverified` and no lock may be issued (the S1 exception and offline re-evaluation are in "Threshold bootstrap"). The check is required on every geometry a lock or reported tensor depends on (list in the procedure). The three vacancy-neighbour and three N-neighbour bond lengths must each agree within `0.005 Å`. **Strained runs** keep C3v-independent checks only (the state check on the strain endpoints, with the crossing response, defined in the procedure). They are *not* required to preserve C3v degeneracy, and the unstrained uniaxiality test (NV-10) does not apply to them. |
| NV-10 | **Frame (pilot only; the paper's NV frame).** `e_z = (1,1,1)/sqrt(3) = unit(r_N - r_V)` (vacancy to nitrogen), `e_y = (1,-1,0)/sqrt(2)`, `e_x = e_y x e_z`, expressed in the cubic supercell axes of the unrelaxed construction (NV-05). The xz plane is the C3v reflection plane. Raw cubic-frame and NV-frame tensors are both retained, with the rotation matrix. This is not the general tensor-frame policy. Because QE symmetry symmetrizes GIPAW output, uniaxiality is tested on the one S2 **symmetry-check run** (`nosym = .true.`, `noinv = .true.`, same geometry and settings): `|A_xx - A_yy| <= 0.01 MHz` and the EFG analogue, else the run is flagged. Production tensors use the default symmetry. |
| NV-11 | **Host-isotope binding (pilot only).** For GIPAW finiteness the C species type reuses the 13C binding retained in GP-02/`gp02b`; its outputs are recorded and are never labels. The only label atom is 14N. Static electronic tensors do not depend on the pw.x mass. This is a technical binding and does not decide canonical isotope identity. |
| NV-12 | **Acceptance is ab initio vs ab initio (GP-07).** See "GP-07 acceptance ladder". Experimental and literature numbers (including the paper's `D`, `A`, quadrupole inputs) are plausibility notes only. The paper's DFT `h` values are the acceptance reference for spin-strain (NV-15). |
| NV-13 | **TR-06 pilot row.** Diamond/NV-/`S=1` is classified `eligible_dss_pilot` for the **DSS-only** label provided: only light elements (C, N) carry spin density; no TR-04 flag applies (orbitally non-degenerate triplet ground state is the claim being tested by NV-09, not assumed); and the label is named `D_SS` with `D_SO` not computed. A run failing NV-09 reverts to `requires_so_review`. |
| NV-14 | **Execution gate.** Every sub-matrix needs (a) a rendered matrix whose `matrix_sha256` is computed exactly as in "Canonical serialization and lock-record schemas" below (a byte-defined canonical JSON of the protocol YAML hash, the `stage_plan_sha256`, every run's name, rendered-input hashes, geometry IDs, UPF and executable hashes, prerequisite lock-record hashes, and the owner's resource fields); (b) a machine-checkable `REVIEW.json` from Tier R (reviewer label, date, verdict `accept`) bound to the `stage_plan_sha256` of the plan that enumerates the sub-matrix; (c) an owner `AUTHORIZATION.json` bound to the same `stage_plan_sha256`, written only at an interactive TTY after the typed phrase defined in "Stage-level authorization" (this is a procedural, not cryptographic, identity control: it records intent and blocks accidental or agent-driven launch); (d) explicit run names; (e) owner-supplied resources, with no defaults. `launch` **revalidates every hash at launch time** and refuses on any mismatch, on a missing `REVIEW.json`/`AUTHORIZATION.json`, on a non-TTY, and on **replay**: a ledger records each executed run name and a run name executes at most once ("Ledger" in "Stage-level authorization"). Tier M may render, check, summarize and implement these refusals; it may not authorize, create a review, submit, or choose resources. **Granularity (owner, 2026-12-17):** (a) is per sub-matrix; (b) and (c) are given once per plan unit; launch also applies the plan checks and the ledger rules in "Stage-level authorization". |
| NV-15 | **ZFS-matrix and `h` extraction convention.** The target is the full symmetric `D` matrix of `H = S^T D S` in the NV frame, not the scalar `D`. The `h` mapping follows the paper's Eq. (3) and (B1)-(B2): the `S_z^2` coefficient is `D_zz - (D_xx + D_yy)/2` once the trace (a constant shift, since `S_x^2+S_y^2+S_z^2 = 2`) is dropped; off-diagonal elements enter as `D_ij` with `{S_i,S_j}`. Independent analytic fixtures (not only a round trip, because a wrong forward/inverse pair would round-trip) are required: `h16 = 2 dD_xy/d eps_yz`, `h26 = 2 dD_yz/d eps_yz`, `h15 = 2 dD_xy/d eps_xy`, `h25 = 2 dD_yz/d eps_xy`, `h41` and `h43` from the `S_z^2` coefficient against `eps_xx + eps_yy` and `eps_zz`, plus the round trip from the six Table I values to 1e-9 relative. Tier R verifies the mapping before any fit. PyZFS's matrix convention, units, and frame must be established from a retained run before use. Strain components are `eps_ij = (du_i/dx_j + du_j/dx_i)/2` (tensor shear, not engineering shear); the paper's Voigt stress conversion uses `2 eps_ij`. The repository's `quadrupole_scalar_mhz` is `Cq = e Q V_zz / h`; the paper's `-4.95 MHz` multiplies `I_z^2` and equals `P = 3 Cq / 4` for `I = 1`, so the two must never be compared directly. |
| NV-16 | **Spin-strain acceptance (proposal).** Each `h` is fit from its series (NV-17). Uncertainty is the least-squares slope standard error combined in quadrature with the half-differences from the cutoff, k-grid and supercell checks. **Hard limits:** the fit uncertainty must be at most 3% of `|h|` (10% for `h43`), otherwise the result is `inconclusive`, never a pass. A pass needs all six signs to agree and each `|h_here - h_paper|` within 10% of `|h_paper|` (20% for `h43`, which carries about 9% uncertainty in the paper); the paper's quoted standard deviations are recorded but do not widen the band. Code, PAW, and cutoff differences are expected; failure is reported with diagnostics, not tuned away. Redundancy checks (`h41` from `eps_xx` vs `eps_yy`, `h26` and `h16` from `eps_xz` vs `eps_yz`) must agree within 5%; this tests that symmetry and the frame were respected. |
| NV-17 | **Strain series (TM-11 proposal).** Mirrors the paper's method: strain tensors defined in the NV frame, rotated into the cubic supercell frame (my reading of "the matrix `1 + eps` in the cubic reference frame"; Tier R confirms), cell vectors transformed by `1 + eps`, ions-only relaxation (NV-08) in the strained cell, negative = compression. Six single-component series (`eps_xx, eps_yy, eps_zz, eps_xz, eps_yz, eps_xy`), each at `-0.01, -0.005, 0, +0.005, +0.01` (shared `0`). The slope is the least-squares fit over all five points (the paper fit 11). **Linearity** is tested on the *even* residual: `|D(+s) + D(-s) - 2 D(0)| / |D(+s) - D(-s)| <= 0.02` for `s = 0.005` and `0.01`, plus the fit residual; symmetric slopes alone cannot detect curvature. The basis changes with the strained cell, so the slope must also be reproduced at one higher cutoff rung and one higher k rung (`<= 2%`) on all six series at `n = 2` (the paper saw `< 0.6%` between 600 and 1000 eV). **Response and noise are component-wise, in MHz, per extracted quantity** `Q` (definitions, denominator rule and the `inconclusive` condition are in "S7 response, noise and linearity units" below): the response `R_Q` must be at least ten times the zero-strain repeatability noise `N_Q` (the S5 rank-count pair of `D`, not the S2 hyperfine pair). **Owner-confirmed 2026-12-17 as written**, with a gate: S7a may not render until the NV-frame-to-cubic strain rotation and the `1 + eps` cell transform pass the Tier M analytic fixture (Tier M item on strain tooling) **and** a Tier R check of that fixture is retained. `n = 4` cost approval remains separate and open. |

## Stages, ladders, and the lock rule

Ladder values are start points chosen by Tier H from the pinned UPF headers
(`ecutwfc >= 44 Ry`, `ecutrho >= 327 Ry` for C/N) and common PAW practice; they
are not known to be converged and any may be extended.

| Stage | Purpose | Method | Observables |
| --- | --- | --- | --- |
| S0 | Lock `a0` | Neutral, non-magnetic pristine 2-atom FCC `vc-relax` with every input fixed in "S0 input specification" below. Ladder A: `ecutwfc {45,55,65,80,100}` Ry, `ecutrho = 8x`, at the provisional k-grid `10^3`; ladder B: k `{6,8,10,12,14}^3` at the locked `ecutwfc`; then a joint recheck and one rank-count reproducibility rerun | `a0` within `0.001 Å` |
| S1 | Reference geometry `G_ref` | `n = 2` (63 atoms) relaxation at the locked `a0` with **provisional** settings `65/520 Ry`, Gamma, `conv_thr 1e-9` (no approval carried), plus the NV-09 state-check run. The state check is `observation_only` here and is **re-evaluated offline** once Tier H has written the Löwdin threshold (see "Threshold bootstrap"); `LOCK-S1` may be issued only if that re-evaluated outcome is `triplet_consistent` | geometry, state identity |
| S2 | Electronic ladders on frozen `G_ref` | One parameter at a time, in order, each step a separate matrix (see "Sequential matrices and step records"). **Fixed baseline for every key not being varied:** `ecutrho = 8 x ecutwfc`, `conv_thr = 1e-10`, k-grid `1x1x1` (the S1 `conv_thr 1e-9` is not reused). Steps: `ecutwfc {45,55,65,80,100}`; then `ecutrho/ecutwfc {8,10,12}` at the locked `ecutwfc`; then `conv_thr {1e-8,1e-10,1e-12}` at the locked cutoffs; then k-grid `{1,2,3,4}^3` at all earlier locks; plus the NV-10 symmetry-check run and the repeatability pair | 14N hyperfine, EFG, max force, level pattern; **after PyZFS is available (S5 prerequisites), the whole ladder is repeated for the six independent `D` matrix elements** |
| S3 | Relaxation ladders | Uses the electronic settings of `LOCK-S2` (so S2 precedes S3). `forc_conv_thr {1e-3, 3e-4, 1e-4, 3e-5}` from the symmetric start and from two seeded 0.03 Å perturbations (seeds `20261216`, `20261217`; algorithm in the geometry section); all must reach the same geometry | geometry, tensors from fresh SCF |
| S2/S3 closure | Joint recheck at the final geometry | Relax with locked S2 settings, then rerun the S2 joint check on that relaxed geometry; repeat the S2 and S3 ladders at most twice until neither lock changes; otherwise escalate to Tier H | locks stable on the relaxed geometry |
| S4 | Geometry/hyperfine/EFG finite size | `n = 2, 3, 4` at locked electronic settings, k by `max(1, round(k_2 x 2 / n))` (`k_for_n`, ties rounded up, R12-1), plus `n = 3` with `k = 1` vs `2` (defined in "Tier H rulings on Tier M open items (revision 10)", R10-2: one relaxation at the rule's `k`, then SCF/GIPAW at the rule's `k` and one k rung higher on that geometry). The NV-09 state check is run on the relaxed geometry of each of `n = 2, 3, 4`. `n = 4` (511 atoms) needs owner cost approval. Its output is the lock record `LOCK-S4-n2n3` (settings, geometry IDs and tensors at `n = 2, 3`), then `LOCK-S4` once `n = 4` exists | hyperfine, EFG, geometry |
| S5 | ZFS | Rendered as sub-matrices `S5.n2n3` and `S5.n4` (and the `D` re-ladder steps `S2D.*`, which need only `LOCK-S2S3`, the PyZFS prerequisites and the earlier `S2D` step records). `S5.n2n3` needs `LOCK-S4-n2n3`, `LOCK-S2S3`, `LOCK-S2D.k` and the PyZFS prerequisites. `S5.n4` additionally needs `LOCK-S4`, because the relaxed `n = 4` geometry exists only in that record. Together they include a zero-strain rank-count repeatability pair of `D` at each of `n = 2, 3, 4` (inputs to S7 noise); full `D` matrix in the NV frame; then the `D` finite size over `n = 2, 3, 4`. `LOCK-S5` needs `LOCK-S4` | `D_SS`, `E`, all `D` elements; `1%` finite-size tolerance |
| S6 | GP-07 | See next section | acceptance |
| S7a | Strain pre-checks | All six series at `n = 2` at the locked, one-higher-cutoff and one-higher-k settings, with the NV-09 state check on the four non-zero strain points of every series; `eps_zz` and `eps_yz` series additionally at `n = 3` (input to the post-hoc size diagnostic, see the S7a/S7b paragraph) | linearity, cutoff/k sensitivity of the slopes |
| S7b | Strain series | NV-16/NV-17 for **all six series at `n = 4`** (no `n = 3` substitute), needing `LOCK-S7a` (not the diagnostic); NV-09 state check on the four non-zero strain points of every series; blocked until the owner confirms. After the runs, the `n = 3` vs `n = 4` slope change of `eps_zz`/`eps_yz` is reported as a diagnostic that only adds uncertainty to `h43`, `h16`, `h26` | six `h` values vs paper |

**Lock rule.** For every target listed for the ladder, find the rung `R_k`
where `|T(R_k) - T(R_{k+1})|` and `|T(R_{k+1}) - T(R_{k+2})|` are both within
tolerance **and every other higher rung that was computed also lies within
tolerance of `T(R_{k+1})`**; **lock `R_{k+1}`**. Extend the ladder if no such
rung exists; an end rung is never locked. A computed higher rung that moves the
target is evidence against the plateau. **Finite-size locks are separate:**
`n` is locked only if `|T(n) - T(4)|` is within the finite-size tolerance;
otherwise `n = 4` is used and reported with the `n = 3 -> 4` change as its
uncertainty, never as converged (no larger cell is affordable). **Joint check:**
one run with all locked values plus one run per parameter raised one rung must
stay within half the tolerance, else the ladders are repeated on the new
geometry (at most twice) and then escalated.
**Reproducibility:** rerun one identical input with a different MPI rank
count; differences must be within one fifth of the tolerance or the ladder
results are invalid. Run names, resources and the meaning of "identical" are
fixed by R10-1 in "Tier H rulings on Tier M open items (revision 10)".

**Tolerances (numerical ladders).** 14N hyperfine components `0.05 MHz`;
EFG principal `V_zz` 1% relative and `eta` 0.02 absolute; geometry
`0.002 Å` maximum displacement; force change `1e-4 Ry/bohr`.
**Finite size:** hyperfine `0.10 MHz`; `V_zz` 2%; `eta` 0.03; `D_SS` 1%
(if `n = 3` to `4` exceeds 1%, report non-convergence and a `1/L^3`
extrapolation for Tier H, and do not label from `n = 3`). **`D` elements** use
the numerical ladder tolerance `1%` of `|D_zz|` per element. These are Tier H
proposals; the owner may tighten them but Tier M may not alter them.
Hyperfine units are the `hfi_output_unit = 'MHz'` printed in the GIPAW log;
EFG units/signs are **unverified** (UN-03) and the ladders therefore compare
raw printed values and may not convert them until GP-07 R-A verifies units.

## S0 input specification

S0 is fully specified here so that no QE default or Tier M value is used.
Fixed for every S0 run (ladder rungs vary only `ecutwfc` and the k-grid):

| Input | Value |
| --- | --- |
| Cell | `ibrav = 0`, `nat = 2`, `ntyp = 1`; primitive FCC vectors `(0,a/2,a/2)`, `(a/2,0,a/2)`, `(a/2,a/2,0)` in Å with starting `a = 3.567 Å`; atoms in crystal coordinates `(0,0,0)`, `(1/4,1/4,1/4)`; species C with the pinned file |
| Calculation | `vc-relax`, `ion_dynamics = 'bfgs'`, `cell_dynamics = 'bfgs'`, `cell_dofree = 'all'`, `press = 0.0`, `cell_factor = 2.0`, `nstep = 100` |
| Thresholds | `etot_conv_thr = 1e-8 Ry`, `forc_conv_thr = 1e-4 Ry/bohr`, `press_conv_thr = 0.1 kbar`, `conv_thr = 1e-10 Ry` |
| Electrons | `nspin = 1`, `tot_charge = 0`, `occupations = 'fixed'`; **no** `tot_magnetization`, `starting_magnetization`, `nbnd`, smearing, `input_dft`, `assume_isolated` other than `'none'`, or `nosym` |
| SCF control | `electron_maxstep = 200`, `mixing_mode = 'plain'`, `mixing_beta = 0.7`, `diagonalization = 'david'`, `startingpot = 'atomic'`, `startingwfc = 'atomic+random'` |
| Cutoffs / k | `ecutrho = 8 x ecutwfc`; `K_POINTS automatic n n n 0 0 0` (Gamma-centred); baselines: ladder A at `n = 10`, ladder B at the locked `ecutwfc` |
| Output | `tprnfor = .true.`, `tstress = .true.`, `verbosity = 'high'`, `disk_io = 'low'` |
| Restart | If `nstep` is exhausted without convergence, rerun as a **new** run from the last geometry; at most 2 restarts, then fail closed to Tier H |
| Technical keys | `restart_mode = 'from_scratch'`, `ATOMIC_SPECIES` mass `12.011` (irrelevant to static output), `ATOMIC_POSITIONS crystal`, `CELL_PARAMETERS angstrom`, `pseudo_dir` (resolved pinned directory), `prefix`, `outdir` (owner scratch), `title`. Any other key in a rendered input that is not in this table is a defect; unlisted QE 7.6 defaults stay unspecified and are not emitted |
| Final SCF | `calculation = 'scf'` in the relaxed cell (the relaxation's `geometries` entry), at the `ecutwfc`, `ecutrho` and k-grid of its relaxation. **Not emitted:** `nstep`, `etot_conv_thr`, `forc_conv_thr`, the `&IONS` namelist (`ion_dynamics`) and the `&CELL` namelist (`cell_dynamics`, `cell_dofree`, `press`, `press_conv_thr`, `cell_factor`). **Kept:** every other key of this table, including `tstress = .true.` (the pressure comes from it), `tprnfor`, `conv_thr` and the SCF-control keys. It must report `|P| <= 1 kbar` (1 kbar is about `0.0003 Å` in `a` for diamond, below the `0.001 Å` tolerance). Otherwise the final SCF is `incomplete`: nothing is rerun automatically, and the ladder or check that needs it cannot pass (R12-3 in "Tier H rulings (revision 12)") |

`a0` is extracted from the final-SCF cell: `a = sqrt(2) x` the mean length of
the three primitive vectors. The cell must be cubic: the three vector lengths
agree within `1e-4` relative and the three inter-vector angles are `60 deg`
within `0.01 deg`, else the rung is `incomplete`. The locked value is
recorded in Å as a decimal string rounded half-even to `0.0001 Å`; that
rounded value is the immutable `a0` for NV-05. Ladder A and ladder B use the
S0 lock rule with the `a0` tolerance, the joint recheck uses half of it, and
one rank-count reproducibility rerun is required.

## Defect-stage input specification

The S0 rule applies equally to every defect-stage `pw.x` input (S1 to S7b,
including the state-check `scf`, which overrides only the keys named in its
own section). Ladder rungs vary only the keys they name; Tier M may not use a
QE default or invent a value for any other key.

| Input | Value |
| --- | --- |
| Geometry keys | `ibrav = 0`, `nat` and `ntyp = 2` (N, C) from the geometry, species order N then C, `CELL_PARAMETERS angstrom` and `ATOMIC_POSITIONS crystal` copied from the immutable geometry |
| Calculation | `scf` or `relax` (NV-08: `ion_dynamics = 'bfgs'`, `nstep = 100`, `forc_conv_thr = 1e-4 Ry/bohr`, `etot_conv_thr = 1e-6 Ry`, ions only, no `cell_dynamics`) |
| Electrons | `nspin = 2`, `tot_charge = -1`, `occupations = 'fixed'`, `tot_magnetization = 2`, `assume_isolated = 'none'`; `nbnd` is **not emitted** (QE default, as in the GIPAW-validated path); `nosym`/`noinv` are **not emitted** (symmetry stays on) except in the NV-10 symmetry-check run; both omissions are deliberate and binding |
| SCF control | `electron_maxstep = 200`, `mixing_mode = 'local-TF'`, `mixing_beta = 0.3`, `diagonalization = 'david'`, `startingpot = 'atomic'`, `startingwfc = 'atomic+random'` |
| Cutoffs / k | rung values; `K_POINTS automatic n n n 0 0 0` only |
| Output | `tprnfor = .true.`, `verbosity = 'high'`, `disk_io = 'low'` (final wavefunctions are still written, as `projwfc.x` and `gipaw.x` need) |
| Technical keys | `restart_mode = 'from_scratch'`, `ATOMIC_SPECIES` masses `13.00335484` (C, the NV-11 binding) and `14.00307400` (N), `pseudo_dir`, `prefix`, `outdir`, `title`. Any other key in a rendered input is a defect |

**Post-processing inputs (binding; no other key may be emitted).**

- `projwfc.x` (state check only): namelist `&PROJWFC` with `prefix`, `outdir`,
  `lsym = .false.` (QE default `.true.` symmetrizes projections, which could
  blur a degenerate pair), `kresolveddos = .true.` (QE requires it for
  unsymmetrized output), `filpdos = 'pdos'`, `filproj = 'proj'`. The per-band,
  per-atom Löwdin weights are read from the printed projection block. If
  `projwfc.x` rejects this combination or does not print the weights, the
  state check is `incomplete` and goes to Tier H; Tier M never alters keys.
  Its absolute path and SHA-256 are the `executables.projwfc_x` entry of every
  run that uses it (owner-supplied, no default).
- `gipaw.x` (`hyperfine`, `efg`): rendered exactly as the retained GP-02/gp02b
  inputs, i.e. `&inputgipaw` with `job`, `prefix`, `tmp_dir`,
  `restart_mode = 'from_scratch'`, `verbosity = 'high'`, for `hyperfine`
  `hfi_output_unit = 'MHz'` and `hfi_nuclear_g_factor(i)`, for `efg`
  `Q_efg(i)`, with the isotope constants of the repository isotope table for
  species `i` (N is `14N`, C is `13C` per NV-11).

## Sequential matrices and step records

A reviewed matrix hashes every rendered input in advance (NV-14), so a run
whose input depends on a *retained result* of an earlier run cannot share a
matrix with it. Rule: **each such dependency starts a new sub-matrix** of the
same stage, with its own `matrix_sha256`, reviewed and authorized under the
stage plan that enumerates it (see "Stage-level authorization"). Its prerequisites include a Tier H **step record** that
has the closed `LockRecord` schema, `lock_name` of the form
`LOCK-<stage>.<step>`, and is written only by Tier H after the report of the
previous sub-matrix. The report is the **lock-rule report** for ladder steps
and an **evidence-only report** (convergence flags, final forces, step count,
geometry ID, no lock-rule evaluation) for `.relax`, `.restart` and `.scf`
boundaries. **Every other non-ladder boundary** (`.joint`, `.iter<j>`,
`S2.final`, `.state`, `.gipaw`, `.zfs`, `.sym`, `.rep`) also gets an
evidence-only report; a lock-rule evaluation that such a boundary feeds (for
example the joint check) is made only in the next ladder or stage lock record.
Either kind is hashed in `lock_rule_report_sha256`. This is what lets a
relaxation record exist before the final SCF that the lock rule needs. Each
sub-matrix has a unique `stage` name equal to
the step it implements (`S2.ecutwfc`, `S5.n2n3`, `S5.n4`, ...). Mandatory
boundaries:

- **Run names and tags.** A run name is `<stage>.<kind>.<tag>` with ASCII
  characters `[A-Za-z0-9._+-]` (case-sensitive; `<stage>` is the matrix
  `stage` verbatim, so it keeps its upper-case `S`), where `kind` is `relax`,
  `scf`, `gipaw`, `zfs`, `state`, `sym` or `rep`, and `tag` is items joined by
  `_`. An item is `<parameter><value>` or a bare flag; `parameter` is lower-case
  letters and `value` contains no `_`: `ecutwfc65`, `k3`, `forc3e-4`, `n3_k2`,
  `seed20261216`, `sym`, `iter1`. A strain item is `eps<ij><sign><magnitude>`
  with `ij` in `xx, yy, zz, xy, xz, yz`, `sign` `p` or `m`, and `magnitude` a
  canonical decimal string: `epszzp0.005`, `epsxym0.0025`. **Parse rule:**
  stage names contain dots and may end in a kind word (`S4.scf`), so a run name
  is never split on the first dot. Strip the exact `stage` of its matrix
  object plus one `.`; the next `.`-delimited token is `kind`, and the
  remainder is `tag`. Example: `S2.ecutwfc.scf.ecutwfc65` in matrix
  `S2.ecutwfc` gives kind `scf`, tag `ecutwfc65`; `S4.n2.relax.relax.n2` in
  matrix `S4.n2.relax` gives kind `relax`, tag `n2` (a first-dot or
  first-kind-word split would fail here). One step record covers all
  runs of its sub-matrix; each geometry that a later run needs appears in its
  `geometries` array with the `run_name` that produced it, which is how a
  dependent run is mapped to its input geometry. A run's `geometry_id` in the
  `matrix_sha256` object must equal an entry of one of its **direct**
  prerequisite records (or the stage's own construction, for first
  relaxations). The mapping is not transitive; this is why every step record
  lists its stage's prerequisite locks explicitly (next bullet).
- **Relax-then-use (general rule).** Any run that needs the *geometry produced
  by a relaxation* (a fresh SCF, state check, `gipaw.x`, `projwfc.x`, PyZFS, a
  joint recheck, or a symmetry/repeatability run) is in a later sub-matrix
  than the relaxation. The relaxation sub-matrix is `<stage>.relax`;
  its step record `LOCK-<stage>.relax` carries the resulting
  `geometries` entries and evidence, and the dependent sub-matrix is
  `<stage>.scf` (or `.gipaw`, `.zfs`, `.state`) with that step record as a
  prerequisite. This applies to S0 (per ladder and for the joint recheck), S1
  (`LOCK-S1.relax`, then the state check, then `LOCK-S1`), S3, S4 (per `n`,
  tag `n<k>`), the closure iterations, and S7a/S7b (per strained point).
- **Prerequisite chain.** A step record's prerequisites are the preceding step
  record of its stage plus the stage's own prerequisite locks, each listed
  explicitly (for example `LOCK-S2.dual: [LOCK-S1, LOCK-S2.ecutwfc]`, so an
  `S2.dual` matrix can reference `G_ref`); the YAML lists the named chains
  (`S0`, `S1`, `S2`, `S2D`) and the stage locks require their last step
  record. `.relax`, `.restart<k>` and `.iter<j>` records follow
  this rule without being enumerated.
- S0: `LOCK-S0.A` (after ladder A, fixes `ecutwfc`), `LOCK-S0.B` (after ladder
  B, fixes the k-grid), `LOCK-S0.joint` (joint recheck and reproducibility (R10-1)
  rerun are sub-matrices rendered after `LOCK-S0.B`); `LOCK-S0` is final.
- S2: `LOCK-S2.ecutwfc`, `LOCK-S2.dual`, `LOCK-S2.convthr`, `LOCK-S2.k`; the
  symmetry-check run and the repeatability pair are the sub-matrix `S2.final`,
  rendered after `LOCK-S2.k`, and `LOCK-S2` (final) needs its evidence. The
  `D` re-ladder (after PyZFS is available) repeats the same steps as
  `LOCK-S2D.<step>` (`.ecutwfc`, `.dual`, `.convthr`, `.k`). **`S2D` geometry
  and baseline:** every `S2D` run uses the `n = 2` S2/S3 closure geometry
  (role `G_closure`, a `geometries` entry of `LOCK-S2S3`, which every `S2D`
  step record lists), not `G_ref`. The same rungs and order as S2 apply, and the
  unvaried keys start from the S2 fixed baseline (`ecutrho = 8 x ecutwfc`,
  `conv_thr = 1e-10`, k `1x1x1`), not from the `LOCK-S2` values. Each later
  step uses the values locked by the earlier `S2D` steps, and the targets are
  the six `D` elements only. The later S5
  sub-matrices (`S5.n2n3`, `S5.n4`) use the `D` settings locked by
  `LOCK-S2D.k` and list it as a prerequisite. `LOCK-S2D.*` do not alter the
  GIPAW locks.
- S3: each restart of an unconverged relaxation (NV-08) is a new sub-matrix
  `LOCK-<stage>.restart<k>` (`k = 1, 2`).
- S2/S3 closure: each iteration `j = 1, 2` is `LOCK-S2S3.iter<j>` with
  `.relax` and `.joint` sub-matrices as above.
- `rep` runs (R10-1) sit in the same sub-matrix as the run they repeat. When
  a relaxation is restarted, the R10-1 and R10-2 runs follow their partners
  into every restart sub-matrix and its dependents (R11-1). Which
  relaxations a restart relaunches, and which it carries forward, is fixed
  by R12-8.
- S4: relaxation sub-matrix, then a fresh-SCF/GIPAW sub-matrix per `n`,
  named `S4.n<k>.relax` and `S4.n<k>.scf` (or `.gipaw`, `.state`). These step
  records follow the chain rule without being enumerated; `LOCK-S4-n2n3`
  requires the last `S4.n2.*` and `S4.n3.*` step records, and `LOCK-S4` the
  last `S4.n4.*` record.

A step record that records no locked ladder value (for example a restart or
`.relax` record) has `locked_values: {}`.

Step records have no authority beyond the sub-matrix that follows them and are
never a substitute for a named stage lock. Tier M validates them exactly like
`LOCK-*` records and never writes one.

## Geometry construction and canonical geometry serialization

**Site enumeration (NV-05).** The cubic supercell has vectors `n a0 x`,
`n a0 y`, `n a0 z`. Sites are indexed by `(i, j, k, b)` with `i, j, k` in
`0..n-1` and `b` in `0..7`, ordered lexicographically with `i` slowest and
`b` fastest. The basis `b` in order is `(0,0,0)`, `(0,1/2,1/2)`,
`(1/2,0,1/2)`, `(1/2,1/2,0)`, then the same four plus `(1/4,1/4,1/4)`. A site's
crystal coordinate is `((i + bx)/n, (j + by)/n, (k + bz)/n)`. The vacancy is
site `(0,0,0,0)` and N occupies `(0,0,0,4)`; carbon atoms follow in ascending
site index.

**Seeded perturbation (S3).** With Python's `random.Random(seed)` (the
Mersenne Twister stream is a documented stable contract), for each atom in
index order draw `x, y, z` as `2 * random() - 1` three times until
`0 < x^2 + y^2 + z^2 <= 1` (reject otherwise), then displace that atom by
`0.03 Å` along `(x, y, z)/norm` (cartesian, cubic frame). No centre-of-mass
correction.

**Canonical geometry object (closed; hashed with the canonical JSON rules
below).** `schema_version` (1), `role` (string, e.g. `G_ref`), `supercell_n`
(integer), `parent_geometry_id` (64-hex, or the string `none`),
`lattice_vectors_angstrom` (3x3 array of decimal strings), `atoms` (array in
atom-index order of `{index, element, mass_number, position_crystal}` with
`position_crystal` an array of three decimal strings). Every decimal string is
rounded half-even to `1e-9` and written in the canonical decimal form. The
`geometry_id` is the SHA-256 of these bytes.

## State-identification procedure (NV-09)

**Counting.** For an `n`-cell, `N_el = 32 n^3 - 2` electrons (63, 215, 511
atoms; `tot_charge = -1`); `N_up = N_el/2 + 1`, `N_dn = N_el/2 - 1` (128/126
for `n = 2`; 432/430 for `n = 3`; 1024/1022 for `n = 4`). Band indices are
1-based and per spin; energies are in eV.

**Run.** A from-scratch `scf` (no restart, no read of any production density;
`startingpot = 'atomic'`, `startingwfc = 'atomic+random'`) on the geometry
under test with the locked electronic settings (the S1 provisional settings
before locks exist), `nspin = 2`, `tot_charge = -1`, `occupations = 'smearing'`,
Gaussian, `degauss = 0.005 Ry`, **no** `tot_magnetization`,
`starting_magnetization(N) = 0.5`, `starting_magnetization(C) = 0.1`,
`nbnd = N_up + 10`, `verbosity = 'high'` (so occupations and per-spin
eigenvalues are printed), then `projwfc.x` with Löwdin projections. The
state check is **one** deterministic start; it is never retried with other
starting magnetizations, and a failure is not tuned away.

**Criteria (unstrained references; all must pass).**

1. Total magnetization `2.00 +- 0.01` Bohr magneton.
2. Occupations: spin-up bands `1..N_up` at least `0.99` and bands above
   `N_up` at most `0.01`; the same for spin-down with `N_dn`.
3. Spin-up channel: `|e(N_up) - e(N_up-1)| <= 0.01 eV` (the `e` pair);
   `e(N_up-1) - e(N_up-2) >= 0.05 eV` (a non-degenerate `a1` below it); and
   `e(N_up+1) - e(N_up) >= 0.3 eV` (empty states clear of the smearing,
   about four `degauss`).
4. Spin-down channel: `|e(N_dn+2) - e(N_dn+1)| <= 0.01 eV` (the empty `e`
   pair) and `e(N_dn+1) - e(N_dn) >= 0.05 eV`.
5. The six defect-level bands (up `N_up-2..N_up`, down `N_dn..N_dn+2`) each
   carry a total Löwdin weight on the **defect shell** (N, the three carbons
   bonded to the vacancy site and the three carbons bonded to N) of at least
   `defect_level_lowdin_weight_threshold` (data slot, Tier H fills from the
   first retained S1 run).
6. The three vacancy-neighbour and three N-neighbour bond lengths each agree
   within `0.005 Å` (C3v).

**k-resolved evaluation.** Every run's k-grid is Gamma-centred, so `Gamma`
is always present. Criteria 3, 4, 5 and the fingerprint use the `Gamma` point
only (the `e` degeneracy is guaranteed by C3v only there); criterion 2
(occupations) must hold at every k point. If a defect level is resonant with
the valence band so that band `N_up-2` (or `N_dn`) lacks the Löwdin weight of
criterion 5, the check fails closed as `not_triplet_consistent`; only a Tier H
amendment may change the criteria.

**Threshold bootstrap.** The S1 state-check run needs `LOCK-S0` and
`LOCK-S1.relax` (the relaxed `G_ref` geometry record). It is
rendered without the Löwdin threshold, is `observation_only`, and can only
produce `unverified` plus the table of the six band weights. Tier H sets the
threshold from that table (record the rule used) and writes it into
`LOCK-S1`. **Exception to "rejected unless the check passes":** S1 is the only
place where an unstrained geometry may exist with an `unverified` outcome, and
only until `LOCK-S1`. Before `LOCK-S1` is issued, the offline state-check
checker is re-run on the *retained* S1 outputs with the newly written
threshold (no DFT); `LOCK-S1` records that re-evaluated outcome in
`state_check_outcomes`, and it may be issued only if the outcome is
`triplet_consistent`, otherwise the case goes to Tier H. No S2 or later matrix
renders without `LOCK-S1`. Because the S1 geometry cannot independently test a
threshold fitted to it, the threshold is tested for real only by the later
closure, S3, S4 and strained state checks.

**Outcome.** `triplet_consistent` if 1-6 pass; `not_triplet_consistent` if any
fails (fail closed, Tier H escalation); `unverified` while the threshold is
unfilled; `incomplete` for missing or non-finite data. **No irreducible
representation is assigned.** The `a1`/`e` labels are a proxy built from
degeneracy, occupation and localization, and `triplet_consistent` is necessary,
not sufficient, evidence for `3A2`. Production runs (fixed occupations) are
separately required to print the up-channel pair `|e(N_up) - e(N_up-1)| <=
0.01 eV` on unstrained geometries and to report total magnetization `2`;
this is a consistency note, not an identity proof.

**Strained runs.** Criteria 1, 2 and 5 apply, and criterion 3 and 4
degeneracies are replaced by ordering: `e(N_up-1) - e(N_up-2) >= 0.05 eV`,
`e(N_up+1) - e(N_up) >= 0.3 eV`, `e(N_dn+1) - e(N_dn) >= 0.05 eV`, and the
six defect-level bands keep the **same band indices as the unstrained
reference** of the same `n`. C3v degeneracy and criterion 6 are not required.
**Character continuity** (an exchange of orbital character can keep indices and
weights unchanged): each defect band has a fingerprint `f`, the vector of
per-atom total Löwdin weights over the seven defect-shell atoms at `Gamma`,
ordered by the immutable atom index. For the non-degenerate bands (up `a1`,
down `a1`) `f` is compared band by band; for each `e` pair the two bands'
fingerprints are **summed** (a rotation inside the pair is allowed). Every
component must differ from the unstrained reference of the same `n` by at most
`0.05` (Tier H proposal, unreviewed); any larger difference or any ambiguity
(missing weight, pair not separable from its neighbour) fails closed.
**Crossing response:** if any criterion fails at any non-zero strain point,
that series is `inconclusive` (reason `state_discontinuity`), none of its
points is discarded or re-run with a changed start, and the case is escalated
to Tier H.

**Required on every geometry a lock or reported tensor depends on:** `G_ref`
(S1, once; S2 rungs reuse it); the S2/S3 closure geometry; every final S3
geometry (the symmetric and both seeded starts); the relaxed `n = 2, 3, 4`
geometries of S4 (`n = 3` at both k); and every non-zero strain point of every
S7a and S7b series. The zero-strain reference of S7 is the S4 geometry of the
same `n`.

## S7 response, noise and linearity units

All quantities are in MHz and component-wise. Each spin-strain series yields
one quantity `Q = sum_ij w_ij D_ij` of NV-frame `D`-matrix elements and a
coupling `h = k dQ/d(eps)`. The mapping follows from the paper's
`H_eps = sum_ij D_ij {S_i, S_j}/2`-form Hamiltonian (extraction file,
section 3.2): `D_zz - (D_xx + D_yy)/2 = h41 (eps_xx + eps_yy) + h43 eps_zz`;
`D_xz = [h26 eps_zx - h25 (eps_xx - eps_yy)/2]/2`;
`D_yz = (h26 eps_yz + h25 eps_xy)/2`;
`D_yy - D_xx = h16 eps_zx - h15 (eps_xx - eps_yy)/2`;
`D_xy = (h16 eps_yz + h15 eps_xy)/2`. The binding series table (`k` is the
multiplier of the slope `dQ/d eps_series`, strain shear in tensor form):

| Coupling | Series (`eps_`) | `Q` (weights `w`) | `k` |
| --- | --- | --- | --- |
| `h43` | `zz` | `D_zz - D_xx/2 - D_yy/2` (1, -1/2, -1/2) | 1 |
| `h41` | `xx`, `yy` | same `Q` | 1 (each; averaged) |
| `h26` | `yz` | `D_yz` | 2 |
| `h26` | `xz` | `D_xz` | 2 |
| `h16` | `yz` | `D_xy` | 2 |
| `h16` | `xz` | `D_yy - D_xx` (1, -1) | 1 |
| `h25` | `xy` | `D_yz` | 2 |
| `h15` | `xy` | `D_xy` | 2 |

`h26` and `h16` are the average of their `yz` and `xz` series estimates (the
redundancy check of NV-16); the `xx`/`yy` series also move `D_xz` and
`D_yy - D_xx` through `h25`/`h15` but are not used to extract those couplings.
The NV-15 analytic fixtures must exercise every row, including the `xz` rows
(a forward model built from the Hamiltonian above, then the inverse).
Tier R round 5 verified every row of this table against the paper's
Hamiltonian, including the `xz` rows and the `D_yy - D_xx` combination.

- **Noise `N_ij`** (element): `max(|D_ij(A) - D_ij(B)|, f)`, where `A` and `B`
  are the rank-count repeatability pair at zero strain **at the same `n`** as
  the series, and `f` is the printed-precision floor (`DATA_SLOT`, MHz, filled
  by Tier H from the retained PyZFS output format). **`f` must be strictly
  positive** (the loader refuses `f <= 0`), so `N_ij > 0` always and a zero
  response can never satisfy the responsiveness gate. **Noise of `Q`:**
  `N_Q = sum_ij |w_ij| N_ij`. While `f` is unfilled, S7 refuses to render.
- **Response:** `R_Q(s) = |Q(+s) - Q(-s)|` for `s = 0.005` and `0.01`.
- **Responsiveness:** `R_Q(s) >= 10 N_Q` for **both** `s = 0.005` and
  `s = 0.01`. Otherwise the `h` from that series is `inconclusive` (reason
  `below_noise`) and **no ratio is formed**, so no ratio has a near-zero
  denominator.
- **Repeatability pairs** (rank-count reruns of the zero-strain geometry, `D`
  elements from PyZFS) are scheduled in S5 at each of `n = 2, 3, 4`; S7 at size
  `n` requires the pair of the same `n` (S7a `n = 2, 3`; S7b `n = 4`).
- **Even residual:** `E_Q(s) = |Q(+s) + Q(-s) - 2 Q(0)|`; linearity requires
  `E_Q(s) <= 0.02 R_Q(s)` for `s = 0.005` and `0.01`, evaluated only after
  responsiveness holds. Elements that vanish by symmetry are not subject to
  these tests.
- The relaxation reproducibility of strained cells is covered by the fit
  uncertainty of NV-16, not by `N_Q`.
- **Size uncertainty and verdicts (NV-16).** The supercell contribution to the
  combined uncertainty is: for `h43`, `h16`, `h26`, the `n = 3` vs `n = 4`
  diagnostic; for `h41`, `h25`, `h15`, none (`size_uncertainty: not_assessed`).
  A coupling with `not_assessed` size may reach `pass`, but its verdict is
  written `pass_size_not_assessed`, its uncertainty is recorded as a **lower
  bound**, and the owner/Tier H must not cite it as a size-converged result.
  The six-coupling overall verdict is `pass` only if every coupling passes
  (qualified or not); the qualifier is propagated to the overall record.

## Canonical serialization and lock-record schemas

**Canonical JSON (binding for every hash in NV-14 and for lock records).**
RFC 8259 JSON text encoded as UTF-8 without BOM, no insignificant whitespace,
separators `,` and `:`, object keys sorted ascending by Unicode code point and
unique, strings escaped only as JSON requires (equivalent to Python
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
allow_nan=False)`), no trailing newline. **Numbers:** only integers (no
fraction, exponent, leading zero or `-0`); every non-integer quantity is a
decimal **string** that **fully** matches (full-string match; a trailing newline is not allowed) `^(0|-?[1-9][0-9]*|-?(0|[1-9][0-9]*)\.[0-9]*[1-9])$` with its unit
in a sibling field. Booleans are allowed; **`null`, floats, NaN and unknown
keys are forbidden** (the schemas are closed). Hashes are 64 lowercase hex
characters; paths are absolute, POSIX, normalized, without trailing slash.
Arrays keep the order stated in the schema (`runs` and `evidence` sorted by run
name, `prerequisites` by lock name, each ascending by code point). A digest is
SHA-256 of the canonical bytes, written as lowercase hex.

**`matrix_sha256` object** (closed; every field required, types as shown):
`schema_version` (integer 1), `protocol_record` (string),
`protocol_yaml_sha256` (hash), `stage_plan_sha256` (hash of the `StagePlan`
that enumerates this sub-matrix), `stage` (string, the sub-matrix name such as
`S2.ecutwfc`, `S5.n4`, `S7b.relax`), `prerequisites` (array of
`{lock_name: string, lock_sha256: hash}`, sorted by `lock_name`; step records
included), and `runs` (array, sorted by `name`, of `{name: string,
geometry_id: hash, supercell_n: integer, rendered_inputs: {filename: hash}, upf_sha256: {element:
hash}, executables: {role: {path: string, sha256: hash}}, resources:
{mpi_ranks: integer, omp_threads: integer, scratch_dir: string,
wall_time_seconds: integer}}`). The roles are `pw_x`, `gipaw_x`, `projwfc_x`
and `pyzfs_python` as each run needs them.

**`LockRecord`** (closed; written only by Tier H, validated and never written
by Tier M; every field required): `schema_version` (integer 1), `record`
(`QE-04-NV-PILOT-LOCK`), `lock_name` (string; a stage lock or a step record,
see "Sequential matrices and step records"), `protocol_record` (string),
`protocol_yaml_sha256` (hash), `prerequisites` (array of `{lock_name,
lock_sha256}`, sorted by `lock_name`), `locked_values` (object `{key: {value,
unit}}`, `value` an integer or decimal string, `unit` a string), `geometries`
(array of `{role: string, supercell_n: integer, geometry_id: hash, run_name:
string}`, sorted by `role`, `run_name`, then `geometry_id`; the geometry bytes are defined in "Geometry
construction and canonical geometry serialization"), `evidence` (array sorted
by `run_name`: `{run_name, manifest_sha256, sums_sha256}`),
`lock_rule_report_sha256` (hash), `state_check_outcomes` (array sorted by
`run_name`: `{run_name, outcome}`, `outcome` one of `triplet_consistent`,
`not_triplet_consistent`, `unverified`, `incomplete`), `decided_by` (`Tier H`),
`decision_date` (`YYYY-MM-DD`), `verdict` (`locked`, or
`relax_not_converged` only for `.relax` and `.restart<k>` step records, which
then permits the next restart and nothing else). `lock_sha256` is the
digest of its canonical bytes, stored beside it as `<lock_name>.sha256`.

**Named lock artifacts and prerequisites:** `LOCK-S0` (a0) ->
`LOCK-S1` (`G_ref`, and the Löwdin threshold) -> `LOCK-S2` -> `LOCK-S3` ->
`LOCK-S2S3` (closure) ->
`LOCK-S4-n2n3` (settings, geometry IDs, tensors at `n = 2, 3`; it does **not**
decide finite size); `LOCK-S4`
(needs `n = 4`) supersedes `LOCK-S4-n2n3` for finite-size claims; `LOCK-S5`
(needs the PyZFS prerequisites, `LOCK-S2S3`, `LOCK-S4-n2n3`, `LOCK-S4` and the
`D` re-ladder step record `LOCK-S2D.k`; its `n = 4` matrix is rendered only
after `LOCK-S4` exists); `LOCK-S7a`
needs `LOCK-S4` and `LOCK-S5`; `LOCK-S7b` (the six-`h` result) needs `LOCK-S4` and `LOCK-S7a`
(the `n = 4` zero-strain geometry lives in `LOCK-S4`). `LOCK-S6` needs
`LOCK-S2S3`. A stage may be rendered only if each of its prerequisite lock
records validates and its `lock_sha256` matches.

## GP-07 acceptance ladder

`PP_GIPAW` presence is not reconstruction quality. **S6 refuses to render** until
Tier H fills these data slots (YAML `S6_gp07_reference.data_slots`): the R-A
molecule and geometry (the candidate is CN, not selected), its charge and spin
multiplicity, the ORCA build and basis ladder, the QE box size ladder, and the
R-B cluster construction. Acceptance requires, in
order:

1. **R-A, transferability.** Same frozen geometry and PBE in QE-GIPAW vs an
   all-electron ORCA calculation on small N- and C-containing radicals
   (candidate CN) with a hyperfine-oriented basis (Tier R confirms the basis and
   ORCA build). To isolate PAW reconstruction from other differences, the
   reference must itself be converged: a basis-set ladder of at least three
   members whose spread is the reference uncertainty; a QE box and cutoff ladder
   by the NV-01 rule; identical charge, multiplicity and verified orbital
   occupation; and no relativistic option differing between codes. Tensors are
   compared as principal values plus the unique-axis direction for axial
   tensors (transverse axes are undefined and not compared); non-axial tensors
   compare all eigenvectors. R-A also verifies GIPAW units, sign, component
   order, and the `Cq`/`P` conversion. Proposed acceptance: each principal
   hyperfine value within `max(0.1 MHz, 5%)` of the reference **and** at least
   twice the reference uncertainty away from the band edge or the result is
   `inconclusive`; `V_zz` within 3%; unique axis within 2 degrees.
2. **R-B, target environment.** All-electron ORCA vs QE-GIPAW on the *same*
   frozen NV- cluster cut from the relaxed periodic geometry (14N hyperfine and
   EFG), same bands and same reference-uncertainty rule. **Conflict:** the
   QE01-10 ruling excludes any GIPAW cell containing H, and a nanodiamond
   cluster needs a terminating species. R-B is therefore **blocked** until the
   owner/Tier H either amend QE01-10 to allow H as a passive, non-label
   termination (with H blocks recorded non-finite and shown not to alter the N
   blocks, validated by a retained run) or approve a termination-free design.
   If neither exists, GP-07 stays **partial**: the hyperfine and EFG routes
   remain `prepared_unsupported` and only the R-A result and the spin-strain
   differential result may be reported, labelled as such.
   **Owner decision 2026-12-17:** take the QE01-10 amendment route (H as a
   passive, non-label termination only). R-B stays blocked until Tier H issues
   that amendment in [QE-01-SPECIES-POLICY](qe01_species_policy_tier_h_decision.md)
   and a retained validation run shows the N blocks are unaffected by the
   non-finite H blocks. H remains ineligible as a label or target.
3. **R-C, plausibility only.** The experimental `D`, `A_par`, `A_perp` and
   quadrupole inputs quoted by the Udvarhelyi paper and other published values.
   Tier R traces each number to its primary source (the paper cites them from
   other works); none is an acceptance criterion.

Failure of R-A or R-B blocks the label route and produces an escalation, not a
tolerance relaxation. **`D_SS` absolute accuracy (TM-09)** needs an independent
expected tensor; none is chosen here. Candidates are a published PAW or
all-electron full `D` matrix for NV- and an independently implemented dipolar
evaluation on the same KS wavefunctions. Until the owner/Tier H select one,
the spin-strain differential comparison with the paper can be run but ZFS
remains `prepared_unsupported`.

## ZFS and spin-strain

**S5.** PyZFS is accepted only as a DSS-only route that returns the full `D`
matrix (NV-15). Prerequisites: an ED-02 profile naming the exact PyZFS
interpreter and version, and retained evidence that PyZFS reads this QE 7.6 save
format and what frame, units and matrix convention it prints. The Python 3.13
and `spinham_env` 3.12 inventories differ; neither is assumed. The unstrained
`D_SS` is a plausibility check against `2870 MHz` (which also contains a
spin-orbit part of order 1%, per the paper), and the strained response is the
acceptance quantity (NV-16). The S2 ladder is repeated for the six independent
`D` elements because hyperfine/EFG convergence does not establish ZFS
convergence.

**S7a/S7b (NV-16, NV-17).** Reproduce the paper's `h` set. Because the paper
used a 512-atom cell, `n = 4` is the comparison cell and is **required for all
six series**; there is no `n = 3` substitute. The `eps_zz` and `eps_yz` series
are also run at `n = 3` as a size diagnostic: their `n = 3` vs `n = 4` slope
change (flagged above 2%) is added to the uncertainty of `h43`, `h16` and
`h26` only. `h41` (`eps_xx`, `eps_yy`), `h25` and `h15` (`eps_xy`) have **no**
size test, are reported with `size_uncertainty: not_assessed`, and rest only
on the `n = 4` cell that matches the paper. S7a runs no `n = 4` series; the
`n = 3` vs `n = 4` comparison is evaluated after S7b as a report that only adds
uncertainty. A different size policy needs a Tier H amendment. The run count
is large (4 non-zero points x 6 components + 1 reference = 25 per cell size,
plus S7a), so the owner must approve cost before rendering. Spin-stress `g` and
hybrid `a1..e` are derived from `h` with the Appendix C compliances and
compared with the paper's tables as an offline conversion test only; no elastic
constants are computed. No strain value here is approved for execution.

## What the owner still has to supply

Status 2026-12-17: item 1 is answered (NV-01..NV-17 confirmed); items 4
(H-termination route chosen) and 6 (TM-11/NV-17 confirmed, `n = 4` cost
open) are partly answered; see "Owner confirmation (2026-12-17)".

1. Confirm or tighten NV-01 to NV-17 values and tolerances.
2. ED-02: exact `pw.x`, `gipaw.x`, PyZFS, MPI/module identities and paths.
3. Resources per run: ranks, threads, scratch, wall-time limit; workstation
   sharing policy. There are no defaults.
4. ORCA build and basis availability for R-A/R-B; **H-termination decision for
   R-B** (amend QE01-10 or approve a termination-free design); chosen
   independent `D_SS` reference.
5. Authorization per stage by `stage_plan_sha256` (see "Stage-level
   authorization").
6. TM-11/NV-17 confirmation, and cost approval for `n = 4` and the S7 run count.

## Owner confirmation (2026-12-17)

Recorded by Tier H from the owner's answers in session; no lock, review or
authorization is created by this record.

| Item | Owner decision | Effect |
| --- | --- | --- |
| Document cleanup | Remove the stale duplicate pre-/post-fix sentences left by revision 5 | Done; no ruling changed |
| NV-14 sub-matrix burden | **Stage-level** review and authorization (below), not one per sub-matrix | NV-14 amended (revision 6); Tier R: accept with required changes (revisions 7 to 9), then **accept** |
| NV-17 / TM-11 | Confirmed as written (rungs `±0.005, ±0.01`; linearity `0.02` at both) | S7a additionally gated on the strain-rotation fixture and its Tier R check; `n = 4` cost still open |
| R-B H-termination | Amend QE01-10 to allow H as a passive, non-label termination | R-B still blocked until the amendment and its retained validation run exist |
| NV-01..NV-16 | **Confirmed as written** (owner noted: NV-09 thresholds are unproven proxies and the bond-length check is trivially met with symmetry on; NV-16's 10% band may absorb code/PAW differences) | Tier H set `status: tier_h_accepted_offline_render` on 2026-12-17 |

### Stage-level authorization

This replaces "one `REVIEW.json` and `AUTHORIZATION.json` per sub-matrix"
in NV-14 (b) and (c). Every other NV-14 check is kept: each sub-matrix keeps
its own `matrix_sha256`, launch-time hash revalidation and replay protection,
and a Tier H step record still separates dependent sub-matrices (Tier H
remains the human checkpoint between them). Revisions 7 and 8 add the Tier
R required changes of the check and the recheck (see "Tier R check of the
NV-14 amendment").

**Plan units.** A `StagePlan` covers exactly one plan unit. A sub-matrix
belongs to a unit when its `stage` **equals** one of the unit's stage tokens
or **starts with** a token followed by `.` (so `S2` matches `S2.ecutwfc` but
not `S2S3.iter1.relax` or `S2D.k`, and `S5.n4` does not match `S5.n42`). Each
run's `supercell_n` must be in the unit's allowed set (`0` denotes the
pristine 2-atom FCC cell of S0). A run outside the set refuses launch, so
`n = 4` work can only run under an `n = 4` unit.

| Plan unit | Stage tokens | Allowed `supercell_n` | Plan prerequisites (lock records) | Plan gates |
| --- | --- | --- | --- | --- |
| `S0` | `S0` | `{0}` | none | none |
| `S1` | `S1` | `{2}` | `LOCK-S0` | none |
| `S2` | `S2` | `{2}` | `LOCK-S1` | none |
| `S3` | `S3` | `{2}` | `LOCK-S2` | none |
| `S2S3` | `S2S3` | `{2}` | `LOCK-S2`, `LOCK-S3` | none |
| `S2D` | `S2D` | `{2}` | `LOCK-S2S3` | `pyzfs_prerequisites` |
| `S4.n2n3` | `S4.n2`, `S4.n3` | `{2, 3}` | `LOCK-S2S3` | none |
| `S4.n4` | `S4.n4` | `{4}` | `LOCK-S2S3`, `LOCK-S4-n2n3` | none |
| `S5.n2n3` | `S5.n2n3` | `{2, 3}` | `LOCK-S2S3`, `LOCK-S4-n2n3`, `LOCK-S2D.k` | `pyzfs_prerequisites` |
| `S5.n4` | `S5.n4` | `{4}` | `LOCK-S2S3`, `LOCK-S4-n2n3`, `LOCK-S4`, `LOCK-S2D.k` | `pyzfs_prerequisites` |
| `S6` | `S6` | not renderable (S6 data slots); its plan form is defined when they are filled | `LOCK-S2S3` | none |
| `S7a` | `S7a` | `{2, 3}` | `LOCK-S4`, `LOCK-S5` | `strain_rotation_fixture` |
| `S7b` | `S7b` | `{4}` | `LOCK-S4`, `LOCK-S7a` | `strain_rotation_fixture` |

**Invariant:** every name in a sub-matrix's `allowed_prerequisites` is either
a plan prerequisite of its unit or a step record of the same unit (written by
Tier H between sub-matrices). Plan **gates** are not lock records. They are
the PyZFS prerequisites (ED-02 profile plus the retained PyZFS interface
evidence, S5) and the strain-rotation fixture with its Tier R check (NV-17).
Each is recorded in the plan as `{name, evidence_sha256}`, where
`evidence_sha256` is the SHA-256 of the retained evidence manifest, and
re-verified at launch.

Within S4, sub-matrix stage names carry the size (`S4.n2.relax`,
`S4.n4.scf`, ...) so the unit is decidable from the name; run tags still
carry the `n<k>` item. An amendment changes `protocol_yaml_sha256` and so
invalidates every plan rendered under the old hash. Lock records keep the
`protocol_yaml_sha256` they were written under, and an amendment that only
appends ladder rungs does not invalidate them. An escalation to Tier H is
outside any plan.

**`StagePlan` object** (closed; canonical JSON as for `matrix_sha256`; every
field required): `schema_version` (integer 1), `record`
(`QE-04-NV-PILOT-STAGE-PLAN`), `protocol_record` (string),
`protocol_yaml_sha256` (hash), `plan_unit` (string, from the table),
`prerequisites` (array of `{lock_name, lock_sha256}` sorted by `lock_name`:
the unit's plan prerequisites, which must exist when the plan is rendered),
`gates` (array of `{name: string, evidence_sha256: hash}` sorted by `name`;
exactly the unit's plan gates, empty if none),
`renderer` (`{sources: [{path, sha256}] sorted by path, python_version:
string, dependency_freeze_sha256: hash}`, defined below), `executables`
(`{role: {path, sha256}}`), `upf_sha256` (`{element: hash}`), `resources`
(array sorted by `supercell_n`, then `role`, of `{supercell_n: integer,
role: "primary" | "rep", mpi_ranks: integer, omp_threads: integer,
scratch_dir: string, wall_time_seconds: integer}`: one `primary` entry per
allowed size that the plan uses, plus one `rep` entry per size at which the
plan enumerates a run of kind `rep` and none elsewhere, with `mpi_ranks`
different from the `primary` entry of that size; R10-1), `submatrices` (array sorted by
`stage`, below), and `max_total_runs` (integer, owner-chosen, at most the
number of enumerated run names). `stage_plan_sha256` is the digest of its
canonical bytes.

Each `submatrices` entry is `{stage: string, run_names: [string] sorted,
allowed_prerequisites: [string] sorted, record_derived_keys: [string] sorted,
optional: boolean}`:

- `run_names` **enumerates every run name** of the sub-matrix (no patterns).
  Ladder rungs, seeds, sizes and strain points are known when the plan is
  rendered, so this is always possible. A ladder that must be extended (lock
  rule) needs a new plan.
- `allowed_prerequisites` is the resolved list of **direct** prerequisite
  lock and step-record names of the sub-matrix: the chain rule plus YAML
  `submatrix_prerequisites`, written out for every sub-matrix (including all
  `S0.*`, `S1.*`, `S2.*` and `S2D.*` steps). The records themselves are written
  later by Tier H; launch checks that each listed record exists, validates and
  matches the `lock_sha256` named in the sub-matrix's `matrix_sha256` object.
- `record_derived_keys` is the **whitelist** of input values the sub-matrix may
  take from those records, a subset of: `geometry` (cell and positions from a
  `geometries` entry), `ecutwfc`, `ecutrho`, `conv_thr`, `k_grid`,
  `forc_conv_thr`. Every other rendered-input value must be a fixed value of
  this document or the YAML. At launch, every rendered key that is not fixed
  must be in the whitelist, and its value must equal either the
  `locked_values` entry (or geometry object) of a listed prerequisite record,
  or the **derived value** that launch recomputes from those entries under
  the closed rules of R12-1 ("Tier H rulings (revision 12)"): the symbolic
  `*up` tags and the S4 k rule `k_for_n`. No other derived value is allowed.
- `optional: true` marks a sub-matrix that may never run (restarts).

**Restarts and iterations.** A restart sub-matrix `<stage>.restart<k>`
(`k = 1, 2`) must be enumerated in the plan with `optional: true`. It may
launch only when its directly preceding step record (`LOCK-<stage>.relax`
or `LOCK-<stage>.restart<k-1>`) has `verdict: relax_not_converged` (see
`LockRecord`). Dependents are enumerated **per predecessor**: the
dependents of `<stage>.relax` are `<stage>.scf` (and `.gipaw`, `.zfs`,
`.state`); those of `<stage>.restart<k>` are `<stage>.restart<k>.scf` (and so
on), marked `optional: true`. Each has exactly one relaxation predecessor in
its `allowed_prerequisites` (`LOCK-<stage>.relax` or
`LOCK-<stage>.restart<k>`), which must have `verdict: locked`. The verdicts
are exclusive, so exactly one dependent chain can launch. A restart
sub-matrix and its dependents enumerate the same `rep` and `n3_kup` runs as
the first pass (R11-1). A restart relaunches only the relaxations that did
not converge plus the other member of each such pair; converged relaxations
are carried forward, not rerun (R12-8).

**Repeats and extensions** get new stage names, so their run names never
collide with earlier ones:

- A closure iteration plan enumerates `S2S3.iter<j>.relax` and
  `S2S3.iter<j>.joint` (`j = 1, 2`). If the joint check fails and the S2/S3
  ladders must be repeated, the repeated steps are rendered in a **new
  `S2S3` plan** with stage names `S2S3.iter<j>.<original stage>` (for example
  `S2S3.iter1.S2.ecutwfc`) and step records `LOCK-S2S3.iter<j>.<original
  stage>`. The repeated S2 steps are the four ladder steps (`ecutwfc`, `dual`,
  `convthr`, `k`) on the geometry of `LOCK-S2S3.iter<j>.relax`. That record,
  not `G_ref`, supplies the geometry, so `LOCK-S1` is not needed. Their direct
  prerequisites chain inside the iteration:
  `S2S3.iter<j>.S2.ecutwfc: [LOCK-S2S3.iter<j>.relax]`, then each later step
  adds the previous repeated step record (for example
  `S2S3.iter<j>.S2.dual: [LOCK-S2S3.iter<j>.relax,
  LOCK-S2S3.iter<j>.S2.ecutwfc]`). The repeated S3 relaxations list
  `LOCK-S2S3.iter<j>.S2.k` and start from their own construction. Every one
  of these is a step record of the `S2S3` unit, so the invariant holds.
- A ladder with no plateau is extended by a Tier H amendment that appends
  rungs to the YAML ladder. The new rungs only run in a new plan as stage
  `<step>.ext<m>` (for example `S2.ecutwfc.ext1`), with the same direct
  prerequisites as `<step>`. No step record is written between `<step>` and
  `<step>.ext<m>` (the amendment is the checkpoint). `LOCK-<step>` is written
  only after the last extension and cites every sub-matrix's evidence.

**Renderer identity.** `renderer.sources` lists, as repository-relative POSIX
paths with the SHA-256 of their bytes, every file under the repository root
that appears in `sys.modules` after the renderer entry point has imported
everything it uses (excluding virtualenv and `site-packages` directories,
which the `pip freeze` hash covers), plus `configs/qe_nv_pilot_protocol.yaml` and
`configs/qe_species_pins.yaml`. `python_version` is `platform.python_version()`.
`dependency_freeze_sha256` is the SHA-256 of the UTF-8 output of
`python -m pip freeze --all`, with its lines sorted and LF-terminated. At render
time and at launch, none of the listed paths may have uncommitted changes, and
every hash must recompute equal. The per-run `rendered_inputs` hashes in
`matrix_sha256` remain the ground truth. The renderer identity is a tripwire
for code drift.

**Review and authorization.** Tier R reviews the plan; `REVIEW.json` is
bound to `stage_plan_sha256`. The owner authorizes it at a TTY by typing
exactly `AUTHORIZE <plan_unit> <max_total_runs> <first 12 hex characters of
stage_plan_sha256>`; `AUTHORIZATION.json` records the phrase and is bound to
the same hash. A plan or authorization for a different unit refuses launch.

**Launching a sub-matrix** under a plan requires, in addition to every
other NV-14 check:

1. the sub-matrix `stage` is in the plan and every launched run name is in
   its `run_names`;
2. the `matrix_sha256` object names the same `stage_plan_sha256`, and each
   run's `supercell_n` is allowed for the unit and equals its geometry's
   size; for a `rep` run it also equals its partner's `supercell_n`
   (R12-4);
3. each run's resources equal the plan entry for its `supercell_n` and role
   (`rep` exactly when the run's kind is `rep`, else `primary`; R10-1), that
   is `run.resources == select_resources(plan.resources, kind, supercell_n)`
   (R12-4), and its executables and UPF hashes equal the plan's;
4. the renderer identity recomputes equal;
5. every name in `allowed_prerequisites` exists as a validated record with the
   hash named in the `matrix_sha256` object, with the restart and dependent
   rules above, and every plan gate's evidence recomputes to its
   `evidence_sha256`;
6. every non-fixed rendered input is whitelisted and equals its record value
   or its R12-1 derived value;
7. `launch_start` entries already in the ledger for this `stage_plan_sha256`,
   plus the runs about to launch, do not exceed `max_total_runs`; this is
   checked **before** any run starts;
8. every `rep` input equals its partner's rendered input key for key, except
   the run-location keys and a geometry taken from a rep relaxation (R10-1
   item 3; R12-4);
9. a launch that names one member of a pair (a `rep` run and its partner, or
   an `n3_kup` run and its `n3` partner of the same kind) names the other in
   the same invocation (R12-8).

Anything else refuses launch and needs a new plan.

**Ledger.** One append-only JSON Lines file, `LEDGER.jsonl`, in the
owner-configured run root. Each line is the canonical-JSON bytes of one entry
followed by exactly one LF (the "no trailing newline" rule applies to the
entry bytes, not the file). The owner creates the empty file once with
`init-ledger` (TTY only, refuses if the file exists); `launch` refuses if it is
missing. Entries are closed objects, all fields required, `null` forbidden:

- `launch_start`: `schema_version` (integer 1), `record`
  (`QE-04-NV-PILOT-LEDGER`), `event` (`"launch_start"`), `seq` (integer,
  0-based line index), `previous_line_sha256` (hash of the previous line's
  entry bytes; for `seq = 0` the SHA-256 of the empty byte string),
  `stage_plan_sha256` (hash), `matrix_sha256` (hash), `prerequisites` (array
  of `{lock_name, lock_sha256}` sorted by `lock_name`, as in the matrix
  object), `run_name` (string), `date` (string `YYYY-MM-DDTHH:MM:SSZ`, UTC).
  Written and fsynced **before** the run's process starts.
- `launch_end`: the same first five fields with `event` `"launch_end"`, then
  `stage_plan_sha256`, `matrix_sha256`, `run_name`, `exit_code` (integer; a
  run killed by signal `N` records `-N`), `date`. It is valid only after a
  `launch_start` for the same `run_name` and `matrix_sha256`.

The replay key is `run_name`, and it is **globally** unique. Stage names never
repeat across plans (iterations, restarts and extensions carry their own
stage tokens, above), so a run name can run at most once. A run with a
`launch_start` entry is consumed even if it fails or is interrupted.
Repeating its work needs a new run name, which means a new plan entry (a
restart or an extension). `launch` holds an exclusive lock (`flock`) on `LEDGER.jsonl` from the
chain validation through the cap check to the fsynced `launch_start` append,
so concurrent launches cannot both pass. There is at most one `launch_end` per
`launch_start`. `launch` validates the whole chain (`seq`
contiguous, each `previous_line_sha256` correct, no malformed line, no orphan or
duplicate `launch_end`) and refuses on any defect. The chain detects edited, inserted
or removed interior lines. Dropping trailing lines cannot be detected. Like
NV-14's TTY phrase, this is a procedural control against accidents, not
against tampering. Because every `launch_start` carries the sub-matrix hash
and its prerequisite hashes, the ledger is the owner's audit trail between
sub-matrices.

## Tier M work package (offline only)

**Deliverable:** a fail-closed offline NV-pilot matrix generator, checker and
summarizer. No DFT, no network, and no scheduler is run by this work.

1. **Loader.** `spinham_ml/dft_backends/qe_protocol.py`: strict loader/validator
   for `configs/qe_nv_pilot_protocol.yaml` (unknown keys rejected, `status`
   must be `tier_h_accepted_offline_render` to render, all pins/hashes verified
   through the existing resolver, no defaults for any listed numeric field).
   Each stage declares its required fields; rendering a stage with any missing
   field (for example an unfilled NV-09 Löwdin threshold, S0 starting lattice,
   `degauss`, noise criterion, GP-07 band, resource field, or review record)
   **refuses and names the field**; the loader never substitutes a value.
   Per-stage calculation settings are explicit: S0 is `vc-relax`, neutral,
   `nspin = 1`; the defect stages use `scf`/`relax` with `tot_charge = -1`.
   The loader also implements the canonical serialization and the closed
   `matrix_sha256`/`LockRecord`/`StagePlan` schemas (`StagePlan` in
   "Stage-level authorization") ("Canonical serialization and
   lock-record schemas") with golden-byte tests (key order, integer-only
   numbers, decimal strings, rejected `null`/float/extra keys), validates every
   prerequisite lock record and its `lock_sha256`, and never writes a lock.
   The state-check and S7 noise/response checkers implement the exact
   criteria and `inconclusive` conditions in their sections.
2. **Geometry builder.** Build pristine and `n x n x n` NV cells per NV-05 from
   a given `a0`; canonical serialization per "Geometry construction and
   canonical geometry serialization" (site enumeration, seeded perturbation,
   closed geometry object), SHA-256 geometry ID, `defect.json`
   (N index, V site, neighbour indices, axis, frame), parent links for
   relaxation outputs. Tests: atom counts (63/215/511), C3v neighbour sets,
   frame orthonormality, ID stability, mutation detection.
3. **Matrix expansion.** Expand each stage into explicitly named runs (stable
   names embedding stage, parameter, rung). One-parameter-at-a-time with
   frozen geometry for S2; relaxation ladders for S3; reject duplicate or
   out-of-order stages; refuse a later stage or sub-matrix without its
   prerequisite lock and step records ("Sequential matrices and step records").
   Render one `StagePlan` per plan unit, enumerating every sub-matrix with its
   run names, resolved direct prerequisites and `record_derived_keys`, and the
   renderer identity.
4. **Input renderer.** `pw.x` (`scf`, `relax`, `vc-relax`), the NV-09
   state-check `scf` (smearing, `nbnd = N_up + 10`) and its `projwfc.x` input,
   and `gipaw.x` (hyperfine, EFG) inputs exactly as in "Defect-stage input
   specification" (key-for-key, including the deliberately omitted `nbnd` and
   `nosym` keys; any other key is a defect): automatic Gamma-centred grid only, no
   `K_POINTS gamma`, no `spline_ps`, explicit `ecutrho` per rung, ions relax
   fields from NV-08. Defect stages: `occupations fixed`,
   `tot_magnetization 2`, `tot_charge -1`, `assume_isolated none`. S0 is
   neutral and non-magnetic. Reuse `QEPseudopotential` pin verification and the
   `run_records` inspector. Golden-file tests for every input kind, including
   that the S0 input contains `tot_charge = 0` and no `tot_magnetization`,
   `starting_magnetization` or `nbnd` line.
5. **Per-run manifest.** `manifest.json` with run name, parent geometry ID,
   resolved executable paths+hashes, UPF hashes, rendered input hashes,
   protocol record ID and hash, `matrix_sha256`, `stage_plan_sha256`, and resource fields copied
   verbatim from owner config. `SHA256SUMS` per run; re-verifiable.
6. **CLI** `scripts/qe_nv_pilot.py`: `build-geometry`, `render` (offline),
   `dry-run` (print commands; default), `check` (inputs vs protocol),
   `init-ledger` (TTY only; creates the empty ledger, refuses if it exists),
   `summarize` (read retained outputs), `authorize` (**refuses without an
   interactive TTY and the exact phrase `AUTHORIZE <plan_unit> <max_total_runs>
   <12 hex of stage_plan_sha256>`; writes `AUTHORIZATION.json` bound to
   `stage_plan_sha256`**; agents must never run it)
   and `launch` (requires `--execute`, `REVIEW.json` and `AUTHORIZATION.json`
   bound to the plan's `stage_plan_sha256`, explicit `--run` names, and the
   plan's resource fields; it recomputes every input, executable, UPF, geometry
   and renderer hash at launch and refuses on mismatch; it applies the nine
   launch checks (seven until revision 12) and the ledger rules of "Stage-level authorization"; no
   scheduler submission, no background spawning, no retries).
   Required refusal tests: modified input, missing/mismatched review,
   missing/mismatched authorization, non-TTY `authorize`, wrong authorization
   phrase, plan or authorization for a different unit, sub-matrix not in plan,
   run name not enumerated, `supercell_n` outside the unit, resources differing
   from the plan entry, a `rep` resources entry missing, unused, or with the
   same `mpi_ranks` as its `primary` entry, a `rep` input differing from its
   partner outside the R10-1 exceptions, renderer hash or uncommitted renderer source, missing or
   mismatched direct prerequisite, non-whitelisted or record-mismatched input,
   restart without `relax_not_converged`, cap exceeded (counted before launch),
   replayed run name (including across sub-matrices and plans), failed run
   not re-runnable, missing ledger or broken ledger chain, orphan `launch_end`,
   gate evidence mismatch, dependent with the wrong predecessor, unnamed run, missing resource
   field, drifted UPF/executable hash; and (R12) a derived value that differs
   from its R12-1 recomputation, a symbolic tag whose base value is off its
   ladder or is the top rung, a base value that is ambiguous across the
   direct prerequisites, the retired spelling `ecutup`, a `rep` run whose
   `supercell_n` differs from its partner's, and a pair member launched
   without the other.
7. **Summarizer/checkers.** From retained outputs only: pw.x normal
   termination, convergence flags, final forces, relax step count, final
   geometry extraction as a new immutable geometry with parent hash, KS level
   pattern, magnetization, C3v spread (unstrained only), non-finite blocks
   (existing inspector), GIPAW units line, per-target raw tensors, ladder
   difference tables, the lock rule (including consistency with **all** higher
   computed rungs and the separate finite-size rule) evaluated **as a report**
   (never writing a lock). Missing or non-finite data produce `incomplete`,
   never a pass.
8. **Spin-strain tooling (offline, no DFT).** (a) NV-frame/cubic-frame
   rotation and the strain-tensor-to-cell-vector transform `1 + eps` with
   shear components `eps_ij` (not engineering shear), sign convention
   negative = compression. (b) The `D`-matrix-to-`h` mapping of NV-15 as a
   pure function plus its inverse, with the **independent analytic fixtures
   and round-trip test** of NV-15, and the slope, **even-residual**
   linearity, redundancy, hard-uncertainty and noise-ratio checks of
   NV-16/NV-17 evaluated as a report (`inconclusive` is a distinct outcome from
   pass and fail). (c) The Appendix C `h` to `g` and
   `g` to `a1..e` conversions with the paper's compliances, tested against
   Table I/II (e.g. `g43 = 2 h41 C13^-1 + h43 C33^-1 = 2.4`, `a1 = (2 g41 + g43)/3`),
   so the extraction file's values are exercised. (d) Matrix expansion for S7
   emits named runs per component and strain value but is refused without the
   owner confirmation record.
9. **Boundaries.** Do not edit `configs/dft_backends.yaml`, tolerances, ladders,
   or `status`; do not mark capabilities supported; do not add tensor parsers
   beyond retained-log-grounded extraction; do not convert EFG units (or
   compute `P`) before the GP-07 R-A unit verification; keep documentation
   edits to directly related docs and a handoff.
10. **Verification.** Offline unit tests for each item, a refusal test for
   every gate in NV-14, `python -m pytest -q`, `ruff check .`,
   `python -m compileall -q spinham_ml tests scripts`, `git diff --check`.

## Tier R review record (independent subagent, 2026-12-16)

Verdict: accept with required changes. Twelve blocking findings were raised and
are dispositioned in this revision: unstrained-only symmetry checks (NV-09,
NV-10); acyclic stage order and S4/S5/S7 split (NV-03); neutral non-magnetic S0
(NV-04); executable state identification with a Tier H data slot (NV-09);
`D`-element ladders and S2/S3 closure (S2, S2/S3 closure); all-higher-rung and
separate finite-size lock rules; even-residual linearity (NV-17); hard
uncertainty limits (NV-16); the R-B/H conflict made explicit and blocked
(GP-07); reference-uncertainty and independent `D_SS` requirements (GP-07);
hash-bound review, authorization, launch revalidation and replay refusal
(NV-14); and the required-field loader and `vc-relax` fix (Tier M item 1,
YAML). NV-15 analytic fixtures and the `Cq`/`P` distinction were also adopted.
This is a protocol review only; no execution result was reviewed, and a second
review of the revised text is still required before status can become
`tier_h_accepted_offline_render`.

## Tier R review checklist for this record

Verify the units/frame/symmetry reasoning (NV-09, NV-10, NV-13), that the lock
rule cannot lock an end rung or a non-monotone plateau, that no ladder uses a
smoke value as an implied default, that GP-07 R-A/R-B isolate reconstruction
error from structure error, that the gating in NV-14 is technically
refusable, and that no claim exceeds the stated non-claims.

## Tier R review 2 (2026-12-16)

**Verdict: accept with required changes.** The revised protocol must not move to
`tier_h_accepted_offline_render` and Tier M implementation must not rely on it
until all blocking findings below are corrected by Tier H and re-reviewed.
This review is read-only with respect to calculations: no DFT, parser,
network, or live-execution validation was performed.

### Blocking findings

1. **S0 is not fully renderable and violates the no-default boundary.**
   NV-04 declares an exact S0 protocol, but S0 omits `ion_dynamics`,
   `cell_dynamics`, `nstep`, the total-energy threshold, `occupations`,
   `electron_maxstep`, mixing mode/beta, and the restart/rerun disposition.
   YAML deliberately gives these settings only under
   `defect_stage_fixed`, which explicitly does not apply to S0. Tier M would
   therefore either use QE defaults or invent Tier H values, contrary to the
   work-package invariant. **Required change:** add every S0 non-ladder QE
   input explicitly to the Tier H record, or make S0 permanently unrenderable
   with a separately named `DATA_SLOT`. The two ladder dimensions must also
   state one fixed baseline value for every other S0 input.

2. **The state-identification protocol is not executable as written.**
   NV-09 says `projwfc.x` Löwdin weights identify `a1/e` symmetry, but atom
   projections alone do not assign an irrep; a singlet may be identified from
   degeneracy and symmetry only with an explicit representation/projection
   rule. The same row also requests `starting_magnetization` while restarting
   from the production density, but a density/file restart and
   initialization-dependent atomic moments are distinct procedures and can be
   mutually ineffective. The "a1/e ordering" criterion also does not name
   which bands are occupied in the spin-up channel. **Required change:** make
   the state check deterministic: specify scratch/from-scratch versus
   file-restart, initial spin pattern, explicit spin-resolved occupations or
   band indices relative to the Fermi level, and a documented symmetry
   assignment method. If irrep assignment is not available, name the exact
   observable proxy and retain the outcome as `triplet_consistent`, not as
   proof of `3A2`.

3. **The permitted `n = 3` strain fallback checks only three of six couplings.**
   S7a compares `eps_zz` and `eps_yz`; those determine `h43` and `h26/h16`,
   respectively. They do **not** determine `h41` (`eps_xx`/`eps_yy`) or
   `h25/h15` (`eps_xy`). The prose nevertheless allows the complete six-`h`
   S7b calculation at `n = 3` on this incomplete evidence. **Required
   change:** either require all six single-component series to pass the
   `n = 3` versus `n = 4` 2% size check before allowing a complete `n = 3`
   fallback, or require `n = 4` for every parameter not covered by an
   explicit size test. The S7a YAML must match.

4. **State continuity is not required where the electronic state can change.**
   NV-09 requires a state check for S1/S2, but the protocol permits S4/S5
   at new supercell sizes and S7 strained geometries without requiring a
   comparable check. In a fixed-`tot_magnetization` production run,
   `total magnetization = 2` is imposed and is not evidence that the intended
   NV state remained continuous. The strained level-continuity criterion
   says what to observe but not on which runs. **Required change:** prescribe
   at least the minimum repeated state check for the unstrained `n = 2,3,4`
   references and the endpoint points needed to detect strain-induced
   crossings (with a named response to a crossing or ambiguous ordering).

### Major technical findings

5. **The machine form is not fully binding.** `S5_zfs.requires` refers to
   `S4_n2_n3_locks`, which is neither a stage nor a defined artifact schema.
   The exact canonical JSON bytes and numeric serialization used by
   `matrix_sha256` are not specified beyond "sorted keys"; two serializers
   can therefore produce different hashes. **Required change:** define a
   `LockRecord` and `matrix_sha256` schema, including field types, UTF-8,
   whitespace, float serialization, list ordering, and forbidden null/extra
   fields. Make S5 depend on a real stage or named lock-record artifact.

6. **The S7 uncertainty/noise units are still ambiguous.** NV-17 compares a
   `D` response with an S2 repeatability quantity, but it does not say whether
   repeatability is a full-matrix norm, an individual element, or a slope
   uncertainty, nor over which strain pair the response is measured. The
   2% even-residual ratio also becomes ill-conditioned near symmetry-zero
   matrix elements. **Required change:** define component-wise response and
   repeatability in MHz, the exact denominator fallback, and the resulting
   `inconclusive` condition before Tier M writes the checker.

### Confirmed from round 1

The vacancy/N orientation and `e_x,e_y,e_z` frame now agree with the paper.
The Eq. (3) factors for `h15/h16/h25/h26`, trace removal for `h41/h43`,
tensor-shear convention, and the separate `Cq` versus `P = 3 Cq / 4`
quadrupole convention are internally correct. The lock rule prevents end-rung
locking and the S4 finite-size fallback is fail-closed. These points do not
offset the blocking findings above.

## Tier H disposition of review 2 (revision 3, 2026-12-16)

| Finding | Disposition |
| --- | --- |
| 1 S0 inputs | "S0 input specification": every non-ladder input fixed (dynamics, `nstep`, thresholds, occupations, mixing, restart, final-SCF pressure check, `a0` extraction and rounding); baselines stated for both ladders; rank-count rerun added. |
| 2 State identification | "State-identification procedure": from-scratch (no density restart), explicit spin-resolved counting, band indices, occupations, degeneracy and Löwdin criteria; outcome renamed `triplet_consistent`, no irrep claim; one start, no retries. |
| 3 `n = 3` fallback | Removed. S7b requires all six series at `n = 4`; `n = 3` for `eps_zz`/`eps_yz` is a diagnostic for `h43/h16/h26` only; `h41/h25/h15` are `size_uncertainty: not_assessed`. |
| 4 State continuity | State check required on `G_ref`, closure and S3 geometries, S4 `n = 2, 3, 4`, and every non-zero strain point of S7a/S7b, with a named crossing response (`inconclusive`, escalation, nothing discarded). |
| 5 Binding schemas | `LockRecord` and `matrix_sha256` closed schemas and byte-level canonical JSON defined; `LOCK-S4-n2n3` is a named artifact with a defined prerequisite graph. |
| 6 S7 units | Component-wise MHz noise, response and even-residual definitions; responsiveness gate precedes any ratio; printed-precision floor `f` is a data slot. |

The numeric values added here (`0.05 eV`, `0.3 eV`, `1 kbar`, `0.99/0.01`
occupations, `etot_conv_thr`, mixing) are Tier H proposals, not results, and
are unreviewed until the third Tier R adjudication. Status remains
`tier_h_proposed`.

## Tier R review 4 (2026-12-17) and Tier H disposition (revision 4)

Round 4 verdict (independent GPT-class reviewer, read-only): **accept with
required changes**; review-2 finding 3 resolved, the others partial. Tier H
dispositioned every finding in this revision; none of it has been re-reviewed.

| Round-4 finding | Disposition |
| --- | --- |
| 1 Input rendering | "Defect-stage input specification": `ibrav`/`nat`/`ntyp`, deliberately omitted `nbnd`/`nosym`, `projwfc.x` and `gipaw.x` inputs key-for-key, `projwfc_x_path` resource. |
| 1 Input rendering | "Defect-stage input specification": `ibrav`/`nat`/`ntyp`, deliberately omitted `nbnd`/`nosym`, `projwfc.x` and `gipaw.x` inputs key-for-key, `projwfc.x` as the executable role `projwfc_x` (path and SHA-256; a `projwfc_x_path` resource before round 6). |
| 2 Bootstrap conflict | "Threshold bootstrap": S1 is the only `unverified` exception; offline re-evaluation of retained S1 outputs with the threshold is a precondition of `LOCK-S1`. |
| 3 Staged matrices | "Sequential matrices and step records": every dependency on a retained result starts a separately reviewed sub-matrix with a Tier H step record (revision 6/7: reviewed and authorized per plan unit, see "Stage-level authorization"). |
| 4 Schemas | Typed closed schemas, `geometries` (role, size, id) replace bare IDs, canonical geometry object defined. |
| 5 Unspecified choices | S2 fixed baseline, seeded-perturbation algorithm, site enumeration, and S6 data slots (S6 refuses to render). |
| 6 S7 mapping | Full series table including the `eps_xz` rows (`D_xz`, `D_yy - D_xx`); NV-17 now cites the S5 pair. The `xz` rows are new and unreviewed. |
| 7 S7 uncertainty | `pass_size_not_assessed` with lower-bound uncertainty; `f` strictly positive. |
| 8 S0 contradiction | S0 emits `tot_charge = 0`; golden test corrected. |

### Tier R round 5 (Gemini-class, 2026-12-17) and disposition

Verdict: accept with required changes. Dispositions 1, 2, 4-8 resolved; the S7
series table (including the `xz` rows) verified; site enumeration, frame and
the lock graph are consistent. Required changes applied (not re-reviewed):
every relax-then-use split now has a named sub-matrix and step record
(general rule in "Sequential matrices and step records"; `S1`, `S2.final`,
`S5.n2n3`/`S5.n4`, `LOCK-S2D.k` prerequisite of S5, `LOCK-S7b`); resource keys
aligned (`wall_time_seconds`; executable roles with path and hash listed
separately); decimal-string regex no longer accepts `-0`; empty `locked_values`
allowed for restart/relax step records.

### Tier R round 7 (2026-12-17): confirmation of the round-6 fixes

- **Reviewer:** Tier R, read-only, Claude-class model (Opus 5.5), acting on
  explicit owner permission. The handoff asked for a GPT- or Gemini-class
  reviewer; the author model of revision 4 was not recorded, so independence
  from the Tier H author is **not established**. Scope: only the six round-6
  fixes and any doc/YAML conflict they touch. No DFT, network, or code change.
  This review edits nothing except this record and the handoff.
- **Verdict:** **accept with required changes** (small and mechanical; no
  scientific content is reopened). Do not set
  `tier_h_accepted_offline_render` until R7-1 and R7-2 are applied.

| Round-6 fix | Result |
| --- | --- |
| Evidence-only report for `.relax` | Resolved for `.relax`, `.restart`, `.scf` (doc and YAML `report_kinds` agree). See R7-3 for the other non-ladder boundaries. |
| Tag grammar and run-to-geometry mapping | **Partial** (R7-1). |
| S1 prerequisite | Resolved: `S1.state` needs `LOCK-S0` and `LOCK-S1.relax`; YAML `LOCK-S1.relax: [LOCK-S0]`, `LOCK-S1: [LOCK-S0, LOCK-S1.relax]` match the threshold-bootstrap text. |
| `S2D` chain | **Partial** (R7-2). |
| `projwfc_x` as an executable | Resolved: doc `executables.projwfc_x`, matrix roles, YAML `state_check.projwfc_input.executable_role` and `authorization.executable_roles_required_with_path_and_sha256` agree. Stale wording only: the round-4 disposition table still says "`projwfc_x_path` resource" (R7-4). |
| Full-string decimal regex | Resolved. Tested with `re.fullmatch`: accepts `0`, `-12`, `-0.5`, `0.0001`, `12.05`; rejects `-0`, `0.0`, `-0.0`, `1.`, `.5`, `1.50`, `01`, `1e-4`, and `"5\n"` (which `re.match` with `$` would accept, as the fix intended to prevent). |

**Required changes.**

- **R7-1 (run-name charset contradicts stage names).** Run names are
  `<stage>.<kind>.<tag>` with characters `[a-z0-9._+-]`, but every stage and
  sub-matrix name begins with an upper-case `S` (`S2.ecutwfc`, `S5.n4`,
  `S7b.relax`), so no conforming run name exists (checked:
  `S2.ecutwfc.scf.ecutwfc65` fails the charset). Either add `A-Z` to the
  charset or require the stage token lower-cased in run names; state which.
  Also state the parse rule: because stage names contain dots and may equal a
  kind (`S4.scf` with kind `scf`), a run name is split by stripping the exact
  `stage` of its matrix object plus `.`, then the next token is `kind` and the
  rest is `tag`. The example `epszz_p0.005` is two `_`-joined items under the
  stated grammar (`epszz`, `p0.005`); write it as one item (e.g. `epszzp0.005`)
  or define the strain item explicitly.
- **R7-2 (chain rule versus YAML, and the geometry mapping).** The document's
  chain rule says a step record's prerequisites are the preceding step record
  **plus the stage's own prerequisite locks**, but the YAML lists
  `LOCK-S2.dual: [LOCK-S2.ecutwfc]` (and `.convthr`, `.k`) without `LOCK-S1`,
  and `LOCK-S2D.dual/.convthr/.k` without `LOCK-S2S3`. This matters for the
  round-6 mapping rule: a run's `geometry_id` must be an entry of one of its
  **direct** prerequisite records, and `G_ref` lives only in `LOCK-S1`, so an
  `S2.dual` matrix built from the YAML chain cannot reference its own geometry.
  Fix the YAML (add the stage prerequisites to each step) or state that the
  mapping rule is transitive; the two texts must agree. In addition, state the
  geometry of the `S2D` re-ladder explicitly (the `LOCK-S2S3` closure geometry
  at `n = 2`, or `G_ref`) and whether its unvaried keys use the S2 fixed
  baseline; "repeats the same steps" leaves both open for Tier M.

**Minor (non-blocking; fix in the same pass).**

- **R7-3.** `report_kinds` names only ladder steps and `.relax`/`.restart`/`.scf`.
  Say which report kind covers `.joint`, `.iter<j>`, `S2.final`, `.state`,
  `.gipaw` and `.zfs` boundaries (simplest: every non-ladder boundary is
  evidence-only).
- **R7-4.** Stale text: the record header still says "a fresh round-4 Tier R
  adjudication is required"; the round-4 table says "`projwfc_x_path`
  resource"; round 6 itself is recorded only in `HANDOFFS.md`.

**Confirmed unchanged:** YAML parses; the 23-record lock graph is closed and
acyclic; the S7 series table was not re-reviewed (round 5 stands).

### Tier R round 6 (2026-12-17) and disposition (record added in revision 5)

Round 6 was recorded only in `HANDOFFS.md` until now (R7-4). Its required
changes were applied in revision 4 and confirmed by round 7, except the two
marked partial there: evidence-only report for `.relax`; tag grammar and
run-to-geometry mapping (partial, R7-1); S1 prerequisite; `S2D` chain
(partial, R7-2); `projwfc_x` as an executable role; and the full-string
decimal regex.

### Tier H disposition of round 7 (revision 5, 2026-12-17)

Applied by Tier H (Claude Opus 5.5, `claude-opus-5-5`, the same model class as
the round-7 reviewer). Mechanical only; no ladder value, tolerance or
scientific ruling changed. Not re-reviewed.

| Finding | Disposition |
| --- | --- |
| R7-1 | Charset widened to `[A-Za-z0-9._+-]`, with the stage token verbatim; parse rule (strip the exact matrix `stage` plus `.`) stated with an example; item grammar defined, strain items written as one item (`epszzp0.005`). YAML `run_name_*` keys updated. |
| R7-2 | Chain rule kept; the geometry mapping rule is stated as direct (not transitive). YAML `LOCK-S2.dual/.convthr/.k` now list `LOCK-S1` and `LOCK-S2D.dual/.convthr/.k` list `LOCK-S2S3`. `S2D` geometry fixed as the `n = 2` closure geometry `G_closure` from `LOCK-S2S3`, with the S2 fixed baseline for unvaried keys. |
| R7-3 | Every non-ladder boundary (`.joint`, `.iter<j>`, `S2.final`, `.state`, `.gipaw`, `.zfs`, `.sym`, `.rep`) gets an evidence-only report; YAML `report_kinds` updated. |
| R7-4 | Header, round-4 table wording and the round-6 record fixed. |

**Open, not introduced here:** whether the PyZFS QE interface accepts k-grids
other than Gamma is unverified (PyZFS route compatibility is already open). If
it does not, the `S2D.k` step cannot run as written and Tier H must rule on it
before `LOCK-S2D.k`.
## Tier R check of the NV-14 amendment (2026-12-17) and disposition (revision 7)

Reviewer: Tier R, read-only subagent, Claude Sonnet 5.5; author Opus 5.5.
Verdict: **accept with required changes**. All required changes were applied
by Tier H in revision 7:

| Finding | Disposition |
| --- | --- |
| B1 stale per-sub-matrix review/authorization text | NV-14 (b)/(c) now bind to `stage_plan_sha256`; "Sequential matrices" rule, Tier M items 1, 3, 5, 6 and refusal tests rewritten; review-4 table row annotated; historical review text left unchanged |
| B2 `StagePlan` not a schema | Closed `StagePlan` object with types, sort orders and `record` name; `matrix_sha256` object gains `stage_plan_sha256` and per-run `supercell_n` |
| B3 doc/YAML names; per-sub-matrix prerequisites | YAML `authorization.stage_plan` mirrors the document; `allowed_prerequisites` resolved per sub-matrix |
| B4 renderer hash | Explicit rule: repository files in `sys.modules` after the entry point imports, plus protocol YAML and species pins, SHA-256 of bytes, must be committed; Python version and `pip freeze` hash; rendered-input hashes remain ground truth |
| B5 unforeseeable inputs | Enumerated run names; per-sub-matrix `record_derived_keys` whitelist with value equality; per-run `supercell_n` check against plan units; ledger carries every sub-matrix and prerequisite hash |
| B6 cap, restarts, iterations | Cap counted from `launch_start` entries before launch; restarts enumerated as optional and need `verdict: relax_not_converged`; closure plans enumerate only `.relax`/`.joint`; repeated ladders and ladder extensions need a new plan |
| B7 ledger | `LEDGER.jsonl`, append-only, fsync before start; globally unique run names; failed or interrupted runs consumed; missing/truncated ledger refuses (closed schemas and hash chain added after the recheck, R4) |
| M1 plan units | Plan-unit table (doc) and `authorization.plan_units` (YAML); `S4.n<k>.*` stage names |
| M2 `n = 4` scope | Enforced by unit `supercell_n` sets; amendments invalidate plans by YAML hash; escalations are outside plans |
| M3 phrase | `AUTHORIZE <plan_unit> <max_total_runs> <12 hex of stage_plan_sha256>` |
| M4 YAML labels | `launch_requires`/`launch_refuses` extended |
| M6 prerequisites table | Resolved into each plan's `allowed_prerequisites` |

New process constraint introduced: the `S4.n4` plan requires `LOCK-S4-n2n3`
(n = 4 runs after n = 2, 3 are locked). No scientific value changed.

### Tier R recheck (2026-12-17) and disposition (revision 8)

Reviewer: fresh read-only subagent, Claude Sonnet 5.5. Verdict: **accept with
required changes**. B1, B2, B4, B5, M2, M3 and M4 were resolved; B3, B6, B7 and
M1 were partial. Required findings, all applied in revision 8:

| Finding | Disposition |
| --- | --- |
| R1 YAML `canonical_json` field lists stale | `stage_plan_sha256` and `supercell_n` added there and to NV-14 (a) |
| R2 restarts/repeats vs globally unique names | Per-predecessor dependents (`<stage>.restart<k>.scf`); repeated ladders `S2S3.iter<j>.<stage>`; extensions `<step>.ext<m>`; undefined "Tier H record" route removed |
| R3 plan-unit prerequisites | S7b adds `LOCK-S4` (also in the `LOCK-S7b` graph); S4.n4 adds `LOCK-S2S3`; invariant stated; PyZFS prerequisites and the strain fixture moved to a separate `gates` field |
| R4 ledger | Closed entry schemas, `seq` and `previous_line_sha256` hash chain, canonical bytes plus LF, `init-ledger` bootstrap, orphan `launch_end` refused; tail-drop limitation stated |
| Minor | Stray "boundaries" removed; S4 names aligned in YAML; `S4.n2.relax.relax.n2` parse example; S4 step-record chain stated; stage-token match rule (equals or token plus `.`); virtualenv excluded from renderer sources |

### Tier R final confirmation (2026-12-17) and disposition (revision 9)

Reviewer: fresh read-only subagent, Claude Sonnet 5.5. Verdict: **accept with
required changes**. R1, R2 and R4 and the minor items were resolved, and R3
was resolved except for one finding, N1. N1: repeated S2 steps in a new
`S2S3` plan named `LOCK-S1`, which breaks the plan-unit invariant, and their
geometry source was unstated. Disposition: the repeated steps chain within
the iteration from `LOCK-S2S3.iter<j>.relax`, which also supplies the
geometry, so `LOCK-S1` is not needed. The optional notes were also applied:
the `LOCK-<step>` timing for extensions, restart names in the YAML, a `flock`
around the ledger append, and at most one `launch_end` per run.

**Confirmation of N1 (same reviewer, 2026-12-17):** N1 resolved; no new
contradiction. **Final verdict on the NV-14 amendment: accept.** Two optional
notes were not applied: the `launch_end` validity sentence does not itself
repeat the one-per-run rule, which is stated in the ledger paragraph, and
extensions inside a repeat (`S2S3.iter<j>.<step>.ext<m>`) follow the same
naming rules without being spelled out.

## Tier H rulings on Tier M open items (revision 10, 2026-12-17)

Tier H (Claude Opus 5.5). Method: document and repository reading only.
These rulings resolve the two `UNRESOLVED` entries in
`spinham_ml/dft_backends/qe_nv_matrix.py` reported in the Tier M second
tranche (HANDOFFS.md, 2026-12-17). No tolerance, ladder rung or `status`
changed, and no lock, review or authorization is created. **Tier R must check
revision 10 before any `REVIEW.json` is written for a plan of the units
`S0`, `S2`, `S4.n2n3`, `S4.n4`, `S5.n2n3` or `S5.n4`.** Tier M may implement
the rulings offline now.

**R10-1. Rank-count reproducibility runs.** Applies to the S0 rerun, the S2
repeatability pair, and the S5 zero-strain `D` pair at each `n`.

1. *Run naming.* A reproducibility run has kind `rep`, sits in the same
   sub-matrix as the run it repeats (its **partner**), and has tag
   `<partner kind>_<partner tag>`. The partner kind is a bare-flag item.
   Examples: `S0.joint.relax.rep.relax_lock`,
   `S2.final.rep.gipaw_lock`, `S5.n2n3.rep.zfs_n3`.
2. *Which runs.*
   - **S0:** the `lock` vc-relax and its final SCF: `S0.joint.relax.rep.relax_lock`, then
     `S0.joint.scf.rep.scf_lock`. The rep SCF uses the cell of the rep
     relaxation (its own `geometries` entry in `LOCK-S0.joint.relax`), not
     the cell of the partner. The compared quantity is `a0` by the S0
     extraction rule **before** rounding: `|a0(A) - a0(B)| <= 0.0002 Å`.
   - **S2:** `S2.final` holds, besides `S2.final.sym.sym`, the fresh pair
     `S2.final.scf.lock` and `S2.final.gipaw.lock` (primary resources), and
     `S2.final.rep.scf_lock` and `S2.final.rep.gipaw_lock`. All four run on
     `G_ref` at the `LOCK-S2.k` settings. The pair is compared on every S2
     GIPAW target with a numerical tolerance, at one fifth of it, and the
     level pattern must be identical.
   - **S5:** at each `n` of the unit, the existing `S5.<unit>.scf.n<k>` and
     `S5.<unit>.zfs.n<k>` are partner A, and `S5.<unit>.rep.scf_n<k>` and
     `S5.<unit>.rep.zfs_n<k>` are B. The pair gives `N_ij` (S7). It also
     must agree within one fifth of the S2D `D` tolerances, or the S5
     results at that `n` are invalid.
3. *Identical input.* A rep input must equal its partner's rendered input
   key for key, except for run-location keys (`prefix`, `outdir`, `title`,
   and the equivalent keys of `gipaw.x`, `projwfc.x` and the PyZFS call) and
   for a geometry that comes from a rep relaxation under item 2. Any other
   difference is refused. A rep run that reads saved data (`gipaw.x`, PyZFS)
   reads its rep `pw.x` run's data, never the partner's.
4. *Resources.* `resources` entries gain `role`, which is `primary` or `rep`
   ("Canonical serialization": stage plan). A run uses the `rep` entry of
   its `supercell_n` exactly when its kind is `rep`. The plan refuses when a
   size with `rep` runs has no `rep` entry, when a `rep` entry has no `rep`
   run, and when the `rep` entry's `mpi_ranks` equals that of the `primary`
   entry of the same size. The other `rep` fields are owner-chosen, with no
   defaults, like every resource field. Executables, UPFs and the renderer
   are the plan's, as for every run.
   The stage-plan `schema_version` stays 1 because no plan has been rendered
   or reviewed yet.
5. `rep` runs count towards `max_total_runs`, are ledgered like every other
   run, and their sub-matrices end in an evidence-only report, as before.

**R10-2. S4 `n = 3` k check.** One relaxation, no second relaxation.

1. `S4.n3.relax` relaxes once at the rule value
   `k_3 = max(1, round(k_2 x 2 / 3))`. `S4.n3.scf` holds, besides the
   `n3` runs, `S4.n3.scf.scf.n3_kup` and `S4.n3.scf.gipaw.n3_kup` (spelling
   fixed in revision 11, R11-2) on the same relaxed
   geometry. `kup` is the S2 k-ladder successor of `k_3`. Because an end rung
   is never locked, `k_2 <= 3`, so `k_3` is 1 or 2 and `kup` is 2 or 3. When
   `k_3 = 1` this is the literal "`k = 1` vs `2`"; when `k_3 = 2` it is `2`
   vs `3` (**owner-confirmed 2026-12-17**). The launch check treats
   `kup` like the other symbolic `*up` tags (the ladder successor of the
   record-derived value).
2. *Pass.* Two conditions:
   - The `n3` and `n3_kup` 14N hyperfine and EFG agree within the full S2
     numerical tolerances.
   - Each atom's force component changes by at most the locked
     `forc_conv_thr` between the two SCFs (`max |F(kup) - F(k_3)|`). That
     threshold is the NV-08 fixed `1e-4 Ry/bohr` used by the S4 relaxation,
     not the `LOCK-S3` value (R12-2).
3. *Fail.* `LOCK-S4-n2n3` is not issued and the work escalates to Tier H.
   There is no automatic re-relaxation at `kup` and no change to the k rule.
   `S4.n4` stays blocked too, because it uses the same rule.
4. The NV-09 state check stays at `k_3` only.

Machine form: the YAML records the same rulings under
`stages.S0_pristine_lattice.reproducibility_rerun`,
`stages.S2_frozen_geometry_ladders.extra_runs`,
`stages.S4_finite_size_geometry_hyperfine_efg.extra_check`,
`repeatability_pairs` and `stage_plan.resources_entry`.

## Tier H rulings on the Tier M third tranche (revision 11, 2026-12-17)

Tier H (Claude Opus 5.5). Method: document and repository reading only. An
independent Opus review of the Tier M third tranche (HANDOFFS.md, 2026-12-17)
found two gaps in revision 10. No tolerance, ladder rung, run cap or `status`
changed, and no lock, review or authorization is created. Tier R checks
revisions 10 and 11 together under the revision-10 gate.

**R11-1. R10 runs when a relaxation is restarted.** Revision 10 put the
S0 `rep` runs and the S4 `n3_kup` runs only in the first-pass sub-matrices
(`S0.joint.relax`, `S0.joint.scf`, `S4.n3.scf`). After a
`relax_not_converged` verdict only the restart chain can launch, so the
reproducibility check (R10-1) and the k check (R10-2) could not be evaluated.
Ruling:

1. *Placement: the runs follow their partners.* Every relaxation sub-matrix
   of the chain (`<stage>.relax`, `<stage>.restart<k>`) enumerates the same
   rep relaxation as the first pass, and every dependent sub-matrix
   (`<stage>.<suffix>`, `<stage>.restart<k>.<suffix>`) enumerates the same
   rep and `n3_kup` runs. The names keep the `<stage>.<kind>.<tag>` rule and
   change only in the stage:
   - S0: `S0.joint.restart<k>.rep.relax_lock` (partner
     `S0.joint.restart<k>.relax.lock`) and
     `S0.joint.restart<k>.scf.rep.scf_lock` (partner
     `S0.joint.restart<k>.scf.scf.lock`), `k = 1, 2`.
   - S4: `S4.n3.restart<k>.scf.scf.n3_kup` and
     `S4.n3.restart<k>.scf.gipaw.n3_kup`, `k = 1, 2`.
   Restart sub-matrices and their dependents stay `optional: true`. A
   sub-matrix with `rep` runs carries the `rep` size (`supercell_n` 0 for
   S0), so the `rep` resources invariants of R10-1 item 4 still hold: the S0
   unit already has a `rep` entry for size 0, and the S4 runs are not `rep`.
2. *Inputs.* A restart rep relaxation has exactly its partner's input (R10-1
   item 3), so it starts from the partner's restart geometry (the partner's
   `geometries` entry in the preceding record), not from the earlier rep
   geometry. The rep SCF in `S0.joint.restart<k>.scf` uses the cell of
   `S0.joint.restart<k>.rep.relax_lock` (its `geometries` entry in
   `LOCK-S0.joint.restart<k>`). The `n3_kup` runs use the geometry of the
   same predecessor record as their `n3` partners.
3. *Verdict.* A relaxation step record has `verdict: locked` only if every
   relaxation launched in its sub-matrix converged, the rep relaxation
   included. A rep relaxation that does not converge makes the record
   `relax_not_converged`, and the pair is restarted together. After the
   second restart, the work fails closed to Tier H (NV-08). What else a
   restart relaunches is fixed by R12-8.
4. *Evaluation.* R10-1 (`a0` within 0.0002 Å) and R10-2 (hyperfine/EFG
   within the full S2 tolerances, force change at most the locked
   `forc_conv_thr`) are evaluated only on the runs of the one dependent
   chain that may launch: the dependents of the relaxation record with
   `verdict: locked`. Runs from sub-matrices whose record is
   `relax_not_converged` are evidence only and are never compared. If that
   chain lacks a required pair (not launched, or refused at launch), the
   check fails closed: `LOCK-S0.joint` or `LOCK-S4-n2n3` is not issued, and
   the work escalates to Tier H.
5. *Cap.* The extra runs are enumerated, so the plan's run count rises. They
   count towards `max_total_runs` and are ledgered like any run. The
   owner's cap still bounds what launches, and running out of cap is refused
   as before.
6. *Unchanged:* relax-then-use, one relaxation predecessor per dependent,
   restarts only after `relax_not_converged`, the R10-1 partner rule (same
   sub-matrix, tag `<partner kind>_<partner tag>`), and the NV-09 state
   check at `k_3` only (`S4.n3.restart<k>.state` gets no `n3_kup` run).

*Tier M must change:* `_relax_chain` in
`spinham_ml/dft_backends/qe_nv_matrix.py` applies `extras` to every index,
not only `index == 0`: the `"relax"` extras (with their rep sizes) go into
each `<base>.restart<k>` sub-matrix, and each dependent-suffix extra into
`<base>.restart<k>.<suffix>`. The docstring changes to match. In
`tests/test_qe_nv_matrix.py`, `test_r10_1_s0_rep_runs` currently asserts that
`S0.joint.restart1.scf` has no rep sizes. It must instead assert that
`S0.joint.restart<k>` holds `S0.joint.restart<k>.rep.relax_lock` and
`S0.joint.restart<k>.scf` holds `S0.joint.restart<k>.scf.rep.scf_lock`, both
with rep sizes `(0,)`, while `S0.A.relax` and `S0.B.*` have none.
`test_r10_2_s4_n3_kup_runs` gains the assertion that
`S4.n3.restart<k>.scf` holds both `n3_kup` runs and that no `n2` or `.state`
sub-matrix does. `_check_rep_runs` must pass on every restart sub-matrix.

**R11-2. R10-2 run names.** Revision 10 wrote `S4.n3.scf.n3_kup` and
`S4.n3.gipaw.n3_kup`, which omit the matrix stage `S4.n3.scf` that the
`<stage>.<kind>.<tag>` rule and its parse rule require. The correct names are
`S4.n3.scf.scf.n3_kup` and `S4.n3.scf.gipaw.n3_kup` (kind `scf`/`gipaw`, tag
`n3_kup`), as the code already emits. R10-2 item 1 and the YAML
`extra_check.extra_runs` are corrected. The other R10 names were checked
against the parse rule and the code and agree: `S0.joint.relax.rep.relax_lock`
and `S0.joint.scf.rep.scf_lock`; `S2.final.sym.sym`, `S2.final.scf.lock`,
`S2.final.gipaw.lock`, `S2.final.rep.scf_lock` and `S2.final.rep.gipaw_lock`;
`S5.<unit>.scf.n<k>`, `S5.<unit>.zfs.n<k>`, `S5.<unit>.rep.scf_n<k>` and
`S5.<unit>.rep.zfs_n<k>`.

**Tier M follow-ups (not rulings; for items 1 and 6 and the renderer):**

- The launch check must resolve the suffixed tag `n3_kup` (item `n3` plus the
  symbolic `kup`), not only a bare `kup`. It must also select the `rep`
  `resources` entry by run kind.
- The size of a `rep` partner should be tied to the size of its `rep`
  resources entry, so that a rep run cannot use the `rep` entry of a
  different `supercell_n`.
- `validate_stage_plan` should require the protocol argument rather than
  skip the re-expansion against the protocol (sub-matrices, prerequisites,
  gates, per-size `rep` entries) when the argument is absent.
- The renderer should derive the `starting_magnetization` species indices
  from `species_order`, not hard-code them.

Machine form: `stages.S0_pristine_lattice.reproducibility_rerun.restarts`,
`stages.S4_finite_size_geometry_hyperfine_efg.extra_check` (`extra_runs`,
`restarts`) and `stage_plan.rep_runs.restarts`.

## Tier H rulings (revision 12)

Tier H (Claude Opus 5.5), 2026-12-17. Method: document and repository
reading only. A Tier R review of the revision-11 state (verdict: accept with
required changes) left the items below for Tier H. No tolerance, ladder rung,
run cap or `status` changed. No lock, review or authorization is created, and
the lock-prerequisite graph is unchanged. Tier R checks revisions 10 to 12
together under the revision-10 gate.

**R12-1. Derived values at launch.** Launch check 6 compares each non-fixed
rendered value with a prerequisite `locked_values` entry. That cannot hold
for the symbolic `*up` runs or for the S4 k values at `n = 3, 4`. Launch
therefore also accepts a **derived value**, but only one from the closed set
below. Launch recomputes every derived value from the records each time.
Records never store a derived value, and no other derivation is allowed.

1. *Base values.* The base value `b(key)` of a run is the `locked_values`
   entry for `key` (`ecutwfc`, `ecutrho`, `conv_thr`, `k_grid`) in the
   **direct** prerequisite records of its sub-matrix (never transitively). If
   the key is missing, or the records hold two different values for it, launch
   refuses. One exception: `S5.*` sub-matrices read the `D` settings from
   `LOCK-S2D.k` only (as S5 already requires). Tier H writes each step record
   so that it repeats every earlier value its dependents read. For example,
   `LOCK-S0.B` repeats the `ecutwfc` of `LOCK-S0.A`. In defect-stage records
   `k_grid` is always the `n = 2` grid number `k_2`. The base dual is
   `d = b(ecutrho) / b(ecutwfc)`, computed exactly. In S0 the dual is the
   fixed `8`.
2. *Ladders.* Runs in `S0.*` sub-matrices use S0 ladder A for `ecutwfc` and
   S0 ladder B for `k_grid`. Every other stage uses
   `stages.S2_frozen_geometry_ladders.ladders` (S2D is `same_as_S2`). The
   ladder is the YAML list under the plan's `protocol_yaml_sha256`, including
   any rungs Tier H appends. `succ(L, v)` is the element after `v` in list
   order. Launch refuses if `v` is not exactly a rung of `L` (exact decimal
   comparison, no float tolerance), or if `v` is the last rung.
3. *Symbolic tags.* A symbolic flag is only the **last** item of a tag, and
   a tag has at most one. Keys the flag does not name take the values of the
   sub-matrix's `lock` run (base values, with the k rule where it applies).
   The table includes restart sub-matrices and their dependents.
   `S2S3.iter<j>.(restart<k>.)joint` below means `S2S3.iter<j>.joint` and
   `S2S3.iter<j>.restart<k>.joint`.

   | Tag | Allowed in | Value |
   | --- | --- | --- |
   | `ecutwfcup` | `S0.joint.*` | `ecutwfc = succ(A, b(ecutwfc))`, `ecutrho = 8 x ecutwfc` |
   | `kup` | `S0.joint.*` | `k = succ(B, b(k_grid))` |
   | `ecutwfcup` | `S2S3.iter<j>.(restart<k>.)joint`, `S7a.*` | `ecutwfc = succ(S2 ecutwfc, b(ecutwfc))`, `ecutrho = d x ecutwfc` (dual held) |
   | `dualup` | `S2S3.iter<j>.(restart<k>.)joint` | `ecutwfc = b(ecutwfc)`, `ecutrho = b(ecutwfc) x succ(S2 dual, d)` |
   | `convthrup` | `S2S3.iter<j>.(restart<k>.)joint` | `conv_thr = succ(S2 conv_thr, b(conv_thr))` (the next, tighter rung) |
   | `kup` | `S2S3.iter<j>.(restart<k>.)joint`, `S7a.*` (`n2_...`) | `k = succ(S2 k, b(k_grid))` |
   | `n3_kup` | `S4.n3.scf`, `S4.n3.restart<k>.scf` | `k = succ(S2 k, k_for_n(b(k_grid), 3))` |

   A tag that ends in a symbolic flag anywhere else is refused. A `rep`
   run's values come from its partner's tag. No current partner tag is
   symbolic.
4. *k rule.* `k_for_n(k_2, n) = max(1, floor(2 k_2 / n + 1/2))`, computed
   exactly on rationals with ties rounded **up**, toward the denser mesh. In
   integers it is `max(1, (4 k_2 + n) // (2 n))`. Python's `round()`
   (half-even) must not be used. On the current ladder `k_2` is 2 or 3, since
   an end rung is never locked. That gives `k_3` = 1 or 2 and `k_4` = 1 or 2.
   The only tie is `k_2 = 3`, `n = 4` (1.5 -> 2), where both rounding rules
   agree, so this ruling changes no current value. It decides extended
   ladders (`k_2 = 5`, `n = 4` gives 3). Its scope is the S4 runs at size `n`:
   the `lock`-like runs at `k_n` and the `n3_kup` base. `k_for_n` is not
   required to land on a ladder rung, except as the base of `n3_kup`.
5. *Spelling (R12-9).* The one spelling is `ecutwfcup`. `ecutup` is retired:
   no plan may enumerate it, and launch refuses it. No plan has been rendered
   or reviewed yet, so nothing is invalidated.

**R12-2. The `forc_conv_thr` in the R10-2 pass condition.** The "locked
`forc_conv_thr`" of R10-2 item 2 and R11-1 item 4 is the **NV-08 fixed
`1e-4 Ry/bohr`** (`defect_stage_fixed.forc_conv_thr_ry_per_bohr`). That is
the threshold the S4 relaxation was rendered with. It is not the `LOCK-S3`
value. All defect-stage relaxations outside the S3 ladder rungs render that
fixed value, and no current sub-matrix takes `forc_conv_thr` from a record.
`forc_conv_thr` stays in the whitelist vocabulary but is unused. In NV-01,
"locked" for the relaxation threshold means that `LOCK-S3` records the
plateau rung as evidence (NV-08: "checked by ladder S3"). On the current
ladder the lockable rungs are `3e-4` and `1e-4`, so the fixed `1e-4` is
always at least as tight. If an extension ever lets `LOCK-S3` lock a rung
below `1e-4`, Tier H must amend NV-08 before any later relaxation renders.
The comparison is `max |F(kup) - F(k_3)| <= 1e-4 Ry/bohr`, done exactly on
the printed values.

**R12-3. S0 final SCF.** The old text said that a failed final SCF "counts
as one restart". That cannot happen: a final SCF is a dependent of a relax
record with `verdict: locked`, and restarts follow only
`relax_not_converged` (R11-1). The text is removed. An `|P| > 1 kbar` or
cubic-check failure makes that final SCF `incomplete`. Nothing reruns
automatically, and an `incomplete` result is never a pass. In ladder A or B,
the lock rule has no value for that rung, so a plateau that needs it cannot
be found. In `S0.joint` (`lock`, `ecutwfcup`, `kup`, `rep.scf_lock`), the
joint or reproducibility check fails closed: no `LOCK-S0.joint` is issued
(R11-1 item 4). In every case the work goes to Tier H, which may order a new
plan. The key set is now explicit in the S0 table:

- **Not emitted:** `nstep`, `etot_conv_thr`, `forc_conv_thr`, `&IONS` and
  `&CELL`.
- **Kept:** `tstress = .true.` and every other key, at the cutoffs and k-grid
  of its relaxation.

**R12-4. Launch checks for `rep` runs (Tier M requirements).** These are
launch checks 2, 3 and 8 in "Stage-level authorization":

- `run.supercell_n == geometry.supercell_n == partner.supercell_n`.
- `run.resources == select_resources(plan.resources, kind, supercell_n)`.
- The `rep` input equals the partner's rendered input key for key, except the
  run-location keys and a geometry from a rep relaxation. Before, this was
  only R10-1 item 3; it is now an explicit launch check.

**R12-7. YAML.** `extra_check.k_grid_n` is now the symbolic `[k_3, kup]`. The
literal `[1, 2]` held only when `k_3 = 1`.

**R12-8. What a restart relaunches.**

1. *Restart contents.* `<stage>.restart<k>` relaunches exactly two groups:
   (a) each relaxation that did not converge in the preceding record, and
   (b) the other member of each pair that has a member in (a). A pair is a
   `rep` run and its partner. Other converged relaxations are **not rerun**;
   Tier H carries them forward. The preceding `relax_not_converged` record
   lists a `geometries` entry for every relaxation it covers: the final
   geometry if converged, the last one if not. The restart record repeats
   the carried runs' `geometries` and `evidence` entries, with the
   `run_name` that produced them in the earlier sub-matrix. So every
   relaxation of the chain has exactly one entry in the record its
   dependents read. Tier H issues `verdict: locked` only if each relaxation
   has a converged geometry, relaunched or carried. A converged relaxation
   outside (b) must not be relaunched; if it is, Tier H does not cite it,
   and it still counts against the cap. The NV-08 limit of two restarts per
   chain is unchanged.
2. *Dependents.* `<stage>.restart<k>.<suffix>` launches its full enumerated
   set, because the first-pass dependents never launched (their predecessor
   was not `locked`).
3. *Cap.* The plan still enumerates every relaxation in every restart
   sub-matrix, so the plan count and the bound on `max_total_runs` do not
   change. In practice, restart `k` consumes only groups (a) and (b), plus
   one full dependent set per chain.
4. *Pairs launch together (launch check 9).* A `launch` that names one member
   of a pair must name the other in the same invocation. This holds in the
   first pass and in every restart. Pairs are a `rep` run and its partner, in
   every unit, and `scf.n3_kup`/`gipaw.n3_kup` with `scf.n3`/`gipaw.n3`. A
   missing member is refused at launch, so it can no longer be discovered
   only at evaluation (R11-1 item 4).

**Open questions for Tier H (with the owner).** These would be new
scientific choices, so this revision does not decide them. Tier R must not
accept a plan of the affected units until they are ruled.

- **Q12-A (`S5.n2n3`, `S5.n4`, `S7a`):** do `D` runs at `n = 3, 4` use
  `k_for_n` applied to the `D` lock `k_2`, or `k_2` unchanged? The protocol
  states the k rule only for S4.
- **Q12-B (`S7a`, `S7b`):** which electronic settings do the strain runs
  use? The candidates are the `D` locks (`LOCK-S2D.k`, carried by `LOCK-S5`
  and `LOCK-S7a`) and the GIPAW locks (`LOCK-S2S3`, carried by `LOCK-S4`).
  Under R12-1 item 1, records that disagree make launch refuse, so the
  source must be named.

**Tier M must change** (offline; code and tests are Tier M's):

1. `spinham_ml/dft_backends/qe_nv_matrix.py`:
   - `_expand_s7` uses `("lock", "ecutwfcup", "kup")`.
   - Remove `"ecutup"` from `SYMBOLIC_TAGS`, refuse it explicitly, and update
     the `parse_symbolic_tag` docstring example.
   - Restrict each flag to the sub-matrices in the R12-1 table.
2. `spinham_ml/dft_backends/qe_nv_launch.py` (`check_run_values` and helpers):
   - `ecutwfcup` derives `ecutrho = d x ecutwfc` (S0: `8 x`).
   - `dualup` derives `ecutrho = b(ecutwfc) x succ(S2 dual, d)` and checks
     `ecutrho`, not a `dual` render key.
   - Every key that the flag does not name equals its base value.
   - Base values must be unambiguous across the direct prerequisites, with
     `S5` reading `LOCK-S2D.k`.
   - `n3_kup` uses `k_for_n`, and only S4 applies `k_for_n`.
   - Keep `k_rule` half-up, which matches this ruling. Its docstring loses
     "Tier R to confirm".
   - Add launch checks 2 (rep partner size), 3 (`select_resources`), 8 (rep
     input identity) and 9 (pairs in one invocation), each with refusal
     tests.
3. The item-7 R10-2 checker reads the threshold from
   `defect_stage_fixed.forc_conv_thr_ry_per_bohr`, never from a record.
   `FULL_SETTING_KEYS` and the renderer are unchanged.
4. The `LockRecord` validator must accept a `geometries`/`evidence` entry
   whose `run_name` belongs to an earlier sub-matrix of the same chain
   (R12-8).
5. If the golden tests do not already assert the S0 final-SCF key set of
   R12-3, add a test that does.

Machine form: `stages.S0_pristine_lattice.final_scf`,
`stages.S4_finite_size_geometry_hyperfine_efg` (`k_rule_rounding`,
`extra_check`), `authorization.stage_plan.derived_values`,
`authorization.stage_plan.rep_runs`, `authorization.restart_rule`,
`authorization.launch_requires` and `authorization.launch_refuses`.
