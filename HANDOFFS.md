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

- **Tier R:** UP-03/UP-04 and the 154-file root-set review is complete. A
  low-severity checksum-manifest verification gap is recorded below; the
  current manifest matched. This is not scientific approval, and the aggregate
  external collection remains partial.
- **Project owner / Tier H:** decide the needed element/source/variant scope
  (QE-01 now ruled for eight pilot species; owner confirmation of scope and
  license stance remains), provide QE-04 values for any scientifically
  meaningful pilot, and define
  GP-07 reference tensors and acceptance criteria. Confirm or explicitly
  disposition the smoke-only QE-04 process deviation without treating its
  values as scientific results.
- **Project owner / Tier H:** resolve the remaining protocol data slots
  (including backend builds, TR-06 regime matrix,
  TM-11 strain protocol, and UN-03 unit/sign evidence) before production
  claims.
- **Tier H / project owner:** approve calibration/OOD semantics and the
  structure-equivalence, isotope-identity, atom-map, and tensor-frame policy.
- **Project owner:** separately authorize real corpus acquisition and any
  live calculations after the required pilot, provenance, cost, and rights
  reviews.

## 2026-12-10 QE-01 species policy decision and species smokes

- **Task:** Tier H ruling on QE-01 (UPF family, variant, failure disposition,
  per-species pins), then owner-authorized species interchange smokes and
  expansion hooks.
- **Agent tier:** Tier H (decision) plus the tooling needed to execute it.
- **Agent model:** Exact model ID was not exposed by the runtime.
- **Owner decisions recorded:** Limited eight-species pilot approved (C, N, B,
  O, Mg, Si, P, H); no expansion now, but hooks requested; smoke runs for B, O,
  Mg, Si, P, H authorized. Redistribution/license stance not yet stated.
- **Completed:** Re-verified the root set (88 pass / 66 fail, hashes). Wrote
  [QE-01-SPECIES-POLICY-v0.2](docs/qe01_species_policy_tier_h_decision.md).
  Added `configs/qe_species_pins.yaml`, `configs/qe_smoke_cases/` and
  `scripts/qe_species_smoke.py` (`verify-pins`, `propose-pin`, `smoke`), with
  tests. Ran five serial smoke cases with the pinned `pw.x`/`gipaw.x` and
  retained them in `evidence/gp02b-species-smoke/` (not committed; 47 MB with
  wavefunctions). **B, P, Si, Mg, O pass; H fails**: `gipaw.x` Fermi contact is
  NaN for H because no UPF mesh point lies inside the Thomson radius (0/0 in
  `hyperfine.f90`). H is `interchange_failed` and blocked for GIPAW cells.
- **Files changed:** `docs/qe01_species_policy_tier_h_decision.md` (new),
  `configs/qe_species_pins.yaml` (new), `configs/qe_smoke_cases/*.yaml` (new),
  `scripts/qe_species_smoke.py` (new), `tests/test_qe_species_smoke.py` (new),
  `evidence/gp02b-species-smoke/` (new), `docs/backend_protocol_decision.md`,
  `docs/next_steps.md`, `HANDOFFS.md`.
- **Public API/implementation:** New standalone script only; no change to the
  package, backends, or `configs/dft_backends.yaml`.
- **Scientific assumptions:** Smoke cutoffs are UPF header minima rounded up,
  cells are unrelaxed, one Gamma point (explicit automatic grid, no `K_POINTS
  gamma`, no `spline_ps`), cells fully enriched in NMR-active isotopes
  (isotope masses entered from standard values; they do not affect static
  output). Nothing validates tensor accuracy, convergence, GP-07 or QE-04.
- **Tests run:** `python -m pytest -q`: 306 passed, 3 warnings; `ruff check .`
  passed; `git diff --check` passed. DFT was run only for the authorized smokes;
  each case's `SHA256SUMS` verifies.
- **Known risks:** H (and by inference Z <= 4 species) can give NaN contacts
  with this mesh; a scratch `use_rt_avg = .false.` run was finite but is not
  adopted or retained. 3C-SiC and N-on-O MgO were used, not the 4H polytype or
  hBN.
- **Blocked by / owner action:** Tier H/owner ruling on the H blocker
  (QE01-10); license stance; any new species via the QE01-11 workflow; Tier R
  review of the pins, harness and `gp02b` evidence.
- **Recommended next task:** Tier M: wire QE01-3/7/9 into the backend profile
  schema, `SHA256SUMS` content check, and non-finite-block detection in the
  production run record. Tier R reviews the evidence.

## 2026-12-10 independent UPF gate review

- **Task:** Independently review UP-03/UP-04 implementation and the generated
  root PSlibrary set, keeping nested-source candidates distinct.
- **Agent tier:** Tier R; no scientific approval.
- **Agent model:** Exact model ID was not exposed by the runtime.
- **Completed:** The structural UP-03 checks and invalid-candidate filtering
  are implemented and covered by tests. The 154 root UPFs divide into 88
  structurally passing and 66 failing; the manifest has 154 matching entries.
  UP-04 surfaces the two Au generation failures as partial. Mg `spn` passes
  while `spnl` fails. The external directory's 271 nested UPFs are not part of
  the root-set verdict.
- **Finding:** Low severity: `check_pseudopotentials` checks that
  `SHA256SUMS` exists, but does not validate its entries against file bytes.
  The current manifest was independently verified; resolver selection hashes
  candidate files live. No separate root-only manifest/report was available.
- **Files changed:** `HANDOFFS.md`, `docs/next_steps.md`.
- **Public API and implementation:** None changed.
- **Verification:** Read-only review of the implementation, tests, current
  external checksum manifest, and build report. No tests or DFT were run;
  documentation diff checked with `git diff --check`.
- **Remaining owner action:** Select the intended pilot species/source/variant
  scope and pin the chosen files and hashes. Do not treat structural passage
  as scientific approval or the nested aggregate as an approved set.
- **Recommended next task:** Continue with the gated project owner/Tier H
  decisions in `docs/next_steps.md`; retain manifest-content verification as a
  low-severity implementation follow-up.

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

## 2026-12-16 user-supplied UPF intake (QE01-12)

- **Task:** Owner request: a way to provide new UPFs separately from the standard
  generate/download path (a folder or a GitHub link).
- **Agent tier:** Tier H (ruling QE01-12) plus Tier M tooling; an independent
  code-review subagent acted as Tier R. No scientific approval.
- **Agent model:** Exact model ID was not exposed by the runtime.
- **Completed:** Wrote QE01-12 in
  [QE-01-SPECIES-POLICY-v0.3](docs/qe01_species_policy_tier_h_decision.md).
  Added `scripts/upf_intake.py` (`stage`, `verify`): local path or https GitHub
  link (repo, `/tree/`, `/blob/`, raw; `--ref`, `--subdir`) -> shallow git fetch
  with commit recorded -> quarantined, content-addressed copy outside
  `$ESPRESSO_PSEUDO` -> hash, UP-03, element/Z identity check -> `INTAKE.json`,
  `SHA256SUMS`, and `proposed_pins.yaml` (`proposal: true`). `qe_species_smoke`
  now rejects proposal tables (smoke refuses `--allow-proposal`), validates
  `origin`, and forbids mixed origins in one table.
- **Checker fix:** `_inspect_upf` only accepted `"true"`; legacy Fortran
  `"T"` header flags (for example the owner's 2014 `atomic` v5.1
  `C.pbe-n-kjpaw_psl.1.0.0.UPF`, SHA-256 `9900d1ef...3d7`, which differs from the
  pinned C) falsely failed with "PP_GIPAW_ORBITALS is missing". Now accepted;
  that file passes UP-03 structurally only.
- **Tier R findings fixed:** filename/content element mismatch passed UP-03;
  staging inside a local source broke re-staging; a `;`-suffixed URL slipped
  through (params/query/fragment now rejected).
- **Files changed:** `scripts/upf_intake.py` (new), `tests/test_upf_intake.py`
  (new), `scripts/qe_species_smoke.py`, `scripts/bootstrap_dependencies.py`,
  `configs/qe_species_pins.yaml` (comment), `docs/qe01_species_policy_tier_h_decision.md`,
  `docs/backend_protocol_decision.md`, `docs/next_steps.md`, `HANDOFFS.md`.
- **Tests run:** `python -m pytest -q`: 329 passed; `ruff check .` passed. The
  GitHub fetch path was tested against a local git repo only; no network, no DFT.
- **Known risks:** A real github.com fetch is untested here. UP-03 still requires
  PAW/PBE/UPF 2.0.1, so norm-conserving or non-PBE user files are rejected until
  a Tier H record widens the gate. License stance is unreviewed.
- **Blocked by / owner action:** Choose files and license stance for any
  user-supplied set, request the amendment, authorize a smoke run.
- **Recommended next task:** Tier R re-reviews QE01-12 and the intake; Tier M
  then wires pin `origin`/`intake` into the backend profile schema (QE01-3/7/9).

## 2026-12-16 QE pin, checksum, and retained-run enforcement

- **Task:** Complete the latest Tier M recommendation: wire QE01-3/7/9 into
  the backend profile schema, verify `SHA256SUMS` content, and detect
  non-finite GIPAW blocks in reusable run-record logic.
- **Agent tier:** Tier M implementation; no scientific approval and no DFT.
- **Completed:** `BackendProfile` pseudopotential entries now accept strict
  isotope and pin metadata, including `origin` and required intake provenance
  for `user_supplied` files, while rejecting mixed origins. `QEBackend` can
  build QE species bindings from a validated profile, verifies the live UPF
  SHA-256 at preparation time, requires isotope mass/g-factor/Q binding for
  GIPAW, rejects default hyperfine g-factor `1.0`, and requires
  `interchange_evidenced` status. The dependency doctor now verifies manifest
  bytes and reports malformed, missing, escaping, duplicate, and mismatched
  entries. A reusable GIPAW run-record inspector retains warnings and locates
  non-finite occurrences by target block; the smoke harness records this
  status in its manifest.
- **Files changed:** `spinham_ml/dft_backends/resolver.py`,
  `spinham_ml/dft_backends/qe.py`,
  `spinham_ml/dft_backends/run_records.py`,
  `spinham_ml/dft_backends/__init__.py`, `scripts/bootstrap_dependencies.py`,
  `scripts/qe_species_smoke.py`, focused tests, and directly related protocol
  documents.
- **Public API/implementation:** `QEPseudopotential` gains optional
  source/isotope/origin/intake/evidence fields; a validated `BackendProfile`
  can now supply `QEBackend` pseudopotentials. `inspect_gipaw_log` and
  `build_gipaw_run_status` are public package helpers. Exact pin checks are
  injectable in offline tests and default to live file hashing.
- **Scientific assumptions:** None added. `configs/dft_backends.yaml` remains
  empty, all QE target capabilities remain `prepared_unsupported`, and no
  profile, cutoffs, tensor acceptance, or production claim was approved.
- **Verification:** Pylance syntax checks passed for the changed backend core;
  `python -m pytest -q` passed 332 tests with 3 warnings; `ruff check .`,
  `python -m compileall -q spinham_ml tests scripts`, and `git diff --check`
  passed. The 332 count includes a committed excerpt of the retained real H
  GIPAW log; no DFT or network access was used.
- **Known risks:** GIPAW log inspection classifies block names from retained
  text headings; it is deliberately fail-closed but is not a scientific parser.
  Real production-output schema acceptance still needs Tier R-reviewed corpus
  evidence. The current profile schema does not decide canonical isotope
  identity or how multiple isotopes of one element map to QE species types.
- **Blocked by / owner action (expanded):**
  1. **H blocker (QE01-10):** owner/Tier H must choose one remediation:
     regenerate H with a finer inner mesh and review the recipe, approve a
     reviewed `gipaw.x` change, or approve `use_rt_avg = .false.` as a changed
     contact definition. Any changed UPF/build requires a fresh retained
     `diamond_h`-type run and exact hash.
  2. **QE-04 pilot protocol:** owner must name the first pilot host/defect,
     charge, spin state, relaxed geometry, and supply target-specific cutoffs,
     k-mesh, smearing, SCF/convergence, magnetization, charged-cell, and any
     hybrid/Fock settings. No smoke value is eligible by default.
  3. **GP-07 tensor acceptance:** owner/Tier H must provide an independent
     all-electron/reference tensor source and acceptance tolerances, frame/atom
     mapping rules, and reconstruction-quality rationale.
  4. **ED-02 approved profile:** owner/ops must supply the approved exact QE,
     GIPAW, PyZFS, MPI/module/build identities, paths, and version evidence
     required before `configs/dft_backends.yaml` may be populated.
  5. **User-supplied UPF policy:** owner must state redistribution/license
     stance, select exactly one intake file per element, request a Tier H
     amendment, and authorize a smoke for each changed hash.
  6. **Cross-cutting decisions:** owner/Tier H must close TR-06 regime
     matrix, TM-11 strain protocol, UN-03 units/sign/component evidence,
     calibration/OOD semantics, structure equivalence, isotope identity, atom
     mapping, and tensor-frame policy before corresponding production claims.
  7. **Tier R:** independently review the pin/profile schema, checksum
     enforcement, run-record inspector, intake, smoke evidence, and the exact
     hashes/log fixtures. Tier M code completion is not scientific acceptance.
  8. **Live execution:** owner separately authorizes any future corpus
     acquisition, scheduler submission, DFT calculation, or production data
     use after pilot, provenance, cost, and rights review.
- **Recommended next task:** Tier R independently reviews this Tier M package
  and the GP-02/`gp02b` retained evidence. In parallel, obtain owner/Tier H
  answers to the blocker questions listed above; the next Tier M implementation
  depends on those answers and should not invent protocol values.

