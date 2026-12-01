# Agent Handoffs

## Model-routing rules

Every handoff must identify both the **agent tier** and the **exact Copilot
model selected**. A tier describes responsibility; it is not a model name.
Add `Agent model`, `Recommended next model`, and `Fallback next model` to every
future handoff.

Use the following routing guide when the models are available in the user's
Copilot Pro model picker:

| Tier | Primary model | Copilot Pro fallback |
| --- | --- | --- |
| Tier L — mechanical | GPT-6 Luna or Claude Haiku 5.5 | MAI Code 2 Flash |
| Tier M — integration | **MAI Code 2** or GPT-5.3-Codex | GPT-6.1 Terra or Claude Sonnet 5.5 |
| Tier H — scientific/modeling | GPT-6.2 Sol or Claude Opus 5.5 | GPT-6.1 Sol or Claude Sonnet 5.5 |
| Tier R — independent review | A heavy model different from the implementer | GPT-6.1 Sol or Claude Sonnet 5.5 |

MAI Code 2 is the default model for Tier M work in this project:

- T0 and T1 integration/scaffolding
- HDF5 and dataset plumbing in T4
- Graph/data integration in T5
- Ingestor implementation after scientific field semantics are specified in T7
- Inference, CLI, and export plumbing in T9
- Phase-2 orchestration around Tier H decisions in T10
- Final integration in T11

MAI Code 2 may implement scientific code only from an already-approved Tier H
specification. It must not independently choose physics conventions, tensor
irreps, rank-4 symmetries, unit semantics, loss objectives, or uncertainty
thresholds. If no heavy model is available, MAI Code 2 may prepare the
implementation and a decision list, but the handoff must remain blocked pending
Tier H/R review.

For independent review, do not use the same model that implemented the change.
Prefer the opposite model family where practical (for example, MAI Code 2
implementation followed by GPT-6.2 Sol review, or GPT implementation followed
by Claude Opus review).

Model names and availability can change. Before each task, verify the model
picker and record the actual model used. If a listed model is unavailable,
choose the next capability-equivalent model in the same row; never silently
substitute a Tier L model for a Tier H task.

### Required handoff fields

```text
- **Task:**
- **Agent tier:** Tier L / M / H / R
- **Agent model:** Exact model selected, or “not recorded by prior agent”
- **Completed:**
- **Files changed:**
- **Public API added/changed:**
- **Scientific assumptions and references:**
- **Tests run and results:**
- **Tests not run / why:**
- **Known risks:**
- **Blocked by:**
- **Recommended next task:**
- **Required next-agent tier:**
- **Recommended next model:**
- **Fallback next model:**
- **Escalation questions for Tier H:**
```

## 2026-12-01: T0 and T1 foundation

- **Task:** T0 baseline audit and T1 repository/schema scaffold
- **Agent tier:** Tier M (Tier L-style mechanical scaffolding)
- **Agent model:** Not recorded by the prior agent
- **Completed:**
  - Confirmed the repository contained only the implementation plan and source
    PDF before adding code.
  - Added conservative setuptools packaging for Python 3.10+ with NumPy/HDF5
    core dependencies and separate `dev`, `ml`, and `dft` extras.
  - Added a CPU-only pytest configuration with no network or DFT dependency.
  - Implemented schema version 1, source/fidelity enums, deterministic record
    IDs, strict shape/finite-value validation, target masks, per-atom masks,
    periodic/cluster rules, unit metadata, NumPy mappings, and atomic HDF5
    serialization.
  - Added focused schema tests and initial phase-1 configuration placeholders.
- **Files changed:** `pyproject.toml`, `README.md`, `configs/**`,
  `spinham_ml/__init__.py`, `spinham_ml/schema.py`, and `tests/test_schema.py`
- **Public API added/changed:** `SpinHamRecord`, `Source`, `Fidelity`,
  `SchemaValidationError`, `SCHEMA_VERSION`, `ARRAY_UNITS`, and
  `make_record_id`; methods for NumPy mappings, tolerant equivalence, and HDF5
  round trips.
- **Scientific assumptions and references:** Cell vectors are row-wise in
  Angstrom; ZFS and EFG are symmetric/traceless; spin-strain is symmetric in
  each pair and traceless in the first pair. Unit strings reflect the source
  implementation plan. No isotope constants or backend conversions were
  introduced.
