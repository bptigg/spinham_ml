# Tier H Decision Memo: NV- Pilot Outputs to `SpinHamRecord`

- **Record ID:** NV-RECORD-DECISIONS-v0.1 (2026-12-17; accepted the same day)
- **Status:** `accepted` (2026-12-17: the owner accepted D1-D7, including
  D1b and D2b, as recommended; see the disposition table). The
  **Recommendation** text below is now the ruling. A later change needs an
  amendment recorded in the disposition table.
- **Prompted by:** [codebase_alignment_review.md](codebase_alignment_review.md)
  findings F1, F2, F3, F5 and F7 (F4/F6 in part).
- **Companion spec:** [nv_output_contract.md](nv_output_contract.md). It
  defines the field-by-field mapping and assumes the recommendations here. If a
  decision changes, the contract changes with it.
- **Method:** repository reading only, plus the retained GP-02 GIPAW logs in
  [evidence/gp02-c-n-smoke/](../evidence/gp02-c-n-smoke/) for the output
  layout. No code, schema, protocol or YAML was changed. No DFT was run.
- **Does not amend:** QE-04-NV-PILOT-PROTOCOL-v0.2 (launch rules, ladders and
  tolerances stay as they are). The open launch rulings from the Tier R final
  review (F1/F2 run-name and geometry binding, F5-F7, Q12-A/B) are separate
  and are not decided here.

## Why this is needed now

The NV- pilot package can render, lock and launch runs, but nothing turns
their outputs into training or validation data. `QEBackend.parse_outputs`
always raises (`spinham_ml/dft_backends/qe.py:538`), no GIPAW tensor parser
exists, and the `qe_nv_*` modules import nothing from `schema`, `data` or
`models`. Three of the pilot's four targets also cannot be stored faithfully
in the current schema (version 2):

| Pilot output | Current schema slot | Problem |
|---|---|---|
| `D_SS` from PyZFS (DSS-only, PG-02) | `zfs_D_matrix` (total `D`) | `physics.py:389-392` forbids presenting `D_SS` as total; no contribution label exists |
| 14N hyperfine from GIPAW, MHz for the 14N `g_n` | `hyperfine_elec` (nuclear-decoupled `A / g_n`) | Conversion and contributions (Fermi contact core relaxation) not defined |
| 14N EFG from GIPAW, atomic units | `efg_V_matrix` (V/m^2) | Unit factor and sign convention not verified from retained output |
| NV-frame couplings `h41..h16` | `spin_strain_M`, rank 4, cubic frame, MHz/strain | No adapter; frame differs |

Spending more effort on launch hardening while these are open produces runs
the model cannot use. Decisions D1-D7 close the gap. Each one is small. Most
of them are the choice of a convention.

---

## D1. How to store `D_SS` (F2)

**Question.** The schema has one ZFS target, `zfs_D_matrix`, read everywhere
as the total `D`. The QE route can only ever produce `D_SS`. Where does it go?

**Options.**

- **(a) Separate target `zfs_D_ss`** (3x3, MHz, symmetric traceless) with
  `mask_zfs_ss`. `zfs_D_matrix` keeps meaning total `D`. Also add
  `zfs_D_ss_low` as the matching prior slot.
- **(b) Contribution qualifier.** Keep one tensor slot and add
  `zfs_contribution: {"total", "ss_only"}`. The loss masks or routes by the
  qualifier.
- **(c) Keep `D_SS` out of the record.** It stays a pilot validation number
  in the evidence bundle only.

**Recommendation: (a).**

- A single head trained on a mix of total and SS-only labels learns a blend
  of the two. With (b), every consumer (loss, metrics, calibration, export)
  has to remember to branch on the qualifier. A separate target makes mixing
  impossible by construction.
- `D_SS` is the only ZFS any approved periodic route produces (PyZFS on QE,
  PG-02). It is likely to be the most common ZFS label in a Phase-1 corpus,
  so it deserves its own head.
- `ZFSContributions` (`physics.py:345`) already models the split. (a)
  matches it, and `total` stays reserved for routes that compute `D_SO`.
- (c) leaves F1 unresolved for the pilot's main ZFS output.