### Owner responses recorded 2026-12-16

- **H:** Keep H excluded from GIPAW targets now. A reviewed finer-mesh or
  reconstruction-update UPF may enter only as a future UP-02/UP-03/validation
  candidate; rejection or absence of that amendment leaves H fail-closed.
- **Requested pilot:** Diamond NV- with one substitutional 14N, one adjacent
  vacancy, charge `-1`, triplet `S=1`, targets 14N hyperfine, EFG, `D_SS`
  ZFS, and spin-strain. A periodic relaxed geometry must be obtained/generated
  and assigned an immutable file/ID before calculation. The owner has selected
  QE `pw.x` as the intended relaxation engine. No initial defect geometry,
  supercell definition, relaxation settings, or approved ED-02 build is yet
  supplied.
- **QE-04:** The owner described every required field but left all numerical
  values as explicit placeholders: cutoffs, non-gamma k-mesh, smearing,
  convergence, occupations/magnetization, charged-cell handling, and
  hybrid/Fock settings. The prior `44/326 Ry`, `1x1x1 Gamma` smoke values are
  explicitly unapproved and must not be reused as production defaults.
- **GP-07:** Candidate reference approaches and mapping conventions were
  supplied, but exact independent tensor values and numeric tolerances are not
  yet pinned. The stated HSE06 level is not currently eligible under QE01-2,
  which approves PBE only; owner/Tier H must either select PBE or add a
  versioned hybrid-UPF/protocol amendment.
- **Scope/profile/intake:** No additional species beyond the existing eight
  are requested. ED-02 software identities and user-supplied-UPF
  license/selection are `not ready yet`.
- **Cross-cutting decisions:** TR-06, TM-11, UN-03, calibration/OOD,
  structure/isotope identity, atom mapping, and tensor-frame policy remain
  undecided. Spin-strain therefore remains blocked even though it is a target
  desired for the pilot.
- **Execution authorization:** The owner expressed intent to allow live DFT
  on the local workstation. That is not yet a run authorization under the
  protocol because no approved geometry, exact QE-04 values, ED-02 profile,
  GP-07 references, Tier R review, spin-strain protocol, or exact command/cost
  scope exists. No live executable or scheduler may be run from this answer
  alone.
- **Blocking decision to ask next:** Does the owner want the first executable
  pilot to use PBE (within QE01-2) or to request a Tier H amendment for HSE06?
  After that, supply the concrete QE-04 values and an approved ED-02 build
  identity. Tier M must remain offline until all exact inputs are present.

### Owner follow-up: functional choice

- **Decision:** Use PBE for the first NV- pilot, retaining QE01-2 rather than
  opening an HSE06 amendment. The owner does not yet know the QE-04 numeric
  values and does not have a value record ready.
- **Guidance for closing QE-04:** define a small deterministic convergence
  protocol using the exact relaxed NV- structure and pinned C/N files:
  (1) record hardware/software/profile identity; (2) test plane-wave cutoffs as
  a series, with `ecutrho` tied to each trial explicitly rather than by an
  assumed universal ratio; (3) test increasing supercell k-meshes while keeping
  all other fields fixed; (4) compare the requested 14N hyperfine/EFG and
  eventually ZFS tensors, not total energy alone; (5) test SCF and
  force/energy criteria by tightening them until the tensors no longer change
  beyond owner/Tier H tolerances; (6) record a separate charged-cell
  supercell/finite-size study for charge -1; and (7) select spin occupations,
  smearing or fixed-magnetization behavior from triplet-state stability
  evidence. The final locked values, tensor-change tolerances, supercell, and
  trial sequence require a versioned Tier H decision; Tier M may automate the
  approved matrix but must not choose it.
- **Next gate:** A Tier H/owner scientific work package must now fill QE-04 and
  GP-07. Once those values and the ED-02 profile exist, Tier R reviews the
  exact proposed plan before live execution.

### Owner follow-up: QE geometry relaxation

- **Decision:** Use QE `pw.x` to obtain the relaxed NV- geometry when the
  prerequisite profile and relaxation protocol are available.
- **Boundary:** Structure relaxation is a live DFT calculation, not merely
  offline geometry preparation. It requires an approved QE executable/build,
  explicit starting supercell and defect construction, pseudopotential pins,
  PBE calculation settings, charge/spin handling, constraints, convergence
  criteria, and authorization for the exact run.
- **Required owner inputs:** pristine diamond lattice source and defect
  placement/centering convention; supercell dimensions; starting lattice
  parameter; fixed-atom or symmetry constraints; relaxation algorithm and
  force/energy convergence thresholds; whether the cell vectors relax or the
  volume is fixed; k-mesh, cutoffs, smearing/occupations, magnetization,
  charged-cell treatment; and maximum wall time/resource allowance.
- **Next task recommendation:** Add an offline QE `relax` request contract and
  convergence/termination-record fields only after the owner supplies the
  inputs above. Keep execution blocked. A later, separately authorized Tier M
  run may use that exact reviewed request and retain inputs, logs, final
  forces/stress, geometry hashes, and software identity.

### Owner relaxation responses

- **Starting construction:** Use a relatively simple periodic diamond
  supercell. Replace one carbon with nitrogen, remove an adjacent carbon to
  create the vacancy, and define the vacancy-to-nitrogen bond as the intended
  quantization axis. Exact atom indices and immutable starting supercell are
  still required; no canonical `NV-` instance exists yet.
- **Tier H guidance required:** relaxation scope (`ions` versus
  ions-plus-cell/volume), ion/cell algorithm and stop criteria, PBE electronic
  settings, maximum ionic steps, and restart policy are unknown. Tier H must
  specify them rather than Tier M defaulting them.
- **Charged-cell policy:** `-1` total charge is requested, but excess-electron
  setup, neutralizing-background treatment, finite-size correction method, and
  dielectric/reference alignment remain open. The triplet magnetization policy
  remains coupled to QE-04 and must not be inferred.
- **Pseudopotentials:** The currently pinned standard-family C and N files are
  acceptable for the baseline, with future alternate hashes testable only
  through a versioned `propose-pin`/Tier H amendment and an exact retained
  comparison; filenames or hashes must not be silently substituted.
- **Execution mode:** Local direct execution is intended. No scheduler is
  currently required, but the exact `pw.x` path/profile, MPI/OpenMP layout,
  scratch location, and wall-time/resource limit are still absent.
- **Authorization:** Offline preparation only. After a request plan is reviewed,
  provide a simple way to render/launch multiple explicitly named runs so the
  owner can execute an approved convergence matrix locally. The tooling must
  never self-submit or present a generated matrix as scientifically approved.
- **Recommended next task sequence:** Tier H supplies the exact relaxation and
  convergence protocol; Tier R reviews it; Tier M then adds a fail-closed
  offline `pw.x` relaxation-matrix generator with per-run manifests, dry-run
  commands, and retained-output summary/check helpers. Live DFT remains outside
  that implementation task until separately authorized.

## 2026-12-16 NV- pilot protocol (QE-04-NV-PILOT-PROTOCOL-v0.1)

- **Task:** Tier H specification of the relaxation, convergence, and
  spin-strain reproduction protocol requested in the owner responses above;
  independent Tier R review; Tier M work package.
- **Agent tier:** Tier H (protocol); one independent subagent acted as Tier R
  (round 1). No scientific approval, no DFT, no code change.
- **Agent model:** Exact model ID was not exposed by the runtime.
- **Reproduction target (owner-supplied):** Udvarhelyi et al., PRB 98, 075201
  (2018): six spin-strain couplings `h41,h43,h25,h26,h15,h16` from the full ZFS
  matrix (`H = S^T D S`), 512-atom cubic cell, PBE/PAW, Gamma, no spin-orbit.
  Its `D`, `A`, and quadrupole numbers are literature inputs (plausibility
  only). Retained as `docs/references/nv_udvarhelyi2018_extracted_parameters.md`
  (an extraction; Tier H spot-checked frame, Eq. 3, Table I, Appendices B/C).
- **Completed:** [docs/qe04_nv_pilot_tier_h_protocol.md](docs/qe04_nv_pilot_tier_h_protocol.md)
  (rulings NV-01..NV-17, stages S0..S7b, lock rule, GP-07 ladder, Tier M work
  package) and its data form `configs/qe_nv_pilot_protocol.yaml`
  (`status: tier_h_proposed`; unfilled slots are `DATA_SLOT`). Tier R round 1:
  accept with required changes; all 12 blocking findings applied.
- **Files changed:** `docs/qe04_nv_pilot_tier_h_protocol.md` (new),
  `configs/qe_nv_pilot_protocol.yaml` (new),
  `docs/references/nv_udvarhelyi2018_extracted_parameters.md` (new, copy),
  `HANDOFFS.md`, `docs/next_steps.md`.