- **Tests run and results:**
  - `python -m pytest tests/test_schema.py -q`: 16 passed.
  - `python -m compileall -q spinham_ml tests`: passed.
  - Editable package build/import: passed (`spinham_ml 0.1.0`).
  - `python -m ruff check spinham_ml tests`: passed.
- **Tests not run / why:** No T2-T10 physics, parser, model, graph, inference, or
  end-to-end tests exist yet because this handoff intentionally stops after T1.
- **Known risks:** Tensor units, source-backend semantics, MolSpin conventions,
  isotope scaling, and any generalized rank-4 symmetry assumptions remain
  scientifically provisional. Isotope and host configuration files are
  placeholders rather than authoritative data.
- **Blocked by:** Required Tier H approval of schema units, tensor conventions,
  and masks before T2-T5 consume the record format.
- **Recommended next task:** Obtain Tier H schema review, then implement T2
  physics primitives and focused tests; T3/T4 may follow in parallel after
  approval.
- **Required next-agent tier:** Tier H for schema review, then Tier H for T2.
- **Recommended next model:** GPT-6.2 Sol for the schema review and T2 physics
  decisions; use Claude Opus 5.5 instead if the reviewer is selected from a
  different model family.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5. MAI Code 2 must not
  make the scientific decisions in this handoff; it may implement only after
  the Tier H decisions are recorded.
- **Escalation questions for Tier H:**
  1. Is the stored `MHz T / uN` hyperfine unit representation correct once VASP
     `g_n` semantics are reconciled?
  2. Are the spin-strain pair symmetries and first-pair trace sufficient, and is
     global-label availability represented at the required granularity?
  3. Should masked atoms retain finite placeholder values, as this schema does,
     or should T4 use sparse/variable per-atom label storage?

## 2026-12-01: Tier H schema review

- **Task:** Review the T1 schema against the project plan and source PDF before
  any T2 implementation.
- **Agent tier:** Tier H
- **Agent model:** Claude Opus 5.5 (user-confirmed selection)
- **Completed:**
  - Approved `MHz T / uN` as the canonical schema unit spelling for the PDF's
    `MHz · T/µN` electronic hyperfine quantity `Ã`; the identity
    `A_I = g_n,I Ã_I` is the project convention.
  - Approved the spin-strain constraints: symmetry in `ij` and `kl`, plus
    zero trace over `ij`. Do not add major pair-exchange symmetry.
  - Approved dense finite placeholder values for unavailable atom-local labels
    when the corresponding atom mask is false. Consumers must exclude those
    entries from losses/metrics; sparse storage is not required for schema v1.
  - Confirmed that high-fidelity hyperfine and EFG use both global and
    per-atom availability masks, and support partial atom labels.
- **Files changed:** `HANDOFFS.md`
- **Public API added/changed:** None.
- **Scientific assumptions and references:** Schema conventions were compared
  with `AI_AGENT_IMPLEMENTATION_PLAN.md` T1/T2 and the source PDF, sections
  1.1 and 3.2. The schema-level hyperfine unit is approved, but this does not
  validate VASP/ORCA source-unit conversion or VASP `g_n` handling; those
  require representative source fixtures before parser implementation.
- **Tests run and results:** Attempted `python -m pytest tests/test_schema.py -q`;
  unable to run because `pytest` is not installed in the active environment.
- **Tests not run / why:** No code changed; automated schema tests remain
  unverified in this environment.
- **Known risks:**
  - Low-fidelity atom-local targets have no per-atom availability masks.
    Treat them as complete arrays or absent; do not encode partially available
    low-fidelity labels until the schema is revised.
  - The finite values stored under false atom masks are placeholders, not
    observed labels.
- **Blocked by:** Source-specific VASP/ORCA conversions remain unvalidated
  until representative output fixtures and their `g_n` semantics are
  available. This blocks backend conversions, not the approved schema-level
  representation.
- **Recommended next task:** Implement T2 physics primitives and focused tests
  using the approved conventions; keep source-specific conversions gated on
  representative fixtures.
- **Required next-agent tier:** Tier H for T2 scientific implementation.
- **Recommended next model:** Claude Opus 5.5 or GPT-6.2 Sol.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.
- **Escalation questions for Tier H:**
  1. Confirm required semantics for low-fidelity partial atom labels before
     adding any such data to the schema.
  2. Validate source-specific hyperfine unit conversion and VASP `g_n`
     handling against representative VASP output before implementing it.

