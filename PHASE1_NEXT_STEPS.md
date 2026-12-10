# Phase 1 Completion Plan

> Historical plan notice (2026-12-10): this detailed inventory is not the
> current task queue. Use [HANDOFFS.md](HANDOFFS.md) for reconciled status,
> [docs/next_steps.md](docs/next_steps.md) for actionable work, and
> [docs/course_of_action.md](docs/course_of_action.md) for the dependency and
> release boundary. Historical step ordering and completion counts below may
> be stale.

## 1. Purpose and phase boundary

This document turns the current repository state into a sequenced plan for
finishing Phase 1. It reconciles:

- `HANDOFFS.md`;
- `AI_AGENT_IMPLEMENTATION_PLAN.md`;
- `Spin Defect Parameter Predictor Implementation Plan (1).md`; and
- `docs/dft_comparison.md`; and
- `docs/pipeline_spec.md`; and
- the executable repository state on 2026-12-01.

Phase 1 has two completion gates:

1. **Software/integration gate:** the package installs in a clean CPU
   environment and the complete path is testable offline.
2. **Scientific Phase-1 model gate:** the package has generated or imported
   reviewed low/high-fidelity labels for well-defined defect supercells and has
   produced a trained, checkpointed model/ensemble suitable for geometry-only
   and paired-prior inference.

The full Phase-1 path is therefore

```text
reviewed host and defect recipe
  -> Stage 1 rough DFT and Stage 3 guarded proper-DFT fallback
  -> canonical record
  -> graph and optional priors
  -> model
  -> training and resumable checkpoint
  -> inference and calibrated dry-run decision
  -> MolSpin-compatible value export
```

The synthetic CPU pipeline remains mandatory for development and CI, but it is
not a substitute for this real-data scientific gate. Real DFT is deliberately
excluded from ordinary unit tests; it is required in the separately controlled
`live`/campaign phase.

Under the PDF-derived plan, **coarse PBE/BP86 DFT and the specified paired
HSE06/B3LYP calibration workflow belong to Phase 1** for established hosts:
diamond, 4H-SiC, monolayer hBN, and MgO. Production active-learning acquisition,
autonomous de novo structure discovery, and AIMD sampling remain Phase 2. A
software scaffold without real Stage 1B data and a trained model is therefore
not complete Phase 1.

## 2. Current position

### Completed or substantially complete

| Work package | Current assessment |
| --- | --- |
| T0 | Packaging, dependency groups, and CPU/offline test strategy exist. |
| T1 | Schema v2, validation, masks, units, provenance, deterministic IDs, and HDF5 conversion exist. |
| T2 | Tensor physics, isotope data, MolSpin tensor helpers, and source-unit helpers exist and have focused tests. |
| T3 | VASP/ORCA backend scaffolding, cluster carving, defect recipes, and strain generation exist, but parser production coverage is conditional. |
| T4 | Versioned HDF5 storage, leakage-safe split manifests, caching, dataset conversion, and collation exist. |
| T5 | Periodic/cluster graphs, translations, image shifts, and atom embeddings exist. |
| T6 | Equivariant backbone, prior fusion, constrained output heads, and predictor assembly exist. |
| T7 | Offline QPOD, ADAQ, and JARVIS-EFG ingestors exist. Materials Project remains explicitly deferred. |
| T8 | Masked losses, train-only scaling, curriculum, checkpointing, metrics, and ensemble training exist. |
| T9 | Checkpoint-bundle inference, isotope-aware physical values, artifacts, CLI, and MolSpin-compatible value export exist. |
| T10 | Structure-provider interfaces, recipe adapter, synthetic lifecycle, calibration plumbing, policy questionnaire, and optional PyCCE/QuTiP value contracts exist. Calibration and orchestration are intentionally disconnected; no downstream simulation is executed. |
| T11 | The synthetic end-to-end dataset, dry-run CLI, clean-package checks, compatibility table, provenance inventory, and release limitations exist. The independent Tier H/R offline review is complete; scientific Phase-1 acceptance remains open. |

### Latest offline verification

On 2026-12-03 in the configured Python 3.14 environment:

- Full test suite: **259 passed**.
- Ruff: **all checks passed**.
- Python compilation and `git diff --check`: passed.
- Wheel and source distribution builds completed; the wheel contains the
  spin-dynamics module and the source distribution excludes bytecode caches
  while retaining provenance documentation.
- `spinham-ml calibration-policy`: **106 unanswered values** (questionnaire
  version 2), including the required approval state.
- The WP7/WP8 handoff records Tier H semantics sign-off for the value-export
  contracts and Tier R acceptance of the offline software gate.
- Hosted CI for checkpoint `9706f0f` passed the Python 3.10/3.14, model,
  integration, packaging, lint, and compilation jobs.

### Remaining blockers

1. The calibration questionnaire is awaiting 106 Tier-H/owner answers.
2. No real high-fidelity held-out calibration labels are established.
3. The T3 parser corpus contains representative fixtures, not complete
   retained outputs from multiple real VASP/ORCA releases.
4. The current `spinham_ml` VASP backend supports hyperfine and EFG only, and
   the current ORCA backend supports EFG only. These are implementation-scope
   limitations, not software limitations: VASP provides a spin-spin ZFS
   calculation through `LDMATRIX`, while ORCA provides hyperfine and ZFS through
   its `%eprnmr` functionality. VASP ZFS and ORCA ZFS/hyperfine must either be
   implemented and validated in this backend or be removed from the Phase-1
   backend claim by an explicit reviewed scope change.