- **Public API:** none. The YAML is not consumed by any code yet.
- **Scientific assumptions:** Ladders and tolerances are Tier H proposals, not
  results. The protocol mirrors the paper (NV-frame strain series, `1 + eps`,
  ions-only relaxation) but its NV-to-cubic strain rotation is my reading of
  the paper and needs Tier R confirmation. Quadrupole `P = 3Cq/4` for `I=1`
  (the repo's `quadrupole_scalar_mhz` is `Cq`).
- **Known risks / open conflicts:** GP-07 R-B needs an H-terminated cluster but
  QE01-10 excludes H; blocked pending an owner/Tier H choice. No independent
  absolute `D_SS` reference is chosen (TM-09). PyZFS's QE 7.6 interface is
  unverified. S7b is ~25 relaxations per cell size at `n = 4`.
- **Owner actions:** confirm/tighten NV-01..NV-17; ED-02 identities; resources
  per run; ORCA build/basis; H-termination decision; independent `D_SS`
  reference; strain and `n = 4` cost approval; per-stage authorization.
- **Required next steps:** (1) second Tier R review of the revised protocol;
  (2) Tier H sets `status` and the `DATA_SLOT` values or leaves stages refusing;
  (3) Tier M implements the offline work package in the protocol document
  (loader, geometry builder, matrix/inputs, manifests, CLI with the NV-14
  refusals, summarizers, spin-strain conversion tooling with analytic fixtures).
  Tier M must not run DFT, create `AUTHORIZATION.json`/`REVIEW.json`, or fill
  any ladder, tolerance, or `DATA_SLOT`.

### 2026-12-16 second Tier R review

- **Agent tier:** Tier R; read-only scientific/protocol review. No DFT,
  network, parser execution, or code implementation.
- **Verdict:** **Accept with required changes**. Do not set
  `tier_h_accepted_offline_render` and do not begin Tier M rendering.
- **Blocking findings:** S0 still lacks exact non-ladder QE inputs (dynamics,
  `nstep`, energy threshold, occupations, mixing/maxstep/restart policy);
  NV-09's `projwfc.x`/`a1`/`e` procedure and restart-versus-starting-magnetization
  logic are not deterministic; the `n = 3` strain fallback checks only
  `h43/h26/h16` and cannot justify `h41/h25/h15`; and state continuity is not
  explicitly checked at all S4/S5 supercells or selected strain endpoints.
- **Major findings:** `S4_n2_n3_locks` is not a defined stage/artifact and the
  canonical JSON/matrix-hash schema is under-specified; component-wise S7
  repeatability and noise/response units, including a near-zero denominator
  rule, are under-specified.
- **Confirmed:** defect/NV frame, Eq. (3) factors, trace removal for
  `h41/h43`, tensor-shear convention, and the separate `Cq` versus
  `P = 3Cq/4` quadrupole conventions are internally correct.
- **Required next action:** Tier H corrects
  [QE-04-NV-PILOT-PROTOCOL-v0.1](docs/qe04_nv_pilot_tier_h_protocol.md) and
  `configs/qe_nv_pilot_protocol.yaml`, then obtain a short third Tier R
  adjudication of only the six findings above. Tier M remains blocked.

## 2026-12-16 NV- protocol revision 3 (QE-04-NV-PILOT-PROTOCOL-v0.2)

- **Task:** Tier H correction of the six findings of Tier R review 2, then a
  narrow Tier R adjudication (independent read-only subagent, round 3).
- **Agent tier:** Tier H (protocol); subagent acted as Tier R. Documentation and
  YAML only: no code, no DFT, no network, no lock/review/authorization created.
- **Completed:** Revised [the protocol](docs/qe04_nv_pilot_tier_h_protocol.md)
  and `configs/qe_nv_pilot_protocol.yaml` (record now `v0.2`, status still
  `tier_h_proposed`). Added sections: S0 input specification, State-identification
  procedure (NV-09), S7 response/noise/linearity units, Canonical serialization
  and lock-record schemas, and a "Tier H disposition of review 2" table. The
  `n = 3` strain fallback was removed (S7b needs all six series at `n = 4`).
- **Round 3 verdict:** accept with required changes (item 3 resolved; items 1, 2,
  4, 5, 6 partial; one new S7a/S7b dependency conflict). Fixes were then applied
  in the same session **but were not re-reviewed**:
  S0 technical keys/`restart_mode`/species mass and a "no other rendered key" rule;
  k-resolved state criteria (Gamma-only degeneracy/gap/weights, occupations at all
  k, resonant levels fail closed); threshold bootstrap (S1 state check renders
  `observation_only` without the Löwdin threshold; Tier H writes it into
  `LOCK-S1`); orbital-character fingerprint for strained points (per-atom Löwdin
  vector over the 7-atom defect shell, e pairs summed, max component change
  0.05); typed `geometry_ids`/`evidence`/`state_check_outcomes`; `LOCK-S3` now
  requires `LOCK-S2`; responsiveness gated at both `s = 0.005` and `0.01`; D
  repeatability pairs scheduled in S5 at `n = 2, 3, 4`; S7a no longer runs `n = 4`,
  the `n = 3` vs `n = 4` diagnostic is a post-S7b report that only adds uncertainty.
- **Tests run:** before the last edits `python -m pytest -q` 332 passed,
  `ruff check .` passed; YAML parses; `git diff --check` clean. Not re-run after
  the final edits (YAML parse and `git diff --check` were).
- **New Tier H proposals (unreviewed numbers):** `0.05/0.3 eV` level gaps,
  `0.99/0.01` occupations, 1 kbar final-SCF pressure, `etot_conv_thr 1e-8`,
  mixing `plain/0.7`, fingerprint `0.05`, `a0` rounding `0.0001 Å`.
- **Known risks:** The proxy state check is unproven on real data (all criteria
  are thresholds guessed before any NV run; a valence-resonant `a1` would fail
  closed). `D` noise floor `f`, Löwdin threshold, `D_SS` reference, and the R-B
  H-termination conflict remain `DATA_SLOT`/blocked.
- **User disconnected mid-task. What remains, in order:**
  1. **Re-read the doc/YAML for consistency** after the last batch of edits
     (stage table vs sections vs YAML; the S2/S3 ordering and `LOCK-*` graph;
     S7a/S7b wording). Run `python -m pytest -q`, `ruff check .`,
     `git diff --check`.
  2. **Round 4 Tier R** (fresh independent reviewer, narrow): confirm the
     round-3 required changes are resolved and no doc/YAML conflict remains.
  3. If accepted: Tier H sets `status: tier_h_accepted_offline_render` only after
     owner confirmation of NV-01..NV-17 (owner has not yet confirmed), then Tier M
     may implement the offline work package (Tier M item list in the protocol).
     Tier M must not run DFT, write locks/reviews/authorizations, or fill
     `DATA_SLOT`s.
  4. `docs/next_steps.md` was updated to point here (done).
  5. Owner items still open: ED-02 identities, resources, `n = 4`/S7 cost
     approval, R-B termination decision, independent `D_SS` reference, TM-11
     confirmation, per-stage authorization.
- **Required next-agent tier:** Tier R (round 4, different reviewer); then Tier H
  for status; then Tier M.

## 2026-12-17 NV- protocol revision 4 (QE-04-NV-PILOT-PROTOCOL-v0.2)

- **Task:** Continue the remaining items of the previous entry: consistency
  re-read, Tier R re-review, then Tier H dispositions.
- **Agent tier:** Tier H (this agent; documentation and YAML only). Tier R was
  three independent read-only subagents on user-named model families (round 4
  and round 6: GPT-class; round 5: Gemini-class). No Tier M work was started:
  the Tier M gate (`status: tier_h_accepted_offline_render` plus owner
  confirmation of NV-01..NV-17) is not met.
- **Agent model:** Exact model ID was not exposed by the runtime.
- **Completed:** Consistency pass found and fixed: stale review text; S5 needing
  the `n = 4` geometry while requiring only `LOCK-S4-n2n3` (now sub-matrices
  `S5.n2n3`/`S5.n4`, `LOCK-S5` needs `LOCK-S4`); defect-stage `pw.x` inputs that
  existed only in the YAML (new "Defect-stage input specification" with
  `ibrav/nat/ntyp`, deliberately omitted `nbnd`/`nosym`, `projwfc.x` and
  `gipaw.x` inputs). Round 4 (8 findings) and round 5 (3 findings) were
  dispositioned: S1 `unverified` exception with offline re-evaluation before
  `LOCK-S1`; "Sequential matrices and step records" (relax-then-use rule, run
  and tag naming, evidence-only reports, `S2D` chain); typed closed schemas and
  `geometries` with `run_name`; canonical geometry object, site enumeration and
  seeded perturbation; S2 fixed baseline; S6 data slots; full S7 `Q`/`k` series
  table including the `eps_xz` rows (verified by round 5); `f > 0` and
  `pass_size_not_assessed`; resource/executable keys; `-0`-safe decimal regex.
- **Files changed:** `docs/qe04_nv_pilot_tier_h_protocol.md`,
  `configs/qe_nv_pilot_protocol.yaml`, `docs/next_steps.md`, `HANDOFFS.md`.
- **Tests run:** `python -m pytest -q` 332 passed; `ruff check .` passed;
  `git diff --check` clean; YAML parses; the YAML lock graph (23 records) is
  acyclic and closed. No DFT, network, or code change.
- **Reviewer state:** Round 6 findings (evidence-only report for `.relax`, tag
  grammar and run-to-geometry mapping, S1 prerequisite, `S2D` chain,
  `projwfc_x` as an executable, full-string regex) are applied **but not
  re-reviewed**. The `eps_xz` series rows were verified in round 5 only.
- **New Tier H proposals (unreviewed numbers):** S2 baseline `conv_thr 1e-10`,
  k `1x1x1`; defect-stage mixing `local-TF`/`0.3` now stated in the document;
  `lsym = .false.` and `kresolveddos = .true.` for `projwfc.x` (QE-doc based, not
  run; a rejection makes the state check `incomplete`).
- **Known risks:** The sub-matrix scheme multiplies owner review/authorization
  steps (every relax-then-use split); Tier H must write many step records. The
  state-check proxy and all thresholds remain unproven on real data. R-B
  H-termination conflict, `D_SS` reference, and `f` remain open.
- **Owner actions:** Confirm or tighten NV-01..NV-17; accept the sub-matrix
  review burden or request a simpler scheme; ED-02 identities (including
  `projwfc.x`); resources; `n = 4`/S7 cost; R-B termination; `D_SS` reference;
  per-stage authorization.
- **Required next steps, in order:** (1) one short Tier R confirmation (a
  GPT- or Gemini-class reviewer, fresh) of only the round-6 fixes; (2) owner
  confirmation of NV-01..NV-17; (3) Tier H sets `status:
  tier_h_accepted_offline_render`; (4) Tier M (`mai-code-2`, as the user
  specified) implements the offline work package in the protocol document. Tier
  M must not run DFT, write locks/reviews/authorizations, or fill `DATA_SLOT`s.
- **Required next-agent tier:** Tier R (confirmation), then the owner, then
  Tier H (status), then Tier M.

## 2026-12-17 Tier R round 7: confirmation of the round-6 fixes

- **Task:** Step (1) of the previous entry: a short Tier R confirmation of only
  the round-6 fixes to QE-04-NV-PILOT-PROTOCOL-v0.2.
- **Agent tier:** Tier R (read-only review; owner gave explicit permission).
  **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`). The previous entry asked
  for a GPT- or Gemini-class reviewer; the revision-4 author model was not
  recorded, so independence from the Tier H author is not established. The owner
  may want one more non-Claude confirmation after the Tier H fixes.
- **Verdict:** **Accept with required changes.** Resolved: evidence-only report
  for `.relax`/`.restart`/`.scf`; S1 prerequisite; `projwfc_x` executable role;
  full-string decimal regex (tested with `re.fullmatch`). Partial: tag grammar
  and S2D chain.
- **Required (R7-1):** the run-name charset `[a-z0-9._+-]` excludes the upper-case
  `S` that begins every stage name, so no conforming run name exists; also state
  the parse rule (strip the matrix `stage` prefix) and fix the `epszz_p0.005`
  example against the `_`-joined item grammar.
- **Required (R7-2):** the YAML step-record chains (`LOCK-S2.dual/.convthr/.k`,
  `LOCK-S2D.dual/.convthr/.k`) omit the stage prerequisite locks the document's
  chain rule requires; with the direct-prerequisite geometry mapping rule, an
  `S2.dual` matrix cannot reference `G_ref` (only in `LOCK-S1`). Make them agree;
  state the `S2D` geometry and baseline explicitly.
- **Minor:** R7-3 report kind for `.joint`, `.iter<j>`, `S2.final`, `.state`,
  `.gipaw`, `.zfs`; R7-4 stale header ("fresh round-4"), "`projwfc_x_path`"
  in the round-4 table, round 6 not recorded in the protocol document.
- **Files changed:** `docs/qe04_nv_pilot_tier_h_protocol.md` (appended "Tier R
  round 7" record only), `docs/next_steps.md` (NV pilot status), `HANDOFFS.md`.
  The YAML and the protocol body are unchanged (Tier H owns them).
- **Checks:** YAML parses; lock graph 23 records, closed and acyclic;
  `git diff --check` clean. Tests not re-run (documentation only).
- **Required next steps, in order:** (1) Tier H applies R7-1..R7-4 to the
  document and YAML (mechanical; no scientific content reopened); (2) optionally
  a very short Tier R check of R7-1/R7-2 only; (3) owner confirmation of
  NV-01..NV-17 and the sub-matrix review burden; (4) Tier H sets `status:
  tier_h_accepted_offline_render`; (5) Tier M implements the offline work
  package. No DFT, lock, review, or authorization may be created by Tier M.
- **Required next-agent tier:** Tier H.

## 2026-12-17 Tier H revision 5: round-7 findings applied

- **Task:** Step (1) of the previous entry: apply R7-1..R7-4 to
  QE-04-NV-PILOT-PROTOCOL-v0.2, then a short Tier R check (owner permitted a
  subagent on a different model).
- **Agent tier:** Tier H (author); Tier R check by a subagent.
  **Agent models:** author Claude Opus 5.5 (`claude-opus-5-5`); reviewer
  Claude Sonnet 5.5 (`claude-sonnet-5-5`). Same vendor but a different tier.
  **2026-12-17 policy update:** per the reviewer-independence policy now in
  [course_of_action.md](docs/course_of_action.md#1-decision), different
  tiers from the same model family establish independence, so this Sonnet
  check counts as an independent Tier R review; the "not established" call
  below is superseded.
- **Completed:**
  - **R7-1:** run-name charset is now `[A-Za-z0-9._+-]`, with the stage token
    verbatim. The parse rule strips the exact matrix `stage` plus `.`. The tag
    item grammar is defined, and strain items are one item (`epszzp0.005`).
  - **R7-2:** S2 and S2D step records list `LOCK-S1` / `LOCK-S2S3`. Geometry
    mapping is direct-only. `S2D` uses `G_closure` (n = 2, from `LOCK-S2S3`)
    with the S2 fixed baseline.
  - **R7-3:** every non-ladder boundary gets an evidence-only report.
  - **R7-4:** stale text fixed; round-6 record and round-7 disposition added.
  - **Sonnet check:** accept with required changes (R7-1/3/4 resolved, R7-2
    partial). Its RC-1 (S3 cannot reach `G_ref`) was dispositioned as a
    clarification: S3 starts from its own construction, not `G_ref`. Its RC-2
    was applied: sub-matrix prerequisites are enumerated in the doc and in
    YAML `submatrix_prerequisites`; `LOCK-S4` re-lists the n = 2, 3
    geometries; S7b lists `LOCK-S4`.
- **Files changed:** `docs/qe04_nv_pilot_tier_h_protocol.md`,
  `configs/qe_nv_pilot_protocol.yaml`, `docs/next_steps.md`, `HANDOFFS.md`,
  `.claude/HANDOFF.md`. Nothing committed.
- **Tests run:** `python -m pytest -q` 332 passed; `ruff check .` passed;
  `git diff --check` clean; YAML parses; lock graph 23 records, closed and
  acyclic.
- **Scientific assumptions:** none changed. New open risk (recorded in the
  document): PyZFS non-Gamma k support is unverified, and `S2D.k` may need a
  Tier H ruling.
- **Required next steps, in order:**
  1. Optionally, a non-Claude Tier R check of the RC-1/RC-2 dispositions only.
  2. Owner confirmation of NV-01..NV-17 and the sub-matrix review burden.
  3. Tier H sets `status: tier_h_accepted_offline_render`.
  4. Tier M implements the offline work package; no DFT, lock, review or
     authorization.
- **Required next-agent tier:** owner (or optional Tier R), then Tier H.
## 2026-12-17 Owner confirmation session (revision 6)

- **Task:** Step 2 of the previous entry: walk the owner through NV-01..NV-17
  and the sub-matrix review burden, record decisions.
- **Agent tier:** Tier H (recording owner decisions; documentation and YAML
  only). **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`).
- **Completed:**
  - Removed stale duplicate pre-/post-fix sentences left by revision 5 in
    "Sequential matrices and step records" (old `[a-z0-9._+-]` charset and
    `epszz_p0.005` example, duplicated geometry-mapping, prerequisite-chain and
    `S2D` sentences, an orphan sentence) and merged the two header Record ID
    lines. No ruling changed by the cleanup.
  - Owner decisions recorded in the new document section "Owner confirmation
    (2026-12-17)" and YAML `owner_confirmation`: **NV-14 amended to
    stage-level review/authorization** bound to `stage_plan_sha256` (new
    subsection "Stage-level authorization"; YAML `authorization` keys);
    **NV-17/TM-11 confirmed as written**, with S7a gated on the
    strain-rotation/`1 + eps` analytic fixture plus a Tier R check of it;
    **R-B: amend QE01-10** to allow H as passive, non-label termination (R-B
    still blocked until the amendment and a retained validation run exist).
- **Files changed:** `docs/qe04_nv_pilot_tier_h_protocol.md`,
  `configs/qe_nv_pilot_protocol.yaml`, `HANDOFFS.md`, `.claude/HANDOFF.md`.
  Nothing committed.
