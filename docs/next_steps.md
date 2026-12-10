# Current Next Steps

Last reconciled: 2026-12-10. This is the current actionable queue, not a
scientific approval. Read [HANDOFFS.md](../HANDOFFS.md) for the verified state
and [docs/backend_protocol_decision.md](backend_protocol_decision.md) for
binding rules. The historical work inventories
[PHASE1_NEXT_STEPS.md](../PHASE1_NEXT_STEPS.md) and
[OFFLINE_SAFE_WORK_PLAN.md](../OFFLINE_SAFE_WORK_PLAN.md) are not current queues.

## Priority 0 — Review the UPF gates and keep candidate sets separate

- **Owner/tier:** Tier R; project owner/Tier H decides scientific scope.
- **Status:** UP-02/03/04 implementation and tests are present. The root
  generated set has 154 files: 88 pass the structural UP-03 checks and 66 do
  not; two Au inputs failed generation and are surfaced by UP-04. The external
  directory also contains 271 nested UPFs from other sources, which cause its
  recursive aggregate doctor result to be `PARTIAL`.
- **Prerequisites/blockers:** Review
  [docs/qe_upf_set_v2_tier_h_review.md](qe_upf_set_v2_tier_h_review.md),
  `scripts/bootstrap_dependencies.py`, its tests, and the current external
  manifest/report. Treat the root PSlibrary output and nested source
  collections as distinct candidates. No whole-set approval is implied.
- **Verification:** Independent review confirms the implemented invariants
  match UP-03, failed generation is surfaced under UP-04, hashes match the
  reviewed root files, and invalid candidates cannot be selected. Record
  dispositions for all required species; leave the aggregate collection
  partial until the owner selects and pins a reviewed set.

## Priority 1 — Close the immediate QE/GIPAW operational gaps

### Tier M: GIPAW input contract and warning retention

- **Prerequisites:** The retained GP-02
  [smoke evidence](../evidence/gp02-c-n-smoke/EVIDENCE_SUMMARY.md) and its
  input/log findings. Do not rerun DFT as part of this software task.
- **Work:** Make the QE/GIPAW request contract exclude `K_POINTS gamma` and
  `spline_ps`; retain `gipaw.x` warnings, including deprecated spline,
  projector-dependence, and experimental core-relaxation notices, in the run
  record. Preserve the existing automatic-grid behavior.
- **Verification:** Focused offline tests assert the generated request avoids
  those unsupported settings and warning text is recorded without converting
  warnings into success-shaped scientific acceptance. Do not add a target
  parser or claim production support from this change.

### Project owner / Tier H: QE-04 and GP-07 decisions

- **Prerequisites:** Tier R review of the UPF gate and a selected, hash-pinned
  species set for the intended pilot.
- **Work:** Identify the pilot system and provide its calculation parameters
  under QE-04. Separately define GP-07 reconstruction validation, including
  appropriate all-electron reference tensors and acceptance rationale. Decide
  how the smoke-only settings' undocumented approval is recorded; do not
  retroactively treat them as converged values.
- **Verification:** A versioned owner/Tier H decision record binds the chosen
  species, files/hashes, system, calculation protocol, reference data, and
  acceptance rationale. No parameter is inferred from the smoke run or UPF
  header suggestions.

### Tier R: GP-02 bundle integrity

- **Status:** The retained run was already conditionally accepted as a
  non-production interchange pass for the pinned QE/GIPAW pair. Its 22
  manifested payload hashes currently verify in
  [evidence/gp02-c-n-smoke/](../evidence/gp02-c-n-smoke/).
- **Scope:** No new review is needed to repeat that ruling. If a later copy,
  profile, or rerun is proposed, review that exact new evidence separately.
- **Verification boundary:** Do not infer tensor accuracy, QE-04 convergence,
  GP-07 reconstruction quality, approval of all 154 files, or general target
  support.

## Priority 2 — Resolve cross-cutting Tier H and owner policy

These decisions can be prepared in parallel; none may be filled by Tier M
defaults.

| Owner/tier | Decision | Prerequisite | Verification/record |
| --- | --- | --- | --- |
| Project owner / Tier H | QE-01 species family, source, license, per-element variant policy, and required host/defect coverage; disposition the 66 UP-03 failures and the two failed Au inputs. Resolve remaining ED-02 add-on/build identities. | Priority 0 review and intended Phase-1 target matrix. | Versioned profile/decision record pins each used file and SHA-256; only reviewed species are eligible. |
| Project owner / Tier H | TR-06 host/defect/spin regime and spin-orbit escalation matrix; TM-11 strain points/relaxation; UN-03 unit, sign, and component evidence. | Binding rules in `docs/backend_protocol_decision.md`; any candidate route and target scope. | Approved versioned records; unfilled slots continue to fail closed. |
| Tier H / project owner | Calibration and OOD policy: answer the current 106 questionnaire items, define frozen real-data populations and label identity, then specify held-out validation. | Approved backend/target scope and eventual real labels. | Questionnaire remains `awaiting_tier_h` until the approval record and empirical evidence exist; Tier R independently adjudicates. |
| Tier H / project owner | Canonical isotope identity and structure equivalence, atom mapping, tolerance, tensor-frame, and collision rules. | Existing exact ordered-geometry boundary and [decision table](structure_equivalence_decision_table.md). | Versioned decisions plus adversarial mappings/tests before any non-exact canonicalization or schema change. |

## Priority 3 — Build reviewed pilot/parser evidence

- **Owner/tier:** Tier M execution under owner authorization; Tier H for
  scientific choices; Tier R independent acceptance.
- **Prerequisites:** Approved QE-01 and QE-04 choices, an intended system,
  compatible pinned executables and UPFs, GP-07 criteria, and explicit
  authorization for any calculation.
- **Work:** Retain complete inputs, outputs, software/build identities,
  environment, hashes, warnings, and independent expected tensors. Implement
  only parsers grounded in retained real outputs, with verified units,
  components, atom mapping, requested blocks, and failure cases.
- **Verification:** Tier R accepts the exact manifest, parser fixtures, and
  independent tensor comparison before any production parser claim. The
  existing GP-02 interchange smoke is not this acceptance evidence.

## Priority 4 — Scientific Phase 1 and release readiness

- **Owner/tier:** Project owner authorizes data/cost/rights; Tier M produces
  corpus/model artifacts; Tier H reviews scientific choices; Tier R reviews
  splits, metrics, and release evidence.
- **Prerequisites:** Approved pilots/parsers and host/defect/target protocol,
  cleared data rights and provenance, and approved identity/calibration rules.
- **Work:** Generate a reviewed real paired corpus and immutable splits; train
  the real model/ensemble; fit and evaluate calibration on frozen real labels;
  validate export semantics and any separately authorized downstream runtime.
- **Verification:** Reproducible manifests, hashes, split-integrity evidence,
  real-data metrics, an approved calibration artifact, and separate findings
  for scientific Phase-1 completion, production parser/data completeness, and
  live active-learning authorization. Synthetic runs do not satisfy these
  gates.

## Do not infer approval

- GP-02 is a pair-specific, non-production interchange result only.
- UP-03 pass means structural eligibility only; GP-07 remains open.
- Smoke cutoffs, grid, magnetization, and other settings are not QE-04
  production decisions.
- `prepared_unsupported`, synthetic training, fixture parsing, calibration
  plumbing, and value-only downstream exports do not constitute production
  support or scientific validation.
