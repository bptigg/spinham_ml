# Current Agent Handoff

Last reconciled: 2026-12-10.

This is the concise, current handoff. The chronological handoff history is
preserved in [HANDOFFS_OLD.md](HANDOFFS_OLD.md). For ordered work with owners,
prerequisites, and acceptance checks, see [docs/next_steps.md](docs/next_steps.md).
The older [PHASE1_NEXT_STEPS.md](PHASE1_NEXT_STEPS.md) and
[OFFLINE_SAFE_WORK_PLAN.md](OFFLINE_SAFE_WORK_PLAN.md) are historical plans,
not the current task queue.

## Repository baseline

- Before this documentation refresh, the checkout was clean on `main` at
  `cc3d317` (`smoke test`).
- Code, tests, and retained evidence are separate from the owner/site
  installations described below. This refresh changes documentation only.
- The project has substantial tested offline software: canonical records,
  storage, graph/model/training/inference plumbing, fixture-conditioned
  backends, and an offline synthetic lifecycle. These are not evidence of a
  real-data model or production DFT support.
- `configs/dft_backends.yaml` has no profiles and
  `configs/phase1_default.yaml` has no backend defaults. Host YAML files remain
  placeholders.

## Current QE, UPF, and smoke evidence

- The QE 7.6 `pw.x` site executable and a separately built QE-GIPAW 7.6
  `gipaw.x` are available at explicit paths in the site environment. The
  retained run pins `pw.x` SHA-256
  `ccd7ece5facf9315bcaba0939fee4502db9956c6108f87c7c05309802ab78e3a`,
  `gipaw.x` SHA-256
  `12ef40a91a37c7701e2983ec505e5be624d20b4700c32634779be8886a220d35`, and
  GIPAW commit `02e76b670b7c298c2f9be6bae87a9094d13225c9`. The current shell
  does not find `pw.x` through `PATH`; the dependency doctor resolves both
  binaries when their explicit paths are supplied.
- `$ESPRESSO_PSEUDO` is set outside the repository. Its root PSlibrary
  generation contains 154 UPFs and a 154-entry manifest. The recorded UP-03
  inspection found 88 structurally passing files and 66 failing variants
  across 55 elements; the build report contains two failed Au inputs, surfaced
  under UP-04. Host-relevant C, N, O, B, Si, P, H, and Mg-`spn` passed the
  static gate; Mg-`spnl` did not. Passing UP-03 is only structural eligibility,
  not scientific approval.
- The same external directory currently also contains nested Ceresoli, GBRV,
  PseudoDojo, and SSSP collections (271 additional UPFs). A recursive doctor
  audit therefore sees 425 files and reports the combined directory as
  `PARTIAL` (including non-GIPAW, non-PAW, non-PBE, and malformed candidates).
  Do not treat this mixed directory or its aggregate audit as an approved
  pseudopotential set. Profiles must pin reviewed per-species files and hashes.
- The retained GP-02 C/N run is in
  [evidence/gp02-c-n-smoke/](evidence/gp02-c-n-smoke/). Its 22 payload hashes
  verify. Tier H/R accepted it as a **non-production executable-interchange
  pass for this QE/GIPAW pair only**: `pw.x` save data was read by `gipaw.x`,
  with matching species/atom metadata, finite hyperfine/EFG blocks, and normal
  termination. It does not validate tensor accuracy, convergence, the full UPF
  set, GP-07 reconstruction quality, QE-04 production settings, or any
  production target capability.
- The check in the current Python 3.13.9 environment found `mpi4py` and PyZFS
  absent. The separate `spinham_env` Python 3.12.16 environment has PyZFS 2.5
  and `mpi4py` 4.1.2 importable. Do not generalize one interpreter's package
  inventory to the other. PyZFS's QE wavefunction interface and route
  compatibility remain unverified.

## Implementation and evidence boundary

| Area | Ground truth |
| --- | --- |
| QE/GIPAW | GP-02 interchange accepted for the retained C/N case only. QE target capabilities remain `prepared_unsupported`; no independent expected tensor or convergence result exists. |
| UP-02/UP-03/UP-04 | Recipe, structural checks, failed-build reporting, and regression tests are implemented. The generated external set remains partial; Tier R review of the implementation and candidate set is open. |
| QE-04 / GP-07 | Open. Smoke settings are one-run values, not approved/converged production parameters. Independent all-electron reconstruction-quality criteria and reference tensors are absent. |
| PyZFS / ZFS | PyZFS availability is interpreter-specific; version/interface compatibility and retained independent `D_SS` evidence remain open. GIPAW does not provide ZFS. |
| VASP / ORCA | VASP is deferred. ORCA EFG is fixture-conditioned; ORCA hyperfine and ZFS remain unsupported. No production parser corpus is available. |
| Calibration / OOD | Software plumbing is present, but the questionnaire currently reports 106 unanswered items. No approved policy or real held-out calibration population exists. |
| Identity / schema | Structure deduplication remains exact and atom-order-sensitive. Isotope mass-number identity and non-exact structure/atom mapping decisions remain open. |
| Model / export | Synthetic model and value-export paths are implemented, but no real Phase-1 corpus, real-data checkpoint/ensemble, approved calibration artifact, or executed PyCCE/QuTiP simulation exists. |
| Execution | Ordinary tests and the lifecycle are offline/synthetic. No live scheduler or production DFT submission is authorized by these artifacts. |