- **Checks:** YAML parses; `git diff --check` clean; no code reads the YAML.
  Tests not re-run (documentation only).
- **Owner confirmed NV-01..NV-16 as written** (same session; recorded in the
  document table and YAML `owner_confirmation.nv_01_to_nv_16`).
- **Still open (owner):** `n = 4` cost; ED-02 identities; resources; `D_SS` reference; ORCA/basis.
- **Required next steps, in order:** (1) Tier R check of the NV-14
  stage-level amendment only (independent reviewer); (2) Tier H sets
  `status: tier_h_accepted_offline_render`; (3) Tier M implements the offline
  work package, now including `StagePlan` rendering and the strain-rotation
  fixture; (4) separately, Tier H drafts the QE01-10 amendment in
  `docs/qe01_species_policy_tier_h_decision.md`.
- **Required next-agent tier:** Tier R, then Tier H.

### 2026-12-17 Tier R check of the NV-14 stage-level amendment

- **Reviewer:** Tier R, read-only subagent, Claude Sonnet 5.5
  (`claude-sonnet-5-5`); author was Opus 5.5 (independent per the
  course_of_action policy). Scope: the NV-14 amendment only.
- **Verdict:** **accept with required changes.** Design accepted; text not yet
  implementable fail-closed.
- **Blocking:** B1 stale per-sub-matrix review/authorization text (doc ~213-215,
  NV-14 (b)/(c) main clause, Tier M items 1/5/6 and refusal tests ~700-748,
  ~921; YAML ~359); B2 `StagePlan` not a closed canonical schema; B3 doc/YAML
  field names differ and no per-sub-matrix allowed prerequisites; B4 renderer
  hash ill-defined (use explicit path list + SHA-256 of bytes, deps/interpreter);
  B5 record-derived inputs need a per-kind key whitelist and per-run
  `supercell_n` check, ledger to log each sub-matrix hash; B6 run cap and
  restarts/iterations need enumeration, sub-caps, count-at-launch; B7 ledger
  key `(stage_plan_sha256, matrix_sha256, run_name)`, append-only, failed run
  consumed.
- **Minor:** M1 define plan units table (S0, S1, S2, S2D, S3, closure, S4 n2n3,
  S4 n4, S5.n2n3, S5.n4, S6, S7a, S7b); M2 n4 exception scope and enforceable
  no-mixing rule; M3 authorization phrase with hash fragment; M4 YAML
  refusal labels; M6 complete per-sub-matrix prerequisites.
- **Next:** Tier H applies B1-B7 and M1-M4/M6, then a short Tier R recheck;
  then `status: tier_h_accepted_offline_render`.

### 2026-12-17 Tier H revisions 7-9 and Tier R acceptance of the NV-14 amendment

- **Agent tier/models:** Tier H author Claude Opus 5.5; Tier R reviewers were
  fresh read-only Claude Sonnet 5.5 subagents (recheck, then final
  confirmation; the N1 confirmation was by the final-confirmation reviewer).
- **Completed:** Revision 7 applied B1-B7/M1-M4/M6 (closed `StagePlan` schema,
  13 plan units, enumerated run names, `record_derived_keys` whitelist, renderer
  identity, restart verdict `relax_not_converged`, ledger, authorization
  phrase). Recheck: accept with required changes, giving R1-R4. Revision 8
  applied them (canonical_json fields, per-predecessor dependents,
  `S2S3.iter<j>.<stage>` and `<step>.ext<m>` naming, S7b/S4.n4 prerequisites,
  `gates` field, closed hash-chained ledger and `init-ledger`). The final
  confirmation found N1 (repeated-ladder prerequisites). Revision 9 fixed it,
  along with the optional notes on extension timing, flock, and one
  `launch_end` per run. **Final Tier R verdict: accept.**
- **Process change introduced:** the `S4.n4` plan needs `LOCK-S4-n2n3`, and
  `LOCK-S7b` now also needs `LOCK-S4`. No scientific value changed.
- **Files:** `docs/qe04_nv_pilot_tier_h_protocol.md`,
  `configs/qe_nv_pilot_protocol.yaml`, `HANDOFFS.md`, `.claude/HANDOFF.md`.
  Nothing committed. YAML parses; lock graph 23 records, closed, acyclic;
  `git diff --check` clean; tests not re-run (no code changed).
- **Next:** (1) Tier H sets `status: tier_h_accepted_offline_render`;
  (2) Tier M implements the offline work package, including `StagePlan`,
  ledger and `init-ledger`, and the strain-rotation fixture. No DFT, lock,
  review or authorization. (3) Separately, Tier H drafts the QE01-10 H-termination
  amendment.

### 2026-12-17 Status set: tier_h_accepted_offline_render

- **Owner instruction** in session; set by Tier H (Claude Opus 5.5).
  `configs/qe_nv_pilot_protocol.yaml` `status: tier_h_accepted_offline_render`
  (`approves_production: false` unchanged); protocol document header, Status
  paragraph and owner table updated; `docs/next_steps.md` NV section rewritten.
- **Meaning:** Tier M may render offline request trees. No DFT, lock, review,
  authorization or `DATA_SLOT` fill.
- **Required next-agent tier:** Tier M (the user earlier named `mai-code-2`),
  implementing the protocol's "Tier M work package".

## 2026-12-17 Tier M NV- offline work package, first tranche (items 1, 2, 4, 8)

- **Task:** Implement the offline work package of QE-04-NV-PILOT-PROTOCOL-v0.2.
- **Agent tier:** Tier M. **Agent model:** Claude Sonnet 5.5 (`claude-sonnet-5-5`).
  No DFT, network, lock, review, authorization, or `DATA_SLOT` fill. No tolerance,
  ladder, or `status` changed.
- **Completed (new files, uncommitted):**
  - `spinham_ml/dft_backends/qe_protocol.py`: canonical JSON/decimal strings and
    hashes; strict loader (unknown keys, wrong record/status refuse; `Protocol.get`
    refuses and names missing or `DATA_SLOT` fields); closed-schema validators for
    `LockRecord` (with `lock_sha256` check) and the `matrix_sha256` object; run-name
    parse rule; geometry builder (63/215/511 atoms, N first, canonical object and
    ID, seeded perturbation, `defect.json` content, C3v bond spread).
  - `spinham_ml/dft_backends/qe_nv_render.py`: key-for-key S0, defect `scf`/`relax`,
    NV-10 symmetry-check, NV-09 state-check, `projwfc.x` and `gipaw.x` inputs. Fixed
    values are read from the protocol YAML.
  - `spinham_ml/dft_backends/nv_spin_strain.py`: NV frame, strain rotation and
    `1 + eps` cell transform, NV-15 forward model and series-table inversion,
    Appendix C `h`/`g`/hybrid conversions, NV-16/17 fit, noise, response,
    even-residual, verdict and redundancy reports.
  - `tests/test_qe_nv_pilot.py`: 53 tests, including analytic fixtures per row, the
    Table I round trip to 1e-9, and Table I/II checks.
- **Checks:** `python -m pytest -q` 385 passed; `ruff check .` passed;
  `compileall` and `git diff --check` clean.
- **Interpretation to confirm (Tier R):** the S0 final-SCF input omits `&ions`,
  `&cell` and the relax-only thresholds; the `xz`-channel `S15` term is unused in
  `h_to_g` (the Table values do not need it); the strain-rotation fixture checks
  `R eps R^T` and `(1+eps)v` but the required Tier R check of it is still open, so
  S7a stays gated.
- **NOT done (remaining items):** item 1 prerequisite-lock graph walking and
  executable/UPF pin hash verification through the resolver; item 3 matrix
  expansion and `StagePlan` rendering; item 5 per-run manifests; item 6 CLI
  `scripts/qe_nv_pilot.py` (`build-geometry`, `render`, `dry-run`, `check`,
  `init-ledger`, `summarize`, `authorize`, `launch`), the ledger, and all NV-14
  refusal tests; item 7 summarizer and the state-check/S7 checkers on retained
  outputs. Agents must never run `authorize`.
- **Recommended next task:** Tier M item 3 (matrix expansion and closed `StagePlan`
  schema), then items 5 and 6.

## 2026-12-17 Tier M NV- offline work package, second tranche (item 3)

- **Task:** Tier M item 3: matrix expansion and the closed `StagePlan` schema.
- **Agent tier:** Tier M. **Agent model:** Claude Sonnet 5.5 (`claude-sonnet-5-5`).
  No DFT, network, lock, review, authorization, `DATA_SLOT` fill, tolerance,
  ladder or `status` change.
- **Completed (new files, uncommitted):**
  - `spinham_ml/dft_backends/qe_nv_matrix.py`: plan-unit table read from the YAML
    `authorization.plan_units`; stage-token matching and `unit_for_stage`;
    `expand_unit` (S0, S1, S2, S3, S2S3, S2D, S4.n2n3, S4.n4, S5.n2n3, S5.n4, S7a,
    S7b) producing sub-matrices with enumerated run names, resolved direct
    `allowed_prerequisites`, `record_derived_keys`, `optional` and sizes;
    relax / restart1-2 / per-predecessor dependents; `check_unit_invariants`
    (stage in unit, unique names, size in unit, prerequisite invariant, one
    relaxation predecessor, restarts optional); closed `StagePlan` validator
    (`validate_stage_plan`, cross-checked against the protocol expansion) and
    `build_stage_plan`; `compute_renderer_identity`, `pip_freeze_digest`,
    `repo_modules_in_sys_modules`.
  - `spinham_ml/dft_backends/qe_protocol.py`: added `STAGE_PLAN_RECORD` only.
  - `tests/test_qe_nv_matrix.py`: 57 tests.
- **Checks:** `python -m pytest -q` 442 passed; `ruff check .` passed;
  `compileall` and `git diff --check` clean.
- **Refusals by design:** S6 (data slots); S4.n4, S5.n4, S7b while
  `owner_confirmation.n4_cost` is `pending`; S7 without the NV-17 owner record.
- **Unresolved, Tier H ruling needed (`UNRESOLVED` in the module; these units
  refuse to expand or plan):**
  1. The rank-count reproducibility reruns (S0, S2.final, S5 zero-strain pairs)
     need a different MPI rank count, but a plan holds one `resources` entry per
     `supercell_n` and launch requires resources equal to it.
  2. The S4 `n = 3` `k = 1` vs `k = 2` check: it is not stated whether both k
     values relax or only re-run SCF/GIPAW.
  Consequently only S1, S3, S2S3, S2D and S7a can currently be planned.
- **Interpretations to confirm (Tier R):** joint-check and S7a higher-setting runs
  use symbolic tags (`ecutwfcup`, `dualup`, `convthrup`, `kup`, `ecutup`); their
  values are a ladder successor of a record value, not equal to it, so the launch
  check (item 6) must allow that for those tags, and S4 `k` is derived by the
  `max(1, round(k2*2/n))` rule. Matrix suffix groupings (`scf` = scf+gipaw or
  scf+zfs, `state` separate) and `S1` having only a state dependent are my reading.
  Repeated-ladder plans (`S2S3.iter<j>.S2.*`) and `.ext<m>` extension stages are
  not implemented.
- **NOT done:** item 1 prerequisite-lock graph walking and resolver pin
  verification; item 5 per-run manifests; item 6 CLI `scripts/qe_nv_pilot.py`,
  ledger and NV-14 refusal tests; item 7 summarizer/checkers. Agents must never
  run `authorize`.
- **Recommended next task:** Tier H rules on the two unresolved items above, then
  Tier M items 5 and 6 (per-run manifests, ledger, CLI).

## 2026-12-17 Tier H rulings on the Tier M open items (protocol revision 10)

