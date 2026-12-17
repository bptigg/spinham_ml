# Current Next Steps

Last reconciled: 2026-12-10. This is the current actionable queue, not a
scientific approval. Read [HANDOFFS.md](../HANDOFFS.md) for the verified state
and [docs/backend_protocol_decision.md](backend_protocol_decision.md) for
binding rules. The historical work inventories
[PHASE1_NEXT_STEPS.md](../PHASE1_NEXT_STEPS.md) and
[OFFLINE_SAFE_WORK_PLAN.md](../OFFLINE_SAFE_WORK_PLAN.md) are not current queues.

## Priority 0 — Review the UPF gates and keep candidate sets separate

- **Owner/tier:** Project owner/Tier H decides scientific scope; Tier R review
  complete.
- **Status:** Independent review confirmed the UP-03 structural checks and
  invalid-candidate filtering, UP-04 reporting of two failed Au inputs, and
  the current root set's 88/154 passing structural checks. All 154 entries in
  the root `SHA256SUMS` matched. The external directory also contains 271
  nested UPFs; its recursive aggregate remains `PARTIAL` and is not the root
  set verdict.
- **Finding resolved (2026-12-16):** the doctor verifies each `SHA256SUMS`
  entry against file bytes and fails the check for malformed, missing, escaped,
  duplicate, or mismatched entries. Resolver/profile paths continue to hash
  selected files live.
- **Remaining owner action:** Choose the required species/source/variant
  scope, disposition failed candidates, and pin the selected files/hashes.
  No whole-set or scientific approval is implied.
- **Review record:** See [HANDOFFS.md](../HANDOFFS.md#2026-12-10-independent-upf-gate-review).
- **Tier H decision (2026-12-10):**
  [QE-01-SPECIES-POLICY-v0.3](qe01_species_policy_tier_h_decision.md) fixes the
  family, variant, failure-disposition and pin rules; the owner approved the
  eight-species pilot (C, N, B, O, Mg, Si, P, H), kept it limited, and
  authorized the species smokes. Pins and smoke cases are data
  ([pins](../configs/qe_species_pins.yaml),
  [cases](../configs/qe_smoke_cases/)); `python -m scripts.qe_species_smoke`
  provides `verify-pins`, `propose-pin` and `smoke`, which is the expansion
  path.
- **User-supplied UPFs (QE01-12):** `python -m scripts.upf_intake stage
  --source <folder|file|https://github.com/...> --staging-dir <dir> [--ref R]
  [--subdir D] [--label L]` quarantines, hashes and UP-03-checks files outside
  `$ESPRESSO_PSEUDO` and writes `INTAKE.json` and an unapproved
  `proposed_pins.yaml`; `verify --staged-dir` re-hashes. Owner action: choose
  files, state the license stance, request the Tier H amendment, then authorize
  a smoke run.
- **Smoke result:**
  [evidence/gp02b-species-smoke/](../evidence/gp02b-species-smoke/EVIDENCE_SUMMARY.md):
  B, P, Si, Mg, O pass (interchange only); **H fails** (NaN Fermi contact), so H
  is blocked for GIPAW targets pending a Tier H ruling (QE01-10).

## Priority 1 — Close the immediate QE/GIPAW operational gaps

### Tier M: QE pin/profile integrity and retained-run status

- **Status:** Complete 2026-12-16. Backend profiles accept exact UPF filename,
  source, hash, isotope mass/g-factor/quadrupole binding, interchange status,
  origin, and intake provenance. A `user_supplied` origin cannot omit intake
  data, and one profile cannot mix origins.
- **Enforcement:** QE GIPAW preparation now re-hashes each selected file,
  rejects an unpinned/drifted or non-interchange-evidenced entry, requires the
  isotope binding, and rejects the default hyperfine g-factor `1.0`.
- **Run records:** Reusable GIPAW log inspection retains warning lines and
  records non-finite occurrences by target block; a retained run with
  non-finite blocks is marked `failed`.
- **Remaining blocker:** This is schema and fail-closed enforcement only.
  Production capability still waits for the owner/Tier H QE-04 and GP-07
  decisions, an ED-02-approved profile, and Tier R acceptance of actual
  retained evidence.

Owner update (2026-12-16): the first intended pilot is diamond NV- with 14N,
charge -1, triplet `S=1`, and hyperfine/EFG/`D_SS`/spin-strain requests. The
owner keeps H excluded and requests no additional species. However, the
relaxed geometry, every numeric QE-04 value, ED-02 executable/build identity,
user-intake policy, GP-07 tolerances/references, TR-06, and TM-11 remain
unresolved. The requested HSE06 level also needs a new Tier H amendment or a
switch to the currently approved PBE-only route. Local live-DFT intent was
expressed, but it is not executable authorization while these exact inputs are
missing.
Functional follow-up: the owner selected PBE, so no HSE06 amendment is required
for the first pilot. The owner does not yet know the QE-04 values; these remain
a Tier H convergence-study/data decision, not a Tier M default.

### Tier H / Tier R / Tier M: NV- pilot protocol (QE-04, TM-11)

- **Status (2026-12-17):** [QE-04-NV-PILOT-PROTOCOL-v0.2](qe04_nv_pilot_tier_h_protocol.md)
  revision 9 is `tier_h_accepted_offline_render`. The owner confirmed
  NV-01..NV-17. NV-14 was amended to stage-level review and authorization
  ("Stage-level authorization"), and Tier R accepted it after three rounds.
  This permits offline rendering only: no DFT, production approval, lock,
  review or authorization.
- **Next:** Tier M implements the "Tier M work package" in the protocol
  document: loader with the `matrix_sha256`/`LockRecord`/`StagePlan`
  schemas, geometry builder, plan and matrix expansion, input renderer,
  manifests, the CLI with `init-ledger`/`authorize`/`launch` refusals and the
  ledger, summarizers, and spin-strain tooling. The strain-rotation fixture
  is the S7a gate. See the last HANDOFFS.md entry. Tier M may not create DFT
  runs, locks, reviews or authorizations, and may not fill `DATA_SLOT`s.
- **Open:** QE01-10 amendment for the GP-07 R-B H termination (owner chose the
  amendment route), independent `D_SS` reference, ED-02 PyZFS/QE profile,
  resources, `n = 4` cost approval, ORCA build/basis.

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
| Project owner / Tier H | QE-01: **ruled for the eight pilot species** in [QE-01-SPECIES-POLICY-v0.1](qe01_species_policy_tier_h_decision.md) (family, variant, failure disposition, pins, isotope binding). Still open: license stance for redistribution, the H blocker, per-element rulings for any other species, and remaining ED-02 add-on/build identities. | Priority 0 review and intended Phase-1 target matrix. | Versioned amendment; only pinned, reviewed species are eligible. |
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