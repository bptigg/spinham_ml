# spinham_ml course of action

Last reconciled: 2026-12-04

## 1. Decision

The repository has completed and independently reviewed the offline software
gate at commit `9706f0f`. Its hosted CI passed on 2026-12-03 and the latest
local offline suite reported 259 passing tests. This is an implementation
milestone, not scientific completion of Phase 1.

The project should now change modes: stop expanding the generic software
scaffold and concentrate on the minimum evidence required for an approved,
real-data Phase-1 claim. Production work must remain fail closed until each
scientific decision and evidence gate below is closed.

The intended final sequence is:

```text
scientific decisions
    -> real parser evidence and reviewed pilot protocol
    -> approved Phase-1 corpus and immutable splits
    -> real-data model and ensemble
    -> independent calibration on frozen labels
    -> independently reviewed scientific release
```

Tier H owns scientific decisions, Tier M implements accepted decisions, and
Tier R independently reviews evidence. Tier R must not approve its own
implementation.

## 2. Governing status

### Complete

- Schema, storage, graph, model, training, inference, and export scaffolding.
- Offline, deterministic synthetic corpus and dry-run pipeline.
- Mocked active-learning lifecycle and fail-closed fault paths.
- Fixture-conditioned VASP hyperfine/EFG and ORCA EFG parsing.
- A first-class ORCA backend module with cluster preparation and
  fixture-conditioned EFG parsing.
- A first-class Quantum ESPRESSO backend module for blocked offline `pw.x`,
  GIPAW, and DSS-only PyZFS request planning with explicit provenance.
- Versioned PyCCE/QuTiP value contracts, reviewed for semantics but not
  executed by those downstream packages.
- Packaging, compatibility, provenance, limitations, local validation, and
  hosted multi-version CI for the offline gate.
- Exact ordered-geometry deduplication and its adversarial test matrix.

### Not complete

- Owner/Tier H backend and protocol rulings exist in
  `DFT-PROTOCOL-DECISION-v0.3`; owner data slots remain open, so no route has
  reached production evidence.
- No complete, retained, real-output parser corpus with independent expected
  tensors.
- No approved calibration or out-of-distribution policy; the questionnaire
  still contains 106 unanswered decisions.
- No real paired coarse/high-fidelity Phase-1 corpus or reviewed host
  structures.
- No mass-number identity embedded in the canonical record schema.
- No approved non-exact structure-equivalence or atom-mapping policy.
- No real-data Stage 1A/1B/1C ensemble or approved calibration artifact.
- No executed live DFT/scheduler, MolSpin, PyCCE, or QuTiP integration.

Synthetic fixtures prove software control flow. They do not validate production
parsers, physical predictions, calibration coverage, or external integrations.

## 3. Documentation precedence and consistency rule

Use evidence in this order when documents disagree:

1. `HANDOFFS.md` for chronological completed work and review evidence.
2. This document for the current dependency order and next-action status.
3. `docs/provenance_and_limitations.md` and `docs/compatibility.md` for release
   boundaries.
4. `docs/calibration_policy_tier_h_review.md` and
   `docs/structure_equivalence_decision_table.md` for open decision gates.
5. `docs/dft_comparison.md`, `docs/pipeline_spec.md`, and the root implementation
   plan for scientific/design intent, not proof of implementation.
6. `docs/ORCA Spin-Orbit Escalation Rules.md`,
   `docs/Unified DFT Setup-Add-On Orchestration and Backend Routing Specification.md`,
   and PDFs as historical/proposed design references, not approved routing
   policy or execution evidence.

When a capability changes, update the README, provenance inventory,
compatibility matrix, pipeline specification, this course of action, and the
Phase-1 plan in the same change. A code path is not a supported capability until
that synchronization is complete and independently reviewed.

## 4. Capability boundary