- **Task:** Rule on the two `UNRESOLVED` items from the Tier M second tranche.
- **Agent tier:** Tier H. **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`).
  Document and repository reading only. No DFT, lock, review, authorization,
  `DATA_SLOT` fill, tolerance, ladder or `status` change. No code changed.
- **Changed (uncommitted):** `docs/qe04_nv_pilot_tier_h_protocol.md` (revision
  10: new section "Tier H rulings on Tier M open items (revision 10)", plus
  cross-references in the S4 row, the reproducibility rule, the step-record
  bullets, the stage-plan `resources` schema, launch check 3 and the refusal
  list); `configs/qe_nv_pilot_protocol.yaml` (nested keys only:
  `S0.reproducibility_rerun`, `S2.final_submatrix_runs`, `S4.extra_check`,
  `repeatability_pairs`, `stage_plan.resources_entry`/`resources_roles`/`rep_runs`).
- **R10-1 (rank-count reruns):** kind `rep`, same sub-matrix as the partner,
  tag `<partner kind>_<partner tag>`. `resources` entries gain `role`
  (`primary` | `rep`). Rep runs use the `rep` entry, whose `mpi_ranks` must
  differ from the `primary` entry. The input must equal the partner's except
  run-location keys and a geometry taken from a rep relaxation. S0 reruns the
  `lock` vc-relax and its final SCF and compares the unrounded `a0` within
  0.0002 Å. `S2.final` gains a fresh `scf`/`gipaw` `lock` pair plus its reps.
  S5 adds `rep.scf_n<k>`/`rep.zfs_n<k>` at each `n`. The stage-plan
  `schema_version` stays 1.
- **R10-2 (S4 `n = 3` k check):** one relaxation at `k_3`. `S4.n3.scf` adds
  `scf`/`gipaw` runs tagged `n3_kup` (`kup` = S2 k-ladder successor of `k_3`).
  It passes if hyperfine and EFG agree within the full S2 tolerances and each
  force component changes by at most the locked `forc_conv_thr`. On failure
  there is no `LOCK-S4-n2n3`, the work escalates to Tier H, and `S4.n4` stays
  blocked. When `k_3 = 2` the check is 2 vs 3, not the literal 1 vs 2
  (owner-confirmed 2026-12-17).
- **Checks:** `python -m pytest -q` 442 passed; `ruff check .` passed;
  `git diff --check` clean; the YAML parses.
- **Gate:** Tier R must check revision 10 before any `REVIEW.json` for the
  units S0, S2, S4.n2n3, S4.n4, S5.n2n3 and S5.n4. Tier M may implement it
  offline now.
- **Still open for Tier R (from Tier M):** S0 final-SCF key set, unused `xz`
  `S15` term, the strain-rotation fixture check (S7a gate), symbolic `*up`
  tags, matrix suffix groupings.
- **Recommended next task:** Tier M: remove the `UNRESOLVED` entries and
  implement R10-1 and R10-2 in `qe_nv_matrix.py` (rep runs in `_expand_s0`,
  `S2.final`, `_expand_s5`; `n3_kup` in `_expand_s4`; `role` in the
  `StagePlan` resources validator, with refusal tests). Then items 5 and 6.
  In parallel, Tier R checks revision 10.

## 2026-12-17 Tier M NV- offline work package, third tranche (R10-1, R10-2)

- **Task:** Implement Tier H revision-10 rulings R10-1 and R10-2 in the matrix
  expander and the `StagePlan` validator.
- **Agent tier:** Tier M. **Agent model:** Claude Sonnet 5.5 (`claude-sonnet-5-5`).
  No DFT, network, lock, review, authorization, `DATA_SLOT` fill, tolerance,
  ladder or `status` change.
- **Completed (uncommitted):** `spinham_ml/dft_backends/qe_nv_matrix.py`:
  `UNRESOLVED` is now empty; `SubMatrix.rep_sizes`; `rep` runs in
  `S0.joint.relax`, `S0.joint.scf` (first pass only, not restarts),
  `S2.final` (`scf.lock`, `gipaw.lock`, `rep.scf_lock`, `rep.gipaw_lock`) and
  `S5.<unit>` (`rep.scf_n<k>`, `rep.zfs_n<k>`); `S4.n3.scf` gains
  `scf.n3_kup` and `gipaw.n3_kup` runs; partner check `_check_rep_runs`;
  `resources` entries carry `role` (`primary` | `rep`), sorted by
  `(supercell_n, role)`, with checks: rep entry has a primary, rep
  `mpi_ranks` differs, rep entry exists exactly when rep runs exist (and per
  size against the protocol expansion). `tests/test_qe_nv_matrix.py`
  updated and extended (457 tests total).
- **Checks:** `python -m pytest -q` 457 passed; `ruff check .` passed;
  `compileall` and `git diff --check` clean.
- **Interpretations to confirm (Tier R):** run names keep the existing
  `<stage>.<kind>.<tag>` convention, so the R10-2 runs are
  `S4.n3.scf.scf.n3_kup` and `S4.n3.scf.gipaw.n3_kup` (the ruling's
  `S4.n3.scf.n3_kup` is shorthand); `n3_kup` runs and S0 reps are added to the
  first-pass sub-matrix only, not to restart sub-matrices; the S0 rep size is
  `supercell_n` 0. The launch check (item 6) must treat `kup` like the other
  `*up` tags and select `rep` resources for kind `rep`.
- **NOT done:** item 1 prerequisite-lock graph walking and resolver pin
  verification; item 5 per-run manifests; item 6 CLI `scripts/qe_nv_pilot.py`,
  ledger and NV-14 refusal tests; item 7 summarizer/checkers. Repeated-ladder
  plans and `.ext<m>` stages still not implemented. Agents must never run
  `authorize`.
- **Recommended next task:** Tier M items 5 and 6 (per-run manifests, ledger,
  CLI), in parallel with Tier R checking revision 10.

## 2026-12-17 Tier H rulings on the third-tranche review (protocol revision 11)

- **Task:** Rule on two issues that an independent Opus review found in the
  Tier M third tranche.
- **Agent tier:** Tier H. **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`).
  Document and repository reading only. No DFT, lock, review, authorization,
  `DATA_SLOT` fill, tolerance, ladder, run-cap or `status` change. No code
  or tests changed.
- **Changed (uncommitted):** `docs/qe04_nv_pilot_tier_h_protocol.md` (record
  ID now revision 11; new section "Tier H rulings on the Tier M third tranche
  (revision 11)"; R10-2 item 1 names corrected; short cross-references in
  the step-record bullets and "Restarts and iterations");
  `configs/qe_nv_pilot_protocol.yaml` (nested keys only:
  `S0...reproducibility_rerun.restarts`, `S4...extra_check.extra_runs`
  respelled plus `extra_check.restarts`, `stage_plan.rep_runs.restarts`).
  The lock-prerequisite graph is unchanged.
- **R11-1 (restarts):** the R10 runs follow their partners. Every
  `<stage>.restart<k>` holds the same rep relaxation, and every
  `<stage>.restart<k>.<suffix>` holds the same rep and `n3_kup` runs. Examples:
  `S0.joint.restart<k>.rep.relax_lock`,
  `S0.joint.restart<k>.scf.rep.scf_lock`, and
  `S4.n3.restart<k>.scf.{scf,gipaw}.n3_kup`. A restart rep relaxation has its
  partner's exact input. A relax record is `locked` only if every launched
  relaxation converged, the rep included. Checks are evaluated only on the
  dependents of the `locked` relax record. A missing pair fails closed: no
  `LOCK-S0.joint` or `LOCK-S4-n2n3`, and the work escalates to Tier H. The
  extra runs count towards the owner's cap. The `.state` sub-matrices get no
  `n3_kup` run.
- **R11-2 (names):** the correct spelling is `S4.n3.scf.scf.n3_kup` and
  `S4.n3.scf.gipaw.n3_kup` (code was right; doc and YAML fixed). The S0, S2
  and S5 R10 names were checked and agree with the code and the parse rule.
- **Checks:** the YAML parses; `git diff --check` is clean; `python -m pytest -q`
  457 passed.
- **Gate:** Tier R checks revisions 10 and 11 together before any
  `REVIEW.json` for S0, S2, S4.n2n3, S4.n4, S5.n2n3 or S5.n4.
- **Recommended next task (Tier M):** in `qe_nv_matrix.py` `_relax_chain`,
  apply `extras` (relax and dependent suffixes, with rep sizes) to every
  index, not just `index == 0`, and update the docstring. In
  `tests/test_qe_nv_matrix.py`, change `test_r10_1_s0_rep_runs` (it currently
  asserts that `S0.joint.restart1.scf` has no rep sizes) to expect the restart
  rep runs with rep sizes `(0,)`, and extend `test_r10_2_s4_n3_kup_runs` to
  cover `S4.n3.restart<k>.scf`. Non-ruling follow-ups:
  - The launch check must resolve the suffixed `n3_kup` tag and select `rep`
    resources by kind.
  - The rep partner's size should be tied to its `rep` entry's size.
  - `validate_stage_plan` should require `protocol`.
  - The renderer should derive the `starting_magnetization` indices from
    `species_order`.

  After that, Tier M items 5 and 6.

## 2026-12-17 Tier M fourth tranche (R11 follow-ups)

- **Task:** Implement the six offline follow-ups from protocol revision 11.
- **Agent tier:** Tier M. **Agent model:** Claude Sonnet 5.5
  (`claude-sonnet-5-5`). Offline only: no DFT, lock, review, authorization,
  `DATA_SLOT` fill, tolerance, ladder or `status` change. Protocol doc and YAML
  untouched.
- **Changed (uncommitted):**
  - `spinham_ml/dft_backends/qe_nv_matrix.py`: `_relax_chain` applies `extras`
    at every index (relax extras to `<base>.restart<k>`, dependent extras to
    every `<prefix>.<suffix>`; `.state` gets none; restarts stay optional);
    `_check_rep_runs` ties each rep partner's size (`n<k>` tag, else the sole
    sub-matrix size) to `rep_sizes`, and `rep_sizes` must equal the partner
    sizes used; new pure helpers `parse_symbolic_tag`, `ladder_successor`,
    `resolve_symbolic_tag` (handles `kup`, `n3_kup`, `ecutwfcup`, `ecutup`,
    `dualup`, `convthrup`) and `select_resources` (kind `rep` -> `rep` entry);
    `validate_stage_plan(plan, protocol)` now requires `protocol` (None raises
    `ProtocolError`; omission is a `TypeError`).
  - `spinham_ml/dft_backends/qe_nv_render.py`: state-check
    `starting_magnetization(i)` indices come from `species_order`.
  - `tests/test_qe_nv_matrix.py`, `tests/test_qe_nv_pilot.py`: updated
    `test_r10_1_s0_rep_runs` and `test_r10_2_s4_n3_kup_runs` (restart cases,
    `_check_rep_runs` on every sub-matrix); new tests for S0/S2 plans with rep
    resources, partner-size tie (failing cases), symbolic tags, resource
    selection, required protocol, and swapped `species_order`.
- **Checks:** `python -m pytest -q` 463 passed; `ruff check .` clean;
  `python -m compileall -q spinham_ml tests scripts` clean; `git diff --check`
  clean.
- **NOT done:** item 1 prerequisite-lock graph walking and resolver pin
  verification; item 5 per-run manifests; item 6 CLI `scripts/qe_nv_pilot.py`,
  ledger and NV-14 refusal tests; item 7 summarizer/checkers. The new helpers
  are not yet wired to a launch check. Agents must never run `authorize`.
- **Recommended next task:** Tier M items 5 and 6 (manifests, ledger, CLI),
  using `resolve_symbolic_tag` and `select_resources`; Tier R checks
  revisions 10 and 11.

## 2026-12-17 Tier M fifth tranche (items 1, 5, 6: locks, manifests, ledger, CLI)

- **Task:** Implement work-package item 1 (lock-graph walking, executable/UPF
  pin verification), item 5 (per-run manifests) and item 6 (CLI, ledger, NV-14
  refusals).
- **Agent tier:** Tier M. **Agent model:** Claude Sonnet 5.5
  (`claude-sonnet-5-5`). Offline only: no DFT, no network, no real executable
  run; no lock, review, authorization, `DATA_SLOT`, tolerance, ladder or
  `status` change; protocol doc and YAML untouched. `authorize` was never run
  against repo state (tests call `write_authorization` on tmp paths only).
- **Created (uncommitted):**
  - `spinham_ml/dft_backends/qe_nv_locks.py`: lock store reader, transitive
    `verify_lock_graph` (closed schema, stored `.sha256`, own name, YAML
    `lock_records.prerequisites` equality when listed, dependency hash
    equality, plan/matrix hash equality, cycle refusal), executables hashed via
    `resolver.resolve_executable(explicit_path=...)`, UPF hashes against the
    species pin table.
  - `spinham_ml/dft_backends/qe_nv_ledger.py`: hash-chained canonical JSONL
    ledger (`init_ledger`, `validate_chain`, `LockedLedger` with `flock`,
    fsynced append, replay by run name, per-plan start count), closed
    `REVIEW.json` and `AUTHORIZATION.json` schemas, `write_authorization`
    (needs `interactive=True` and the exact phrase).
  - `spinham_ml/dft_backends/qe_nv_launch.py`: run specs, input re-render,
    run directories with `manifest.json` and `SHA256SUMS`, matrix object
    writer, `check_launch` (all stage-plan checks 1 to 7 plus review and
    authorization binding), `dry_run`, `launch` (needs `execute=True`; ledger
    `launch_start` fsynced before each process; sequential, no retry),
    `render_plan`. Uses `parse_symbolic_tag`, `resolve`-style ladder
    successor, `select_resources`.
  - `scripts/qe_nv_pilot.py` (thin): `build-geometry`, `render`, `dry-run`,
    `check`, `init-ledger` (TTY), `summarize` (ledger only), `authorize` (TTY +
    phrase), `launch` (`--execute`).
  - `tests/test_qe_nv_launch.py` (66 tests, tmp dirs, stub executable and
    injected runner).
- **Checks:** `python -m pytest -q` 523 passed; `ruff check .` clean;
  `compileall` clean; `git diff --check` clean.
- **Interpretations needing Tier R/H:**
  1. Run dir layout, `run_spec.json` (render parameters, re-rendered at
     launch), owner config JSON, `REVIEW.json`/`AUTHORIZATION.json` schemas
     (`QE-04-NV-PILOT-REVIEW`, `...-AUTHORIZATION`) and the manifest fields are
     Tier M inventions; the protocol fixes only the hashes and the phrase.
  2. S0 `geometry_id` (no geometry object exists for the 2-atom cell) is the
     canonical hash of `{schema_version, supercell_n 0, a_angstrom,
     cell_rows_angstrom}`.
  3. `locked_values` keys are assumed to be the record-derived key names
     (`ecutwfc`, `ecutrho`, `conv_thr`, `k_grid`) plus `a0_angstrom` for the
     constructed geometries; a constructed (non-record) geometry must equal
     `build_nv_geometry` (+ `perturb_geometry` with a YAML seed) at a locked
     `a0_angstrom`.
  4. `n3_kup` base value is `k_rule(k_grid of LOCK-S2S3, 3)` with halves rounded
     up (`max(1, round(2 k / n))`); in S4 stages `k_grid` must equal that rule.
     `dualup` symbolic tags are refused (no ladder mapping defined).
  5. "Fixed" (non-record) values are the union of the YAML ladders, S1
     provisional values and baselines per setting; `forc_conv_thr` is not
     checked because the renderer fixes it from the protocol.
  6. A rep run's input must equal its partner's outside `prefix`, `outdir`,
     `title`, `tmp_dir` and, for `scf`/`gipaw`/`zfs` partners, the geometry
     blocks; outdir must lie under the plan `scratch_dir`.
  7. MPI: `mpi_ranks > 1` needs an owner `--mpi-launcher` path (not hashed,
     not in the plan); commands are `[launcher, -np, N, exe, -in, file]`.
     Timeouts (`wall_time_seconds`) are recorded as exit code `-9`.
  8. No `zfs` (PyZFS) input renderer exists, so `zfs` runs cannot be rendered.
