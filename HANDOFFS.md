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