5. Structure equivalence is exact and atom-order-sensitive. `defect_center` is
   included in the deduplication key, retries are finite and cooldown-gated,
   and the orchestrator only accepts synthetic high-fidelity records.
6. PyCCE/QuTiP contracts export values only; neither Hamiltonian construction
   nor simulation execution has been validated in either downstream package.
7. All four host configuration files are placeholders.
8. Isotope/mass-number identity is not stored in `SpinHamRecord`; it is supplied
   separately during inference. This blocks isotope-aware conversion of QPOD
   physical hyperfine eigenvalues.
9. No reviewed production DFT calculation protocol, completed Phase-1 paired
    supercell corpus, or trained real-data Stage 1A/1B ensemble exists yet.
10. The common `data/dft_orchestrator.py` and `data/parsers.py` described by the
    production specification do not exist. QE has a blocked preparation
    module but no target parser; GPAW is not registered, and VASP/ORCA guards
    remain narrower than the full specification.

## 3. Dependency and execution order

The critical path is:

```text
1. Freeze and audit current state
   |
   +--> 2. Resolve backend/parser scope
   |       -> 3. Install/access DFT, validate parsers, and run pilot
   |             calculations on named host/defect supercells
   |       -> 5. Generate the real Phase-1 paired DFT corpus and split it
   |
   +--> 4. Approve calibration and OOD policy
           -> 5. Freeze held-out calibration labels from the real corpus
           -> 6. Integrate calibration with offline orchestration
   |
   +--> 7. Approve structure identity and atom mapping
           -> 8. Harden offline orchestration
   |
   +--> 9. Add synthetic end-to-end fixture and generator
           -> 10. Add dry-run CLI pipeline
           -> 11. Train the actual Stage 1A/1B/1C Phase-1 model and ensemble
   |
   +--> 12. Complete release documentation, CI, clean install, and audit
           -> 13. Independent final review and Phase-1 acceptance
```

Work in steps 2-4 and 7 can proceed in parallel. DFT installation/access begins
after Step 2 fixes the supported target matrix and calculation protocol; it is
not acceptable to launch arbitrary default calculations before that review.
T11 integration should retain a synthetic fast path, but final acceptance also
requires the real-data model campaign described in Step 14.

## 4. Detailed next steps

### Step 1 — Freeze and audit the current implementation

**Owner/tier:** Tier M, followed by a Tier M/R audit.

**Why:** The implementation is almost entirely uncommitted, and the handoffs are
newer than the Git history. A reproducible Phase-1 baseline must be anchored to
an exact commit.

**Actions:**

1. Review the complete uncommitted diff for accidental generated files,
   credentials, large binaries, and unrelated edits.
2. Re-run the full CPU suite, lint, compile checks, and a package build from the
   reviewed tree.
3. Confirm that the retained test fixtures are redistributable and record their
   provenance and transformation history.
4. Create a focused commit series or a single reviewed baseline commit that
   includes source, tests, fixtures, and handoffs. Do not silently discard the
   existing work.
5. Tag the baseline or record its exact commit in the eventual release report.

**Acceptance criteria:**

- `git diff --check`, lint, full tests, package build, and editable install pass.
- No generated cache, credential, or unexplained binary is included.
- Every handoff-referenced file exists in the committed baseline.
- A clean checkout at the baseline commit can reproduce the test result.

### Step 2 — Decide and document the Phase-1 DFT backend scope

**Owner/tier:** Tier H for scientific scope, Tier M for implementation changes.

**Status (2026-12-04):** The owner ratified
[DFT-PROTOCOL-DECISION-v0.3](docs/backend_protocol_decision.md). QE is the
primary periodic route, ORCA is the restricted second cluster route, and VASP
is deferred. Offline M-1 to M-8 implementation defines evidence levels, strict
profiles and resolution, fail-closed production manifests, non-production
markers, Cartesian ZFS helpers, and the explicit TR-04 regime guard. This
software does **not** authorize or evidence a production capability.

The PDF-derived [ORCA SO-ZFS escalation proposal](docs/ORCA%20Spin-Orbit%20Escalation%20Rules.md)
collects candidate physics-regime triggers, cluster preparation, tensor handling,
and provenance rules. It is design input for this decision, not an approved
protocol or evidence that these routes are currently implemented.

The [unified DFT setup and backend-routing specification](docs/Unified%20DFT%20Setup-Add-On%20Orchestration%20and%20Backend%20Routing%20Specification.md)
transcribes candidate executable-resolution precedence, QE pseudopotential and
add-on setup, backend routing, dataset ingestion, and unit/export contracts.
It is a design reference, not a current capability or approved calculation
protocol. The current capability ledger and approved decisions take precedence.

**Ratified v0.3 scope and remaining owner-data work:**

Use the following reviewed matrix:

| Backend | Software capability | Current `spinham_ml` status |
| --- | --- | --- |
| VASP ZFS | `D_SS` only in eligible collinear states. | Unsupported; VASP is deferred |
| VASP hyperfine | `LHYPERFINE`. | Fixture-conditioned; deferred |
| VASP EFG | `LEFG`. | Fixture-conditioned; deferred |
| ORCA ZFS | Candidate DSO/multireference route. | Unsupported; parser out of first wave |
| ORCA hyperfine | Restricted cluster candidate. | Unsupported |
| ORCA EFG | Restricted `%eprnmr` cluster route. | Fixture-conditioned |
| QE ZFS (`D_SS`) | Primary periodic PyZFS route. | `prepared_unsupported` |
| QE hyperfine | Primary periodic GIPAW route. | `prepared_unsupported` |
| QE EFG | Primary periodic GIPAW route. | `prepared_unsupported` |