- **NOT done:** item 7 summarizer/state-check/S7 checkers (`summarize` only
  reports the ledger); repeated-ladder plans (`S2S3.iter<j>.S2.*`) and
  `.ext<m>` stages; PyZFS inputs; real-repo renderer-source check passes only
  after the renderer files are committed (they are currently untracked, so a
  real `render` will refuse). Agents must never run `authorize` or
  `init-ledger`.
- **Recommended next task:** Tier R review of the interpretations above, then
  Tier M item 7.

## 2026-12-17 Tier H rulings on the Tier R review (protocol revision 12)

- **Task:** Rule on the Tier R findings that needed Tier H (R12-1, R12-2,
  R12-3, R12-4, R12-7, R12-8, R12-9).
- **Agent tier:** Tier H. **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`).
  Document and repository reading only. No DFT, lock, review, authorization,
  `DATA_SLOT` fill, tolerance, ladder, run-cap or `status` change. No code
  or tests changed (Tier M was working on them at the same time).
- **Changed (uncommitted):**
  - `docs/qe04_nv_pilot_tier_h_protocol.md`: record ID is now revision 12.
    New section "Tier H rulings (revision 12)". Cross-references added in
    the S4 row, the S0 final-SCF row, the step-record `rep` bullet, the
    whitelist rule, "Restarts and iterations", launch checks 2, 3, 6, 8 and
    9, Tier M item 6 (nine checks, new refusals), R10-2 item 2 and R11-1
    item 3.
  - `configs/qe_nv_pilot_protocol.yaml`: nested keys only (`S0.final_scf`,
    `S4.k_rule_rounding`, `S4.extra_check`, `stage_plan.rep_runs`,
    `stage_plan.pairs_launch_together`, `stage_plan.derived_values`,
    `restart_rule`, `launch_requires`, `launch_refuses`).
  - The lock graph is unchanged.
- **Rulings:**
  - **R12-1:** a closed set of derived values that launch recomputes.
    - Base values come only from the direct prerequisites. If records
      disagree, launch refuses, except `S5.*`, which reads `LOCK-S2D.k`.
    - Ladders: S0 uses ladders A and B; every other stage uses the S2
      ladders. Successor = the next rung in list order; refuse if off the
      ladder or the top rung.
    - `ecutwfcup` holds the dual (S0: `8 x`). `dualup` raises `ecutrho` at
      the base `ecutwfc`. `convthrup` and `kup` step one rung.
    - `n3_kup = succ(k_for_n(k_2, 3))`.
    - `k_for_n = max(1, (4 k_2 + n) // (2 n))`: ties round **up**, not
      half-even. This matches the code's `k_rule`; there is no k rule in
      `qe_nv_matrix.py`. No current value changes.
    - **R12-9:** the only spelling is `ecutwfcup`; `ecutup` is retired.
  - **R12-2:** the R10-2 force threshold is the NV-08 fixed `1e-4 Ry/bohr`,
    not `LOCK-S3`.
  - **R12-3:** the unreachable "counts as one restart" text is removed. An
    `incomplete` final SCF means no automatic rerun, the dependent check
    cannot pass, and the work goes to Tier H. The final-SCF key set is now
    explicit.
  - **R12-4:** the `rep` size, `select_resources` and input-identity checks
    are now launch checks.
  - **R12-7:** `extra_check.k_grid_n` is now `[k_3, kup]`.
  - **R12-8:** a restart relaunches the unconverged relaxations plus the
    other member of their pairs. Converged relaxations are carried forward
    in the restart record. Pair members must be launched in the same
    invocation.
- **Open (Tier H with owner; blocks Tier R acceptance of S5/S7 plans):**
  - Q12-A: the `D`-run k at `n = 3, 4`.
  - Q12-B: the S7 settings source (`D` locks or GIPAW locks).
- **Checks:** the YAML parses; the lock graph equals HEAD's; `git diff
  --check` is clean; `python -m pytest -q` 523 passed (this count includes
  the concurrent Tier M tests).
- **Recommended next task (Tier M):** apply "Tier M must change" in revision
  12:
  - `_expand_s7` tags become `ecutwfcup`; drop `ecutup` from `SYMBOLIC_TAGS`.
  - In `check_run_values`, derive `ecutrho` for `ecutwfcup`/`dualup`.
  - Refuse ambiguous base values (`S5` reads `LOCK-S2D.k`), and apply
    `k_for_n` only in S4.
  - Add launch checks 2, 3, 8 and 9 with refusal tests.
  - In the R10-2 checker, take the threshold from `defect_stage_fixed`.
  - Make the `LockRecord` validator accept carried geometry and evidence
    entries.

  In parallel, Tier R checks revisions 10 to 12.

## 2026-12-17 Tier M sixth tranche (R12 code changes and Opus review findings)

- **Task:** Apply "Tier M must change" of revision 12 and the Opus review
  findings (a) to (c).
- **Agent tier:** Tier M. **Agent model:** Claude Sonnet 5.5
  (`claude-sonnet-5-5`). Offline; no DFT, network, `authorize`,
  `init-ledger`, lock, review, authorization or `DATA_SLOT` fill. The protocol
  doc and YAML were not edited.
- **Changed (uncommitted):**
  - `spinham_ml/dft_backends/qe_nv_matrix.py`: `_expand_s7` uses
    `("lock", "ecutwfcup", "kup")`; `ecutup` removed from `SYMBOLIC_TAGS` and
    refused (`RETIRED_FLAGS`); new `symbolic_flag`, `base_tag`,
    `check_symbolic_allowed` (R12-1 table; flag last, at most one; enforced in
    `_sub` and `validate_stage_plan`); `k_for_n(k_2, n)`; `resolve_symbolic_tag`
    applies it for the `n<k>` prefix.
  - `spinham_ml/dft_backends/qe_nv_launch.py`: `k_rule` now delegates to
    `k_for_n`; `symbolic_ladders` (S0 A/B, else S2; exact `Fraction`);
    `base_values` (direct records, ambiguity/missing refused, S5 reads only
    `LOCK-S2D.k`); `expected_values` (closed derived set; `ecutwfcup`,
    `dualup`, `convthrup`, `kup`, `n3_kup`; unnamed keys equal base; k rule
    only in S4); `check_run_values` rewritten on them (S0 `ecutrho` must be
    `8 x ecutwfc`); check 9 (`paired_runs`, `_check_pairs_together`, called
    right after run names are matched to the plan); checks 2 and 8 in
    `_check_rep_partners` (partner size, input identity from the rendered
    texts of both runs). Check 3 was already in `check_launch`; now tested.
  - `spinham_ml/dft_backends/qe_protocol.py`: `validate_lock_record` accepts
    carried `geometries`/`evidence` entries from the same chain's `relax` or an
    earlier `restart<j>` (new `_check_chain_run_names`).
  - `spinham_ml/dft_backends/nv_spin_strain.py`: `h_to_g` docstring on why
    `S15` is unused.
  - Tests: `tests/test_qe_nv_matrix.py`, `tests/test_qe_nv_launch.py`,
    `tests/test_qe_nv_pilot.py` (rotation fixture, `S46 = -2 S15`, explicit
    `eps_xz` matrix, S0 final-SCF golden key set, lock chain entries, k rule,
    flag/ladder/stage-restriction tests, rep binding, pair refusals).
- **Checks:** `python -m pytest -q` 577 passed; `ruff check .` clean;
  `compileall` clean; `git diff --check` clean.
- **Interpretations for Tier R:**
  1. Chain check on lock records is stricter than the doc says: for
     `LOCK-<chain>.relax`/`.restart<k>` every `geometries` and `evidence`
     `run_name` must be in `<chain>.relax` or `<chain>.restart<j>`, `j <= k`.
     Other records are not checked.
  2. Check 9 for `n3_kup`: same-kind pairing (`scf.n3_kup` with `scf.n3`,
     `gipaw.n3_kup` with `gipaw.n3`), not all four together.
  3. Flags in S7a require an `n2_` prefix (the only form the plan emits);
     other stages require no prefix, and S4 only `n3`.
  4. Base values come from the plan's `allowed_prerequisites` that are in the
     graph (including the predecessor relax/restart record); two different
     values for one key refuse.
  5. S0 `ecutrho`, when rendered, must equal `8 x ecutwfc` of the same run.
  6. Check 8 keeps the line-based comparison; the geometry exemption applies
     to `scf`/`gipaw`/`zfs` partners.
- **Blocked on Tier H:** Q12-A (`D` runs at `n = 3, 4`: `k_for_n`?) and Q12-B
  (S7 settings source). Neither is implemented; S5/S7 apply no k rule.
- **NOT done (remaining):** item 7 summarizer/checkers, including the R10-2
  checker reading `defect_stage_fixed.forc_conv_thr_ry_per_bohr` (never a
  record); repeated-ladder plans (`S2S3.iter<j>.S2.*`) and `.ext<m>` stages;
  the PyZFS input renderer; Q12-A/B.
- **Recommended next task:** Tier R check of revisions 10 to 12 and this
  tranche, then Tier M item 7.

## 2026-12-17 Tier R final review of the NV- offline package (revisions 10-12, sixth tranche)

- **Task:** Independent read-only review of the full uncommitted NV- pilot offline
  package, checking the revision-12 rulings and the Tier M sixth-tranche fixes.
- **Agent tier:** Tier R. **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`). No repo
  file modified; no DFT, network, `authorize` or `init-ledger`.
- **Verdict:** **Accept with required changes.** R12-1..R12-4, R12-8 and launch
  checks 1-9 are implemented correctly and consistently. Checks: `python -m pytest -q`
  577 passed; `ruff check .` clean; `git diff --check` clean. Two older launch-path
  gaps remain open; they must be closed before any `REVIEW.json` is written, because
  `REVIEW.json` binds only run names and launch is the only gate on run content.
- **Major findings:**
  1. A run's name is not bound to what it renders: check 6 accepts any non-whitelisted
     value found anywhere in the ladders/baselines/S1 values (`qe_nv_launch.py:113-137`,
     `:301-305`). Probes passed `check_launch`: `S0.A.relax.relax.ecutwfc45` at
     `ecutwfc = 55`; a "relax" run rendered as `calculation = scf`; S0 with `k = 3`.
  2. The geometry source is not bound (`:306-318`): any same-size `geometries` entry of
     any direct prerequisite is accepted. Check 8's geometry exemption (`:1053`) is wider
     than R10-1 item 3 (only a rep-relax geometry in S0). Nothing forces the S0 rep SCF
     to use the rep relaxation's own entry.
  3. Q12-A is a silent default: `expected_values` applies `k_for_n` only in S4
     (`:220-221`), so S5/S7a at n = 3/4 use `k_2` and tests pin it
     (`tests/test_qe_nv_launch.py:1294-1296`, `:1315-1317`). `UNRESOLVED` is empty.
- **Medium:** F4 protocol and pins paths come from the owner config and are not tied to
  the committed files (`scripts/qe_nv_pilot.py:47,53`); F5 gipaw saved-data binding and
  run order not checked; F6 MPI launcher unhashed and unrecorded; F7 lock
  `protocol_yaml_sha256` must equal the loaded YAML, contradicting the doc's
  appended-rungs rule; F8 matrix file overwritten on re-render.
- **Low:** F9 outdir prefix test lacks `..` normalisation; F10 renderer "committed"
  check misses gitignored files; F11 a CLI refusal test depends on stdin not being a TTY;
  F12 chain validator accepts dependent run names; F13 doc nits (`round(...)` text in
  R10-2 item 1 and YAML `k_rule`; `n2_` missing in the R12-1 `ecutwfcup` S7a row);
  F14 minimal launch environment and timeout kills only the launcher.
- **Confirmed correct:** R12-1 derived values and ladders; `k_for_n` half-up; R12-2
  documented; R12-3 golden key set; ledger (hash chain, flock, replay, cap, failed run
  consumed); authorization (TTY + exact phrase, O_EXCL; no code path writes
  `REVIEW.json`; tests write only under tmp paths); lock-graph walking and pin checks;
  strain tooling (frame, `eps_xz`, Appendix C S11..S66 with S15 > 0 and S46 < 0,
  `h_to_g`).