| Area | Current boundary | Advance only when |
| --- | --- | --- |
| VASP | Fixture-conditioned hyperfine/EFG parsing; deferred by v0.3; ZFS unsupported | Owner re-enters VASP with an approved build/licence and complete real-output evidence; until then no pilot is requested |
| ORCA module | Fixture-conditioned EFG parsing for a restricted cluster route; hyperfine and ZFS unsupported | Owner supplies a build, bridge/cap map, target method and basis, then complete real `%eprnmr` outputs and independent tensors pass review |
| Quantum ESPRESSO module | Primary periodic route, but `pw.x`/GIPAW/PyZFS preparation is only `prepared_unsupported`; all parsers and execution remain blocked | Compatible `gipaw.x` and PyZFS, approved UPFs/settings, complete real outputs, independent tensors, controlled pilots, and Tier R acceptance exist; DSS-only PyZFS is never labelled total ZFS |
| Other DFT packages | Specification or comparison reference only | A module closes the same preparation, parser, provenance, unit, pilot, and review gates |
| Calibration | Software artifacts and synthetic decision tests only | Tier H approves policy values and data identity, then frozen real labels produce an auditable artifact |
| Active learning | Offline SQLite lifecycle with caller-supplied decisions | Calibrated production policy, real provider authorization, recoverability, and Tier R acceptance exist |
| Structure identity | Exact ordered geometry only | Tier H approves each equivalence, tolerance, atom map, tensor transform, and collision witness |
| Model | Architecture and synthetic training are tested | A real paired corpus produces reproducible real-data checkpoints and held-out metrics |
| Downstream dynamics | Versioned MolSpin/PyCCE/QuTiP values only | A separately authorized integration executes and independently validates downstream results |

## 5. Dependency-gated work packages

### A. Reconcile and preserve the offline baseline

**Status:** Complete.

**Owner:** Tier M, with Tier R acceptance.

**Evidence retained:**

- reviewed checkpoint `9706f0f`;
- hosted CI success for Python 3.10 and 3.14, model/integration lanes, clean
  wheel/source installs, lint, and compilation;
- local full offline suite: 259 passed;
- package, provenance, limitations, and downstream adapter acceptance.

**Rule:** Do not reopen unrelated offline work. Defects found in later stages
must be fixed with focused regression evidence rather than used to restart the
whole scaffold.

### B. Approve the Phase-1 scientific decision set

**Status:** Immediate blocker; required before production calculations or real
data acquisition expands.

**Owner:** Project scientific owner and Tier H. Tier R reviews the resulting
records.

Create three versioned decision records:

1. **Backend and calculation protocol**
   - name the supported modules from VASP, ORCA, and Quantum ESPRESSO, including
     the version range, host/defect population, target matrix,
     k-point/functional/basis/pseudopotential rules, and reference geometry;
   - decide whether Phase 1 uses ORCA for a specific periodic-to-cluster route
     and QE/GIPAW or QE/PyZFS for a periodic route, rather than treating their
     presence in `dft_backends/` as interchangeable validation;
   - review whether to adopt the candidate binary/module discovery precedence,
     backend configuration fields, and structured missing-backend behavior
     transcribed in the [unified DFT setup specification](Unified%20DFT%20Setup-Add-On%20Orchestration%20and%20Backend%20Routing%20Specification.md);
   - decide the supported QE software/build versions, UPF provenance and
     compatibility, cutoff/convergence protocol, and whether PyZFS and/or
     QE-GIPAW is in scope for each target; the converted proposal's
     pseudopotential, HSE, add-on, routing, and unit claims are not approved by
     inclusion in the document;
   - define DSS/DSO ownership for ZFS and the supported hyperfine, EFG, and
     spin-strain terms;
   - review the candidate SO-ZFS trigger and ORCA cluster/method/tensor rules
     in [the ORCA escalation proposal](ORCA%20Spin-Orbit%20Escalation%20Rules.md),
     explicitly accepting, revising, or rejecting each production-relevant
     rule; do not infer SO capability from standard PyZFS or QE-GIPAW;
   - state which broader backend claims are out of Phase 1.