The v0.3 route order is binding; the owner must now fill only the listed data
slots before a pilot request can be prepared:

| Regime | Preferred rough route | Preferred proper route |
| --- | --- | --- |
| Light-element periodic ZFS/hyperfine/EFG | Approved QE 7.6 `pw.x` profile | Reviewed QE-GIPAW/PyZFS pilot after owner data |
| Spin-strain/spin-stress | QE periodic relaxation | Reviewed periodic strained targets only |
| Heavy-atom/strong-SOC ZFS or orbital hyperfine | Out of production scope until TR-04 review | Approved ORCA route only after a separate method decision |
| Excited-state/multireference case | Symmetry-broken PBE prior | ORCA CASSCF/NEVPT2 on a reviewed cluster/QMMM model |
| Core-property benchmark | VASP PBE | WIEN2k/Elk, CASTEP, or reviewed ORCA core-property calculation |

The remaining owner slots are ED-02 add-ons/builds, QE-01 UPFs, QE-04
calculation settings, TR-06 regimes, TM-11 strain data, and UN-03
unit/sign/component conventions. At the time this historical plan was written,
`gipaw.x` and PyZFS were absent. Later external builds and the scoped GP-02
smoke are recorded in [HANDOFFS.md](HANDOFFS.md); no QE production parser or
label is accepted by that smoke.

Official capability references:

- [VASP `LDMATRIX` (zero-field splitting)](https://vasp.at/wiki/index.php/LDMATRIX):
  computes the spin-spin ZFS matrix and writes it in MHz to `OUTCAR`; it is
  documented for collinear `ISPIN = 2` calculations and cannot be combined
  with noncollinear magnetic calculations. This is not, by itself, a complete
  spin-orbit-plus-spin-spin ZFS implementation.
- [VASP `LHYPERFINE`](https://vasp.at/wiki/index.php/LHYPERFINE): hyperfine
  tensors are computed in spin-polarized calculations and printed in MHz.
- [VASP `LEFG`](https://vasp.at/wiki/index.php/LEFG): full EFG tensors and
  principal values are printed in V/Angstrom².
- [ORCA EPR parameters](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/epr.html):
  documents the `%eprnmr` spin Hamiltonian, hyperfine coupling, and
  zero-field-splitting calculations, including method-specific limitations.
- [ORCA NMR/EPR magnetic-property keywords](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/nmr.html#eprnmr-keywords-for-magnetic-properties):
  documents the `%eprnmr` nucleus/property selection used for hyperfine and
  electric-field-gradient requests.

Unsupported operations continue to fail clearly. VASP re-entry and ORCA
hyperfine/ZFS work require a later versioned owner amendment and evidence.

For SO-ZFS specifically, the decision must state whether and how to bypass
Stage 2 on heavy-atom, transition-metal/rare-earth, orbital-degeneracy, or
multireference regimes. Do not use low ensemble variance to infer that a
spin-spin-only model covers `D_SO`. Choose whether the approved Stage 3 route is
ORCA, a separately validated SO-capable periodic implementation, or an
explicitly limited result. The source proposal's element/spin heuristics and
benchmark values are unapproved until reviewed.

**Implementation points:**

1. Define the exact output blocks and units for each accepted combination.
2. Define target-specific spin, charge, basis, method, and convergence
   requirements.
3. Define atom-order mapping, including ORCA caps, symmetric tensor component
   order, and duplicate output blocks.
4. Review the VASP contact/core/dipolar summation and ORCA ZFS/hyperfine
   convention against official or retained calculation evidence.
5. Update backend capability declarations, configuration validation, README,
   model/data compatibility table, and release notes.
6. Keep the typed routing contract and common parser boundary fail closed.
   GPAW remains unavailable. For QE, inventory and pin the complete task
   toolchain: `pw.x`, a compatible
   `gipaw.x`, the exact PyZFS version and wavefunction conversion/interface
   requirements, reviewed pseudopotentials, MPI and runtime/build
   dependencies, scheduler integration, plus ASE/pymatgen workflow support.
   Add parsers, input generators, guards, and retained real-output fixtures for
   relaxation/SCF, GIPAW hyperfine and EFG, and PyZFS DSS; do not imply support
   for DSO or unvalidated core corrections.
   If executable discovery is in scope, decide whether to adopt the proposed
   six-tier precedence (explicit binary, prefix, site profile, environment,
   optional module, `PATH`), record backend-specific executable names and
   environment keys, and require executable pre-flight checks and structured
   missing-backend diagnostics. Keep VASP available through an explicit path
   even if it is absent from the module tree.
7. Encode the VASP and ORCA pre-submission guards in
   `docs/pipeline_spec.md`; a conflicting tag combination, missing target block,
   SCF failure, or spin collapse must fail before a record is appended.
8. Treat the [ORCA SO-ZFS proposal](docs/ORCA%20Spin-Orbit%20Escalation%20Rules.md)
   as a candidate protocol only. Approve its trigger matrix, method and
   geometry/embedding choices, tensor combination and unit rules, provenance,
   and failure behavior before implementing or claiming SO-ZFS routing.
9. Review the proposed QE UPF families, cutoff ratios, HSE setup, PyZFS/GIPAW
   capabilities, and unit/export conversions against approved software
   versions, retained outputs, and independent references. Do not use the
   converted specification alone to approve any of these scientific settings.

**Acceptance criteria:**

- There is no ambiguity between a supported and merely prepared target.
- Every backend exposes a programmatic capability list.
- Unsupported target requests fail before writing a misleading calculation.
- The backend scope in code, tests, and all three planning documents agrees.

### Step 3 — Build and validate the real parser corpus

**Owner/tier:** Tier M integration, Tier H parser review, Tier R independent
verification.

**Why:** This closes the open T3 production-parser gate. Representative snippets
do not prove version-specific block layouts, repeated output sections, atom
ordering, or principal-value semantics.

**Required inputs:**

- Access to the approved VASP and/or ORCA installation(s), licenses, and
  scheduler resources, or a retained-output handoff from an authorized
  installation.
- At least two complete retained VASP `OUTCAR` files from distinct software
  versions or materially different output variants.
- At least two complete retained ORCA `orca.out` files from distinct software
  versions or materially different output variants.
- The input metadata and atom mapping for every retained output.
- Independently calculated or independently reviewed expected tensors for each
  requested target.
- A provenance/licensing statement for every fixture.

**Actions:**

1. Store fixtures in versioned, source-labelled test directories rather than as
   ad hoc root files.
2. Install/access DFT only after Step 2 approves the backend/target matrix,
   calculation settings, and authorization boundary. Record executable
   version, pseudopotential/basis set, functional, and scheduler environment.
3. Run a named pilot calculation for each required host/backend/target
   combination and inspect it manually before scaling to a campaign.
4. Add a manifest recording software version, functional, basis, target,
   structure mapping, source atom count, expected unit, and expected tensor.
5. Test full-file parsing, malformed variants, repeated blocks, absent targets,
   nonfinite values, atom-index errors, and duplicate records.
6. Test VASP species reordering and `NGYROMAG` lookup on complete files.
7. Test ORCA cluster/source mapping, hydrogen caps, repeated nucleus sections,
   and physical-vs-nuclear-decoupled hyperfine convention where applicable.
8. Add guard tests for VASP `LDMATRIX`/noncollinear and SOC conflicts, explicit
   HSE06 `HFSCREEN`/`AEXX`, hyperfine core-polarization assembly, raw EFG matrix
   axis sorting, ORCA `ssandso`/core-basis requirements, and requested property
   blocks that are absent despite successful SCF completion.
9. Remove any parser assumptions that are valid only for the synthetic
   snippets.
10. Mark live/external calculations separately; the standard fixture corpus must
   remain network-free.

**Acceptance criteria:**

- Every retained file parses to the expected canonical arrays within an explicit
  tolerance.
- The corpus covers at least the two output variants required for each backend.
- Tier H and a different Tier R reviewer sign off on the format interpretations.
- At least one controlled pilot for each required Phase-1 calculation class
  has been prepared, completed, parsed, and independently checked.
- The parser gate is recorded as closed in `HANDOFFS.md`.

### Step 4 — Complete and approve the calibration policy

**Owner/tier:** Owner + Tier H, with Tier R policy review if values change the
accepted fallback interpretation.

**Why:** The current calibrator is correct plumbing but is unusable for
production decisions until all scientific inputs are supplied.

**Actions:**

1. Fill all 106 unresolved paths reported by:

   ```bash
   spinham-ml calibration-policy \
     --config configs/calibration_policy_questionnaire.yaml
   ```

2. For ZFS and spin strain, confirm that the Cartesian Frobenius norm is the
   intended record-level score.
3. For hyperfine and EFG, approve the maximum-over-valid-labelled-atoms rule and
   the required atom-count/domain strata.
4. Set target- and mode-specific `alpha`, physical-unit spread floor, minimum
   sample count, physical error tolerance, stratum mapping, supported strata,
   and deterministic OOD/support rule.
5. Decide whether one policy is sufficient or host/fidelity/source/atom-count
   subpolicies are required.
6. Confirm the accepted conformal guarantee: marginal population coverage, not
   conditional recall among above-tolerance errors.
7. Record the approver, review model/tier, policy version, date, rationale, and
   evidence supporting each nontrivial choice.
8. Change `review_status.value` to `approved` only after the complete
   questionnaire passes validation.

**Acceptance criteria:**

- The calibration-policy CLI exits successfully and `load_calibration_policy`
  returns all eight target/mode policies.
- The questionnaire cannot be used while any required field is missing.
- The policy is versioned and bound to schema, units, target reductions, model
  fingerprint requirements, and inference modes.
- No unresolved value is represented as a code default.

### Step 5 — Generate the real Phase-1 corpus and freeze held-out calibration data

**Owner/tier:** Tier H for population and split design; Tier M for data
engineering.

**Why:** Phase 1 is not merely a software scaffold. The source plan requires
real doped/defective supercells with low- and high-fidelity paired labels and a
separately sampled calibration/test population.

**Actions:**

1. Replace the four pending host placeholders with reviewed pristine structures.
2. Approve the explicit defect recipe matrix: substitutions, vacancies,
   complexes, charge states, spin multiplicities, and nearby nuclei.
3. Generate the Phase-1 structures across the four established hosts using
   deterministic recipes and persistent structure-group IDs.
4. Run reviewed coarse PBE/BP86 calculations to provide low-fidelity priors.
5. Run the selected HSE06/B3LYP paired calculations for the approved
   high-fidelity subset, including all four target classes where supported.
6. Run the reviewed relaxed-ion Voigt-strain subset required for spin-strain
   labels. Do not substitute clamped-ion or elasticity-only labels without a
   separately approved mapping.
7. Size the campaign from the approved source-plan range—approximately
   400-800 doped supercells plus about 60 core relaxed-strain defects—or record
   a Tier-H-approved reduced pilot scope and its statistical limitations.
8. Append only successfully parsed and validated records; retain failed
   calculations as operational provenance, never as training labels.
9. Define which VASP/ORCA labels are exchangeable with the intended calibration
   population.
10. Exclude active-learning-acquired labels from calibration, policy-selection,
   early-stopping, and final-test splits.
11. Group by calculation family so low/high pairs, strain siblings, AIMD
   snapshots, and related structures cannot cross split boundaries.
12. Keep geometry-only and prior-assisted predictions separate.
13. Fit each policy stratum only when its approved sample minimum is satisfied.
14. Retain the full prediction members, target, masks, metadata, member count,
   model fingerprint, schema version, and code/config hashes.
15. Add a reproducible report for achieved finite-sample quantiles, empirical
   coverage, unsupported strata, and per-stratum sample counts.
16. Define invalidation rules for a model update, schema update, target-unit
   change, isotope-table change, or fine-tune.

**Phase-1 substitute:**

Before real labels exist, generate a deterministic synthetic residual corpus
solely to test the plumbing. Such a corpus may validate serialization and
decision logic, but it must never be labelled as scientific calibration.

**Acceptance criteria:**

- Synthetic end-to-end calibration tests pass without external data.
- Real high-fidelity labels and the intended coarse-DFT priors are retained with
  complete job/config/parser provenance.
- Production calibration cannot be fitted until the reviewed real dataset and
  approved policy are supplied.
- A production artifact identifies every split, source label, target/mode, and
  model fingerprint it depends on.

### Step 6 — Integrate calibration decisions with the offline orchestrator

**Owner/tier:** Tier M, with Tier H/R review of decision semantics.

**Why:** Calibration exists, but the active-learning orchestrator currently
accepts only a Boolean `SimulatedDecision`.

**Actions:**

1. Introduce a typed decision provider with three distinct outcomes:
   `calibrated_accept`, `calibrated_trigger`, and `human_review`.
2. Bind decisions to target, inference mode, model/checkpoint fingerprint,
   calibration artifact, stratum, tolerance, and OOD result.
3. Keep direct or Boolean decisions confined to tests and dry-run fixtures;
   mark them explicitly as uncalibrated.
4. Persist the full decision reason in the job database before any side effect.
5. Require a calibrated trigger before the offline planner may create a job.
6. Route unsupported strata to human review with an inspectable reason; never
   silently accept or drop them.
7. Persist invalidated or stale artifacts as review outcomes.
8. Add a dry-run path that performs inference, policy selection, and planning
   without submitting anything.
9. Preserve separate persisted trigger reasons for calibrated uncertainty,
   rough-DFT/SCF or spin-collapse failure, and physics-regime/backend
   incompatibility. The latter two are operational/scientific routing triggers,
   not substitutes for calibration.
10. Route through the reviewed backend capability matrix; `human_review` is
    required when no approved target/backend/provider combination exists.

**Acceptance criteria:**

- An above-tolerance calibrated bound creates one planned job.
- An in-tolerance bound creates no job.
- Unsupported or stale calibration creates `human_review`, never a submission.
- A raw ensemble standard deviation cannot enter the production decision API.
- Tests demonstrate that policy/artifact mismatch fails closed.

### Step 7 — Approve canonical structure equivalence and atom mapping

**Owner/tier:** Tier H for physical equivalence, Tier M for canonicalization.

**Why:** Current exact deduplication misses translations, rotations, periodic
rewrapping, and atom permutations. It also includes `defect_center`, even though
that field is a graph feature rather than necessarily a new physical
calculation.

**Decisions required:**

- Periodic rewrapping and lattice-frame treatment;
- translation and rigid-rotation invariance;
- atom permutation handling for equivalent species;
- cluster versus periodic equivalence;
- numerical position/cell tolerances;
- charge/spin-state identity;
- treatment of defect center and provenance-only fields;
- how to preserve a source-to-canonical atom map for tensor labels.

**Actions:**

1. Define a canonical geometric representation and a documented invariant
   fingerprint. The offline pre-approval matrix is recorded in
   `docs/structure_equivalence_decision_table.md`; its current conservative
   behavior and Tier-H decisions remain open.
2. Keep an explicit atom permutation/rewrapping map so output tensors can be
   mapped back to canonical source atoms.
3. Add adversarial equivalence tests: translated, rotated, rewrapped, permuted,
   near-tolerance, symmetry-equivalent, and genuinely distinct structures.
4. Revisit `RecordStore` deduplication and active-learning job deduplication so
   they use the same approved semantics.
5. Document cases that intentionally remain order-sensitive.

**Acceptance criteria:**

- Physically equivalent approved cases deduplicate to one job.
- Physically distinct cases cannot collide within tested tolerances.
- Atom-local predictions and labels remain in an auditable atom order.
- The deduplication method is stable across platforms and process runs.

### Step 8 — Harden the offline job lifecycle

**Owner/tier:** Tier M, followed by Tier R.

**Why:** The lifecycle now handles the main happy path and major crash cases,
but several explicitly documented risks remain.

**Actions:**

1. Add a reviewed maximum retry policy, backoff/cooldown metadata, and terminal
   failure behavior.
2. Persist decision, calibration, executor, parser, target, and policy
   fingerprints in the job store.
3. Make idempotency a tested provider contract, including repeated submit,
   parse, append, and fine-tune after process interruption.
4. Decide and implement the external-writer policy:
   - reject concurrent writers explicitly; or
   - provide an enforced lock/transaction coordination mechanism.
5. Generalize accepted result sources from synthetic-only to explicitly
   registered VASP/ORCA providers only after the real parser gate closes.
6. Require target-specific record validation and exact structure/atom mapping.
7. Add reconciliation for external jobs that exist in the provider but not in
   the local job database, and for local jobs whose external state is unknown.
8. Add bounded state-recovery and operator-inspection CLI commands.
9. Add corruption, stale-attempt, append-conflict, training-conflict, retry-limit,
   and repeated-side-effect tests.

**Acceptance criteria:**

- The T10 mocked gate passes without DFT or network access.
- Every transition records why it occurred and is restart-safe.
- No incomplete, failed, mismatched, duplicate-conflicting, or stale result can
  append or trigger fine-tuning.
- Production source classes remain disabled until their reviewed providers are
  selected.

### Step 9 — Complete schema and metadata decisions

**Owner/tier:** Tier H for scientific metadata, Tier M for migration.

**Why:** Several remaining risks are metadata problems rather than model
problems.

**Actions:**

1. Decide whether isotope identity belongs in `SpinHamRecord`.
   - The recommended complete solution is to store a per-atom authoritative
     mass number/isotope identifier, with zero/unknown represented explicitly
     and validation against atomic number.
2. If approved, define and test a schema-v3 migration from schema v2. Preserve
   backward compatibility only with explicit conversion.
3. Add host/domain and calculation-family fields if existing provenance strings
   are insufficient for approved leakage groups and calibration strata.
4. Decide whether defect-centerless bulk records remain valid for global heads.
   Preserve the existing `available_defect_center` mask unless a more
   restrictive rule is approved.
5. Reconcile model, dataset, checkpoint, artifact, storage, and cache versions
   after any schema migration.

**Acceptance criteria:**

- Inference and calibration do not require an unversioned sidecar isotope map
  to interpret a canonical record.
- Old records either migrate deterministically or are rejected with a precise
  version error.
- A compatibility test covers JSON, HDF5, dataset, checkpoint, and prediction
  artifacts across the approved migration path.

If the project elects not to store isotope identity in Phase 1, this must be
recorded as an explicit release limitation and QPOD physical hyperfine labels
must remain an isolated auxiliary task.

### Step 10 — Add Phase-2 interfaces without claiming production implementations

**Owner/tier:** Tier M, Tier H for adapter semantics.

**Why:** T10 requires `spin_dynamics.py` and optional PyCCE/QuTiP adapters to
remain value-only until their unit and Hamiltonian semantics are explicitly
reviewed and accepted.

**Actions:**

1. Add `spinham_ml/export/spin_dynamics.py`.
2. Define typed, versioned `PyCCE` and `QuTiP` adapter interfaces.
3. Use reviewed upstream fixtures to test units, spin/tensor ordering, isotope
   identity, and partial-availability behavior.
4. Keep adapters optional and dependency-gated.
5. Reject unsupported isotope, spin, Hamiltonian-term, or ordering conventions
   rather than silently omitting them.
6. Add a capability/disclaimer report that distinguishes adapter value output
   from a runnable downstream simulation.
7. Leave de novo discovery and AIMD provider protocols as typed extension points
   unless reviewed concrete implementations are in Phase-1 scope.

**Acceptance criteria:**

- The project can export values to the minimum reviewed interfaces or clearly
  report unsupported capabilities.
- No test imports PyCCE/QuTiP when optional dependencies are absent.
- No documentation claims a runnable spin-dynamics simulation unless it has
  actually been executed and validated.

### Step 11 — Replace placeholder host inputs

**Owner/tier:** Domain owner + Tier H, Tier M for loaders/tests.

**Why:** Diamond, 4H-SiC, hBN, and MgO configuration files currently contain no
structure path or validated source.

**Actions:**

1. Provide a reviewed pristine structure file or stable loader for each host.
2. Record lattice, source, source checksum, relaxed state, pseudopotential or
   method assumptions, and allowed charge/spin/defect recipes.
3. Add licensed and redistributable small fixture subsets for tests; keep large
   host structures or proprietary files outside the package if necessary.
4. Add loaders that validate periodicity, atomic numbers, finite geometry, and
   defect-center policy.
5. Ensure host names are metadata/configuration, not hard-coded branches in the
   model graph or embeddings.

**Acceptance criteria:**

- No Phase-1 host config contains `structure_source: pending`.
- Each host has either a tested local structure or an explicit supported external
  loader with a deterministic checksum/provenance contract.
- Host configuration is absent from the core model's atom-to-prediction logic.

### Step 12 — Add the synthetic end-to-end dataset generator

**Owner/tier:** Tier M.

**Why:** T11 explicitly requires an end-to-end CPU fixture independent of DFT
and network data.

**Actions:**

1. Add a small deterministic generator that creates:
   - periodic and cluster records;
   - every canonical target across multiple label/mask combinations;
   - geometry-only and paired-prior examples;
   - partial atom labels;
   - multiple calculation families for split-leakage testing;
   - low and high fidelity records.
2. Generate physically constrained analytical tensors. ZFS and EFG must be
   symmetric/traceless; spin strain must satisfy the approved pair symmetries
   and first-pair trace.
3. Provide fixed seeds and manifests.
4. Store a compact committed HDF5 or generate an equivalent fixture at test
   time; do not make the full suite depend on a generated large dataset.
5. Add tests that take the same records through storage, graphing, collation,
   training, checkpoint resume, inference, calibration dry run, and export.

**Acceptance criteria:**

- The synthetic dataset is reproducible byte-for-byte or tensor-for-tensor.
- It covers all four targets and both model inference modes.
- A full CPU end-to-end test completes without external services.

### Step 13 — Add the command-line dry-run pipeline

**Owner/tier:** Tier M.

**Why:** T11 requires one documented command for
`structure -> graph -> optional prior -> model -> prediction -> export`.

**Actions:**

1. Add `spinham-ml dry-run` or an equivalent reviewed subcommand.
2. Accept either:
   - a canonical record JSON/HDF5 store plus record ID; or
   - a validated synthetic structure generated by Step 12.
3. Validate config, schema, graph config, checkpoint, target scales, isotope
   metadata, and optional calibration artifact together.
4. Support geometry-only and prior-assisted modes explicitly.
5. Emit an immutable prediction artifact, MolSpin-compatible values, and a
   decision report that defaults to no side effects.
6. Include `--calibration` only for a matching approved artifact; otherwise
   label the run uncalibrated and do not permit job planning.
7. Provide `--plan-job` as an offline planning mode with fake providers only.

**Acceptance criteria:**

- One README command reproduces the full offline path from the committed
  synthetic fixture.
- No network, scheduler, VASP, ORCA, or live spin-dynamics call is made.
- Outputs contain hashes/versions sufficient to reproduce the exact run.

### Step 14 — Train the Phase-1 model and ensemble on the real corpus

**Owner/tier:** Tier M, Tier H/R review of reported metrics.

**Why:** Unit and synthetic smoke tests prove software behavior but do not
produce the completed ML model required by the original Phase-1 plan.

**Actions:**

1. Retain a tiny synthetic model-training example for deterministic CI.
2. Train Stage 1A on the approved open-database pretraining corpus, using
   geometry-only supervision and leakage-safe grouped splits.
3. Fine-tune Stage 1B on the paired coarse/high-fidelity VASP/ORCA corpus with
   residual learning and record-level modality dropout.
4. Evaluate every target on the frozen real held-out set in physical units and
   separately by source, host, fidelity, atom-count stratum, and inference mode.
5. Train Stage 1C's four independent seeds and package the ensemble.
6. Refit the approved calibration policy on the frozen held-out calibration
   population after the final model/ensemble state is selected.
7. Save, resume, and continue training from checkpoints; verify checkpoint
   reconstruction and strict compatibility.
8. Run inference in geometry-only and prior-assisted modes.
9. Export prediction artifacts and MolSpin-compatible values for held-out
   examples.
10. Record model/config/schema/loss/target-scale/checkpoint/calibration versions
    and hashes, together with dataset and split manifests.
11. Publish model cards with training scope, hosts, defect classes, target
    coverage, metrics, known failure regimes, and unsupported extrapolations.

**Acceptance criteria:**

- The synthetic example completes on CPU within a documented time/memory budget.
- The real Stage 1A/1B/1C training campaign is reproducible from recorded
  manifests and approved compute infrastructure.
- Held-out physical-unit metrics and calibration results are reported rather
  than represented only by synthetic smoke-test success.
- Resume produces a compatible continuation and does not silently reset state.
- Repeat inference is reproducible under the documented determinism policy.
- Synthetic and real-trained artifacts are explicitly distinguished.

### Step 15 — Add CI, clean-environment, and compatibility acceptance

**Owner/tier:** Tier M, Tier R for release acceptance.

**Actions:**

1. Split CI into:
   - `unit`: base dependencies only;
   - `model`: CPU PyTorch/e3nn/PyG;
   - `integration`: retained parser/storage/training fixtures;
   - `live`: opt-in network/DFT tests excluded from default CI.
2. Test the supported Python floor and upper bound, not only the current local
   Python version.
3. Build a wheel and source distribution.
4. Install each artifact into a clean environment with base, `ml`, and `dev`
   dependency combinations.
5. Confirm package data includes isotope configuration and any required host
   fixture metadata.
6. Run compile, lint, unit, model, and integration jobs separately.
7. Add a compatibility table for:
   - schema versions;
   - storage and cache versions;
   - checkpoint/model/loss versions;
   - calibration artifact version;
   - job-store version;
   - inference artifact version;
   - supported dependency ranges.
8. Add an explicit rejection test for every incompatible version.

**Acceptance criteria:**

- Fresh install and import work from built artifacts, not only editable source.
- Standard CI performs no network call and launches no DFT software.
- All mandatory equivalence, physics, parser-fixture, and end-to-end tests are
  required checks.
- Compatibility failures are explicit and user-actionable.

### Step 16 — Publish licensing, provenance, and limitations

**Owner/tier:** Tier M documentation, Tier H/R verification.

**Actions:**

1. Add one release-facing compatibility/limitations document or a dedicated
   README section.
2. List source terms and redistribution status for:
   - ADAQ data;
   - QPOD data;
   - JARVIS-EFG data;
   - Materials Project, if ever enabled;
   - isotope references;
   - VASP/ORCA fixtures;
   - host structure templates;
   - MolSpin/PyCCE/QuTiP interface references.
3. State package and data provenance separately; a BSD package license does not
   automatically grant rights to redistribute third-party data.
4. Record all deliberate scope restrictions:
   - unsupported backend targets;
   - deferred Materials Project ingestion;
   - optional downstream adapters;
   - synthetic-only orchestrator unless enabled through reviewed providers;
   - uncalibrated uncertainty until an approved artifact is loaded;
   - QPOD hyperfine convention limits;
   - absent live DFT/scheduler validation.
5. Reconcile `README.md`, `AI_AGENT_IMPLEMENTATION_PLAN.md`, the PDF-derived plan,
   and this document so they do not make contradictory completion claims.

**Acceptance criteria:**

- Every external fixture and dataset has a retention/provenance note.
- Every unresolved assumption is visible in release documentation.
- No provisional convention is described as production-validated.

### Step 17 — Final independent Phase-1 review

**Owner/tier:** Tier M integrates, Tier H verifies scientific behavior, and Tier R
performs an independent release review with a different model family when
possible.

**Review checklist:**

1. Clean install from wheel and source distribution.
2. Full default test matrix passes without network, GPU, or DFT.
3. Analytical tensor, unit, rotation, reflection, permutation, translation,
   batch-isolation, and atom-order tests pass at the approved thresholds.
4. Real VASP/ORCA fixtures parse to reviewed expected tensors.
5. Geometry-only and prior-assisted inference pass.
6. Checkpoint resume, ensemble reconstruction, and prediction artifacts are
   reproducible.
7. Approved calibration decisions, unsupported strata, and OOD cases fail or
   route as documented.
8. The offline lifecycle cannot append an invalid record or trigger on raw
   ensemble variance.
9. Documentation and capability metadata match code exactly.
10. All known limitations and post-Phase-1 dependencies are release-visible.

**Acceptance evidence:**

- Exact commit and tag;
- CI job links and retained logs;
- package artifacts and hashes;
- test/coverage report;
- compatibility table;
- T3 parser corpus manifest and sign-offs;
- calibration policy and synthetic integration evidence;
- independent Tier H/R review;
- updated final handoff with no hidden blocker.

## 5. Phase-1 Definition of Done

Phase 1 may be marked complete only when all of the following are true:

1. T0-T9 have no undocumented blocker.
2. T3 parser scope is explicit and every claimed parser target passes retained
   real-output fixtures and controlled pilot calculations. VASP/ORCA tag
   guards, units, atom mapping, and requested-block checks match the production
   specification.
3. Reviewed host supercells and defect recipes have produced a canonical
   Phase-1 corpus containing real coarse-DFT priors and paired high-fidelity
   labels for the supported targets.
4. Stage 1A, 1B, and 1C have produced real-data checkpoints, a four-member
   ensemble, held-out physical metrics, and an approved calibration artifact.
5. T10's offline plan/execute/parse/append/retrain workflow uses calibrated
   three-outcome decisions in the approved policy path, while real provider
   execution remains opt-in and separately authorized.
6. The calibration questionnaire values are approved, versioned, and fitted
   to the frozen real high-fidelity calibration population.
7. Structure identity and atom mapping have a reviewed implementation or are
   explicitly limited to exact ordered geometry.
8. T11's synthetic dataset, dry-run CLI, training example, clean install,
   compatibility table, provenance notes, independent offline review, and
   release limitations exist. The remaining evidence gate is the real-data
   scientific review.
9. A clean checkout passes the required CPU matrix and produces the documented
   synthetic prediction/export artifacts.
10. Independent Tier H and Tier R reviews are complete.
11. The final handoff distinguishes:
   - **Phase-1 complete**;
   - **production parser/data complete**; and
   - **live active learning enabled**.

Those are deliberately separate claims. Completion of Phase 1 must not imply
that arbitrary autonomous VASP/ORCA jobs, AIMD sampling, or live active learning
are authorized. It does imply that reviewed, manually authorized coarse and
paired high-fidelity DFT calculations on the defined Phase-1 host/defect corpus
have been completed and used to train/evaluate the delivered model. It also
does not imply support for every backend named in
`docs/dft_comparison.md`; QE-GIPAW, GPAW, WIEN2k, Elk, CP2K, FHI-aims, ABINIT,
and CASTEP remain routing/validation references unless a registered
implementation closes the same parser, unit, provenance, and guard gates.

## 6. Recommended next package of work

The highest-value next package is the Tier H scientific-decision set in
[docs/course_of_action.md](docs/course_of_action.md): the Step 2
backend/protocol decision, Step 4 calibration/OOD decision, and Step 7
structure/isotope/atom-mapping decisions. The first real DFT pilot follows
approval of Step 2:

1. Resolve the backend capability matrix and collect the real-output fixture
   corpus requirements.
2. Have the owner/Tier H complete and approve the calibration questionnaire.
3. Resolve the structure-equivalence and isotope identity decisions.

These are scientific-owner decisions, not additional software-scaffold tasks.
The deterministic synthetic path already exists. Do not connect the calibrator
to job submission until Step 4 is approved and Step 6 is independently reviewed.
Do not describe Phase 1 as complete until the real-data Stage 1A/1B/1C model
gate in Step 14 is met.

For a complete, dependency-ordered package of work that is safe to execute
without DFT software or production calibration, see
[OFFLINE_SAFE_WORK_PLAN.md](OFFLINE_SAFE_WORK_PLAN.md). That plan advances the
software/offline gate through a reproducible baseline, deterministic synthetic
corpus, dry-run CLI, mocked lifecycle hardening, packaging/CI acceptance, and
independent offline review. It deliberately does not count synthetic plumbing
as scientific validation or Phase-1 completion.