## 2026-12-01: T2 source-independent physics

- **Task:** Implement and test T2 tensor primitives and isotope-table plumbing
  without inventing unsupported isotope data or MolSpin conversion semantics.
- **Agent tier:** Tier H
- **Agent model:** Claude Opus 5.5 (user-confirmed selection)
- **Completed:**
  - Added symmetric-traceless projection, deterministic ZFS scalar extraction,
    EFG principal values/asymmetry, project-defined quadrupole frequency,
    isotope-specific hyperfine/EFG conversion APIs, Voigt conversions, and
    spin-strain contraction.
  - Defined the ZFS near-tie policy: prefer the larger eigenvalue for z and
    order x/y so E is non-negative.
  - Defined tensorial Voigt order `xx, yy, zz, yz, xz, xy`; engineering strain
    order doubles the shear entries. Rank-4 conversion enforces minor pair
    symmetries and first-pair trace, without major pair-exchange symmetry.
  - Added cited isotope record validation and YAML loading. The existing
    isotope config remains pending and intentionally cannot be loaded.
  - User approved `e Q Vzz / h` in MHz as a project-defined convention, not a
    MolSpin-native conversion.
  - Tier R review found a symbol/atomic-number consistency gap; it was fixed,
    and a narrow independent follow-up found no significant issue in that
    guard. The original reviewer found the tensor primitives and project
    formula otherwise correct.
- **Files changed:** `spinham_ml/physics.py`, `spinham_ml/__init__.py`,
  `tests/test_physics.py`, `pyproject.toml`, `README.md`, generated
  `spinham_ml.egg-info/PKG-INFO`, `spinham_ml.egg-info/SOURCES.txt`,
  `spinham_ml.egg-info/requires.txt`, and `HANDOFFS.md`.
- **Public API added/changed:** `PhysicsValidationError`, `IsotopeProperties`,
  `EFGScalars`, `load_isotopes`, `lookup_isotope`,
  `scale_hyperfine_by_g`, `scale_hyperfine_for_isotope`, `efg_to_scalars`,
  `efg_to_isotope_scalars`, `quadrupole_scalar_mhz`,
  `symmetrize_traceless`, `zfs_to_scalars`, tensorial and engineering Voigt
  conversions, rank-4 mappings, spin-strain contraction, and exact SI
  constants. `PyYAML` is now a core dependency for YAML isotope loading.
- **Scientific assumptions and references:**
  - `e Q Vzz / h` in MHz is the user-approved project formula. Research of
    MolSpin source at commit `73f10c0e` found only a generic quadratic-spin
    interaction in angular-frequency units (rad/ns), not a nuclear-Q/EFG
    scalar mapping. Do not describe this helper as a MolSpin export conversion.
  - Exact elementary charge and Planck constants use NIST CODATA 2022 values:
    https://physics.nist.gov/cgi-bin/cuu/Value?e and
    https://physics.nist.gov/cgi-bin/cuu/Value?h. The millibarn conversion is
    `1 mb = 1e-31 m^2`.
  - The only retrieved isotope moment table was a 2001 preprint with an
    express-permission notice and outdated/uncertain quadrupole data. No
    isotope values were copied; `configs/isotopes.yaml` remains pending.
- **Tests run and results:**
  - `python -m pytest -q`: 35 passed.
  - `python -m ruff check spinham_ml tests`: passed.
  - `python -m compileall -q spinham_ml tests`: passed.
  - `python -m pip install -e '.[dev]'`: passed.
- **Tests not run / why:** No real VASP/ORCA fixtures or authoritative isotope
  table were available; source-specific conversions and isotope values remain
  untested and unimplemented.
- **Known risks:**
  - `configs/isotopes.yaml` is still empty and pending Tier H validation, so
    bundled isotope lookup is unavailable until cited values are added.
  - The project's quadrupole frequency is not proven to map to MolSpin's
    quadratic-spin tensor. No MolSpin export conversion was added.
  - VASP/ORCA hyperfine and EFG source-unit conversions remain unvalidated.
  - The Tier R review runtime did not expose its exact model name.
- **Blocked by:** Authoritative, permitted isotope references; an approved
  mapping (or explicit no-mapping decision) from project quadrupole frequency
  to MolSpin's quadratic-spin tensor; and representative DFT fixtures for
  backend conversions. These blockers do not invalidate the source-independent
  tensor helpers.