- **Needs a Tier H ruling:** F1 (per-sub-matrix fixed values: tag rung equals rendered
  value, unvaried keys equal baseline, kind maps to calculation/input_kind/job/
  symmetry_check/seed/size, or put expected values in the plan); F2 (which record and
  entry supplies each run's geometry; narrow the check-8 exception to S0 rep runs);
  F5; F6; F7; F13; Q12-A and Q12-B (S5/S7 settings sources).
- **Tier M code fixes after rulings:** implement F1/F2; F3 (add S5.n2n3, S5.n4, S7a, S7b
  to `UNRESOLVED` naming Q12-A/B and drop the `k_2`-pinning tests); F4 (require the
  committed protocol and pins); F8 (write-once matrix); F9-F12 and F14.
- **State:** Nothing committed. Not done: item 7 (summarizer, state-check/S7 checkers,
  R10-2 checker reading `defect_stage_fixed.forc_conv_thr_ry_per_bohr`), repeated-ladder
  plans, `.ext<m>` stages, the PyZFS input renderer. A real `render` refuses until the
  renderer sources are committed.
- **Required next-agent tier:** Tier H (F1, F2, F5, F6, F7, Q12-A/B), then Tier M, then
  a short Tier R recheck.

## 2026-12-17 Tier H draft: NV- record decisions and output contract

- **Task:** Draft the Tier H decision memo and NV- output contract recommended by
  `docs/codebase_alignment_review.md` (F1, F2, F3, F5, F7).
- **Agent model:** Claude Opus 5.5 (`claude-opus-5-5`). Documents only; no code,
  schema, protocol, YAML or test changed; no DFT.
- **Created:** `docs/tier_h_nv_record_decisions.md` (NV-RECORD-DECISIONS-v0.1,
  `draft_awaiting_tier_h`: D1 separate `zfs_D_ss` target; D2 `M` canonical with an
  `h`-to-`M` bridge in `physics.py`; D3 optional per-atom `mass_numbers`; D4 hyperfine =
  FC total incl. core relaxation + symmetrized dipolar, N-only labels; D5 EFG from
  magres, a.u. factor, sign verified on printed `Cq`; D6 pilot = reference/validation,
  `fidelity=low`, split guard; D7 one record from LOCK-S4/S5(/S7b), record-Cartesian
  frame, `defect_center` rule) and `docs/nv_output_contract.md`
  (NV-OUTPUT-CONTRACT-v0.1: inputs, field mapping, provenance keys, GIPAW parser rules,
  closed refusal list, fixture tests).
- **Open choices for Tier H:** core relaxation in/out (D4); `defect_center` rule (D7).
- **Recommended next task:** Tier H disposition of D1-D7 (table at the end of the memo);
  then Tier M (Sonnet) steps 1-4 of the memo's implementation order, which need no
  pilot run. The launch rulings from the Tier R final review remain separate.

## 2026-12-17 Owner disposition: NV-RECORD-DECISIONS D4 and D7

- **Accepted as recommended:** D4 (hyperfine label = Fermi contact total *including* core
  relaxation + symmetrized dipolar, divided by `g_n(14N)`; N-only labels; core-relax value
  kept in provenance; to be confirmed against S6/GP-07) and D7 (one record per defect from
  LOCK-S4/S5(/S7b), staged immutable versions, record-Cartesian frame, `defect_center` =
  centroid of N and the three vacancy-bordering C in the relaxed geometry).
- **Still awaiting Tier H:** D1, D1b, D2, D2b, D3, D5, D6. Tier R to verify the
  Szász et al. PRB 88, 075202 (2013) citation added to D4.

## 2026-12-17 Owner disposition: NV-RECORD-DECISIONS D1-D3, D5, D6 (memo fully accepted)

- **Accepted as recommended:** D1 (separate `zfs_D_ss` target + `mask_zfs_ss`), D1b
  (`zfs_D_matrix_low` = total `D`; new `zfs_D_ss_low`), D2 (`M` canonical; `h`-to-`M`
  bridge in `physics.py`), D2b (strained points are evidence, not records), D3 (optional
  per-atom `mass_numbers` + provenance keys), D5 (EFG from `.magres`, a.u. to V/m^2, sign
  verified on printed `Cq`), D6 (pilot = reference/validation, `fidelity=low`, split guard).
  With D4/D7 earlier, NV-RECORD-DECISIONS-v0.1 is `accepted`.
- **Verified for D2:** general `M` has 30 free components; C3v in the NV frame leaves 6;
  the `h -> M` map from `d_elements_from_h` has rank 6 and is C3v-invariant, so `h` is a
  lossless parameterization for NV-. Recorded in the memo as a required Tier M test.
- **Next:** short Tier R read of `docs/nv_output_contract.md`, then Tier M (Sonnet) steps
  1-4 of the memo's implementation order (schema v3 + migration; `zfs_D_ss` task;
  `physics.py` EFG constant and `spin_strain_from_nv_couplings`; GIPAW parser on the GP-02
  fixtures). None needs a pilot run. Tier R still to verify the Szász et al. citation (D4).

## 2026-12-17 Tier R review of NV-OUTPUT-CONTRACT-v0.1

- **Reviewer:** Claude Sonnet 5.5 (`claude-sonnet-5-5`) subagent; independent of the
  Opus 5.5 author per course_of_action.md:40-50. Read-only; `pytest` 577 passed.
- **Verdict:** **Accept with required changes.** The h->M bridge (max rel. error 1.1e-15
  over 20 random strains), frame-rotation direction, 511-atom count, charge/magnetization
  signs, EFG factor and hyperfine convention are confirmed.
- **Blocking:** R-NV-1 source must be the *primary* S4.n4 scf/gipaw runs, not the rep run
  (rep runs use their own rep-relax geometry, protocol YAML:564-567). R-NV-2 lock geometry
  entries hold only `[role, supercell_n, geometry_id, run_name]` (YAML:419); name and hash the
  retained geometry-object file; geometry objects are already in angstrom (no bohr step);
  require S5.n4 and S7b `geometry_id` == LOCK-S4 n=4 `geometry_id`.
- **Major:** R-NV-3 `defect_center` needs minimum-image wrapping (vacancy at origin);
  R-NV-4 PyZFS frame double-rotation risk (record input frame; check D_ss axis vs N-V axis);
  R-NV-5 the `Cq` sign check is circular and untestable on GP-02 (N EFG = 0) - use a
  synthetic tensor + the S6/GP-07 external check; R-NV-6 state which S7b outcomes allow
  version B (`pass_size_not_assessed` is expected) and `supersedes` is unsupported in
  storage/dataset; R-NV-7 magres prints 4 decimals vs log 6 (verified), so magres is not
  "full precision" and fails schema tracelessness - changes accepted D5's source choice.
- **Minor/Nit:** R-NV-8..R-NV-18 (complete field list incl. `units`; refusal 7 scope;
  close the refusal list; Q printed in mb not 1e-30 m^2; C mass_number 13 not copied;
  S5 mandatory; split-guard home; reuse `ORCA_EFG_AU_TO_V_PER_M2`; g_n print precision;
  reuse `geometry_id` in `structure_id`; provenance float format).
- **Needs owner/Tier H:** amend D5 source (log 6-decimal block vs magres); R-NV-6 (which
  S7b outcomes, and B-only vs implementing supersession). The rest are Tier M-free doc fixes
  to the contract by the author, then a short Tier R recheck.

## 2026-12-17 Tier R recheck of NV-OUTPUT-CONTRACT-v0.2 -> v0.2.1 (accepted)

- **Reviewer:** Claude Sonnet 5.5 (`claude-sonnet-5-5`), same independent reviewer.
  **Verdict: Accept.** R-NV-1..R-NV-18 resolved (3, 10 mostly; finished in v0.2.1).
  Scratch-verified: FC sums <= 1.0e-6, T_dip and EFG trace residuals <= 1.0e-6 on GP-02
  (no false E14/E19), g_n species index (N = species 2 in GP-02), D_SS axis check
  (|cos| 1.0 correct, 0.577 for double or missing rotation), vacancy shell 1.85 vs 2.52 A.
- **Minor R-NV-19..22 fixed in v0.2.1 (author, Opus 5.5):** E14/E19 bounds 2e-6 (slack
  over 1.5e-6 worst-case rounding); species index from `ATOMIC_SPECIES`, species name passed
  to the parser; origin-drift guard (four-neighbour centroid within 0.2 A of the origin,
  E23), and N->V uses that centroid; reference geometry selected by run name
  (`S4.n4.relax` / highest `S4.n4.restart<k>`), not `role`; rep-run citation corrected
  (rep_runs YAML:561-570 + reproducibility YAML:505-507; repeatability_pairs YAML:485 is S5);
  N/C atom-count check added to E17; E27 documented as a backstop. Memo D7 leftovers fixed
  (S7 verdict wording, PyZFS frame `cell`|`nv`, `defect_center` marked accepted).
- **State:** NV-RECORD-DECISIONS-v0.1 accepted (D5/D7 amended); NV-OUTPUT-CONTRACT-v0.2.1
  `tier_r_accepted`. Docs only; nothing committed.
- **Next (Tier M, Sonnet):** memo implementation order steps 1-4 / contract section 8:
  schema v3 (`zfs_D_ss`, `zfs_D_ss_low`, `mask_zfs_ss`, `mass_numbers`, units) + v2->v3
  migration; `zfs_D_ss` model/loss/metrics task; `physics.py` `EFG_AU_TO_V_PER_M2` alias and
  `spin_strain_from_nv_couplings` (+ C3v invariance/rank-6 tests); `gipaw_parse.py` on the
  GP-02 fixtures; dataset `corpus_type` + split guard. None needs a pilot run. Still open
  elsewhere: Tier R check of the Szász et al. citation (D4); the launch rulings from the
  NV package final review (F1/F2 binding, F5-F7, Q12-A/B).

## 2026-12-17 Tier R review of decision D4 (hyperfine label, core relaxation)

- **Reviewer:** Claude Sonnet 5.5 (`claude-sonnet-5-5`), independent of the Opus 5.5 author;
  read-only, used web search for the literature. **Verdict: Accept with required changes.**
  The D4 ruling stands; no Tier H amendment needed.
- **Citation:** verified. K. Szász, T. Hornos, M. Marsman, A. Gali, "Hyperfine coupling of
  point defects in semiconductors by hybrid density functional calculations: The role of core
  spin polarization", PRB 88, 075202 (2013), doi:10.1103/PhysRevB.88.075202. Its general
  finding (the core contribution can be very large) is supported. The memo's 14N-specific
  claim ("comparable to the valence one") could not be verified from accessible text.
- **Experimental 14N NV-:** Felton et al., PRB 79, 075203 (2009): A_par = -2.14(7) MHz,
  A_perp = -2.70(7) MHz (signs from secondary tabulations); a_iso = -2.51 MHz.
