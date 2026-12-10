# Offline-Safe Phase 1 Work Plan

> Historical plan notice (2026-12-10): the offline software plan is retained
> for its detailed work-package history, but its original sequencing and
> proposed work may be completed or superseded. Follow
> [HANDOFFS.md](HANDOFFS.md) and [docs/next_steps.md](docs/next_steps.md) for
> current status and next actions.

## Purpose and boundary

This document identifies all work that can be completed without:

- a DFT executable, license, scheduler, or proprietary retained output;
- approved production calibration values or real held-out labels;
- live network-backed scientific services; or
- authorization to submit calculations or train on real Phase-1 data.

It is an execution plan for the **software/offline Phase-1 gate**, not a claim
that Phase 1 is scientifically complete. It complements
[PHASE1_NEXT_STEPS.md](PHASE1_NEXT_STEPS.md); each work package below links to
the relevant step in that roadmap.

The plan must preserve these boundaries:

1. Synthetic examples may test software behavior but are not scientific
   calibration or validation evidence.
2. Uncalibrated ensemble spread must not drive production acquisition.
3. Production DFT provider and parser claims must not be broadened without
   retained real-output evidence and Tier H approval.
4. Scientific values in the calibration questionnaire remain unanswered until
   reviewed and approved.
5. Review-gated scientific design work may produce a proposal, decision table,
   or tests for an approved contract, but must not silently select conventions.
6. Every side-effecting dry run must default to no network access, no scheduler
   submission, no live DFT call, and no fine-tuning.

## Proposed execution order

```text
WP0 Baseline audit and repository hygiene
  |
  +--> WP1 Deterministic synthetic corpus
  |      |
  |      +--> WP2 Offline dry-run pipeline
  |      +--> WP3 Calibration-plumbing fixtures and fault tests
  |
  +--> WP4 Mocked lifecycle hardening
  +--> WP5 Existing-fixture parser and backend-contract hardening
  |
  +--> WP6 Offline package, CI, and compatibility gate
  +--> WP7 Provenance, limitations, and documentation
  |
  +--> WP8 Independent offline release review
```

WP0 should be completed first because the current worktree contains substantial
uncommitted implementation. WP4 and WP5 can proceed in parallel with WP1 after
the baseline is understood. WP2 depends on WP1. WP6 depends on the executable
paths being stable enough to package and test. WP8 is the final review of this
offline package only.

## WP0 — Freeze and audit the current baseline