- **Recommended next task:** Obtain authoritative isotope moment sources and
  decide the MolSpin quadrupole interface before populating isotope data or
  implementing MolSpin export. Then complete T2's Tier R review of the final
  conventions and fixtures.
- **Required next-agent tier:** Tier H for nuclear-data and MolSpin convention
  decisions; Tier R for independent review before T2 is marked complete.
- **Recommended next model:** Claude Opus 5.5 or GPT-6.2 Sol for unresolved
  scientific decisions.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.
- **Escalation questions for Tier H:**
  1. Which authoritative, permitted source should supply nuclear spin,
     signed `g_n`, and quadrupole moments for the phase-1 isotope set?
  2. Should the project `e Q Vzz / h` scalar remain a project-only output, or
     how should it map into MolSpin's `quadraticspin` tensor and rad/ns units?
  3. Which representative VASP/ORCA outputs will validate source-specific
     hyperfine and EFG conversions?

## 2026-12-01: T2 approval completion

- **Task:** Apply the user-approved Tier H conventions, complete isotope data,
  MolSpin tensor mappings, and source-unit helpers, then execute Tier R review.
- **Agent tier:** Tier M implementation from an approved Tier H specification
- **Agent model:** MAI Code 2
- **Completed:**
  - Populated the exact approved 18-isotope Phase-1 table with signed moments,
    `g_n`, quadrupole moments, and citations.
  - Added MolSpin rad/ns tensors for ZFS, hyperfine, and nuclear quadrupole
    interactions. The I=1 and I=3/2 Hamiltonian identities are tested.
  - Added VASP hyperfine/NGYROMAG/EFG and ORCA ZFS/EFG conversion constants
    and source-independent helper functions.
  - Added representative VASP `OUTCAR` and ORCA output golden fixtures.
  - Corrected traceless validation to tolerate floating-point rotation error
    relative to the tensor scale in both physics and schema validation.
  - Added explicit positive-spin isotope validation and all-18 exact data
    checks.
  - Final independent Tier R adjudication passed with no remaining blockers.
- **Files changed:** `configs/isotopes.yaml`, `spinham_ml/physics.py`,
  `spinham_ml/schema.py`, `spinham_ml/__init__.py`,
  `tests/test_physics.py`, `tests/test_schema.py`, `tests/fixtures/**`,
  `pyproject.toml`, `README.md`, generated `spinham_ml.egg-info/**`, and
  `HANDOFFS.md`.
- **Public API added/changed:** Isotope config now exposes `mu_N`, MHz
  `A_tilde`, and complete Phase-1 values. Added MHz/rad-per-ns conversion,
  MolSpin ZFS/hyperfine/quadrupole tensor helpers, and VASP/ORCA unit helpers.
  `hyperfine_elec` and `hyperfine_elec_low` schema unit metadata are now
  `"MHz"`.
- **Scientific assumptions and references:**
  - The latest user-supplied Tier H resolution supersedes the earlier
    provisional `MHz T / uN` schema wording. `A_tilde_I = A_I / g_n,I` is
    stored in MHz and `A_I = g_n,I A_tilde_I`.
  - Quadrupole values cite Stone INDC(NDS)-0658 (2014) and magnetic moments
    cite INDC(NDS)-0794 (2019). The approved Zn-67 `+122.0 mb` value is
    explicitly attributed to the later INDC(NDS)-0833 recommendation rather
    than the 2014-era `+150(15) mb` value.
  - `Q_scalar = e Q Vzz / h` remains a project summary. MolSpin quadrupole
    input is a tensor in rad/ns:
    `2 pi 1e-3 * e Q V / (2 I (2 I - 1) h)`.
- **Tests run and results:**
  - `python -m pytest -q`: 43 passed.
  - `python -m ruff check spinham_ml tests`: passed.
  - `python -m compileall -q spinham_ml tests`: passed.
  - Tier R review: PASS; final reviewer model name was not exposed.
- **Tests not run / why:** No live VASP/ORCA executable calls; the accepted
  fixtures and conversion-only tests intentionally avoid external DFT.
- **Known risks:** Fixtures are representative conversion fixtures, not raw
  complete calculations. Full parser coverage, malformed-output handling, and
  atom mapping remain T3 work. MolSpin parser/export syntax remains T9 work.
