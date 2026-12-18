# Codebase alignment review 2 and progress tracker (read-only, 2026-12-17)

Author: Claude Opus 5.5 (Tier R style), independent of the Sonnet 5.5 author of the code under review. No code was changed. The only file written is this one.
Follows [codebase_alignment_review.md](codebase_alignment_review.md) (review 1, same date, before the NV record path existed).
Sources: `.claude/HANDOFF.md`, HANDOFFS.md:1258-1593, course_of_action.md, next_steps.md, module_inventory.md, tier_h_nv_record_decisions.md (D1-D7), tier_h_nv_m6_conventions.md (C1-C6), tier_h_nv_s5_pyzfs_decisions.md (Z1-Z4), tier_h_nv_launch_rulings.md, tier_m_nv_record_plan.md (v1, v1.1), and the working tree (uncommitted, based on `3808103`).
Checks run once in this review: `python -m pytest -q` reports **745 passed, 3 warnings**, and `ruff check .` reports **clean**. Both match the handoff. No DFT, no network.

This is **not** the Tier R review of plan v1.1 F/G/M6a (HANDOFF section 4 item 1). Section 6 lists observations for that review. They are not verdicts.

## 1. What changed since review 1

- **Schema v3:** `SCHEMA_VERSION = 3` (schema.py:21). New fields `zfs_D_ss`, `zfs_D_ss_low`, `mask_zfs_ss` and `mass_numbers` (schema.py:189-192). Migration `migrate_record_mapping_v2_to_v3` (schema.py:118).
- **`zfs_D_ss` learning task:** heads, fusion, dataset, loss, metrics and predictor. Untrained tasks are gated (predictor.py:46-56, :516-533).
- **Physics:** `BOHR_TO_ANGSTROM` (physics.py:21), the `EFG_AU_TO_V_PER_M2` alias (:25), `nv_frame_matrix` (:697), `spin_strain_from_nv_couplings` (:713) and `nv_couplings_from_spin_strain` (:762). `nv_spin_strain` imports its frame from physics (nv_spin_strain.py:17,:26).
- **Five new `dft_backends` modules (1,966 LOC):**

  | Module | LOC | Purpose |
  |---|---|---|
  | `gipaw_parse.py` | 555 | GIPAW parser |
  | `qe_scf_xml.py` | 139 | reader for the SCF `pw.xml` |
  | `qe_nv_retain.py` | 146 | retain tool, plus the `scripts/qe_nv_pilot.py retain` subcommand |
  | `qe_nv_s7_report.py` | 237 | S7 report writer and validator |
  | `qe_nv_records.py` | 889 | record builder |

- **Split guards:** one in the manifest (storage.py:24, :264-328) and one in the trainer (trainer.py:95-182).
- **Tests:** 33 test files. New: `test_qe_nv_records` (43 tests), `test_gipaw_parse` (20), `test_qe_nv_retain` (11), `test_qe_nv_s7_report` (6), `test_qe_scf_xml` (3), plus the `nv_record_fixture.py` helper.
- **Not changed:** calibration, active learning, export code, open-DB ingestion, configs, and `qe_nv_{launch,matrix,render,ledger,locks}.py`.

## 2. Subsystem classification (re-classified)