**Roadmap link:** [Phase-1 Step 1](PHASE1_NEXT_STEPS.md#step-1--freeze-and-audit-the-current-implementation)

**Owner/tier:** Tier M, followed by Tier R audit.

### Work

1. Inventory tracked, modified, untracked, generated, and ignored files.
2. Remove or ignore interpreter caches and other generated artifacts; preserve
   source and test fixtures.
3. Review the complete current diff for accidental binaries, credentials,
   unrelated edits, and inconsistent claims.
4. Verify provenance and redistribution notes for every committed fixture.
5. Run:
   - `git diff --check`;
   - full CPU pytest suite;
   - Ruff;
   - Python compilation;
   - wheel and source-distribution builds;
   - clean installation and import.
6. Create a focused, reviewed baseline commit or commit series. Do not merge
   unrelated generated files merely to make the tree clean.
7. Record the commit in the release/audit notes.

### Acceptance

- A clean checkout reproduces the verified offline result.
- No credential, cache, unexplained binary, or accidental user file is tracked.
- Every documented fixture and package-data file is accounted for.
- The package can be built without ML optional dependencies; ML checks run
  separately when available.

## WP1 — Add a deterministic synthetic end-to-end corpus

**Roadmap link:** [Phase-1 Step 12](PHASE1_NEXT_STEPS.md#step-12--add-the-synthetic-end-to-end-dataset-generator)

**Owner/tier:** Tier M; Tier H review only if a physical tensor convention is
changed.

### Work

1. Add a deterministic generator with fixed seeds and an explicit manifest.
2. Generate a compact mix of:
   - periodic and cluster geometries;
   - ZFS, hyperfine, EFG, and spin-strain records;
   - geometry-only and paired low/high-fidelity examples;
   - complete and partial atom labels;
   - one-label, multi-target, and fully masked records;
   - multiple parent/calculation-family IDs to exercise split leakage tests.
3. Generate analytical tensors using the conventions already implemented in the
   canonical schema: symmetric/traceless ZFS and EFG, and the approved
   spin-strain symmetries.
4. Exercise record validation, JSON/HDF5 storage, split manifests, graphing,
   batching, training, checkpoint resume, ensemble reconstruction, inference,
   synthetic calibration, and export.
5. Keep the fixture compact enough for CPU CI. If a committed binary is used,
   record its generation command, seed, code version, and tensor/manifest
   digest.

### Acceptance

- A fixed seed reproduces the same records tensor-for-tensor.
- The fixture covers every canonical target and both inference modes.
- The full test path requires no network, DFT executable, GPU, or external
  service.
- The fixture is labelled synthetic in every artifact and cannot be mistaken
  for scientific calibration data.

## WP2 — Add the side-effect-free dry-run pipeline

**Roadmap link:** [Phase-1 Step 13](PHASE1_NEXT_STEPS.md#step-13--add-the-command-line-dry-run-pipeline)

**Owner/tier:** Tier M.

**Depends on:** WP1.

### Work

1. Add `spinham-ml dry-run` with two input modes:
   - a canonical record plus record ID; or
   - the deterministic synthetic generator from WP1.
2. Validate the record/schema, graph configuration, model/checkpoint,
   target-scale metadata, and isotope metadata together.
3. Support explicit geometry-only and prior-assisted runs.
4. Emit:
   - an immutable prediction artifact;
   - optional MolSpin-compatible values;
   - a decision-report artifact containing status `uncalibrated` by default.
5. Require an explicitly matching approved calibration artifact before emitting
   a calibrated decision. Do not construct a production policy automatically.
6. If job planning is exposed, restrict it to a fake provider and an explicit
   dry-run flag; persist no external side effect and never label the output as
   production acquisition.
7. Add one README command that reproduces the complete offline path and hashes
   its main inputs and outputs.

### Acceptance

- One documented command works from a clean install.
- Repeated runs under the documented determinism policy produce compatible
  artifacts.
- No code path submits a DFT/scheduler job, accesses the network, or fine-tunes
  the model by default.
- A run without an approved matching calibration artifact is clearly marked
  uncalibrated and cannot request production planning.

## WP3 — Extend synthetic calibration and fail-closed integration tests

**Roadmap link:**
[Phase-1 Step 5 substitute](PHASE1_NEXT_STEPS.md#step-5--generate-the-real-phase-1-corpus-and-freeze-held-out-calibration-data)
and [Phase-1 Step 6](PHASE1_NEXT_STEPS.md#step-6--integrate-calibration-decisions-with-the-offline-orchestrator).

**Owner/tier:** Tier M. No scientific policy value is selected.

### Work

1. Generate deterministic synthetic residual/calibration populations with
   independent-family IDs, disjoint manifests, stale artifacts, missing
   strata, and mismatched fingerprints.
2. Test the calibration path end to end:
   - finite-sample quantile selection;
   - spread floors;
   - family deduplication and partition leakage;
   - JSON serialization and version validation;
   - artifact/model/mode/unit binding;
   - joint marginal decisions;
   - unsupported-stratum human review.
3. Add a typed decision-result contract containing `calibrated_accept`,
   `calibrated_trigger`, and `human_review`, with full reason/context fields.
4. Add compatibility adapters between the calibration output and the dry-run
   planner only when the orchestrator remains fake/offline.
5. Add fail-closed tests for stale, unknown-version, incomplete, mismatched,
   and unapproved artifacts.

### Acceptance

- Every test is explicitly identified as synthetic-plumbing validation.
- No test or CLI path interprets raw ensemble standard deviation as production
  calibration.
- Unsupported, stale, incomplete, or mismatched calibration yields
  `human_review`, never submission.
- Production orchestration remains disconnected until the policy in Step 4 is
  approved and independently reviewed.

## WP4 — Harden the mocked offline job lifecycle

**Roadmap link:** [Phase-1 Step 8](PHASE1_NEXT_STEPS.md#step-8--harden-the-offline-job-lifecycle)

**Owner/tier:** Tier M, followed by Tier R.

### Work

1. Define and enforce a finite retry policy, terminal failure state, and
   backoff/cooldown metadata without inventing a production scheduler.
2. Persist decision, executor, parser, target, configuration, and policy
   fingerprints available to a fake/offline run.
3. Test repeated submit, completion, parse, append, and fine-tune operations
   after simulated process interruption.
4. Define the concurrent-writer policy and fail explicitly if multiple writers
   cannot be coordinated safely.
5. Add bounded state-recovery and operator-inspection commands for local SQLite
   job stores.
6. Test corruption, stale attempts, append conflicts, training conflicts,
   retry limits, unknown external state, and repeated side effects.
7. Keep accepted result classes synthetic until the parser/provider gate is
   approved. A fake provider must be visibly identifiable in stored
   provenance.

### Acceptance

- The complete mocked lifecycle works without ML, DFT, or network dependencies
  when the caller uses fake providers.
- Every state transition has an inspectable reason and is restart-safe.
- No incomplete, failed, mismatched, conflicting, or stale result can append or
  trigger fine-tuning.
- The offline job-store version and migration/rejection behavior are tested.

## WP5 — Harden backend and parser contracts using existing fixtures

**Roadmap link:** [Phase-1 Step 2](PHASE1_NEXT_STEPS.md#step-2--decide-and-document-the-phase-1-dft-backend-scope)
and [Phase-1 Step 3](PHASE1_NEXT_STEPS.md#step-3--build-and-validate-the-real-parser-corpus).

**Owner/tier:** Tier M for mechanical work; Tier H review for any new
scientific/backend interpretation.

### Work

1. Refactor only the code needed to expose a common typed capability/parser
   boundary without adding unsupported target claims.
2. Make supported and prepared-but-unsupported backend/target combinations
   programmatically distinguishable.
3. Expand tests against the existing retained snippets for:
   - malformed or truncated sections;
   - absent requested properties;
   - duplicate blocks;
   - nonfinite values;
   - atom-index and species-order errors;
   - unit/convention mismatch rejection.
4. Add clear errors for requests that the implementation currently does not
   support; do not infer how VASP ZFS or ORCA ZFS/hyperfine should be parsed.
5. Inventory which full retained files and independent expected tensors are
   still needed for each claimed parser target.
6. Prepare versioned fixture-manifest schemas and provenance requirements for
   the later real parser corpus.
7. Improve guards that can be validated from static request configuration or
   existing fixtures, without inventing missing scientific settings.
8. Prepare the Quantum ESPRESSO backend offline, behind explicit capabilities:
   - add `qe.py` using the common backend contract;
   - model and validate static `pw.x`, `gipaw.x`, and PyZFS request
     requirements without executing any external binary;
   - generate versioned calculation layouts and dry-run commands with mocked
     executable, pseudopotential, MPI, and scheduler checks;
   - test target-level rejection, missing-tool errors, incompatible
     pseudopotential metadata, atom-order mapping, cleanup/retry behavior, and
     provenance;
   - define manifest and fixture contracts for retained `pw.x`, GIPAW, and
     PyZFS outputs and independently checked reference tensors;
   - use synthetic format fixtures only to exercise parser control flow and
     normalization, without claiming that those fixtures validate a real QE
     version or scientific interpretation.
   The actual `pw.x`/`gipaw.x`/PyZFS process execution, live scheduler provider,
   real-output parser acceptance, and pseudopotential convergence validation are
   not part of this offline package.

### Acceptance

- Existing supported fixtures remain stable.
- Unsupported requests fail before a calculation is written or a record is
  appended.
- No parser format or scientific claim is described as production-validated
  solely because synthetic snippets pass.
- The code and roadmap agree on which combinations are implemented, prepared,
  and blocked.
- The QE package can prepare and reject requests offline, and never starts an
  external DFT executable in the default test path.
- QE tool availability is represented through explicit, testable checks rather
  than silently degraded behavior. DSS-only PyZFS and GIPAW hyperfine/EFG
  remain prepared but blocked until their Tier-H decisions and retained
  real-output corpus are accepted.

## WP6 — Complete the offline CI, packaging, and compatibility gate

**Roadmap link:** [Phase-1 Step 15](PHASE1_NEXT_STEPS.md#step-15--add-ci-clean-environment-and-compatibility-acceptance)

**Owner/tier:** Tier M, followed by Tier R acceptance.

### Work

1. Split tests into fast `unit`, `model`, `integration`, and opt-in `live`
   selections.
2. Ensure the default test path performs no network call and starts no DFT
   process.
3. Test the supported Python floor and intended upper bound.
4. Build wheels and source distributions and install each into clean
   environments.
5. Verify base-only, ML, and development dependency combinations separately.
6. Verify inclusion of isotope configuration and all required package data.
7. Add compatibility/version tests for schema, storage/cache, checkpoints,
   models, losses, calibration artifacts, inference artifacts, and job stores.
8. Add explicit, actionable rejection tests for unsupported versions.
9. Record CPU time and memory expectations for the synthetic end-to-end path.

### Acceptance

- Fresh wheel and source installs work outside an editable checkout.
- All default checks are offline.
- Compatibility failures identify the incompatible version and required
  migration/re-export action.
- Mandatory physics, fixture-parser, lifecycle, and synthetic end-to-end tests
  are required CI checks.

## WP7 — Add optional interfaces, provenance, and limitations

**Roadmap links:**
[Phase-1 Step 10](PHASE1_NEXT_STEPS.md#step-10--add-phase-2-interfaces-without-claiming-production-implementations)
and [Phase-1 Step 16](PHASE1_NEXT_STEPS.md#step-16--publish-licensing-provenance-and-limitations).

**Owner/tier:** Tier M; Tier H signs off adapter semantics.

### Work

1. Define typed, versioned optional PyCCE and QuTiP adapter contracts without
   importing those packages in the core installation.
2. Reject unsupported isotope, spin, term, tensor-ordering, or partial-data
   combinations explicitly.
3. Use existing reviewed upstream examples or purpose-built synthetic fixtures
   only for value/ordering tests.
4. Distinguish adapter value export from an actually executed downstream
   spin-dynamics simulation.
5. Inventory and document package, data, isotope, parser-fixture, host, and
   downstream-interface licensing/provenance separately.
6. Add one release-facing limitations section and keep it synchronized with
   backend capabilities, calibration state, parser evidence, and Phase 2
   interfaces.
7. Reconcile claims in the README, implementation plan, Phase-1 roadmap, and
   release-facing documents.

### Acceptance

- Base tests do not import optional spin-dynamics dependencies.
- No documentation claims a runnable downstream simulation unless one has been
  executed and evidenced.
- Every retained external fixture has a provenance/redistribution note.
- Current limitations are release-visible and not buried in handoffs.

## WP8 — Perform an independent offline release review

**Roadmap link:** [Phase-1 Step 17](PHASE1_NEXT_STEPS.md#step-17--final-independent-phase-1-review)

**Owner/tier:** Tier R, using a reviewer different from the primary implementer.

### Review scope

The review must cover:

1. clean installation from wheel and source;
2. the default no-network/no-DFT test matrix;
3. analytical tensor, unit, rotation, reflection, permutation, translation,
   atom-order, and batch-isolation tests;
4. synthetic corpus reproducibility;
5. dry-run checkpoint and ensemble reconstruction;
6. geometry-only and prior-assisted inference;
7. checkpoint resume and prediction/export reproducibility;
8. calibration fail-closed behavior;
9. offline job lifecycle crash and conflict recovery;
10. consistency among code, capabilities, limitations, and documentation.

### Acceptance evidence

- exact commit/tag;
- package artifact hashes;
- CI and test logs;
- synthetic fixture manifest and hashes;
- compatibility table;
- review findings and disposition;
- an updated handoff explicitly stating that only the software/offline gate is
  closed.

## Review-gated preparation that is safe to begin

The following tasks may be prepared without DFT or calibration data, but their
scientific implementation is not safe to finalize without the stated approval:

| Preparation | Safe output now | Required gate before production implementation |
| --- | --- | --- |
| Structure equivalence — [Step 7](PHASE1_NEXT_STEPS.md#step-7--approve-canonical-structure-equivalence-and-atom-mapping) | Decision table, tolerance proposal, canonicalization test matrix, synthetic adversarial fixtures | Tier H definition of physical equivalence and atom mapping |
| Isotope metadata — [Step 9](PHASE1_NEXT_STEPS.md#step-9--complete-schema-and-metadata-decisions) | Schema-v3 migration design, compatibility tests, unknown-isotope representation proposal | Tier H decision on canonical isotope identity and physical routing |
| Backend routing — [Step 2](PHASE1_NEXT_STEPS.md#step-2--decide-and-document-the-phase-1-dft-backend-scope) | Typed capability model and failure tests around the current scope | Tier H target/method/routing matrix |
| Quantum ESPRESSO backend — [Step 2](PHASE1_NEXT_STEPS.md#step-2--decide-and-document-the-phase-1-dft-backend-scope) | Offline backend skeleton, static `pw.x`/`gipaw.x`/PyZFS validation, dry-run workflow, mocked tool/scheduler checks, synthetic control-flow fixtures | Tier H capability and version/pseudopotential matrix; retained real outputs for parser acceptance |
| Calibration OOD inputs — [Step 4](PHASE1_NEXT_STEPS.md#step-4--complete-and-approve-the-calibration-policy) | Structured schema, grammar parser, and fail-closed fixture tests | Tier H values/grammar, frozen corpus, and Tier R adjudication |
| Host loader — [Step 11](PHASE1_NEXT_STEPS.md#step-11--replace-placeholder-host-inputs) | Config schema, provenance/checksum validation, small synthetic host fixture | Reviewed host structure and source |

## Explicit exclusions

Completing every package in this plan does **not** include or authorize:

- real VASP, ORCA, QE, GPAW, WIEN2k, Elk, CASTEP, or other DFT calculations;
- parser claims based on unseen full DFT output variants;
- population of the four host placeholders with unreviewed structures;
- approval or empirical fitting of calibration thresholds;
- real-data Stage 1A/1B/1C training;
- calibrated active-learning submission;
- live scheduler integration;
- QE `pw.x`, `gipaw.x`, or PyZFS execution, including pseudopotential
  convergence and real-output scientific validation;
- AIMD, autonomous defect discovery, or production fine-tuning.

Those remain gated by the scientific/data steps in
[PHASE1_NEXT_STEPS.md](PHASE1_NEXT_STEPS.md).