- **Fixed in the memo (author, Opus 5.5):** R-D4-1 rationale rewritten (full citation, no
  14N size claim, Felton values; dropped "about -2 MHz" and "to be verified"); R-D4-2 stale
  "Tier H must pick one" and "Recommendation" text replaced by "Ruling (accepted)";
  R-D4-3 the S6/GP-07 comparison is a hard gate and must report 14N a_iso with and without
  core relaxation against Felton and the all-electron reference (GIPAW method 1 differs
  from Szász's PAW approach and is unvalidated for 2p elements); R-D4-4 GP-02 value marked
  as non-NV-. The contract already implements D4 faithfully, so it needed no change.
- **Note for the S6 protocol work:** add the both-variants 14N report to the GP-07 ladder
  when S6 data slots are filled.

## 2026-12-17 Tier M implementation of TM-NV-RECORD-PLAN-v1, M1-M5 (M6 not started)

- **Implementer:** Tier M, Claude Sonnet 5.5 (`claude-sonnet-5-5`). Code and tests only;
  no DFT, no lock or review records, no docs/protocol/YAML edits, nothing committed.
- **Done:** M1 schema v3 (`zfs_D_ss`, `zfs_D_ss_low`, `mask_zfs_ss`, `mass_numbers`, units,
  `migrate_record_mapping_v2_to_v3`, store/record refusal naming it); M2 `zfs_D_ss` task
  (head on pooled features, fusion prior, dataset, loss, metrics, inference task, synthetic
  corpus labels; exports untouched, tests assert `zfs_D_ss` is never exported as total D);
  M3 `physics.py` (`EFG_AU_TO_V_PER_M2`, `nv_frame_matrix`, `spin_strain_from_nv_couplings`,
  `nv_couplings_from_spin_strain`; `nv_spin_strain` frame now derived from it);
  M4 `dft_backends/gipaw_parse.py` + `tests/test_gipaw_parse.py` (GP-02 fixture, one
  corrupted copy per E08/E11/E12/E13/E14/E15/E18/E19/E20, synthetic non-zero N EFG);
  M5 `corpus_type` in dataset metadata and `allow_reference_validation` split guard.
- **Stopped before M6** (`qe_nv_records.py`): a fixture lock graph needs protocol decisions
  that are not written down (see report). No M6 code was added.
- **Files:** src: `schema.py`, `__init__.py`, `physics.py`, `data/{dataset,storage,
  synthetic_corpus}.py`, `models/{tensor_heads,fusion,predictor_model}.py`,
  `training/{losses,metrics,trainer}.py`, `inference/predictor.py`,
  `dft_backends/nv_spin_strain.py`, new `dft_backends/gipaw_parse.py`. Tests: new
  `test_gipaw_parse.py`; extended `test_{schema,storage,physics,tensor_heads,equivariance,
  losses,inference,spin_dynamics,molspin_adapter,synthetic_corpus}.py`; version constants
  updated in `test_{compatibility,dry_run,training_smoke}.py`.
- **Checks:** pytest 620 passed (baseline 577); ruff clean; compileall clean; git diff --check clean.
- **Split of duty (M1):** the schema checks `mass_numbers` only as 0 or Z <= A <= 300; the
  isotope-table check (E16/E17) belongs to the ingester or builder.
- **Deviations:** see the final report of this task (held-out split names, eta check
  threshold, forward model imported lazily in `physics`, `zfs_ss` prior projection widens
  `prior_irreps`, default loss tasks unchanged).
- **Next:** Tier R review by a model other than Sonnet 5.5; Tier H to settle the M6 inputs.

## 2026-12-17 Owner decisions: NV- record builder (M6) conventions

- **Record:** `docs/tier_h_nv_m6_conventions.md` (NV-M6-CONVENTIONS-v0.1, accepted; all as
  recommended). Drafted by Claude Opus 5.5 after the Tier M agent stopped before M6.
- **C1** post-run *retain* step copies the required outputs into the run dir and reseals
  `SHA256SUMS`; the lock's `sums_sha256` cites the post-retain file (no lock-schema change).
  **C2** fixed names: `pw.in.out`, `pw.xml`, `projwfc.in.out`, `gipaw.in.out`, `efg.magres`,
  and `relaxed_geometry.json` (item 7). **C3** reference geometry = relax run's
  `relaxed_geometry.json`, and the label runs' `geometry.json` must share its `geometry_id`;
  before item 7, the GIPAW run `geometry.json` is used, with provenance noting it. **C4** runs
  are found via `R/runs/<stage>/<run name>/` using the launcher's parsing, verified against
  the lock evidence hashes. **C5** M6 is split: M6a builder with a `DssResult` interface now,
  M6b PyZFS later (the owner is writing a PyZFS research doc for `docs/`); the ED-02 PyZFS
  evidence must state frame, units, matrix convention and print precision. **C6** the S7
  result is `LOCK-S7b.rule_report.json` (schema in the doc), hash = `lock_rule_report_sha256`.
- **To fold in:** protocol revision 13 (with the launch rulings); contract v0.2.2 and plan
  update (new Tier M items: retain tool, S7 report writer/validator, then M6a), deferred
  until the in-flight Opus Tier R review of M1-M5 returns.

## 2026-12-17 Tier R review of Tier M M1-M5 (TM-NV-RECORD-PLAN-v1)

- **Reviewer:** Claude Opus 5.5 (`claude-opus-5-5`) subagent, independent of the Sonnet 5.5
  implementer. Read-only. 620 passed; ruff clean. **Verdict: Accept with required changes**
  (no blocking).
- **Major R-TM-1:** the predictor always outputs `zfs_D_ss`, but default loss/scale tasks omit
  it, so default-trained checkpoints return an untrained head with ensemble variance that
  looks like real uncertainty (`inference/predictor.py:46-48`, `training/losses.py:96-100,184-188`).
- **Minor:** R-TM-2 physics test re-derives the implementation (add a spin-1 Hamiltonian-level
  test); R-TM-3 v2 HDF5 refusal misses the migration hint (`schema.py:546`, `np.int64` vs
  `int`), and v2 stored data cannot be migrated; R-TM-4 half-ulp tolerances fail on exact
  rounding ties (`gipaw_parse.py:332`, `:282`; add ~1e-12 slack); R-TM-5 Cq sign ambiguous
  near eta = 1 (`:476`; compare |Cq| when |Vzz|-|Vyy| < 3e-6 a.u.); R-TM-6 `nv_spin_strain.E_X`
  1 ulp off HEAD (use literal [-1,-1,2]/sqrt6); R-TM-7 Fermi-contact header not asserted
  (`:226`); R-TM-8 `equivalent()` raises on None vs array (`schema.py:519`, pre-existing);
  R-TM-9 missing negative tests (E11 absent, E12 variants, E15 index absent, E19
  antisymmetric, E20 label); R-TM-10 split guard bypassable outside `create_split_manifest`.
- **Nits:** D_SS metrics keyed "D"/"E" (rename D_SS/E_SS); `SYNTHETIC_CORPUS_VERSION` not
  bumped; eta skip reported as 0 error; storage refusal names v2->v3 for any version; lazy
  `dft_backends` import in `physics`.
- **Deviations:** split-guard semantics agreed; eta/Cq structure agreed, with the eta bound
  changed to 5e-6 + (2+eta)*1.5e-6/|Vzz| and the |Vzz| < 1e-4 skip to be recorded in the
  contract; others agreed except R-TM-1.
- **Independently verified:** spin-1 Hamiltonian check of the h->M bridge (6.7e-16; the
  reversed rotation fails at 1.24); `zfs_D_ss` equivariance with rotation and inversion
  (<= 1.4e-7, the same floor as total ZFS); D_SS cannot reach a total-D export.
- **M6 gaps:** no SCF-XML reader (needed for E08-E10); `check_efg` does not return the
  projected V/m^2 tensor; fix R-TM-3/R-TM-8 first; PyZFS parser absent (M6b).

## 2026-12-17 Owner decisions on the M1-M5 review; plan v1.1

- **Decided (all as recommended):** R-TM-1 both fixes (`zfs_D_ss` in the default loss tasks,
  and the predictor gates untrained tasks); EFG tolerances tightened to the analytic eta
  bound, plus |Cq| near eta = 1, the |Vzz| < 1e-4 a.u. eta skip and 1e-12 tie slack, recorded
  in contract v0.2.3; R-TM-3 hint fix only (no store-migration tool); R-TM-10 trainer guard
  added.
- **Docs:** `docs/nv_output_contract.md` v0.2.3 (points to NV-M6-CONVENTIONS; section 3.2
  tolerances); `docs/tier_m_nv_record_plan.md` gains section "TM-NV-RECORD-PLAN-v1.1": F
  (review fixes), G (retain tool, SCF-XML reader, `check_efg` V/m^2 output, S7 report), M6a
  (builder), M6b (PyZFS; blocked on the owner's research doc).
- **Next:** Tier M (Sonnet) runs plan v1.1 F, G, M6a; then Tier R by a non-Sonnet model.

## 2026-12-17 Owner decisions: NV- S5 D_SS route via PyZFS (Z1-Z4)

- **Record:** `docs/tier_h_nv_s5_pyzfs_decisions.md` (NV-S5-PYZFS-DECISIONS-v0.1, accepted),
  based on the owner's `docs/pyzfs_outcar_research.md`. Drafted by Claude Opus 5.5.
- **Design:** a dedicated D-SCF run on the locked geometry, separate from GIPAW runs.
  **Z1** measure first: an n = 2 PAW vs norm-conserving comparison, with PAW accepted if every
  D element agrees within 1% of |Dzz|; needs a Tier H record allowing NC UPFs for D-SCF only.
  **Z2** offline `.dat` -> HDF5 converter matching PyZFS's qeh5 layout (after checking for
  native `.dat` support), validated once against PyZFS's cube route on a small system. The
  scratch probe read GP-02 `wfcup1.dat` cleanly (ngw 1503, 17 bands); PAW band-1 norm is 1.067.
  **Z3** Gamma-only D runs (1x1x1 Gamma-centred grid); the S2D D k-step is dropped
  (`k_rule: gamma_only_pyzfs`), and n = 2..4 finite size covers k. **Z4** Python wrapper
  around ZFSCalculation writes canonical JSON (D, eigen, Dvalue/Evalue, versions, units,
  frame); zfs.xml and stdout are retained and cross-checked.
- **Blocking M6b:** owner evidence item 1 (PyZFS source answers on .dat support,
  Gamma-only, wrapper API, units, frame). Fold into protocol revision 13 with the launch
  rulings.

## 2026-12-17 Owner rulings on the NV- launch findings (input to protocol revision 13)

- **Record:** `docs/tier_h_nv_launch_rulings.md` (NV-LAUNCH-RULINGS-v0.1, accepted; all as
  recommended). Drafted by Claude Opus 5.5.
- **F1** launch derives every run's full expected settings from stage, tag and kind, and
  refuses mismatches. **F2** closed per-stage geometry-source table; check-8 exemption
  narrowed to S0 rep runs. **F5** GIPAW prefix/outdir = SCF partner's; the SCF must have
  ended exit 0 and be retained; pw.xml hash recorded. **F6** MPI launcher pinned (path +
  sha256) and recorded. **F7** append-only `configs/qe_nv_protocol_amendments.jsonl`; locks
  survive only `append_rungs` steps. **F13** text fixes approved. **Q12-A** resolved by Z3
  (Gamma-only D). **Q12-B** S7 relax uses S2S3/S3 locks; S7 D evaluation uses S2D locks
  (Gamma-only).
- **Next on this track:** Tier H drafts protocol revision 13 (these rulings + Z1-Z4 + C1/C2/C6),
  then a Tier R check by another model, then Tier M implements F1/F2/F5/F6/F7 plus the
  no-ruling fixes F4, F8-F12, F14. No REVIEW.json until then.

## 2026-12-17 Tier M implementation of TM-NV-RECORD-PLAN-v1.1: F, G, M6a (M6b not started)

- **Implementer:** Tier M, Claude Sonnet 5.5 (`claude-sonnet-5-5`). Code and tests only; no DFT,
  no network, no lock/review records, no docs/protocol/YAML edits, nothing committed.
- **Done:** **F** review fixes F1-F10 (default loss/scale tasks include `zfs_D_ss`; predictor
  withholds untrained gated tasks and lists `unavailable_tasks`; spin-1 Hamiltonian test of the
  h->M bridge; v2 HDF5/store hints; contract v0.2.3 tolerances with `1e-12` tie slack, analytic
  eta bound, `|Cq|` near eta = 1, eta skip count; literal `e_x`, bit-identical to HEAD; Fermi header
  tokens; `equivalent()` None-vs-array; negative tests; trainer reference-validation guard
  `allow_reference_validation`; `D_SS`/`E_SS` metric keys; `SYNTHETIC_CORPUS_VERSION` 2).
  **G** retain tool (`qe_nv_retain.py`, CLI `retain`), SCF-XML reader (`qe_scf_xml.py`),
  `check_efg` returns `.efg_v_m2`, S7 report writer/validator (`qe_nv_s7_report.py`).
  **M6a** record builder (`qe_nv_records.py`: `build_nv_record`, `write_nv_record_file`,
  `DssResult`, `NVRecordError` E01-E27).
- **Files:** new `dft_backends/{qe_nv_retain,qe_scf_xml,qe_nv_s7_report,qe_nv_records}.py`,
  tests `test_qe_nv_{retain,s7_report,records}.py`, `test_qe_scf_xml.py`, `tests/nv_record_fixture.py`.
  Modified: `inference/predictor.py`, `training/{losses,metrics,trainer}.py`, `physics.py`
  (`nv_frame_matrix` literal `e_x`, new `BOHR_TO_ANGSTROM`), `schema.py`, `data/{storage,
  synthetic_corpus}.py`, `dft_backends/gipaw_parse.py`, `scripts/qe_nv_pilot.py`, and tests
  (`test_{inference,losses,physics,schema,storage,training_smoke,gipaw_parse}.py`).
- **Checks:** pytest 745 passed (baseline 620); ruff clean; compileall clean; git diff --check clean.
- **Deviations / questions:** see the final report of this task (numbered list).
- **Next:** Tier R review by a model other than Sonnet 5.5; M6b (PyZFS) stays blocked.

## 2026-12-17 Session close: next steps set by the owner

- **Agent:** Claude Opus 5.5 (`claude-opus-5-5`), coordinating. The Tier M v1.1 run (Sonnet
  5.5) is complete (745 passed; verified). Nothing committed.
- **The owner deferred** the Tier R review of plan v1.1 F/G/M6a to the next session.
- **Next session, in order:** (1) a non-Sonnet Tier R review of F/G/M6a (focus: Tier M
  deviations 1, 4, 5, 8, 9, 11, the retain semantics, E09 on a real 511-atom pw.xml);
  (2) a complete codebase review and progress tracker in the style of
  `docs/codebase_alignment_review.md`, as a new dated doc tracking F1-F10 progress and a
  decision/implementation/review table for D1-D7, C1-C6, Z1-Z4 and the launch rulings;
  (3) owner's choice: protocol revision 13 (also settle Tier M deviations 8 and 9) and/or
  commit. Full detail in `.claude/HANDOFF.md`.

## 2026-12-17 Tier M: record of the v1.1 F/G/M6a deviations (partial, reconstructed)

- **Agent:** Claude Sonnet 5.5 (Tier M), docs only. Nothing committed.
- **Problem (finding N6 of `docs/codebase_alignment_review_2.md`):** the 13 deviations from the
  v1.1 Tier M run were only in that run's final report, which is not in the repo. The text at the
  "Deviations / questions" line of the 2026-12-17 v1.1 entry points to a report that cannot be
  recovered from the repo.
- **Recoverable now (descriptions come from the Opus review of the code, not from the original
  report; the numbering is the original's):**
  - **1:** predictor gating covers only `zfs_D_ss` and `spin_strain_M`; `zfs_D_matrix`, hyperfine
    and EFG are always output (`predictor.py`).
  - **2:** contract v0.2.3 EFG tolerances applied (plan R-TM-4/R-TM-5).
  - **4, 5:** `DssResult` and E22 bounds: trace <= 2 x floor, antisymmetric part <= 1 x floor,
    each plus 1e-12 slack; axis check |cos| >= 0.99 (`qe_nv_records.py:89-92, :425-449`). The
    floor depends on evidence that does not exist yet.
  - **8, 11:** run selection: `_primary` accepts `S4.n4` and `S4.n4.*` (restarts), and silently
    skips cited runs it cannot locate (`qe_nv_records.py:544-566`). Restart-name spelling is for
    revision 13 to settle.
  - **9:** S7b zero strain = an n = 4 entry whose run name does not match
    `(?:^|_)eps(xx|...)[pm]` (`qe_nv_records.py:95, :717-729`). Revision 13 must define it.
- **Not recoverable:** deviations 3, 6, 7, 10, 12 and 13. They exist only in the lost report.
- **Next:** the owner or the session that has the original report should paste the full list here
  before the non-Sonnet Tier R review starts. Do not infer the missing six from the code.