- **Blocked by:** None for beginning T3.
- **Recommended next task:** Implement T3 backend abstraction, VASP/ORCA
  parsers, periodic structure input handling, and cluster workflow with
  malformed-fixture coverage.
- **Required next-agent tier:** Tier M integration with Tier H format review.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** Review T3 parser interpretation once
  representative real OUTCAR/orca.out parser fixtures expose source-level
  edge cases.

## 2026-12-01: T3 backend and structure scaffold

- **Task:** Implement the T3 backend abstraction, VASP/ORCA preparation and
  fixture-conditioned parsing, cluster carving, defect enumeration, and Voigt
  strain generation.
- **Agent tier:** Tier M
- **Agent model:** MAI Code 2
- **Completed:**
  - Added typed `StructureData`, strict backend/configuration errors, canonical
    record construction, atomic POSCAR preparation, and duplicate-safe backend
    registry behavior.
  - Added VASP hyperfine/EFG preparation and parsers for separate contact,
    dipolar, and six-component EFG tables. Requested targets are enforced.
    Charged VASP calculations require explicit `NELECT`; singlet hyperfine is
    rejected.
  - Added ORCA EFG preparation/parsing with nucleus-scoped blocks and
    output-to-source atom mapping. ZFS/hyperfine are rejected rather than
    returning success-shaped partial ORCA records.
  - Added periodic/nonperiodic deterministic radius carving, skew-cell
    minimum-image search, H passivation, no-empty-cluster checks, and cap
    mapping.
  - Added composable defect recipes, nearest-neighbor dopants, charge/spin
    enumeration, and six engineering-shear Voigt strain modes.
  - Tier H final review: PASS WITH CONDITIONS after follow-up fixes; no
    remaining implementation blockers were found in the retained fixtures.
- **Files changed:** `spinham_ml/dft_backends/**`, `spinham_ml/data/**`,
  `tests/test_dft_backends.py`, `tests/test_physics.py`,
  `tests/fixtures/vasp_OUTCAR.txt`, `tests/fixtures/orca.out`, `README.md`,
  `HANDOFFS.md`, and related schema/physics integration from T2.
- **Public API added/changed:** `StructureData`, `BaseDFTBackend`,
  `DFTBackendError`, `DFTConfigError`, `DFTParseError`, `VASPBackend`,
  `ORCABackend`, `DFTBackendRegistry`, `CarvedCluster`, `carve_cluster`,
  `DefectRecipe`, `DefectComplexRecipe`, `nearby_dopant_recipe`,
  `enumerate_defect_structures`, `StrainedStructure`, and
  `generate_voigt_strains`.
- **Scientific assumptions and references:**
  - VASP hyperfine uses `A = (A_tot + A_1c) I + A_dip`, then divides by
    species `g_n = NGYROMAG / (mu_N/h)`.
  - VASP EFG and ORCA EFG/ZFS conversions use the Tier H-approved T2
    constants. EFG tensors are reconstructed from six symmetric components.
  - Engineering strain is `xx, yy, zz, 2yz, 2xz, 2xy`; periodic geometry uses
    row-wise cell vectors and a local 27-lattice-image closest-vector search.
- **Tests run and results:**
  - `python -m pytest -q`: 52 passed.
  - `python -m ruff check spinham_ml tests`: passed.
  - `python -m compileall -q spinham_ml tests`: passed.
  - Tier H parser gate: final narrow confirmation PASS; production-format
    condition remains open.
- **Tests not run / why:** No live VASP/ORCA calculations and no complete raw
  outputs from distinct real software releases were available.
- **Known risks:** The retained VASP/ORCA fixtures are representative synthetic
  snippets. They cannot prove exact version-specific header variants,
  multi-nucleus species ordering, real ORCA tensor/principal-value layouts,
  or complete output-block repetition semantics. Do not claim production
  parser completion.
- **Blocked by:** Before removing the T3 production-parser gate, obtain at
  least two complete retained VASP outputs and two complete retained ORCA
  outputs from distinct releases, then add executable expected-tensor tests.
- **Recommended next task:** T4 HDF5 storage/indexing/PyG dataset. Keep T3
  parser-dependent ingestion explicitly feature-gated until the raw-fixture
  blocker is resolved.
- **Required next-agent tier:** Tier M for T4; Tier H review for future parser
  fixtures and format variants.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** Which complete versioned VASP/ORCA
  outputs should become the golden parser corpus, and are repeated/principal
  component output variants equivalent for each target?