2. **Calibration and OOD policy**
   - resolve all 106 questionnaire values;
   - finalize target/mode/defect-family/host strata, tolerances, sample floors,
     grouping rules, joint-target behavior, support/OOD rules, and fallback;
   - identify label provenance and the independent populations available for
     policy fitting and final testing.
3. **Identity and metadata policy**
   - resolve the isotope/mass-number requirement in `SpinHamRecord`;
   - decide every item in the structure-equivalence table;
   - approve charge/spin identity, origin, frame, atom map, tensor transforms,
     tolerances, and collision witnesses.

**Acceptance evidence:** approved, versioned decisions with owner, rationale,
affected code/configuration, test requirements, and unresolved exclusions. An
unanswered item remains fail closed; it is not inferred from a test fixture.

### C. Establish production parser evidence

**Status:** Starts after work package B fixes the target matrix. Fixture
preparation may proceed only for candidate versions explicitly listed there.

**Owner:** Tier M implementation, with Tier H and Tier R physics/format review.

Deliver:

- complete retained outputs from every supported backend/version, with input,
  geometry, software version, calculation mode, and provenance;
- for **ORCA**, production `%eprnmr` fixtures and a reviewed cluster-carving and
  cap-atom map for the supported targets; the existing EFG parser is the
  starting point, while hyperfine and ZFS stay unsupported until implemented;
- for any approved ORCA SO-ZFS route, complete outputs that expose the
  separately requested `D_SS`, `D_SO`, and total tensors, independent expected
  tensors, frame/atom mapping, spin-contamination checks, and verified unit
  conversions; any composite periodic-`D_SS` plus cluster-`D_SO` method needs
  explicit evidence that the electronic state and geometry conventions are
  compatible;
- for **Quantum ESPRESSO**, versioned `pw.x` and GIPAW/PyZFS inputs/outputs plus
  pseudopotential hashes and compatibility evidence; implement target parsers
  only after the corresponding tensor units, axes, atom mapping, and requested
  blocks are approved;
- for any adopted executable resolver, mocked tests covering precedence,
  configuration and environment sources, missing/non-executable paths, and
  deterministic error diagnostics, without relying on live HPC modules;
- independently computed expected tensor values, units, component ordering,
  atom order, spin/electron identity, and missing-block cases;
- strict handling for incomplete sections, unsupported modes, wrong units,
  inconsistent atom counts, unavailable targets, and failed calculations;
- controlled pilots linking exact input requests to parsed records.

**Acceptance evidence:** a machine-readable manifest and hashes, retained
source/output fixtures, independent expected tensors, focused adversarial
tests, and Tier R sign-off. A backend claim without this evidence must be
removed or explicitly narrowed.

### D. Generate the reviewed real Phase-1 corpus

**Status:** Blocked by B and C plus authorized compute/data access.

**Owner:** Scientific/data owner and Tier M, reviewed by Tier R.

Deliver:

- reviewed host configurations replacing every placeholder;
- approved coarse-DFT priors and paired high-fidelity labels for the named
  host/defect/target population;
- full provenance, geometry, code version, calculation settings, target
  contributions, isotope metadata, and failure records;
- leakage-safe parent/family/geometry group manifests;
- frozen training, model-selection, calibration, and final-test populations
  before fitting or model selection.

**Acceptance evidence:** reproducible corpus manifest, checksums, label
availability report, split-integrity proof, and an independently reviewed
frozen held-out calibration/test set. Held-out labels must never participate
in scaling, architecture selection, training, or policy fitting.

### E. Train and independently calibrate the real model

**Status:** Blocked by D.

**Owner:** Tier M, with Tier H metric review and Tier R split/artifact review.

Deliver:

- reproducible Stage 1A, 1B, and 1C runs;
- a four-member or otherwise explicitly approved ensemble;
- target-, mode-, host-, and family-aware physical metrics;
- calibration artifacts bound to model fingerprint, schema, units, mode,
  policy, corpus, and frozen calibration split;
- quantified marginal and approved conditional coverage, error, quantile
  stability, unsupported-stratum behavior, false-trigger rate, and missed
  high-error rate.

