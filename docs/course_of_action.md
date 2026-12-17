# spinham_ml course of action

Last reconciled: 2026-12-10

> **Current status update:** The QE/GIPAW GP-02 smoke run is now retained and
> conditionally accepted for non-production executable interchange only. UP-02
> through UP-04 are implemented, but the external UPF set is still partial and
> the production/scientific gates remain open. See the current
> [handoff](../HANDOFFS.md) and [action queue](next_steps.md); this document's
> older task ordering is superseded where it conflicts with those current
> records.

## 1. Decision

The repository completed and independently reviewed the offline software gate
at checkpoint `9706f0f`; its hosted CI passed on 2026-12-03. The current local
full test suite reports 301 passed with 3 warnings. This is an implementation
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

**Reviewer-independence policy (2026-12-17):** a Tier R reviewer is
independent of a Tier H/Tier M author whenever the two runs use a different
model, including two different tiers from the same model family (for
example, Claude Opus authoring and Claude Sonnet reviewing, or the reverse).
Same-model self-review (identical model id authoring and reviewing) still
does not establish independence. A different vendor/family reviewer remains
acceptable and is not required where a different same-family tier was used.
See [AI_AGENT_IMPLEMENTATION_PLAN.md](../AI_AGENT_IMPLEMENTATION_PLAN.md#tier-r--independent-reviewer)
for the full tier/model-selection policy this amends. This supersedes earlier
handoff language that required a non-Claude, GPT-, or Gemini-class reviewer
for independence; see the dated entries in [HANDOFFS.md](../HANDOFFS.md) for
the prior practice this replaces.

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
- UP-02/UP-03/UP-04 bootstrap and doctor behavior, with focused tests. The
  external generated 154-file set is only partially UP-03 passing (88 pass,
  66 fail), and two Au build failures are reported.
- GP-02 QE/GIPAW executable interchange for one C/N smoke case, retained in
  [the evidence bundle](../evidence/gp02-c-n-smoke/). The Tier H/R acceptance
  is explicitly non-production and pair-specific.

### Not complete

- Owner/Tier H backend and protocol rulings exist in
  `DFT-PROTOCOL-DECISION-v0.3`; owner data slots remain open, so no route has
  reached production evidence. The GP-02 interchange evidence is not an
  independent tensor reference or a validated production calculation.
- No complete, retained, real-output parser corpus with independent expected
  tensors; the one retained QE/GIPAW smoke is limited to interchange and
  finite-output checks.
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

1. Repository code, tests, and retained evidence for what is present and
   reproducible.
2. `HANDOFFS.md` for the reconciled current status; `HANDOFFS_OLD.md` is
   chronological history, not the current task queue.
3. [The next-steps document](next_steps.md) for ordered work and acceptance
   criteria; this course of action records the broader dependency boundary.
4. `docs/provenance_and_limitations.md` and `docs/compatibility.md` for release
   boundaries.
5. `docs/calibration_policy_tier_h_review.md` and
   `docs/structure_equivalence_decision_table.md` for open decision gates.
6. `docs/dft_comparison.md`, `docs/pipeline_spec.md`, and the root implementation
   plan for scientific/design intent, not proof of implementation.
7. `docs/ORCA Spin-Orbit Escalation Rules.md`,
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
| Quantum ESPRESSO module | Primary periodic route. GP-02 interchange is conditionally accepted for the retained C/N smoke only; target capabilities remain `prepared_unsupported` | Approved UPFs/settings, independent tensors, GP-07 validation, controlled pilots, and Tier R acceptance exist; PyZFS is DSS-only and never labelled total ZFS |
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
- current local full offline suite: 301 passed, 3 warnings (2026-12-10);
- package, provenance, limitations, and downstream adapter acceptance.

**Rule:** Do not reopen unrelated offline work. Defects found in later stages
must be fixed with focused regression evidence rather than used to restart the
whole scaffold.

### B. Approve the Phase-1 scientific decision set

**Status:** The protocol decision record exists and establishes the binding
rules. Its owner data slots and the additional scientific identity/calibration
decisions remain blockers before production calculations or real-data
acquisition expands.

**Owner:** Project scientific owner and Tier H. Tier R reviews the resulting
records.

Complete the open decisions in the existing versioned records; do not recreate
the already-ratified backend decision. The remaining decision groups are:

1. **Backend and calculation protocol**
   - retain the existing v0.3 rulings: QE is the primary periodic route, ORCA
     is a restricted cluster candidate, and VASP is deferred; change them only
     through an explicit reviewed amendment;
   - fill the open ED-02 identities for compatible QE-GIPAW and PyZFS builds
     and interfaces, and any ORCA build selected for Phase 1;
   - decide the QE-01 species files, source/licensing, and per-element
     variants, plus target-specific QE-04 settings and convergence protocol;
   - complete the TR-06 regime matrix, TM-11 strain protocol, and UN-03
     unit/sign/component evidence;
   - decide any ORCA cluster/method/tensor scope from the
     [ORCA escalation proposal](ORCA%20Spin-Orbit%20Escalation%20Rules.md);
     do not infer SO capability from standard PyZFS or QE-GIPAW.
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

Follow the current, priority-ordered [next-steps document](next_steps.md).
Immediate work is Tier R review of the UP-03/UP-04 implementation and generated
root-set evidence, followed by the owner/Tier H choices and Tier M operational
work listed there. The GP-02 smoke run has already happened and must not be
presented as a future task or as production acceptance. The old chronological
work inventories are linked from [HANDOFFS.md](../HANDOFFS.md).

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