## Current blockers and authority

- **Tier R:** independently review UP-03/UP-04 behavior and the 154-file
  generated root set, keeping the nested-source candidates separate. The
  retained GP-02 evidence review is already recorded; do not repeat or broaden
  its acceptance.
- **Project owner / Tier H:** decide the needed element/source/variant scope,
  provide QE-04 values for any scientifically meaningful pilot, and define
  GP-07 reference tensors and acceptance criteria. Confirm or explicitly
  disposition the smoke-only QE-04 process deviation without treating its
  values as scientific results.
- **Project owner / Tier H:** resolve the remaining protocol data slots
  (including backend builds, QE-01 species files, TR-06 regime matrix,
  TM-11 strain protocol, and UN-03 unit/sign evidence) before production
  claims.
- **Tier H / project owner:** approve calibration/OOD semantics and the
  structure-equivalence, isotope-identity, atom-map, and tensor-frame policy.
- **Project owner:** separately authorize real corpus acquisition and any
  live calculations after the required pilot, provenance, cost, and rights
  reviews.

The binding protocol record is
[docs/backend_protocol_decision.md](docs/backend_protocol_decision.md).
Historical review findings are in
[docs/qe_pilot_set_tier_h_review.md](docs/qe_pilot_set_tier_h_review.md),
[docs/qe_upf_set_v2_tier_h_review.md](docs/qe_upf_set_v2_tier_h_review.md),
and [HANDOFFS_OLD.md](HANDOFFS_OLD.md). Follow
[docs/next_steps.md](docs/next_steps.md) for the current ordered work.

## 2026-12-10 documentation reconciliation

- **Task:** Reconcile repository, environment, evidence, and planning documents;
  archive the long chronological handoff and publish a concise status plus
  actionable next steps.
- **Agent tier:** Tier M (documentation maintenance; no scientific approval).
- **Agent model:** Copilot SDK coding model; exact model ID was not exposed by
  this runtime.
- **Completed:** Inspected the repository state, code/configuration, current
  external dependency audit, retained GP-02 hashes, and existing review and
  next-step documents. Replaced this file with the current summary and moved
  the previous handoff history intact to `HANDOFFS_OLD.md`.
- **Files changed:** `HANDOFFS.md`, `HANDOFFS_OLD.md`,
  `docs/next_steps.md`, `docs/course_of_action.md`,
  `docs/qe_pilot_set_tier_h_review.md`,
  `docs/qe_upf_set_v2_tier_h_review.md`,
  `docs/compatibility.md`, `PHASE1_NEXT_STEPS.md`,
  `OFFLINE_SAFE_WORK_PLAN.md`, and `README.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No scientific ruling or new
  numerical parameter was introduced. Status is bounded by the protocol and
  Tier H/R records linked above and the committed GP-02 evidence bundle.
- **Tests run and results:** `python -m pytest -q`: 301 passed, 3 warnings;
  `ruff check .`: passed; `git diff --check`: passed. The root UPF manifest
  verified 154/154 entries and the GP-02 manifest verified 22/22 payloads.
- **Tests not run / why:** No DFT calculation was run; this task is a
  documentation reconciliation and the retained GP-02 run is already present.
- **Known risks:** External pseudopotential collections are outside Git and the
  combined directory is partial. Its status can change independently of this
  checkout.
- **Blocked by:** Owner/Tier H decisions and Tier R review listed above.
- **Recommended next task:** Tier R reviews UP-03/UP-04 implementation and the
  generated root-set evidence; then follow the gated owner/Tier H tasks in
  `docs/next_steps.md`.
- **Required next-agent tier:** Tier R for the implementation/evidence review;
  project owner/Tier H for scientific decisions.
- **Recommended next model:** A Tier R model different from the UPF
  implementation author; verify the available model picker.
- **Fallback next model:** Another heavy independent-review model available in
  the picker.
- **Escalation questions for Tier H:** Which species and source/variant
  families are required; what QE-04 protocol and independent references define
  the next scientific pilot; what GP-07 acceptance criteria apply?