**Acceptance evidence:** exact commands/configurations, checkpoint and
artifact hashes, immutable split IDs, machine-readable metrics, calibration
report, and Tier H/R approval. Synthetic training cannot satisfy this gate.

### F. Enable only reviewed production integrations

**Status:** Blocked by D and E; downstream runtime integration is an
independent extension.

**Owner:** Tier M under explicit operator/scientific authorization, with
Tier R review.

Integrate in this order:

1. calibration decisions into the existing offline orchestrator;
2. one authorized real provider/DFT submission path;
3. parser-to-job/attempt binding and idempotent retry/recovery evidence;
4. optional downstream dynamics validation.

**Acceptance evidence:** no submission without a validated decision artifact,
complete job/attempt provenance, bounded retries, recoverable local side
effects, no fingerprint mismatch, and separately reviewed live outcomes.
Unsupported providers and OOD cases must route to human review.

### G. Perform scientific Phase-1 release acceptance

**Status:** Future.

**Owner:** Tier R, with Tier H sign-off.

Review exactly one identified commit and its distributions:

- backend and parser scope against real fixtures;
- corpus provenance, rights, splits, and isotope/atom identity;
- model and ensemble metrics;
- calibration coverage and policy behavior;
- production orchestration authorization and recovery;
- README, capability matrix, provenance, compatibility, and limitations;
- package artifacts and their hashes.

Issue three separate findings:

1. Phase-1 scientific completeness;
2. production parser/data completeness;
3. live active-learning authorization.

Passing one must not imply passing the others.

## 6. Immediate action sequence

1. **Tier M:** keep this review and the synchronized status corrections as
   the next documentation checkpoint.
2. **Scientific owner/Tier H:** schedule and complete the three decision
   records in work package B. They can be reviewed in parallel, but all three
   must close before their dependent implementation begins.
3. **Tier M/Tier H:** acquire or select one minimal, authorized real pilot for
   each approved backend route. If both ORCA and Quantum ESPRESSO are in scope,
   choose target-specific pilots that exercise their distinct cluster and
   periodic workflows rather than duplicating the same uninformative fixture.
   Use the pilots to close each parser and calculation protocol before building
   the corpus.
4. **Tier R:** accept or reject the pilot parser manifest and independent
   tensors before corpus-scale execution.
5. **Project owner:** authorize the real-data corpus only after the pilot,
   provenance, cost, storage, and rights review.
6. **Tier M:** implement only accepted schema/canonicalization changes, then
   generate the frozen corpus and proceed to training/calibration.

The next scientifically useful agent task is therefore the Tier H review of
work package B, beginning with the existing calibration review and
structure-equivalence decision table, plus a new backend/protocol decision
record. [`backend_protocol_decision.md`](backend_protocol_decision.md)
(`DFT-PROTOCOL-DECISION-v0.3`) now records the Tier H rulings on the v0.1
draft, ratified by the owner with Quantum ESPRESSO as the primary periodic
route, and the offline Tier M instructions (M-1 to M-9). QE `pw.x` 7.6 is
available through a site module, but `gipaw.x` and PyZFS are not installed. It
is not production policy: the owner must still fill the remaining data slots
(UPFs, QE protocol values, regime matrix, strain points, add-on versions)
before any pilot is authorized. Further generic scaffolding is lower priority.

## 7. Stop conditions

Stop and escalate rather than work around any of the following:

- a requested backend or target is outside the approved matrix;
- a parser output lacks a reliable atom map, unit, contribution label, or
  completed-calculation marker;
- a calibration stratum is underpowered or OOD;
- training/selection would consume frozen calibration or final-test data;
- a canonicalization transform lacks an invertible atom map or tensor frame
  rule;
- external data rights, attribution, or retained-output provenance are
  unclear;
- a failed/restarted provider job has unknown external side effects;
- a downstream package requires an interpretation not fixed by the reviewed
  export contract.

The safe outcome in every case is explicit human review, a narrower claim, or
no release—not an assumed default.