**Sub-question D1b.** The meaning of the existing `zfs_D_matrix_low` prior is
undefined today. Recommendation: define it as total `D`, mirroring
`zfs_D_matrix`, and route PBE `D_SS` priors to the new `zfs_D_ss_low`.

**Consequences.** Schema version 2 to 3 (bundle with D3). One extra
symmetric-irreps head on the pooled features in `models/tensor_heads.py`, one
more task in the loss/metrics task tables, an explicit migration for stored
records (`require_exact_version` refuses version 2 records otherwise), and
`ARRAY_UNITS` gains `zfs_D_ss` and `zfs_D_ss_low` in MHz.

## D2. Canonical spin-strain form and the `h` to `M` bridge (F3)

**Question.** The pilot measures the paper's six NV-frame couplings `h41,
h43, h25, h26, h15, h16` (MHz/strain). The model predicts rank-4
`spin_strain_M`. Which is canonical, and who owns the conversion?

**Options.**

- **(a) `M` stays canonical** in the record's Cartesian frame. `h` is a
  derived, validation-only quantity. One bridge function builds `M` from `h`.
- **(b) Store `h` in the record** as an NV-specific (C3v) target.
- **(c) Keep spin-strain out of the record** for Phase 1.

**Recommendation: (a), with this construction** (exact, because the forward
model is linear in strain):

1. For each unit tensor-shear strain `E^(kl)` in the NV frame, evaluate
   `d_elements_from_h(h, E^(kl))` (`nv_spin_strain.py:111`) and rebuild the
   traceless NV-frame `delta D`: `Dzz = 2Q/3`,
   `Dxx = -Q/3 - (Dyy-Dxx)/2`, `Dyy = -Q/3 + (Dyy-Dxx)/2`, off-diagonals
   as given.
2. Set `M_nv[i,j,k,l] = delta D_ij(E^(kl))`. For shear components, split the
   coefficient equally between `(k,l)` and `(l,k)`, so that the full
   contraction in `physics.contract_spin_strain` (which sums both orders with
   tensor shear) reproduces the forward model.
3. Rotate all four indices to the cubic/Cartesian frame with
   `R = frame_matrix()` (`v_cubic = R v_nv`):
   `M = einsum("ai,bj,ck,dl,ijkl->abcd", R, R, R, R, M_nv)`.
4. Validate with `physics._validated_spin_strain` (pair symmetry, traceless
   first pair).

Required test: for all six series and random strains,
`contract_spin_strain(M, R eps_nv R^T) == R deltaD_nv(h, eps_nv) R^T` to
1e-10 relative. Also: Voigt round trip through `rank4_to_voigt` /
`voigt_to_rank4`, and `h` recovered from `M` by projection.

**Symmetry check (2026-12-17, scratch script, not committed).** A general `M`
(symmetric traceless first pair, symmetric second pair) has 30 free
components. Imposing C3v in the NV frame (C3 about `e_z`, mirror `y -> -y`)
leaves exactly 6. The map `h -> M` built from `d_elements_from_h` has rank 6,
and every `M` it produces is C3v-invariant. So `h` is a complete, lossless
parameterization of the C3v subspace of `M`. Storing `M` loses nothing for
NV-, and `h` is recovered exactly by projection. Tier M must add this as a
test: invariance of `M(h)` under both generators, and rank 6.

The function is pure and general, so it belongs in `physics.py`
(`spin_strain_from_nv_couplings`). `nv_spin_strain.py` should import the frame
rotation from it rather than keep a second copy. That removes the duplication
flagged against `data/strain_generator.py` and `physics.py:620`.

**Why (a).** The model is equivariant and has no NV axis. A target defined in
the defect's own frame breaks that. `M` in the record frame is
convention-free once D2 fixes the shear rule. (b) is C3v-only and does not
generalize to other defects. (c) leaves S7b with no consumer.

**Sub-question D2b.** Should the 25+ strained supercells become records?
Recommendation: **no, not in Phase 1.** They are one system at tiny
perturbations. They stay in the evidence bundle, and only the fitted `M`
reaches the record (see D6). This avoids one defect dominating a small corpus.

## D3. Isotope identity in the record (F5)

**Question.** `course_of_action.md:90` lists "no mass-number identity in the
canonical record" as open. Does the record need it?

**Background.** `hyperfine_elec` is nuclear-decoupled (`A / g_n`,
`physics.py:501`; ingestion requires `hyperfine_convention=nuclear_decoupled`,
`open_db_ingestors.py:234`). The EFG tensor `V` is a property of the electron
density. So **the labels themselves are isotope-independent** (up to the
hyperfine anomaly, which is ignored). The isotope matters at two points:
(i) the parser has to divide by the `g_n` that GIPAW actually used, and
(ii) inference outputs physical `A` and `Cq` per isotope (`predictor.py:174`).

**Options.**

- **(a) Optional per-atom `mass_numbers`** `(N,) int64` field, `None`
  allowed, `0` meaning "natural / unspecified" for an atom. When present, the
  predictor uses it as the default for `isotope_mass_numbers`.
- **(b) Provenance only.** Required keys `label_isotopes` (for example
  `"N:14"`) and `hyperfine_g_n_source`.
- **(c) Nothing.**

**Recommendation: (a) plus the provenance keys from (b).** It closes the
open item in course_of_action.md, and the schema bump from D1 is already
happening. Validation: entries are `0` or a mass number known to
`physics.load_isotopes`. The parser refuses if the `g_n` printed in the GIPAW
log differs from the isotope table entry by more than 1e-6 relative.

## D4. Hyperfine label definition and which atoms carry labels

**Question.** GIPAW prints a symmetrized total dipolar tensor and a Fermi
contact term with four columns: bare, GIPAW, core-relax and total
(`evidence/gp02-c-n-smoke/gipaw-hyperfine.log:1255`, `:1336`). GIPAW labels
core relaxation "an experimental feature" (`:281`). What exactly is the label?

**Ruling (accepted by the owner 2026-12-17; rationale corrected after the
Tier R review of D4, R-D4-1..4).**

- `A = a_iso * I + T_dip` with `T_dip` = "total dipolar (symmetrized)" and
  `a_iso` = **the Fermi contact "total" column, including core relaxation**.
  Divide by the 14N `g_n` to get `hyperfine_elec`. Store
  `hyperfine_convention=nuclear_decoupled` and
  `hyperfine_core_relax=included`.
- Keep the core-relax column value in provenance
  (`hyperfine_core_relax_mhz_<atom>`), so a later ruling can remove it without
  rerunning anything.
- **Alternative considered and not chosen:** exclude core relaxation
  (`bare + GIPAW`) because GIPAW labels it experimental. This choice sets the
  convention for the whole corpus. The retained GP-02 value (-0.07 MHz
  against a 641 MHz N total) comes from a substitutional-N smoke fixture,
  not NV-, and says nothing about the NV- size (R-D4-4).
- **Why include it:** the frozen-core pseudopotential misses the spin
  polarization of the N 1s pair caused by the unpaired valence spin. Core
  s-orbitals are concentrated at the nucleus, so this changes the Fermi
  contact term, while the dipolar term is barely affected. Szász, Hornos,
  Marsman and Gali, "Hyperfine coupling of point defects in semiconductors
  by hybrid density functional calculations: The role of core spin
  polarization", Phys. Rev. B 88, 075202 (2013),
  doi:10.1103/PhysRevB.88.075202, report in general that the core
  contribution to hyperfine couplings of semiconductor defects can be very
  large. Tier R verified the reference but could not read a 14N-specific
  valence-versus-core breakdown, so this memo makes **no claim about its
  size for 14N in NV-** (R-D4-1). The small experimental 14N coupling makes
  the term potentially significant: Felton et al., Phys. Rev. B 79, 075203
  (2009) give `A_par = -2.14(7)` MHz and `A_perp = -2.70(7)` MHz, so
  `a_iso = -2.51` MHz and the dipolar anisotropy is about `+0.19` MHz (signs
  as tabulated in secondary sources).
- **S6/GP-07 gate (R-D4-3).** GIPAW's core relaxation (method 1) is a
  different method from the PAW core polarization used by Szász et al., and
  no source was found that establishes it for 2p elements. The S6/GP-07
  comparison is therefore a **hard gate** for this convention. It must report
  14N `a_iso` **both** with core relaxation (`total`) and without it
  (`bare + GIPAW`), against Felton et al. and the all-electron reference. If
  the gate favours exclusion, Tier H amends D4. The value kept in
  `hyperfine_core_relax_mhz_N` means no rerun is needed.
- Sign: keep GIPAW's sign as printed. 14N `g_n > 0`, so the sign of
  `A / g_n` equals the sign of `A`.

**Labelled atoms.** The protocol binds the host to 13C for technical reasons
only and says host outputs "never become labels"
(`configs/qe_nv_pilot_protocol.yaml:31-35`). Recommendation: **keep that for
the pilot.** `mask_hyperfine_atoms` and `mask_efg_atoms` are true only on the
N atom. Revisiting host-carbon labels (isotope-independent under D3, and
valuable for training) needs its own Tier H item after GP-07 covers carbon.

## D5. EFG units and sign

**Question.** GIPAW prints EFG in atomic units (`units efg au` in the
`.magres` file; "total EFG" rows in the log). The schema stores V/m^2.

**Recommendation.**

- Factor: 1 a.u. of field gradient = `E_h / (e a_0^2)` =
  9.7173624292e21 V/m^2 (CODATA 2018). Put it in `physics.py` as a named
  constant with a test.
- ~~Source file: the `.magres` file ... full precision.~~ **Amended
  (owner, 2026-12-17, after Tier R R-NV-7):** values come from the log's
  `total EFG (symmetrized)` block (6 decimals). The `.magres` file prints only
  4 decimals, so it is a units/layout cross-check (agreement within 1e-4 a.u.).
  Reuse `physics.ORCA_EFG_AU_TO_V_PER_M2` through an alias instead of a new
  literal.
- ~~Sign verified by reproducing the printed `Cq`.~~ **Amended (R-NV-5):**
  GIPAW's printed `Cq` comes from its own tensor, so matching it proves only
  parser self-consistency, and the GP-02 N EFG is zero anyway. The tensor is
  stored as printed, with `efg_sign_convention = gipaw_as_printed_unverified`.
  The S6/GP-07 comparison of NV- 14N `Cq` against an external reference
  settles the sign.

Details: [nv_output_contract.md](nv_output_contract.md) section 3.2.

## D6. Pilot role, fidelity and split policy (F7)

**Question.** What do NV- pilot records mean to the model?

**Recommendation.**

- **Role.** The pilot is a **single-system reference and validation set**
  (GP-07 comparison, Udvarhelyi `h` reproduction), **not training corpus**.
  Write this into `docs/course_of_action.md` and the protocol's scope section.
- **Fidelity.** PBE is the project's low tier (`pipeline_spec.md:61`
  PBE-to-high-fidelity residual). Records are `source=qe`, `fidelity=low`.
  The PBE tensors go in the **label** fields (there is no hybrid label to
  pair them with yet). The `*_low` prior fields stay empty.
- **Splits.** `provenance.corpus_type = "reference_validation_pilot"`,
  `provenance.group_id = "diamond-NV-1"`. The dataset/split code must refuse
  to put `corpus_type=reference_validation_pilot` records into a training
  split unless a config flag explicitly allows it (Tier M: one check in
  `data/storage.py` split assignment).
- **Later reuse.** When a hybrid NV- calculation exists, the PBE pilot
  tensors become that record's `*_low` priors. Nothing has to be recomputed.

## D7. Which runs become records, and when

**Question.** The pilot produces sizes n = 2, 3, 4, ladder runs, restarts and
strained series. Which ones are emitted?

**Recommendation.**

- **One canonical record per defect**, built from **locked** runs only:
  - geometry and hyperfine/EFG from the run cited by `LOCK-S4` (n = 4,
    512-atom cell, the paper's cell);
  - `D_SS` from `LOCK-S5` (S5.n4 sub-matrix, same geometry);
  - `M` from `LOCK-S7b` (S7b n = 4 fit), only when the S7 overall verdict
    is `pass` or `pass_size_not_assessed` (NV-16/NV-17).
- Ladder runs, n = 2/3 cells, restarts and strained points stay as evidence.
  They are never records.
- **Emission: one current record (amended by the owner, 2026-12-17, after
  Tier R R-NV-6).** The builder keeps a single record file. Stage A (after
  LOCK-S4 and LOCK-S5) has `mask_strain=false`. Stage B (after LOCK-S7b with
  an S7 overall verdict of `pass` or `pass_size_not_assessed`) replaces it.
  There is no `supersedes` field and no storage support for multiple
  versions. Contract section 4 has the details.
- **Geometry source (corrected after R-NV-1/R-NV-2).** The retained
  geometry-object file (angstrom, crystal coordinates) whose hash equals the
  `geometry_id` of the n = 4 relaxed entry in `LOCK-S4`. Labels come from
  the primary (non-rep) runs on that geometry. This is also the answer for
  this path to the review's F4/F6 duplication: the record never rebuilds the
  cell from `a0` or `hosts/diamond.yaml`.
- **Frame.** All tensors are stored in the **Cartesian frame of the record's
  `positions` and `cell`** (the cubic supercell axes). If the retained PyZFS
  output is in the NV frame, it is rotated back with `R`. If it is already
  in the cell frame, it is not rotated. The ED-02 evidence states which
  (`pyzfs_output_frame`), and an axis check catches a wrong choice (contract
  section 3.3). This is required for an equivariant model.
- **`defect_center`.** Recommendation: centroid of the N atom and the three
  carbon atoms bordering the vacancy, all in the relaxed geometry. It is
  computable without a ghost site and close to the spin-density centre.
  **Accepted** (owner, 2026-12-17), using minimum-image vectors (contract
  section 5). The unrelaxed-vacancy-site alternative was not chosen.

---

## Implementation order once accepted (Tier M, Sonnet)

1. Schema version 3: `zfs_D_ss`, `zfs_D_ss_low`, `mask_zfs_ss`,
   `mass_numbers`, plus a version 2 to 3 migration function and tests (D1, D3).
2. Model/loss/metrics: add the `zfs_D_ss` task (D1). Synthetic tests only.
3. `physics.py`: EFG a.u. constant, `spin_strain_from_nv_couplings`, and the
   shared NV frame (D2, D5).
4. GIPAW hyperfine/EFG parser against the retained GP-02 files (D4, D5).
5. NV record builder per [nv_output_contract.md](nv_output_contract.md)
   (D6, D7), tested on a fixture lock graph.
6. Split guard for `reference_validation_pilot` (D6).

Steps 1-4 do not depend on any pilot run and can start as soon as D1-D5 are
accepted.

## Disposition (Tier H fills)

| Item | Recommendation | Disposition | Notes |
|---|---|---|---|
| D1 | separate `zfs_D_ss` target | **accepted** (owner, 2026-12-17) | |
| D1b | `zfs_D_matrix_low` means total `D` | **accepted** (owner, 2026-12-17) | |
| D2 | `M` canonical; bridge in `physics.py` | **accepted** (owner, 2026-12-17) | after the C3v check below: `h` is a lossless parameterization of `M` for NV; `h` recoverable from `M` |
| D2b | strained points not records | **accepted** (owner, 2026-12-17) | |
| D3 | optional `mass_numbers` + provenance | **accepted** (owner, 2026-12-17) | |
| D4 | FC total incl. core relaxation; N-only labels | **accepted** (owner, 2026-12-17) | core relaxation **included**; to be confirmed against the S6/GP-07 all-electron reference; core-relax value kept in provenance. Tier R review of D4 (Sonnet 5.5, 2026-12-17): ruling stands; rationale corrected (citation verified, no 14N-specific claim, Felton 2009 values); S6/GP-07 must report 14N with and without core relaxation (hard gate) |
| D5 | magres source; a.u. factor; sign verified on `Cq` | **accepted, then amended** (owner, 2026-12-17) | amended after Tier R: values from the log's 6-decimal block, magres cross-check only; sign stored as printed and settled by S6/GP-07 |
| D6 | validation role; `fidelity=low`; split guard | **accepted** (owner, 2026-12-17) | |
| D7 | one record from LOCK-S4/S5(/S7b); Cartesian frame; `defect_center` rule | **accepted** (owner, 2026-12-17) | `defect_center` = centroid of N and the three vacancy-bordering C (relaxed geometry, minimum image). Amended after Tier R: one current record (stage B replaces A when S7 verdict is `pass`/`pass_size_not_assessed`), no `supersedes`; geometry from the hashed geometry-object file; primary runs only |