| Subsystem | Files | Class (review 1, then now) | Notes |
|---|---|---|---|
| Canonical record and units | schema.py, physics.py, compatibility.py | Model-forward (core), unchanged | Review 1's F2, F3 and F5 schema gaps are closed. `mass_numbers` is stored but not yet used (N1). |
| Graph and dataset | data/graph_builder.py, dataset.py, storage.py | Model-forward | `corpus_type` metadata and the split guard are added. Dataset does not carry `mass_numbers` (grep shows no hit in dataset.py). |
| Model | models/* | Model-forward (core) | There are now five heads. The `zfs_ss` prior comes from `zfs_D_ss_low`. Spin-strain still has no prior. |
| Training | training/* | Model-forward | `zfs_D_ss` is in the default loss and scale tasks (losses.py:96-100). Trainer guard. Synthetic data only. |
| Inference | inference/predictor.py | Model-forward | Gates `zfs_D_ss` and `spin_strain_M` only. The gating rule is weaker than it looks (N2). |
| Export | export/* | Downstream plumbing, unchanged | Tests check that `zfs_D_ss` never reaches a total-D export (test_molspin_adapter.py:121-124, test_spin_dynamics.py:268-275). |
| Calibration, active learning | inference/calibration*, active_learning.py, dry_run.py | Plumbing ahead of need; frozen in practice | Untouched (plan rule 4). Docs do not mark them dormant yet. |
| Open-DB ingestion | data/open_db_ingestors.py | Model-forward, idle | Unchanged. Does not fill `mass_numbers`. Not in the queue. |
| Synthetic corpus | data/synthetic_corpus.py | Test plumbing | `SYNTHETIC_CORPUS_VERSION` is 2. Some records carry `zfs_D_ss` labels. |
| Structure generation | data/supercell_doper.py, strain_generator.py, phase2_hooks.py | Plumbing, partly dormant | Unchanged. |
| Generic DFT backends | base, qe, orca, vasp, resolver, registry, run_records | Offline plumbing | `QEBackend.parse_outputs` still always raises (qe.py:538-544). The new parsers are not wired into it. |
| **GIPAW / SCF-XML parsing (new)** | gipaw_parse.py, qe_scf_xml.py | **Model-forward (parser layer)** | Generic: no NV knowledge in `gipaw_parse`. The first real-output tensor parsers for the QE route. Fixture: GP-02 only. |
| **NV record path (new)** | qe_nv_records.py, qe_nv_retain.py, qe_nv_s7_report.py | **Bridge: pilot to `SpinHamRecord`** | Imports `schema`, `physics` and `gipaw_parse` (qe_nv_records.py:39-73). This closes the island of review 1's F1 on the output side. Library only: no CLI builds a record or writes an S7 report. |
| NV launch package | qe_protocol, qe_nv_{render,matrix,launch,locks,ledger}, nv_spin_strain, scripts/qe_nv_pilot.py | Offline plumbing; launch rulings pending | Unchanged except the `retain` subcommand (scripts/qe_nv_pilot.py:137-143). Revision 13 is not written. The launch rulings are not implemented (section 4). |
| UPF and species tooling | scripts/upf_intake.py, qe_species_smoke.py, bootstrap_dependencies.py | Ops plumbing | Unchanged. |
| Configs | phase1_default.yaml, hosts/*.yaml | Dead / placeholder, unchanged | Nothing loads them. `hosts/diamond.yaml:4 structure_source: pending`. |

**Size check.** The NV-specific code is now about 6.5k LOC:

- 4.6k launch-side: qe_protocol, qe_nv_matrix, qe_nv_render, qe_nv_launch, qe_nv_ledger, qe_nv_locks and nv_spin_strain;
- 1.3k record-side: qe_nv_records, qe_nv_retain and qe_nv_s7_report;
- 0.7k parsers: gipaw_parse and qe_scf_xml.

That is about 5x the size of `models/` (1.2k LOC). The new code is the part course_of_action.md:20-23 asks for: minimum evidence that connects to the model.

## 3. Progress on review 1 findings F1-F10

| # | Finding | Status | Evidence |
|---|---|---|---|
| F1 | NV pilot is a closed island | **Largely closed (output side).** No real record can be built yet. | `build_nv_record` builds a validated schema-v3 `SpinHamRecord` (qe_nv_records.py:569-840). It uses source=QE, fidelity=LOW and `corpus_type=reference_validation_pilot` (:766-768, :802-810). A real build refuses with E21 until M6b exists (:395-401). No CLI entry point. `QEBackend` is still not used (F4/F10). |
| F2 | Schema cannot represent `D_SS` | **Closed** | `zfs_D_ss`/`mask_zfs_ss` (schema.py:189-191). Units in MHz (schema.py:56). Head, loss and metrics tasks exist. Builder provenance `zfs_contribution: D_SS_only` (qe_nv_records.py:786). Export exclusion is tested. |
| F3 | Spin-strain conventions do not connect | **Closed** | `spin_strain_from_nv_couplings` and its inverse (physics.py:713, :762). One frame source (physics.py:697, nv_spin_strain.py:17). The Hamiltonian-level test from R-TM-2 is reported done by Tier M (HANDOFFS.md:1562). Its content was not re-read here. The builder uses the bridge (qe_nv_records.py:735). |
| F4 | Parallel geometry and QE-input stacks | **Mitigated for records, open for inputs** | Records take geometry from the hashed geometry object (D7/C3), never from `a0`. `build_nv_geometry` (qe_protocol.py:578) and `qe_nv_render.py` still duplicate `supercell_doper` and `QEBackend`. |
| F5 | Isotope identity missing from the record | **Schema closed. Consumer not wired.** | `mass_numbers` (schema.py:192). The builder sets N=14 and others=0 (qe_nv_records.py:830-832). D3 says the predictor uses it as the default isotope. That is not implemented: dataset.py never emits `mass_numbers`, so `predictor._resolve_mass_numbers` (predictor.py:594-605) never sees it. The `0` means "natural" mapping is untested there. See N1. |
| F6 | Dead configs | **Open** | Nothing loads `phase1_default.yaml` or `hosts/*.yaml` (grep). They are not marked as placeholders. |
| F7 | Strain prior and pilot role | **Role decided (D6) and enforced in code. Text not written.** | Guards: storage.py:311-328, trainer.py:149-170. course_of_action.md has no D6 text (grep `reference_validation` finds nothing in it or in the protocol doc/YAML). course_of_action.md:90 still lists "no mass-number identity" as open, which is now stale. Spin-strain still has no low-fidelity prior. |
| F8 | Over-built downstream plumbing | **Frozen in practice; not marked dormant** | Plan rule 4 was respected: no diffs in calibration or active learning. There is no doc or code marker yet. |
| F9 | Open-DB ingestion un-sequenced | **Open** | open_db_ingestors.py is unchanged and does not fill `mass_numbers`. Not in any queue. The data-rights decision is still pending. |
| F10 | NV package is not a backend | **Open; boundary now blurrier** | No `spinham_ml/pilots/`. `dft_backends/__init__.py` exports none of the new modules. Generic parsers (`gipaw_parse`, `qe_scf_xml`) now sit next to NV-only modules. See N7. |

## 4. Decision and progress tracker

Legend:

- **Decided:** owner/Tier H accepted.
- **Impl:** implemented in code, with tests.
- **Reviewed:** Tier R by a model other than the author.
- **Open:** what remains.

"v1.1 unreviewed" means the code exists but the Tier R review of plan v1.1 F/G/M6a has not happened (HANDOFF section 4 item 1).

### 4.1 NV record decisions (tier_h_nv_record_decisions.md)

| Item | Decided | Impl | Reviewed | Open / evidence |
|---|---|---|---|---|
| D1 separate `zfs_D_ss` | yes | yes (M1/M2) | decision: contract review (Sonnet). Code: M1-M5 (Opus, accept with changes). F-fixes: v1.1 unreviewed | — |
| D1b `zfs_D_matrix_low` = total D | yes | yes (docstring per plan M1) | as D1 | — |
| D2 `M` canonical, h-to-M bridge | yes | yes (physics.py:713-762) | M1-M5 review independently verified the bridge (6.7e-16, HANDOFFS.md:1504) | — |
| D2b strained points are not records | yes | yes (builder emits one record) | v1.1 unreviewed | — |
| D3 `mass_numbers` and provenance | yes | partly: field, validation, builder, provenance keys (qe_nv_records.py:782-783) | M1 reviewed | predictor default from the record is not wired (N1) |
| D4 FC total incl. core relaxation; N-only labels | yes | yes: `hyperfine_core_relax=included`, `hyperfine_core_relax_mhz_N` (qe_nv_records.py:780-781) | D4 reviewed (Sonnet); parser in M1-M5 | **S6/GP-07 hard gate** (with and without core relaxation) is not done |
| D5 EFG from the 6-decimal log, a.u. factor, sign as printed | yes (amended) | yes: `efg_sign_convention=gipaw_as_printed_unverified` (:785) | contract reviewed; v1.1 tolerances unreviewed | sign settled only by S6/GP-07 |
| D6 validation role, `fidelity=low`, split guard | yes | code yes (storage.py, trainer.py, builder :766-768) | manifest guard reviewed (M5); trainer guard v1.1 unreviewed | **course_of_action.md and protocol scope text not written** (F7) |
| D7 one record from S4/S5(/S7b); frame; `defect_center` | yes (amended) | yes (M6a) | **v1.1 unreviewed** | real build blocked at E21 (M6b) |

### 4.2 M6 conventions (tier_h_nv_m6_conventions.md)

No Tier R review of the conventions document itself is recorded in HANDOFFS.md (:1462-1479 is owner acceptance only).

| Item | Decided | Impl | Reviewed | Open / evidence |
|---|---|---|---|---|
| C1 retain and reseal | yes | yes (qe_nv_retain.py:84-143; CLI scripts/qe_nv_pilot.py:137) | v1.1 unreviewed | reseal is not atomic (N5); protocol text goes into revision 13 |
| C2 fixed names | yes | partial: pw/state/gipaw/efg (qe_nv_retain.py:46-56) | v1.1 unreviewed | `relaxed_geometry.json` has no producer (item 7 summarizer absent, N4); PyZFS names wait for M6b |
| C3 reference geometry | yes | yes, both paths (qe_nv_records.py:595-627) | v1.1 unreviewed | in practice only `label_run_input` can happen until item 7 exists |
| C4 run lookup | yes | yes (qe_nv_records.py:212-283) | v1.1 unreviewed | `_primary` silently skips unlocatable cited runs (:548-549); see section 6 |
| C5 `DssResult`, M6a/M6b split | yes | M6a yes (:136, :392-450); M6b no | v1.1 unreviewed | M6b blocked (Z1-Z4 evidence) |
| C6 LOCK-S7b report | yes | writer and validator yes (qe_nv_s7_report.py:74-237); builder reads it (qe_nv_records.py:701-745) | v1.1 unreviewed | no real producer; the zero-strain definition is deviation 9 (needs revision 13) |

### 4.3 S5 PyZFS decisions (tier_h_nv_s5_pyzfs_decisions.md)

None of Z1-Z4 has a recorded Tier R review.

| Item | Decided | Impl | Reviewed | Open / evidence |
|---|---|---|---|---|
| Z1 PAW vs NC, measured at n = 2 | yes | no | no | needs a Tier H record for NC UPFs in D-SCF only (not written) and a DFT run |
| Z2 `.dat` to HDF5 converter | yes | no | no | first, owner answers on native `.dat` support from the PyZFS source |
| Z3 Γ-only D runs | yes | no | no | code still derives `k_grid = 2` for S5 (test_qe_nv_launch.py:1293-1296). The F3 interim is not applied (N3) |
| Z4 wrapper plus `zfs.xml` | yes | no | no | API, units and frame from the source are a prerequisite for M6b |

### 4.4 Launch rulings (tier_h_nv_launch_rulings.md)

All were decided by the owner on 2026-12-17. None is implemented: they wait for revision 13 (rulings doc :115-123), and `qe_nv_launch.py`/`qe_nv_matrix.py` have no diff. None is reviewed: a Tier R check follows the revision 13 text.

| Ruling | Open / evidence |
|---|---|
| F1 derive and compare run settings | the old "value appears somewhere" check is still in place (qe_nv_launch.py:113-137, :301-305 per the review) |
| F2 per-stage geometry table | table not written; the check-8 exemption is not narrowed |
| F5 GIPAW-to-SCF binding and order | retain exists, but launch does not require an SCF that ended with exit 0 and was retained |
| F6 MPI launcher pin | the launcher is a bare string (qe_nv_launch.py:540, :1124-1126); no hash |
| F7 amendment chain | `configs/qe_nv_protocol_amendments.jsonl` does not exist |
| F13 text fixes | not applied (protocol is revision 12) |
| Q12-A resolved by Z3 | the F3 interim "stays in force", but `UNRESOLVED` is empty (qe_nv_matrix.py:84) and the k_2-pinning tests remain (N3) |
| Q12-B S7 relax vs D settings | the S5/S7 matrix expansion is not updated |

### 4.5 Reviews and blockers

| Item | Status |
|---|---|
| Tier R review of plan v1.1 F/G/M6a | **pending** (next-session item 1; non-Sonnet reviewer) |
| Tier M deviations 1-13 of v1.1 | **not in the repo.** HANDOFFS.md:1578 says "see the final report". The handoff's claim that they are in HANDOFFS.md is wrong (N6) |
| Protocol revision 13 | **unwritten** (Tier H). Folds in the launch rulings, Z1-Z4, C1/C2/C6 and deviations 8 and 9 |
| M6b PyZFS | **blocked** on owner answers from the installed MICCoMpy/pyzfs source (`.dat`, Γ-only, API, units, frame). Never `pip install pyzfs` |
| `REVIEW.json` / pilot authorization | barred until revision 13 is accepted and launch F1/F2 are implemented |
| Commit | nothing committed. About 47 uncommitted paths, 1260+ inserted lines in tracked files |

## 5. New findings (ranked)

- **N1 (high) No end-to-end consumer of the NV record has been tested.**
  - The builder output round-trips through storage and dataset in the fixture tests (plan M6 test list; not re-run individually here).
  - The record's `mass_numbers` do not reach the predictor (dataset.py has no `mass_numbers`; predictor.py:603 reads only a batch key that the dataset never sets).
  - There is no CLI for `build_nv_record` or `write_s7_report`. So F1 is closed only at the library level.
  - Recommendation: carry `mass_numbers` in `record_to_tensors` (0 maps to None), and add one integration test: fixture record, then store, then dataset, then predictor.
- **N2 (medium) The R-TM-1 gating rule keys on configured loss tasks, not on labels seen.**
  - `_untrained_tasks` withholds a gated task only if it is absent from `loss.tasks` (predictor.py:516-533).
  - The default tasks now include both gated tasks (losses.py:96-100). So a default checkpoint trained on a corpus with no `D_SS` or strain labels still outputs untrained heads, with variance that looks like uncertainty.
  - `TargetScales.fit` already drops tasks with zero labels (losses.py:123-128). Gating on the fitted scale keys, or on recorded label counts, would close this.
  - Found by reading. Not executed. Belongs in the v1.1 review.
- **N3 (medium) The Q12-A/F3 interim is not in force.**
  - The launch rulings say the F3 interim stays until revision 13 is implemented: S5/S7 fail closed, and the k_2-pinning tests are dropped.
  - In the code, `UNRESOLVED` is `{}` (qe_nv_matrix.py:84), and the tests still pin `k_grid == 2` for S5 (test_qe_nv_launch.py:1293-1296).
  - Under Z3, the S5 D runs must be Γ-only, so the current derivation is now known to be wrong.
  - No launch is possible without `REVIEW.json`, so the impact is low today. It is still a fail-closed gap.
- **N4 (medium) The item 7 summarizer does not exist.** `cmd_summarize` only lists ledger exit codes (scripts/qe_nv_pilot.py:124-134). As a result:
  - no `relaxed_geometry.json` is produced, so C3's authoritative path is untestable on real runs;
  - no S7 report is produced from real slope fits;
  - the state-check, S7 and R10-2 checkers (HANDOFFS.md:1305-1306) are missing.

  The record path depends on all three.
- **N5 (low) Reseal is not atomic, and retain does not check the exit code.**
  - `write_sums` writes `SHA256SUMS` in place (qe_nv_launch.py:558-566). A failure during reseal can destroy the pre-run sums, even though retain rolls back the copied outputs (qe_nv_retain.py:140-143).
  - Retain does not consult the ledger exit code. C1 leaves that to Tier H lock writing, and F5 to launch.
  - Retain seals every file in the directory, including stray ones (C1 step 3 allows this).
- **N6 (low, governance) Deviation records are missing, and the capability docs are out of sync.**
  - The 13 v1.1 deviations exist only in a past agent report. The pending Tier R review and revision 13 (deviations 8 and 9) need them in the repo.
  - course_of_action.md (2026-12-10; "301 passed"; :90 stale), next_steps.md (2026-12-10; cites revision 9), module_inventory.md (`SCHEMA_VERSION = 2`; no new modules or `retain`), and README, compatibility.md and provenance_and_limitations.md (no mention of `zfs_D_ss` or schema v3) all trail the code. This breaks the sync rule in course_of_action.md:119-122.
  - Not checked: `docs/manual/`, which another agent was editing during this review.
- **N7 (low) The package boundary is drifting.** `gipaw_parse` and `qe_scf_xml` are generic QE parsers but live beside the NV harness, and neither is used by `QEBackend.parse_outputs`. Splitting `dft_backends/qe_parsers` (generic) from `pilots/nv` (study harness) is still the cheaper move now, before the PyZFS modules (M6b) add more.
- **N8 (low) Some provenance is hard-coded.**
  - The builder writes `"codes": "pw.x 7.6; gipaw.x 7.6; ..."` as a literal (qe_nv_records.py:776), not read from the retained outputs or pins.
  - `functional` and `supercell` are literals as well.

  These are acceptable for one pilot, but an E25-style check against the retained logs would be stronger.

## 6. Observations for the pending v1.1 Tier R review (not verdicts)

- **Deviations 8 and 11 (run selection).** `_primary` matches `stage == "S4.n4"` or `startswith("S4.n4.")`, so restarts count as primary candidates. It also silently skips cited runs it cannot locate (qe_nv_records.py:544-566). Check this against C3/C4 and the "highest restart" rule of contract v0.2.1.
- **Deviation 9 (S7b zero strain).** Zero strain means an n = 4 entry whose run name does not match `(?:^|_)eps(xx|...)[pm]` (qe_nv_records.py:95, :717-729). The definition belongs in revision 13.
- **Deviations 4 and 5 (`DssResult`/E22).** The bounds are trace ≤ 2 × floor and antisymmetric part ≤ 1 × floor, each plus 1e-12 slack, and the axis check requires |cos| ≥ 0.99 (qe_nv_records.py:89-92, :425-449). The floor comes from evidence that does not exist yet.
- **E09 at 1e-6 Å.** Tested only on the GP-02 `pw.xml`. The 511-atom case and QE 7.6's internal bohr constant vs `BOHR_TO_ANGSTROM = 0.529177210903` were **not verified** here.
- **Predictor gating scope.** Deviation 1 keeps `zfs_D_matrix`, hyperfine and EFG always-output. See N2 for the rule itself.

## 7. Recommended next phase

1. **Run the pending Tier R review of v1.1 F/G/M6a** (non-Sonnet). Before it starts, persist deviations 1-13 into HANDOFFS.md (N6).
2. **Draft protocol revision 13 (Tier H).** It should cover:
   - the launch rulings and Z1-Z4;
   - C1, C2 and C6;
   - deviations 8 and 9;
   - the Tier H record for NC UPFs in D-SCF only (Z1).

   Then a Tier R check of the text.
3. **Tier M bundle after revision 13.** It should include:
   - the launch work: F1, F2, F5, F6, F7, F4, F8-F12 and F14;
   - the F3/Q12-A interim now, ahead of the rest (N3, a small change);
   - the item 7 summarizer: relaxed geometry and the real S7 report (N4);
   - an atomic reseal (N5);
   - wiring `mass_numbers` through the dataset, plus the end-to-end test (N1);
   - gating on fitted scales or label counts (N2).
4. **Sync the docs** (N6, F7): the D6 role text in course_of_action.md; refresh next_steps.md and module_inventory.md; mention schema v3 and `zfs_D_ss` in the README and compatibility docs.
5. **M6b when the owner answers** the PyZFS source questions (Z2-Z4 prerequisites).
6. **Commit at a green point**, preferably after step 1, so the reviewed state is pinned.
7. **Hold F6, F8, F9 and F10** until the pilot has a real run. Reconsider F10 (with N7) before M6b adds modules.

## 8. Not verified in this review

- The content of individual new tests (counts only), including the R-TM-2 Hamiltonian test.
- The real 511-atom E09 behaviour.
- Whether `docs/manual/` is in sync.
- The runtime behaviour behind N2 (inferred from reading).
- Line numbers for `qe_nv_launch.py:113-137, :301-305`, which are quoted from the sixth-tranche review. That file is unchanged, but those lines were not re-read.
