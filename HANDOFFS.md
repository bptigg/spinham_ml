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

## 2026-12-01: Backend capability documentation correction

- **Task:** Clarify that missing VASP/ORCA tensor combinations are gaps in
  `spinham_ml`'s backend implementation rather than software limitations, and
  cite official capability documentation.
- **Agent tier:** Tier M documentation update with scientific scope caveat
- **Agent model:** Not recorded by runtime
- **Completed:**
  - Distinguished current backend coverage from VASP and ORCA capabilities in
    the Phase-1 next steps, README, and implementation plan.
  - Recorded VASP `LHYPERFINE`, `LEFG`, and `LDMATRIX` capabilities and ORCA
    `%eprnmr` hyperfine/ZFS capabilities with official links.
  - Clarified that VASP `LDMATRIX` computes the spin-spin ZFS contribution for
    documented collinear, high-spin conditions, not a general complete
    spin-orbit-plus-spin-spin ZFS path.
- **Files changed:** `PHASE1_NEXT_STEPS.md`, `README.md`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:**
  - [VASP `LDMATRIX`](https://vasp.at/wiki/index.php/LDMATRIX)
  - [VASP `LHYPERFINE`](https://vasp.at/wiki/index.php/LHYPERFINE)
  - [VASP `LEFG`](https://vasp.at/wiki/index.php/LEFG)
  - [ORCA EPR parameters](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/epr.html)
  - [ORCA EPRNMR magnetic-property keywords](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/nmr.html#eprnmr-keywords-for-magnetic-properties)
- **Tests run and results:** Not applicable; documentation-only change.
- **Tests not run / why:** No source code or behavior changed.
- **Known risks:** Official documentation confirms software capability but does
  not validate the repository's absent parser/output semantics. VASP and ORCA
  properties still require project-specific convention and retained-output
  validation before backend support can be claimed.
- **Blocked by:** None for the documentation clarification.
- **Recommended next task:** Tier H should select the Phase-1 VASP/ORCA target
  matrix; then Tier M can implement and validate each selected missing backend
  combination.
- **Required next-agent tier:** Tier H for target/protocol scope, then Tier M
  with Tier H review for parser implementation.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5 for scientific
  scope; MAI Code 2 or GPT-5.3-Codex for integration.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5 for Tier H; GPT-6.1
  Terra or Claude Sonnet 5.5 for Tier M.
- **Escalation questions for Tier H:** Should Phase 1 implement all
  documented VASP/ORCA target combinations, and which ZFS contributions and
  ORCA method/settings define the approved scientific label?

## 2026-12-01: T4 HDF5 storage, indexing, and dataset

- **Task:** T4 versioned HDF5 collection storage, leakage-safe split
  manifests, canonical caching, and PyG/DataLoader dataset conversion.
- **Agent tier:** Tier M
- **Agent model:** Not exposed by this runtime
- **Completed:**
  - Added copy-on-write single-record and batch HDF5 appends with full-record
    validation before an atomic replacement; duplicate IDs and corrupt store
    versions fail without changing the active database.
  - Added deterministic record indexing/querying, explicit leakage-prevention
    group IDs, and JSON split manifests that assign every group and record
    exactly once.
  - Added a map-style `SpinHamDataset` with dense node/global tensor
    conversion, explicit global/per-atom availability masks, variable atom
    collation, periodic/cluster handling, optional model-boundary dtype
    conversion, and PyG batch dimensions for global quantities.
  - Added versioned canonical caches that are written only after source
    validation and checked against record, schema, and source digests.
  - Implemented and passed the ten-record heterogeneous DataLoader/PyG gate.
- **Files changed:** `spinham_ml/data/storage.py`,
  `spinham_ml/data/dataset.py`, `spinham_ml/data/__init__.py`,
  `tests/test_storage.py`, `tests/test_dataset.py`, `README.md`, and
  `HANDOFFS.md`.
- **Public API added/changed:** `RecordStore`, `SplitManifest`,
  `StorageError`, `SpinHamDataset`, `DatasetError`, `record_to_tensors`,
  `collate_records`, and the `STORAGE_VERSION`/`CACHE_VERSION` constants.
- **Scientific assumptions and references:** No new physics convention was
  introduced. Canonical storage retains schema-v1 float64 arrays and units;
  dtype conversion occurs only for model tensors. Split leakage is defined by
  `structure_id`, a stored `group_id`, a record ID, or an explicit provenance
  key selected by the caller.
- **Tests run and results:**
  - `python -m pytest -q`: 60 passed.
  - `python -m ruff check spinham_ml tests`: passed.
  - `python -m compileall -q spinham_ml tests`: passed.
  - Focused T4 suite: 8 passed, including the ten-record Torch DataLoader and
    PyG collation cases.
- **Tests not run / why:** No network, live DFT, GPU, or distributed-HDF5
  checks are needed for the CPU-local T4 contract.
- **Known risks:** Atomic replacement protects each append from partial
  overwrite but concurrent writers in separate processes still require
  external serialization; there is no distributed locking in T4. Canonical
  per-record HDF5 temporary files add I/O overhead for large batch appends.
- **Blocked by:** None for T5 graph/data integration.
- **Recommended next task:** Implement T5 periodic/cluster graph construction
  and host-agnostic embeddings on the T4 dataset contract, preserving batch,
  mask, cell, and periodic image semantics.
- **Required next-agent tier:** Tier M implementation with Tier H review of
  physical equivariance and graph/image conventions.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5.
- **Escalation questions for Tier H:**
  1. What defect-center representation should T5 use so translation
     equivariance is preserved?
  2. What self-image edge policy and neighbor-count tie-breaking should be
     canonical for periodic graphs?

## 2026-12-01: T5 periodic graphs and host-agnostic embeddings

- **Task:** T5 periodic/cluster radius graphs, translation-invariant defect
  features, graph-aware T4 collation, and host-agnostic atom embeddings.
- **Agent tier:** Tier M implementation with an independent Tier H-style
  scientific correctness review.
- **Agent model:** Not exposed by this runtime
- **Completed:**
  - Added one graph builder for periodic and cluster records, with
    complete triclinic image enumeration within the configured cutoff,
    deterministic `(source, target)` edge indices, integer source edge shifts,
    and explicit opt-in self-image edges.
  - Added node-local nearest-image defect-center offsets and distances, so no
    raw global defect coordinate enters model input.
  - Made `max_neighbors` a soft cap that retains every equal-distance
    boundary neighbor, preserving chemistry under atom permutations.
  - Integrated graph fields into `record_to_tensors`, `SpinHamDataset`, custom
    collation, and PyG data. Batched edge indices receive cumulative node
    offsets and PyG examples carry explicit node counts for isolated atoms.
  - Added continuous periodic-table descriptors and `AtomEmbedding`, with a
    geometry-only path, independently masked low-fidelity moments, explicit
    moment scaling, and batched graph-level availability expansion.
- **Files changed:** `spinham_ml/data/graph_builder.py`,
  `spinham_ml/data/dataset.py`, `spinham_ml/data/__init__.py`,
  `spinham_ml/models/embeddings.py`, `spinham_ml/models/__init__.py`,
  `tests/test_graph_builder.py`, `tests/test_dataset.py`, `README.md`, and
  `HANDOFFS.md`.
- **Public API added/changed:** `AtomicGraph`, `GraphConfig`,
  `GraphConstructionError`, `build_graph`, `AtomFeatureTable`,
  `atomic_descriptors`, `AtomEmbedding`; `record_to_tensors` and
  `SpinHamDataset` accept `graph_config`.
- **Scientific assumptions and references:**
  - Cell vectors are row-wise. For an edge, `edge_vector =
    positions[source] + edge_shift @ cell - positions[target]`.
  - Periodic self-image edges are off by default. Neighbor caps are soft at
    the final equal-distance boundary to preserve permutation equivariance.
  - Defect features use nearest-image node offsets rather than a raw global
    center. The exhaustive image bounds use reciprocal-cell column norms.
  - Initial Phase-1 elements use tabulated covalent radii and Pauling
    electronegativities; other valid atomic numbers use explicit periodic
    trend estimates plus a descriptor-validity feature. Low-fidelity magnetic
    moments are divided by a configurable 5 Bohr-magneton scale.
- **Tests run and results:**
  - `python -m pytest -q`: 72 passed, 2 skipped.
  - `python -m ruff check spinham_ml tests`: passed.
  - `python -m compileall -q spinham_ml tests`: passed.
  - Independent T5 correctness review: no remaining high-confidence review
    findings after fixes; runtime PyG/Torch remains unverified here.
- **Tests not run / why:** The environment does not have optional PyTorch
  installed, so the module-level T4 dataset/PyG tests and the Torch embedding
  test were skipped. No GPU, e3nn model, live DFT, or network work was needed.
- **Known risks:** Covalent-radius and electronegativity coverage is currently
  tabulated only for the initial Phase-1/early-period elements, with marked
  periodic-trend estimates elsewhere. PyTorch/PyG execution was not available
  in this environment.
- **Blocked by:** No implementation blocker for T6. Run the optional-ML test
  suite in a `[ml]` environment before model integration is accepted.
- **Recommended next task:** T6 multi-fidelity O(3)-equivariant model, irrep
  priors, backbone, and constrained tensor heads. Reuse T5 graph shifts,
  defect offsets, soft caps, masks, and graph-aware batching unchanged.
- **Required next-agent tier:** Tier H for T6 implementation, followed by
  independent Tier R/Tier H equivariance review.
- **Escalation questions for Tier H:**
  1. Should the periodic graph include self-image edges by default when a
     requested cutoff reaches the shortest reciprocal-cell separation?
  2. Which authoritative full 1-118 covalent-radius/electronegativity table
     should replace the current validity-marked periodic estimates?
  3. What irrep parity convention should convert hyperfine antisymmetric
     components and low-fidelity priors through the T5 edge/displacement frame?

## 2026-12-01: T6 multi-fidelity O(3) model and tensor heads

- **Task:** T6 multi-fidelity prior fusion, equivariant message passing,
   constrained Cartesian tensor heads, and predictor assembly.
- **Agent tier:** Tier H implementation with an independent Tier R-style
   scientific correctness review.
- **Agent model:** Not exposed by this runtime
- **Completed:**
   - Added record-level prior dropout with an explicit strict geometry-only
     mode and invariant masking for each available tensor prior.
   - Added configurable Bessel-radial, O(3)-equivariant tensor-product message
     passing with equivariant scalar-gated activations, node-wise invariant
     normalization, and defect-distance/scalar attention pooling.
   - Added ZFS and EFG `2e` heads, general hyperfine
     `0e + 1e + 2e` decomposition, residual prior injection, and structural
     symmetric/traceless reconstruction.
   - Implemented the exact schema spin-strain output space: 30 components from
     `2e x (0e + 2e)`, yielding pair symmetries and a traceless first pair
     without imposing unsupported major-pair symmetry.
   - Added end-to-end `SpinHamPredictor`, serialized Phase-1 model defaults,
     public exports, README architecture documentation, and model tests.
- **Files changed:** `spinham_ml/models/fusion.py`,
   `spinham_ml/models/backbone.py`, `spinham_ml/models/tensor_heads.py`,
   `spinham_ml/models/predictor_model.py`, `spinham_ml/models/__init__.py`,
   `configs/phase1_default.yaml`, `tests/test_equivariance.py`,
   `tests/test_tensor_heads.py`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `SpinHamPredictor`, `PredictorModelConfig`,
   `EquivariantBackbone`, `TensorConversion`, and Phase-1 model configuration.
- **Scientific assumptions and references:**
   - Cartesian polar-vector indices use the polar `1o` representation. The
     antisymmetric rank-2 hyperfine sector is consequently the O(3)-even
     pseudovector `1e`; reflection tests apply full matrix conjugation
     `R A R.T`.
   - The canonical schema permits pair symmetries but no major-pair exchange for
     spin strain. First-pair `2e` tracelessness crossed with a full symmetric
     second pair (`0e + 2e`) is the 30-dimensional output space represented here.
   - Low-fidelity tensors enter only through availability-masked irreps. A
     single per-record dropout decision applies jointly to all available low
     modalities and magnetic moments during training.
   - Global pooling uses only irrep-invariant scalar attention scores and
     nearest-image defect distances; node order and global translations are not
     learned graph coordinates.
- **Tests run and results:**
   - `python -m pytest -q`: 89 passed.
   - `python -m ruff check spinham_ml tests`: passed.
   - `python -m compileall -q spinham_ml tests`: passed.
   - Independent T6 review: no high-confidence correctness findings.
   - Double-precision rotation/reflection, permutation, translation, batch
     isolation, geometry-only fallback, isolated-atom, and tensor-constraint
     tests pass; normalized equivariance uses the required `< 1e-5` tolerance.
- **Tests not run / why:** No GPU/CUDA benchmark, distributed training, live DFT,
   or multi-record HDF5-to-model training run was needed for T6.
- **Known risks:** Mixed-unit priors are algebraically decomposed but are not
   yet target-scaled for optimization; validate numerical normalization in T8.
   Periodic self-image edge policy remains the explicit T5/T6 convention
   (`false` by default). Real hyperfine antisymmetry semantics remain dependent
   on source-format validation.
- **Blocked by:** No implementation blocker. T6 is accepted for T8 work only
   after the documented rank/irrep conventions are retained.
- **Recommended next task:** T7 open-database ingestors, as ordered by the
   implementation plan, while preserving T6's model contracts. T8 may begin
   after T7 without reworking the model if prior scaling and masks remain
   explicit.
- **Required next-agent tier:** Tier M implementation with Tier H review of
   source-label/provenance semantics.

## 2026-12-01: T7 open-database ingestors

- **Task:** T7 offline-first QPOD, ADAQ, and JARVIS-EFG ingestion.
- **Agent tier:** Tier M implementation with an independent Tier H/R review of
   source-label and provenance contracts.
- **Agent model:** Not exposed by this runtime.
- **Completed:**
    - Added source-specific QPOD SQLite, ADAQ adapter/JSON, and JARVIS-EFG JSON
      parsing with one isolated canonical normalization path.
    - Added deterministic deduplication, explicit source units and methods,
      adapter/raw-source provenance, partial atom masks, and failures for
      missing geometry, unsupported units, or ambiguous full-hyperfine labels.
    - Upgraded the canonical schema to v2 with a separate per-atom
      `hyperfine_eigenvalues` target. QPOD principal values are never padded or
      relabeled as full matrices.
    - Allowed bulk records to use `defect_center=None`; dataset examples carry
      `available_defect_center`, while graph defect offsets are masked zero
      placeholders until T8 decides how global pooling treats bulk records.
    - Added offline ADAQ and JARVIS JSON fixtures plus a minimal ASE-like QPOD
      SQLite fixture. Materials Project remains explicitly unsupported until a
      reviewed fixture/mapping exists.
    - Added public data-package exports and README ingestion/schema guidance.
- **Files changed:** `spinham_ml/schema.py`,
   `spinham_ml/data/open_db_ingestors.py`, `spinham_ml/data/dataset.py`,
   `spinham_ml/data/graph_builder.py`, `spinham_ml/data/__init__.py`,
   `tests/test_open_ingestors.py`, `tests/test_schema.py`,
   `tests/test_dataset.py`, `tests/fixtures/minimal_qpod.db`,
   `tests/fixtures/adaq/records.json`,
   `tests/fixtures/jarvis_efg/records.json`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** Schema v2; optional defect centers;
   `hyperfine_eigenvalues` plus global/per-atom masks; `ingest_qpod`,
   `ingest_adaq`, `ingest_jarvis_efg`, `ingest_materials_project`,
   `ADAQAdapter`, `ADAQJsonDirectoryAdapter`, `RawOpenDBRecord`,
   `OpenDBIngestError`, and normalization helpers.
- **Scientific assumptions and references:**
    - Full `hyperfine_elec` ingestion is accepted only when the source explicitly
      states `hyperfine_convention=nuclear_decoupled`, matching the canonical
      \(A/g_n\) target. Physical-source principal values remain a separate
      eigenvalue task with convention preserved in provenance.
    - EFG tensors are converted to V/m^2 only from explicit supported source
      units; the fixture verifies V/Angstrom^2 -> V/m^2 with the \(10^{20}\)
      factor.
    - Bulk JARVIS-EFG records have no defect center. Zero defect offsets are
      placeholders behind `available_defect_center=False`, not inferred defect
      coordinates.
    - No spin-strain labels are synthesized from elasticity or other rank-4
      sources, and no missing atom label is filled by a tensor-valued zero.
- **Tests run and results:**
    - `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q`: 87 passed, 2 skipped
      (optional `e3nn` tests; package absent).
    - `python -m ruff check spinham_ml tests`: passed.
    - Independent T7 review identified fabricated bulk defect centers, adapter
      provenance loss, and ambiguous physical/nuclear-decoupled hyperfine input;
      all three were fixed and the focused suite re-run.
- **Tests not run / why:** No network/live ADAQ, HTTK, JARVIS, Materials
   Project, ASE-version matrix, GPU, or production DFT checks were used.
- **Known risks:** Cached adapters define reviewed offline wire formats, not
   every historical/live upstream schema. QPOD isotope identity is not yet
   promoted into a canonical isotope field, so its physical eigenvalue task
   needs source-aware scaling in T8 rather than feeding the full-hyperfine
   head. Dataset pooling now exposes missing defect-center availability but
   the T6 model does not consume it yet.
- **Blocked by:** No implementation blocker for T8. A live T7 smoke-test gate
   remains optional until upstream access and representative snapshots are
   available.
- **Recommended next task:** T8 losses, target scaling, eigenvalue loss
   handling, and training curriculum. Gate missing-defect global heads from
   bulk records and use explicit source/unit/convention metadata.
- **Required next-agent tier:** Tier H for loss/normalization decisions with a
   Tier R review of masked multi-task semantics.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.

- **Escalation questions for Tier H:**
    1. Should T8 compare QPOD physical hyperfine eigenvalues after isotope-aware
       scaling to the predicted nuclear-decoupled tensor, or keep them as a
       source-specific auxiliary task?
    2. Should unavailable defect-center records disable global ZFS/strain heads
       structurally, or only through target masks while using permutation-
       invariant pooling?
    3. Which authoritative isotope/mass-number field must be added if the
       eigenvalue task is converted to physical \(A_I\) predictions?

### Handoff: PDF implementation-plan Markdown conversion

- **Agent tier:** Tier L.
- **Completed work:** Converted the complete attached PDF, “Spin Defect
  Parameter Predictor Implementation Plan (1).pdf,” into a structured Markdown
  document at `Spin Defect Parameter Predictor Implementation Plan (1).md`.
  Preserved the abstract, table of contents, physical equations, data-source
  strategy, canonical schema, backend specifications, repository layout, GNN
  architecture, training curriculum, MolSpin adapter, and verification hooks.
- **Files changed:** `Spin Defect Parameter Predictor Implementation Plan (1).md`
  and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** The Markdown conversion retains the
  PDF’s existing scientific claims and references. No scientific conclusions
  were independently validated or changed; the source conversion was performed
  as a documentation task.
- **Tests run and results:** Not applicable for a documentation-only conversion.
  The resulting Markdown structure and major section coverage were checked
  against all nine PDF pages.
- **Tests not run / why:** No code tests; no implementation was changed.
- **Known risks:** The PDF table’s truncated access-method text was expanded
  based on surrounding page text. Minor formatting and terminology were
  normalized for readable Markdown, but source claims were preserved.
- **Blocked by:** None.
- **Recommended next task:** Continue the next implementation work package in
  the latest handoff, using `AI_AGENT_IMPLEMENTATION_PLAN.md`.

## 2026-12-01: T8 losses, curriculum, trainer, and evaluation

- **Task:** T8 masked multi-task losses, target scaling, curriculum training,
  checkpointing, physical metrics, and ensemble calibration.
- **Agent tier:** Tier H implementation with Tier R review.
- **Agent model:** Not exposed by this runtime.
- **Completed:**
  - Added train-only RMS target scales with checkpoint serialization and
    strict train-source provenance; absent tasks remain inactive without
    inventing scales or fallback labels.
  - Added masked Huber losses balanced per atom, per record, and then per task,
    so record counts cannot let atom-rich tasks dominate global objectives.
  - Added explicit residual-vs-absolute supervision: retained compatible
    priors train the delta, while missing or dropout priors retain full-target
    supervision.
  - Added normalized low-fidelity prior projection with raw physical residual
    injection and float32 tensor heads, preventing mixed-unit prior domination
    and float16 EFG overflow during AMP.
  - Added deterministic Stage 1A geometry-only, Stage 1B paired-prior, and
    Stage 1C independent-seed training paths; gradient clipping, explicit
    AMP/device policy, atomic resume-safe checkpoints, RNG, model, optimizer,
    scaler, loss, schema, and train-scale state are supported.
  - Added physical MAE/RMSE/Frobenius metrics, grouped source/host/fidelity
    reports, ZFS `D`/`E`, optional isotope-aware EFG `Q_scalar`, and ensemble
    variance/NLL/interval calibration. Missing quadrupole metadata is explicit
    rather than silently treated as zero.
  - Preserved QPOD hyperfine principal values as an auxiliary convention-gated
    task. They are not passed to the canonical full-hyperfine head.
  - Added focused loss, scaling, finite-difference gradient, metric,
    checkpoint, determinism, one-batch overfit, prior-normalization, and
    residual fallback tests. Independent Tier R findings were fixed.
- **Files changed:** `spinham_ml/training/**`,
  `spinham_ml/models/fusion.py`, `spinham_ml/models/predictor_model.py`,
  `spinham_ml/data/dataset.py`, `configs/phase1_default.yaml`,
  `tests/test_losses.py`, `tests/test_training_smoke.py`,
  `tests/test_equivariance.py`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `TargetScales`, `MultiTaskLoss`, `LossResult`,
  `TrainingDataError`, `compute_physical_metrics`,
  `compute_ensemble_metrics`, `EnsembleMetrics`, `MetricGroup`,
  `CurriculumStage`, `TrainingConfig`, `SpinHamTrainer`, `TrainingError`, and
  `train_checkpoint_ensemble`; `SpinHamPredictor.set_target_scales`; dataset
  batches expose `host` and `hyperfine_convention`.
- **Scientific assumptions and references:**
  - The canonical target scales are per-element training RMS values; only
    valid record/atom components enter the estimate, and no validation/test
    batch can update a fitted scale.
  - EFG units near \(10^{20}\ \mathrm{V/m^2}\) are normalized only before hidden
    prior projection. Raw canonical-unit priors remain exact residual
    corrections at the constrained physical heads.
  - QPOD physical hyperfine eigenvalues cannot be compared with electronic
    nuclear-decoupled tensors without isotope identity and signed \(g_n\);
    they remain an explicitly separate task.
  - Bulk records without defect centers continue to use zero defect-distance
    placeholders behind `available_defect_center`; global task eligibility is
    controlled by target masks. No synthetic global spin labels are created.
  - Ensemble intervals currently use the same canonical prediction convention
    with a normal predictive distribution; coverage and NLL are reported in
    addition to variance.
- **Tests run and results:**
  - `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q`: 115 passed.
  - `python -m ruff check spinham_ml tests`: passed.
  - Independent Tier R review found Stage 1A residual masking, mixed-unit prior
    projection/AMP overflow, and missing Q-scalar reporting; all findings were
    fixed with targeted tests.
- **Tests not run / why:** No GPU/CUDA execution or distributed training was
  available; the AMP path is covered structurally with CPU-safe tests and uses
  float32 physical tensor heads. No multi-hour dataset run was performed.
- **Known risks:**
  - `Q_scalar` still requires per-atom quadrupole-moment metadata, which is not
    part of schema v2; the metric explicitly reports the missing state.
  - QPOD eigenvalue labels require isotope/mass-number fields before any
    conversion to canonical \(A/g_n\) predictions can be implemented.
  - Ensemble normal calibration is a reporting baseline, not a fitted
    calibrated-uncertainty policy; T9 must preserve this distinction.
- **Blocked by:** No implementation blocker for T9. A validated isotope field
  blocks converting QPOD eigenvalues into the canonical full-hyperfine task.
- **Recommended next task:** T9 inference, uncertainty, checkpoint/version
  loading, and MolSpin export. Load model config, target scales, schema, loss
  convention metadata, and isotope metadata together.
- **Required next-agent tier:** Tier M implementation with Tier H review of
  uncertainty and MolSpin conventions.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5.
- **Escalation questions for Tier H:**
  1. Which isotope/mass-number field and authoritative data contract should T9
     require for physical-to-electronic hyperfine conversion?
  2. Which MolSpin version syntax is the golden export interface?
  3. Should calibration adjust predictive scale post hoc in T9, or remain only
     an evaluation diagnostic until held-out residuals are available?
- **Required next-agent tier:** Tier H, as specified by the preceding
  implementation handoff.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.

## 2026-12-01: T9 inference, uncertainty, and MolSpin-compatible export

- **Task:** T9 checkpoint-bundle inference, uncertainty, isotope-aware physical
  values, MolSpin-compatible export, artifacts, and CLI.
- **Agent tier:** Tier M implementation; uncertainty and MolSpin values remain
  subject to Tier H scientific review.
- **Agent model:** Not exposed by this runtime.
- **Completed:**
  - Added strict single-checkpoint and ensemble loading with checkpoint version,
    schema, model, loss-task, target-scale, and curriculum-stage compatibility
    checks. Floating checkpoint dtype is preserved during reconstruction.
  - Added geometry-only and optional-prior inference from canonical records or
    graph batches. Outputs retain canonical units, member predictions, mean,
    sample variance, standard deviation, and explicit
    `calibrated: false` uncertainty provenance.
  - Added per-atom isotope lookup, post-prediction `g_n` hyperfine scaling,
    quadrupole tensors/scalars, and explicit missing/unknown isotope states.
    No unknown isotope is silently zero-filled as a known physical value.
  - Added atomic JSON and HDF5 prediction artifacts plus the
    `spinham-ml predict` CLI.
  - Added a MolSpin-compatible value adapter based on the requested upstream
    `big_merge-1` NV-centre examples and `quadraticspin` test. Full ZFS,
    quadrupole, and hyperfine tensors are already in rad/ns, so the output sets
    `commonprefactor = false` and `prefactor = 1`. The export includes source
    atom index, isotope, and record identity, but does not claim to be a
    complete runnable `.msd` simulation.
  - Added packaged isotope data and focused inference/export tests covering
    ensemble moments, isotope scaling, unknown mass numbers, checkpoint
    rejection, artifact round trips, full checkpoint loading, ordering, and
    direct scalar/value equality.
- **Files changed:** `spinham_ml/inference/**`, `spinham_ml/export/**`,
  `spinham_ml/cli.py`, `spinham_ml/resources/**`, `pyproject.toml`,
  `tests/test_inference.py`, `tests/test_molspin_adapter.py`, `README.md`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `InferencePredictor`, `SpinHamInference`,
  `InferenceError`, `load_inference_predictor`, `save_prediction_artifact`,
  `build_molspin_input`, `write_molspin_input`, `MolSpinExportError`,
  `MOLSPIN_SOURCE_COMMIT`, and the `spinham-ml predict` entry point.
- **Scientific assumptions and references:**
  - The canonical model output remains the electronic nuclear-decoupled
    hyperfine tensor. Physical hyperfine is multiplied by the resolved
    isotope-specific signed `g_n` only after prediction; ensemble variance is
    multiplied by `g_n^2`.
  - Ensemble variance is epistemic spread under independent members only. It
    is not calibrated uncertainty and is not scaled post hoc.
  - MolSpin values use the existing approved MHz-to-rad/ns helper
    \(2\pi 10^{-3}\). The syntax/value interface follows
    `MolSpin-Group/MolSpin` branch `big_merge-1`, commit
    `c287e6ae2af8950f9ead6d197e9c9d087a7c8c94`, especially
    `Example/NV-Centre` and `Tests/tests_spinapi.cpp`.
- **Tests run and results:**
  - `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q`: 123 passed.
  - `python -m ruff check spinham_ml tests`: passed.
  - VS Code diagnostics report no errors in the new inference, export, CLI, or
    test files.
- **Tests not run / why:** No live MolSpin executable/run parser was available,
  and a complete simulation file is outside the T9 interface clarified for
  this implementation. No held-out residual set was available for uncertainty
  calibration.
- **Known risks:**
  - Isotope identity is still supplied separately from schema-v2 records;
    T10 and future schema revisions should persist an authoritative
    mass-number field rather than relying only on inference-side metadata.
  - A prediction batch can be exported per record only; callers must select
    `record_id` for multi-record predictions.
  - Ensemble variance is uncalibrated and must not be used directly as an
    active-learning acquisition threshold.
- **Blocked by:** No implementation blocker for beginning T10. Tier H review
  is still required for production uncertainty calibration policy and final
  MolSpin scientific convention ownership.
- **Recommended next task:** Implement T10 typed active-learning interfaces,
  threshold calibration, persistent job state transitions, and optional
  PyCCE/QuTiP adapters. Feed them calibrated per-target uncertainty rather
  than raw ensemble variance.
- **Required next-agent tier:** Tier H for active-learning policy with Tier M
  integration.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.

## 2026-12-01: T10 offline structure hooks and execution split

- **Task:** Begin T10 without DFT software; separate offline work from
  scientific and live-DFT prerequisites.
- **Agent tier:** Tier M integration; no Tier H policy decision made.
- **Agent model:** Not exposed by this runtime; model-picker availability could
  not be verified.
- **Completed:**
  - Added typed label-free `DeNovoComplexGenerator` and `AIMDRattler` provider
    contracts, plus `RecipeComplexGenerator` as an adapter to the existing
    explicit substitution/vacancy enumeration.
  - Split T10 in the implementation plan into offline hooks and mocked
    orchestration, Tier H calibration approval, optional dynamics adapters, and
    a separate live-DFT production gate. Documented that mock decisions cannot
    be presented as calibrated acquisition.
  - Added focused tests for recipe enumeration and error propagation.
- **Files changed:** `spinham_ml/data/phase2_hooks.py`,
  `spinham_ml/data/__init__.py`, `tests/test_phase2_hooks.py`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `DeNovoComplexGenerator`, `AIMDRattler`,
  `RecipeComplexGenerator`, exported from `spinham_ml.data`.
- **Scientific assumptions and references:** No new scientific sampling or
  uncertainty convention. The concrete adapter reuses the existing T3 defect
  recipes; it is not interstitial discovery or an AIMD implementation. T9's
  ensemble variance remains explicitly uncalibrated.
- **Tests run and results:**
  - `PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/test_phase2_hooks.py tests/test_dft_backends.py -q`:
    11 passed.
  - `python -m ruff check spinham_ml/data/phase2_hooks.py spinham_ml/data/__init__.py tests/test_phase2_hooks.py`:
    passed.
  - Pylance syntax checks and diagnostics for the new source and test: passed.
  - `git diff --check`: passed for tracked changes.
- **Tests not run / why:** Full suite not run for the focused interface change;
  no DFT executable, scheduler, live calculation, AIMD, calibrated acquisition,
  or spin-dynamics execution was used.
- **Known risks:** `StructureData` requires a defect center and does not
  represent centerless bulk structures; provider protocols do not themselves
  enforce provenance, reproducibility, or physically valid sampling. No
  production trigger or job lifecycle is implemented.
- **Blocked by:** Production acquisition requires a Tier H-approved
  calibration/threshold policy and held-out labels. Production DFT integration
  additionally requires licensed/access-controlled software and scheduler,
  reviewed settings, and the T3 real-version fixture/parser gate. Neither
  blocks mocked offline orchestration.
- **Recommended next task:** Implement persistent, restart-safe offline job
  transitions with explicit fake decision and execution providers, deduplication,
  failure/retry cases, and validated-record-only retraining. In parallel,
  obtain Tier H calibration and threshold specifications; do not activate a
  real trigger until approved.
- **Required next-agent tier:** Tier M for mocked orchestration; Tier H for
  calibration/acquisition policy; Tier R for independent review.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex for integration;
  GPT-6.2 Sol or Claude Opus 5.5 for Tier H.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5 for integration;
  GPT-6.1 Sol or Claude Sonnet 5.5 for Tier H.
- **Escalation questions for Tier H:** What held-out calibration and
  per-target acquisition thresholds, tensor/atom reduction, data provenance,
  and out-of-domain policy should be used? What validated identity and
  structure-equivalence rules should deduplication use?

## 2026-12-01: T10 mocked job lifecycle and calibration proposal

- **Task:** Develop the offline T10 job workflow and obtain a proposed
  calibration policy in parallel, without DFT software.
- **Agent tier:** Tier M integration; separate policy subagent requested for
  Tier H work, with no claimed Tier H approval.
- **Agent model:** Implementer model not exposed by the runtime; policy
  subagent: GPT-6.1 Terra (user-confirmed). Model-picker availability could
  not be verified.
- **Completed:**
  - Added a versioned SQLite lifecycle with explicit simulated selection,
    submission, completion, result parsing, HDF5 append, and fine-tuning.
    Incomplete or failed jobs cannot produce training records; failed jobs may
    be retried with a new attempt and stale completions are rejected.
  - Validated returned canonical records again, requiring synthetic high-fidelity
    source, the requested target, and exact matching structure. Pre-existing
    record IDs do not trigger retraining. A persisted append intent permits
    single-writer crash recovery when an append completed before state update.
  - Deduplicated exact ordered geometries and target without relying on
    `structure_id`; documented that equivalent rotations, translations,
    periodic images and atom permutations are not deduplicated.
  - Delayed inference's optional ML imports so the offline lifecycle can run
    without Torch, e3nn, or PyG.
  - Recorded the policy subagent's split-conformal proposal, fail-closed
    requirements, and unresolved owner decisions in the implementation plan.
    The proposal is not implemented or independently approved.
- **Files changed:** `spinham_ml/inference/active_learning.py`,
  `spinham_ml/inference/__init__.py`, `tests/test_active_learning.py`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `ActiveLearningOrchestrator`, `OfflineJob`,
  `JobState`, `SimulatedDecision`, `SimulatedExecutor`, and
  `ActiveLearningError` in `spinham_ml.inference.active_learning`; the
  existing inference package exports are lazily loaded.
- **Scientific assumptions and references:** No calibration, uncertainty
  threshold, or physical structure-equivalence policy was approved or
  implemented. The proposed norm-based conformal policy and its coverage,
  distribution-shift and validation limitations are in
  `AI_AGENT_IMPLEMENTATION_PLAN.md`. Mock decisions do not consume T9's
  uncalibrated ensemble variance as a production trigger.
- **Tests run and results:**
  - `PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/test_active_learning.py tests/test_inference.py tests/test_phase2_hooks.py tests/test_storage.py -q`:
    22 passed.
  - `python -m ruff check spinham_ml/inference/active_learning.py spinham_ml/inference/__init__.py tests/test_active_learning.py`:
    passed.
  - Pylance diagnostics for active learning and inference package: no errors;
    syntax checks passed for the new source and tests.
  - `git diff --check`: passed for tracked changes.
- **Tests not run / why:** Full suite, GPU, DFT executables, scheduler, live
  parser formats, real training, and calibration on held-out data were not
  exercised; this package uses explicit test providers only.
- **Known risks:** The SQLite database and `RecordStore` require one externally
  serialized writer. Submission and fine-tuning providers must be idempotent
  for the same job ID and attempt for crash recovery; the scaffold cannot
  enforce provider idempotency. Exact identity is frame- and atom-order-sensitive.
  The workflow is explicitly synthetic and not a production scheduler.
- **Blocked by:** Production acquisition remains blocked on owner choices and
  independent Tier H/R approval of calibration and OOD policy, held-out data,
  and real-format DFT parser/operational validation. PyCCE/QuTiP adapters and
  equivalence-aware deduplication remain unimplemented.
- **Recommended next task:** Obtain owner decisions and Tier H/R review for
  the documented calibration proposal; separately specify and test
  equivalence-aware structure identity and atom mapping. Continue optional
  adapters only against reviewed fixtures, with no DFT required.
- **Required next-agent tier:** Tier H for calibration and structure identity,
  Tier R for independent review, and Tier M for integration from approved
  specifications.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5 for Tier H;
  MAI Code 2 or GPT-5.3-Codex for integration.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5 for Tier H;
  GPT-6.1 Terra or Claude Sonnet 5.5 for integration.
- **Escalation questions for Tier H:** Choose target coverage and sample-size
  minimums, tolerances/budgets, domain and atom-count strata, norm versus
  component guarantees, and a defensible OOD test. Define structure
  equivalence, atomic mapping, tolerances, and periodic-image policy.

## 2026-12-01: T10 Tier H/R review (offline lifecycle and calibration proposal)

- **Task:** Independent review of the T10 mocked job lifecycle and the
  GPT-6.1 Terra calibration/threshold proposal.
- **Agent tier:** Tier R for the code, Tier H (fallback model) for the policy.
- **Agent model:** Claude Sonnet 5.5 (user-confirmed). This is a Tier H
  *fallback*, from a different family than the GPT-6.1 Terra author. A
  preferred-tier heavy model (GPT-6.2 Sol / Claude Opus 5.5) should confirm
  the policy amendments before implementation.
- **Completed:**
  - Read the full lifecycle, tests, T9 uncertainty code, and the proposal, and
    probed edge cases by execution rather than relying on the prior summary.
  - Confirmed and fixed two state-machine bugs: (1) a record with an unstorable
    `record_id` passed `parse` and then stuck forever in `append_pending`
    (now rejected at `parse`, job stays `completed`); (2) an existing record
    with the same ID but different contents was silently reported as
    `duplicate` (now raises and the job stays `validated`). Added regression
    tests for both.
  - Verified that EFG, hyperfine (partial atom masks), and spin-strain records
    survive the JSON persistence round trip and full lifecycle.
  - Reviewed the calibration proposal; nine required amendments are recorded in
    `AI_AGENT_IMPLEMENTATION_PLAN.md` ("Tier H/R review of the proposal").
- **Files changed:** `spinham_ml/inference/active_learning.py`,
  `tests/test_active_learning.py`, `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  `HANDOFFS.md`.
- **Public API added/changed:** None (behaviour of `parse`/`append` tightened).
- **Scientific assumptions and references:** Split-conformal prediction gives
  marginal coverage under exchangeability only. Key amendments: floor, do not
  drop, degenerate-spread calibration records; the recall guarantee for errors
  above a tolerance follows from the calibrated bound, so the tolerance is an
  owner decision rather than data-tuned; acquired labels are not exchangeable
  and must never enter calibration/threshold/test splits; calibrate against
  hybrid-DFT labels, not open-database labels; recalibrate after every
  fine-tune; handle out-of-domain as review, not silent drop.
- **Tests run and results:**
  - `python -m pytest tests/test_active_learning.py tests/test_inference.py tests/test_phase2_hooks.py tests/test_storage.py -q`:
    24 passed.
  - `python -m ruff check spinham_ml/inference tests/test_active_learning.py`:
    passed.
- **Tests not run / why:** Full suite not re-run (change is confined to the
  orchestrator); no calibration could be tested because none is implemented and
  no real hybrid-DFT labels exist.
- **Known risks (unfixed, documented in the plan):** results are not bound to
  job ID/attempt so a stale parse is undetectable; the dedup key includes
  `defect_center`, which can create duplicate DFT jobs for the same atoms;
  retries are unbounded; `source` is hard-coded to `SYNTHETIC`; dedup is exact
  and order-sensitive; single-writer assumption is not enforced.
- **Blocked by:** Owner decisions (coverage, tolerances/budgets, strata, OOD
  test), heavy-model confirmation of the amendments, and real hybrid-DFT labels
  (T3 real-format parser gate) for any non-synthetic calibration.
- **Recommended next task:** Owner decides the listed parameters; then
  implement the calibrator against synthetic residuals with the amendments
  (floored spread, grouped splits, artifact binding, three-way outcome). In
  parallel, define structure equivalence and bind results to job ID/attempt.
- **Required next-agent tier:** Tier H for amendments sign-off; Tier M to
  implement from the approved spec.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5 for sign-off.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** Is split-conformal on floored
  norm-normalised ensemble spread acceptable for ~4-member ensembles, or should
  a learned/heteroscedastic variance head be required? What is the approved
  out-of-domain support test?

## 2026-12-01: Acceptance of fallback policy review

- **Task:** Record the user's acceptance of the Claude Sonnet 5.5 review.
- **Agent tier:** Tier M documentation and integration.
- **Agent model:** GPT-6.1 Terra (user-confirmed session model).
- **Completed:** Recorded that the user accepts the fallback review without
  requiring an additional Opus review. Corrected its conformal guarantee:
  marginal coverage bounds the joint probability of an above-tolerance error
  and a missed trigger, not conditional recall among above-tolerance errors.
  Corrected the unsupported assertion that suitable real hybrid-DFT labels
  cannot exist before the parser gate; their availability is not established.
- **Files changed:** `AI_AGENT_IMPLEMENTATION_PLAN.md`, `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** For error `e`, bound `b`, and
  tolerance `tau`, `{e > tau and b <= tau}` is contained in `{e > b}`.
  This correction supersedes the recall claim in the preceding handoff.
- **Tests run and results:** Not applicable; documentation-only correction.
- **Tests not run / why:** No code or executable policy changed.
- **Known risks:** A calibrated bound is not a conditional-recall guarantee.
  A 90% target remains a proposed starting point, not evidence of achieved
  coverage or an agreed per-target tolerance.
- **Blocked by:** Production acquisition still needs specified tolerances,
  calibration data, distribution/OOD and validation rules, and the live DFT
  workflow gates. No additional Opus review is required by the user.
- **Recommended next task:** Continue offline orchestration fixes and
  calibration plumbing; do not silently invent policy inputs.
- **Required next-agent tier:** Tier M for orchestration from the reviewed
  contract; Tier H for scientific calibration decisions.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex for integration;
  Claude Sonnet 5.5 for scientific decisions.
- **Fallback next model:** GPT-6.1 Terra for integration; GPT-6.1 Sol for Tier H
  if available.
- **Escalation questions for Tier H:** Define per-target tolerances, spread
  floors, minimum samples, domain/atom-count support, and OOD criteria before
  activating calibration decisions.

## 2026-12-01: Active-learning result artifact binding

- **Task:** Close the offline orchestration stale-parse gap by binding every
  validated result to the exact SQLite job and attempt.
- **Agent tier:** Tier M orchestration and integration.
- **Agent model:** GPT-based Copilot SDK model; exact model ID not exposed.
- **Completed:** Required parsed synthetic high-fidelity records to carry the
  completed `job_id` and decimal-string `attempt` in provenance. Added tests
  for missing, mismatched, and stale-attempt provenance while preserving
  duplicate-record, retry, append-crash, and training-crash recovery behavior.
  Updated the implementation plan and Phase 2 status documentation.
- **Files changed:** `spinham_ml/inference/active_learning.py`,
  `tests/test_active_learning.py`, `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `ActiveLearningOrchestrator.parse` now rejects
  otherwise valid records whose provenance does not match the current job and
  attempt. Simulated executors must stamp both values.
- **Scientific assumptions and references:** No scientific or calibration
  policy was changed. This package only validates artifact identity and
  lifecycle provenance; uncalibrated ensemble spread remains unusable for
  acquisition.
- **Tests run and results:**
  - `python -m pytest -q tests/test_active_learning.py`: 17 passed.
  - `python -m pytest -q`: 142 passed, with three unrelated Torch/CUDA
    compatibility or deprecation warnings.
  - `python -m ruff check spinham_ml tests`: passed.
- **Tests not run / why:** No live scheduler, VASP, ORCA, or real calibration
  labels were used; the task is confined to offline result provenance.
- **Known risks:** Exact ordered-geometry deduplication still has no
  translation/rotation/permutation/rewrapping equivalence rule; the dedup key
  includes `defect_center`; retries remain unbounded; source is still limited
  to `SYNTHETIC`.
- **Blocked by:** Owner/Tier H choices for coverage, tolerances or budgets,
  atom-count/domain strata, spread floors, minimum sample sizes, and OOD
  support remain unresolved. A production calibrator must not be enabled
  without those decisions and suitable held-out hybrid-DFT labels.
- **Recommended next task:** Obtain and record the Tier H/owner calibration
  decisions, then implement and independently test the versioned conformal
  calibration artifact and three-outcome decision provider. In parallel,
  approve explicit structure-equivalence and atom-mapping rules before
  changing deduplication.
- **Required next-agent tier:** Tier H for calibration and structure-equivalence
  policy; Tier M for the resulting implementation.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H
  decisions; MAI Code 2 or GPT-6.1 Terra for Tier M integration.
- **Fallback next model:** GPT-6.1 Terra for integration.
- **Escalation questions for Tier H:** Which exact fields define physical
  structure equivalence after dedup canonicalization, what is the approved OOD
  support test, and what per-target tolerances and calibration sample floors
  should the production artifact enforce?

## 2026-12-01: Explicit calibration plumbing and policy questionnaire

- **Task:** Implement Tier-M-only conformal calibration plumbing and an
  editable, self-describing Tier-H policy questionnaire without activating
  production acquisition or inventing scientific defaults.
- **Agent tier:** Tier M orchestration and integration.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Added policy-parameterized Frobenius and maximum-labelled-atom
    split-conformal calibration with finite-sample rank selection, sample
    variance (`ddof=1`), and one physical-unit floor applied as
    `sqrt(s^2 + eps^2)`.
  - Added versioned JSON calibration artifacts, explicit member/model/mode
    compatibility checks, stratum counts, strict nonfinite/missing-data
    failures, and three outcomes: calibrated accept, calibrated trigger, and
    human review for unsupported strata.
  - Kept the calibration layer disconnected from
    `ActiveLearningOrchestrator`; no trigger can submit a DFT job from it.
  - Added `configs/calibration_policy_questionnaire.yaml` with descriptions
    beside every field, covering alpha, floors, sample counts, tolerances,
    atom-count/domain strata, supported strata, and OOD tests for both
    inference modes.
  - Added a `spinham-ml calibration-policy` command that reloads edited YAML
    immediately and lists every unanswered value path. The questionnaire
    defaults to `review_status: awaiting_tier_h` and cannot load as a usable
    policy until explicitly approved.
- **Files changed:** `spinham_ml/inference/calibration.py`,
  `spinham_ml/inference/calibration_policy.py`,
  `spinham_ml/inference/__init__.py`, `spinham_ml/cli.py`,
  `configs/calibration_policy_questionnaire.yaml`,
  `tests/test_calibration.py`, `README.md`, `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  and `HANDOFFS.md`.
- **Public API added/changed:** `CalibrationSample`,
  `NormConformalCalibration`, `NormBound`, `CalibrationDecision`,
  `CalibrationPolicy`, `load_calibration_policy`, and
  `unanswered_calibration_questions`; CLI subcommand
  `spinham-ml calibration-policy`.
- **Scientific assumptions and references:** No policy value was selected.
  Coverage, floors, tolerances, strata, OOD tests, and sample minima remain
  explicit required inputs. Global tensor reductions use the Cartesian
  Frobenius norm; atomwise tasks use the maximum valid labelled-atom score.
  The implementation reports the reviewed marginal conformal bound, not
  conditional recall.
- **Tests run and results:**
  - Focused calibration/inference/orchestration suite: 33 passed.
  - `python -m pytest -q`: 153 passed, with two unrelated Torch/Python 3.14
    deprecation warnings.
  - `python -m ruff check spinham_ml tests`: passed.
  - Pylance diagnostics for both calibration modules: none.
- **Tests not run / why:** No real hybrid-DFT labels, live scheduler, or
  distribution-shift validation exists; the task intentionally tests only
  synthetic calibration plumbing and questionnaire handling.
- **Known risks:** A questionnaire value is not evidence for scientific
  suitability. Calibration still relies on exchangeability and approved
  grouped strata, and the OOD description is only a requested deterministic
  test until Tier H supplies one. `CalibrationPolicy.fit` checks that every
  declared supported stratum is represented and no sample uses an undeclared
  stratum.
- **Blocked by:** Tier-H/owner answers in
  `configs/calibration_policy_questionnaire.yaml` plus suitable held-out
  high-fidelity labels. Production acquisition must remain disconnected.
- **Recommended next task:** Tier H/owner completes and approves the
  questionnaire. Tier M can then fit synthetic end-to-end examples, validate
  actual per-target artifacts, and separately define the approved
  structure-equivalence implementation.
- **Required next-agent tier:** Tier H for all questionnaire answers and
  scientific sign-off; Tier M for artifact integration once approved.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H;
  MAI Code 2 or GPT-6.1 Terra for Tier M integration.
- **Fallback next model:** GPT-6.1 Terra for integration.
- **Escalation questions for Tier H:** Complete every field marked `value:`
  in the calibration questionnaire, confirm whether one value per target/mode
  is sufficient, and provide the production OOD/support decision test.

## 2026-12-01: Phase-1 completion roadmap

- **Task:** Reconcile the current implementation, handoffs, and both planning
  documents; establish the current project position and write the detailed
  roadmap required to finish Phase 1.
- **Agent tier:** Tier M documentation and integration, using Tier H/R
  decisions already recorded in the handoffs.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Reconciled T0-T10 implementation status and the unimplemented T11 release
    deliverables against the agent plan and PDF-derived plan.
  - Verified the current executable baseline: 153 tests pass and Ruff reports
    no errors; calibration policy inspection reports 57 unanswered values.
  - Identified the critical remaining gates: backend target-scope decision,
    multi-version real parser fixtures, Tier-H/owner calibration policy, frozen
    held-out labels, structure equivalence, lifecycle hardening, isotope/schema
    metadata, optional dynamics interfaces, host templates, synthetic
    end-to-end pipeline, and clean-release integration.
  - Added a sequenced, dependency-aware plan with responsible tiers, detailed
    actions, validation, and explicit acceptance criteria for each step.
- **Files changed:** `PHASE1_NEXT_STEPS.md`, `README.md`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No new scientific convention was
  selected. The roadmap preserves the previously accepted tensor, isotope,
  conformal-bound, and unit conventions, and keeps calibration, parser-format,
  structure-equivalence, and live-DFT claims explicitly gated.
- **Tests run and results:**
  - `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q`: 153 passed, with two
    unrelated Torch/Python 3.14 deprecation warnings.
  - `python -m ruff check spinham_ml tests`: passed.
  - `spinham-ml calibration-policy --config
    configs/calibration_policy_questionnaire.yaml`: expected nonzero result
    reporting 57 unanswered questions.
- **Tests not run / why:** No code was changed. Clean-wheel installation,
  multi-version parser fixtures, live DFT, and production calibration data are
  acceptance tasks documented in the new roadmap, not available in this
  documentation work package.
- **Known risks:**
  - The repository contains substantial uncommitted T0-T10 implementation work;
    a committed, reproducible baseline is still required.
  - The current plans disagree with the implementation on some claimed DFT
    target combinations and on stale statements about calibration availability.
  - Phase-1 software completion must not be confused with enabling live DFT or
    production active learning.
- **Blocked by:** The next work package requires either owner/Tier H policy
  decisions or external real DFT output fixtures. A Tier M agent can begin the
  synthetic end-to-end dataset independently.
- **Recommended next task:** Execute Step 2 (backend capability scope) and
  Step 4 (calibration questionnaire approval) in parallel; start Step 12's
  deterministic synthetic end-to-end fixture as independent Tier M work.
- **Required next-agent tier:** Tier H for backend/policy decisions and Tier M
  for the synthetic dataset and later integration.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H
  decisions; MAI Code 2 or GPT-6.1 Terra for Tier M integration.
- **Fallback next model:** GPT-6.1 Terra for integration; another heavy
  scientific model for scientific sign-off.
- **Escalation questions for Tier H:** Approve the VASP/ORCA target matrix,
  complete all 57 calibration-policy values, and define the canonical
  structure-equivalence and atom-mapping rules before production integration.

## 2026-12-01: Clarified Phase-1 DFT boundary

- **Task:** Correct the Phase-1 completion boundary to match the original
  PDF-derived plan's real coarse-DFT and paired high-fidelity supercell
  training requirement.
- **Agent tier:** Tier M documentation and scope integration.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Recorded that DFT software enters after the calculation/target matrix is
    reviewed, for controlled parser pilots and real Phase-1 data generation.
  - Added a distinct software/offline gate and scientific real-data model gate.
  - Reframed the Phase-1 corpus as reviewed coarse PBE/BP86 priors paired with
    HSE06/B3LYP labels on established host/defect supercells, plus the planned
    relaxed-strain subset.
  - Updated the final training package to require real Stage 1A/1B/1C
    checkpoints, a four-member ensemble, held-out physical metrics, and a
    calibration artifact rather than accepting synthetic smoke tests alone.
  - Kept autonomous active learning, de novo discovery, and AIMD in the later
    separately authorized scope.
- **Files changed:** `PHASE1_NEXT_STEPS.md`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** The original Markdown conversion
  specifies Phase-1 paired PBE/BP86 and HSE06/B3LYP calculations for doped
  defect supercells, approximately 400-800 structures, and about 60 relaxed
  Voigt-strain core defects. No reduced campaign was approved.
- **Tests run and results:** Not applicable; documentation-only scope correction.
- **Tests not run / why:** No executable code changed and no DFT installation or
  calculation was requested.
- **Known risks:**
  - Actual Phase-1 DFT software, scheduler access, licenses, pseudopotentials,
    host structures, calculation settings, and compute budget remain external
    prerequisites.
  - The prior T11 wording could be read as allowing a synthetic-only model to
    satisfy Phase 1; this handoff explicitly supersedes that interpretation.
- **Blocked by:** Tier H approval of the backend/target matrix and calculation
  protocol before the first live pilot; then licensed software/access and
  controlled compute resources.
- **Recommended next task:** Approve Step 2's VASP/ORCA target and method matrix,
  then install/access the required DFT executable for Step 3 pilot
  calculations. In parallel, continue synthetic CI work.
- **Required next-agent tier:** Tier H for calculation scope and Tier M for
  backend/workflow integration.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H;
  MAI Code 2 or GPT-6.1 Terra for integration.
- **Fallback next model:** GPT-6.1 Terra for integration; another heavy
  scientific model for scientific sign-off.
- **Escalation questions for Tier H:** Which DFT target/backend combinations are
  required in the Phase-1 capability matrix, and which reviewed settings,
  host/defect list, and campaign-size commitment define the real-data gate?

## 2026-12-02: DFT reference conversion and roadmap reconciliation

- **Task:** Convert both supplied DFT/pipeline PDFs to Markdown and reconcile
  the implementation plan and Phase-1 next steps with their requirements.
- **Agent tier:** Tier M documentation and integration.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Added complete Markdown conversions as `docs/dft_comparison.md` and
    `docs/pipeline_spec.md`.
  - Linked both references from the agent plan, Phase-1 plan, and README.
  - Added the specified rough-DFT, equivariant residual, and proper-DFT
    fallback stages to the roadmap.
  - Expanded T3 requirements for a common parser boundary, DFT orchestrator,
    target/physics-regime routing, VASP/ORCA silent-failure guards, and future
    QE-GIPAW/GPAW hooks.
  - Expanded Phase-1 backend, parser-fixture, and fallback-decision work
    packages while keeping every unimplemented capability explicitly gated.
- **Files changed:** `docs/dft_comparison.md`, `docs/pipeline_spec.md`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, `PHASE1_NEXT_STEPS.md`, `README.md`, and
  `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** The new documents are direct
  Markdown conversions/reconstructions of the two user-supplied PDFs. They do
  not independently validate the cited benchmark values, software limitations,
  or proposed thresholds. The roadmap continues to require Tier H/R review of
  backend routing, parser semantics, VASP/ORCA conversions, and production
  calibration before those claims become accepted implementation scope.
- **Tests run and results:**
  - `git diff --check`: passed.
  - Verified both Markdown files exist and the added repository links resolve
    to those paths.
- **Tests not run / why:** Documentation-only task; no source code changed and
  no DFT binaries, licenses, or calculation fixtures were requested.
- **Known risks:**
  - The source PDFs specify capabilities and numerical conventions that still
    require retained-output fixtures and scientific sign-off before coding.
  - QE-GIPAW, GPAW, and the proposed common orchestrator/parser modules remain
    specification targets, not implemented backends.
  - Existing uncommitted implementation work remains in the repository.
- **Blocked by:** Tier H approval of the backend/target/routing matrix and VASP/
  ORCA guard details before implementing the new T3 orchestration scope.
- **Recommended next task:** Execute Phase-1 Step 2: approve the target, method,
  and routing matrix; then implement the guarded parser/orchestrator contract
  and collect full real-output fixtures.
- **Required next-agent tier:** Tier H for route and calculation-policy
  approval; Tier M for the resulting backend/orchestrator integration.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H;
  MAI Code 2 or GPT-6.1 Terra for integration.
- **Fallback next model:** GPT-6.1 Terra for integration; another capable Tier
  H scientific model for review.
- **Escalation questions for Tier H:**
  1. Which VASP, ORCA, QE-GIPAW, and GPAW target combinations are required for
     Phase 1, and which are references only?
  2. Are the proposed VASP tag guards, ORCA method/basis rules, spin-collapse
     criterion, strain amplitudes, and DSO routing values approved as written?
  3. Which properties require benchmark cross-validation with WIEN2k, Elk,
     CASTEP, or another all-electron/GIPAW backend?

## 2026-12-02: Conformal calibration policy PDF conversion

- **Task:** Convert the supplied conformal calibration policy PDF to a
  repository Markdown reference.
- **Agent tier:** Tier L mechanical document conversion.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Added `Spinhamml Conformal Calibration Policy Study.md` with direct text
    extraction of all 11 PDF pages.
  - Linked the Markdown conversion from `README.md`.
- **Files changed:** `Spinhamml Conformal Calibration Policy Study.md`,
  `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** The Markdown is a direct conversion
  of the supplied PDF and does not independently validate or approve the
  policy values. The PDF's `awaiting_tier_h` status remains preserved as source
  text and has not been interpreted as repository approval.
- **Tests run and results:**
  - Confirmed the source PDF has 11 pages and the Markdown contains 858 lines.
  - Checked that the extraction contains no Unicode replacement characters.
  - `git diff --check`: passed.
- **Tests not run / why:** Documentation-only task; no source code changed.
- **Known risks:** Layout-preserving extraction does not rebuild every visual
  table or equation as a rich Markdown table or LaTeX expression. The PDF
  remains the visual source artifact.
- **Blocked by:** Tier H approval is still required for the policy values and
  stratum/OOD specifications; this conversion is not approval.
- **Recommended next task:** Have Tier H review and reconcile the policy study
  against `configs/calibration_policy_questionnaire.yaml`, then integrate only
  approved values.
- **Required next-agent tier:** Tier H for scientific policy review; Tier M for
  questionnaire integration after approval.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H;
  MAI Code 2 or GPT-6.1 Terra for Tier M.
- **Fallback next model:** GPT-6.1 Terra for integration; another capable Tier
  H scientific model for review.
- **Escalation questions for Tier H:**
  1. Do the concrete 56-field values in the study fully replace or reconcile
     with every unanswered questionnaire field?
  2. Are the stratum counts, tolerance floors, OOD guards, and grouped
     defect-family assumptions approved exactly as written?

## 2026-12-02: Tier H conformal calibration policy review

- **Task:** Scientifically review the supplied conformal calibration policy
  study and identify required revisions before questionnaire approval.
- **Agent tier:** Tier H.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Reviewed the policy against `configs/calibration_policy_questionnaire.yaml`
    and the normalized conformal implementation in
    `spinham_ml/inference/calibration.py` and
    `spinham_ml/inference/calibration_policy.py`.
  - Did not change the questionnaire, approval status, tolerance values,
    supported strata, or OOD predicates.
- **Files changed:** `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** Review is based on the supplied
  policy study, repository conventions, and implementation evidence only.
  It does not independently validate cited DFT benchmarks or approve the
  proposed numerical thresholds.
- **Tests run and results:** Documentation-only review; no executable tests or
  scientific calculations were run.
- **Tests not run / why:** No real held-out DFT corpus or golden DFT labels
  are available in the repository for empirical threshold validation.
- **Known risks:**
  - The proposed thresholds are unvalidated against a frozen independent
    real-data calibration/test split.
  - Host-plus-atom-count strata do not explicitly distinguish defect topology,
    charge, spin state, or ligand/charge-compensation motif.
  - Defect-family grouping is described operationally but is not enforceable
    by the current calibration fit API.
  - Several OOD predicates depend on metadata fields that the implementation
    or parsers do not yet expose and verify.
  - The policy's heavy-element ZFS gate does not itself reject a spin-spin-only
    or otherwise incomplete ZFS label source.
- **Blocked by:** Real frozen held-out labels, verified parser metadata,
  and explicit Tier H approval of the revised stratum and OOD definitions.
- **Recommended next task:** Revise the policy for empirical validation,
  structured OOD metadata, defect-family grouping, and a complete ZFS label
  convention; then submit it for independent Tier R adjudication.
- **Required next-agent tier:** Tier H for policy revision, then Tier R for
  independent verification.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H;
  a heavy model different from the reviewer for Tier R.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5 for Tier H;
  GPT-6.1 Sol or another heavy scientific model for Tier R.
- **Escalation questions for Tier H:**
  1. Should supported strata include defect family, charge, spin state, and
     chemical-site/substructure features in addition to host and atom count?
  2. Which ZFS label source/contribution is approved for each supported
     defect class, and should incomplete LDMATRIX spin-spin labels be
     explicitly rejected?
  3. What is the empirical held-out minimum sample target for each revised
     stratum, and can the 25-sample spin-strain settings survive a beta-tail
     risk assessment?
  4. Should OOD support predicates be machine-readable structured rules rather
     than free-text strings?

## 2026-12-02: Tier H review export

- **Task:** Export the Tier H conformal calibration policy findings into a
  standalone repository review document and identify next steps.
- **Agent tier:** Tier M documentation integration of the Tier H review.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Added `docs/calibration_policy_tier_h_review.md`.
  - Linked the standalone review from `README.md`.
  - Preserved every numeric and policy value in `awaiting_tier_h` state.
- **Files changed:** `docs/calibration_policy_tier_h_review.md`, `README.md`,
  and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** The exported document contains the
  Tier H findings above. It does not approve or independently validate any
  policy threshold.
- **Tests run and results:** `git diff --check` passed for the export.
- **Tests not run / why:** Documentation-only export; no real DFT data or
  production policy implementation was changed.
- **Known risks:** The review remains a pre-approval specification. Empirical
  validation requires external real-data and retained parser-fixture work.
- **Blocked by:** Frozen real data, verified parser metadata, Tier H decisions,
  and independent Tier R adjudication.
- **Recommended next task:** Resolve the stratum, ZFS, isotope, spin-strain,
  OOD, and held-out-corpus decisions; revise the questionnaire; then begin
  frozen-corpus validation.
- **Required next-agent tier:** Tier H for scientific decisions, then Tier R
  for independent review.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H;
  a heavy model different from the Tier H reviewer for Tier R.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5 for Tier H;
  GPT-6.1 Sol or another heavy scientific model for Tier R.
- **Escalation questions for Tier H:**
  1. Which stratum dimensions are required beyond host and atom count?
  2. Which ZFS label contributions and backends are approved for each family?
  3. Are isotope-normalized hyperfine thresholds sufficient for Phase 1?
  4. Is 25 independent defect families sufficient for spin strain, or should the
     policy require 40 or wait for empirical evidence?
  5. Should structured OOD rules replace or supplement free-text fields?
  6. Which frozen held-out population defines scientific approval?

## 2026-12-02: Tier M calibration contract hardening

- **Task:** Implement only the executable safeguards from the Tier H
  calibration-policy review that do not select scientific policy values.
- **Agent tier:** Tier M integration from the Tier H review.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Required immutable `family_id` values on every calibration sample and
    rejected duplicate defect families globally within a calibration fit.
  - Added frozen-corpus identifiers and fingerprints, policy fingerprints, and
    model/task/mode/unit compatibility checks to version-2 calibration
    artifacts.
  - Persisted raw record counts, independent-family counts, and family IDs per
    stratum. Added a partition-level helper to reject family leakage among
    calibration, threshold-selection, and independent-test populations.
  - Enforced the finite-sample `ceil(1/alpha)-1` minimum both while loading a
    policy and while validating a saved artifact.
  - Added fail-closed joint marginal decisions using a Bonferroni joint-alpha
    bound; an unsupported marginal target routes the simultaneous decision to
    `human_review`.
  - Kept the questionnaire and all scientific thresholds, strata, OOD rules,
    and approval state unchanged.
- **Files changed:** `spinham_ml/inference/calibration.py`,
  `spinham_ml/inference/calibration_policy.py`,
  `spinham_ml/inference/__init__.py`, `tests/test_calibration.py`, `README.md`,
  and `HANDOFFS.md`.
- **Public API added/changed:** `CalibrationSample` now requires `family_id`;
  calibration fitting requires frozen-corpus and policy fingerprints;
  calibration artifacts use version 2. Added `JointCalibrationDecision`,
  `combine_calibration_decisions`, `validate_family_partitions`, and
  `CalibrationPolicy.fingerprint`.
- **Scientific assumptions and references:** No threshold, supported stratum,
  ZFS contribution, isotope routing, spin-strain minimum, or OOD predicate was
  selected or approved. Independent-family identity remains an explicit input;
  its scientific construction is not inferred.
- **Tests run and results:**
  - Focused calibration suite: 15 passed.
  - Full suite: 157 passed, with two unrelated Torch/Python 3.14 deprecation
    warnings.
  - Ruff: passed.
  - Pylance diagnostics for the changed Python files: none.
  - `git diff --check`: passed.
- **Tests not run / why:** No frozen real DFT corpus or parser-provenance corpus
  exists for empirical coverage, isotope, backend-label, or strain validation.
- **Known risks:** Questionnaire OOD predicates are still free-text and
  parser/canonical-record metadata is not yet sufficient to evaluate the
  Tier H-required ZFS, hyperfine, EFG, and strain support rules. Artifact
  fingerprints prove binding, not scientific suitability.
- **Blocked by:** Tier H decisions for structured OOD inputs/versioning,
  approved family/stratum construction, target label sources, isotope routing,
  and frozen corpus selection; retained real parser fixtures and held-out data.
- **Recommended next task:** Tier H should revise the questionnaire into an
  approved structured OOD and provenance contract. Tier M can then wire the
  machine-readable rules to calibration and canonical records, followed by
  frozen-corpus integration tests.
- **Required next-agent tier:** Tier H for the remaining scientific data
  contract; Tier M for integration after approval; Tier R before approval is
  claimed.
- **Escalation questions for Tier H:**
  1. What exact fields and deterministic versioned rule grammar define each OOD
     predicate, and which missing fields are fatal?
  2. Which immutable family identifier source is canonical across rattles,
     strains, charges, and fidelity pairs?
  3. Which metadata schema identifies ZFS contribution, EFG backend settings,
     and hyperfine isotope/convention provenance?

## 2026-12-02: Tier M questionnaire v2 revision

- **Task:** Revise `configs/calibration_policy_questionnaire.yaml` into the
  structured provenance/OOD contract requested by the Tier H review, without
  selecting any scientific value.
- **Agent tier:** Tier M structural revision; scientific content remains Tier H.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Bumped the questionnaire to version 2. Added `policy_contract` (policy
    ID/version, approval record, frozen corpus and partitions, family
    identity, OOD grammar version and fatal-missing metadata, joint-decision
    rule).
  - Added per-target `data_contract` sections: ZFS label source/metadata/
    incomplete-label policy/heavy-element gate tied to label source; hyperfine
    convention, H/F isotope routing, physical-tolerance report and fixture
    checks; EFG nuclei/metadata/fixture checks; spin-strain sweep,
    convergence/linearity and rank-4 symmetry checks.
  - Added per-mode `stratum_dimensions`, a structured `ood_rule`, and
    `heldout_validation`; kept free-text `ood_support_test` as a reviewer
    narrative (supplement, pending Tier H question 5). Clarified that
    `minimum_samples` counts independent families.
  - The loader now requires all contract answers, validates `ood_rule`
    (rule_id, rule_version, required_inputs, unique-ID checks,
    `missing_data_behavior == human_review`) and `heldout_validation`, and
    includes every contract answer in `CalibrationPolicy.fingerprint`.
  - All values remain `null`/`[]` and `review_status` stays `awaiting_tier_h`;
    the proposed numbers in the policy study were not copied in.
- **Files changed:** `configs/calibration_policy_questionnaire.yaml`,
  `spinham_ml/inference/calibration_policy.py`, `tests/test_calibration.py`,
  `README.md`, `PHASE1_NEXT_STEPS.md`,
  `docs/calibration_policy_tier_h_review.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `QUESTIONNAIRE_VERSION` is 2 (version-1 files
  are rejected). `CalibrationPolicy` gains `stratum_dimensions`, `ood_rule`,
  `heldout_validation`, and `contract`; fingerprints change accordingly.
- **Scientific assumptions and references:** Structure follows the Tier H
  review findings 1-9. The `human_review` missing-data rule is the review's
  required fail-closed behavior. No threshold, stratum, or rule was approved.
- **Tests run and results:** `tests/test_calibration.py` 20 passed; full suite
  162 passed (3 unrelated warnings); ruff passed. CLI reports 106 unanswered
  items.
- **Tests not run / why:** No frozen real DFT corpus exists; the structured OOD
  rules are validated for shape only and are not yet evaluated against records.
- **Known risks:** `ood_rule.checks[].rule` is still a free-form string until
  Tier H fixes the grammar; contract values are fingerprinted, not enforced
  against parsers or canonical records.
- **Blocked by:** Tier H answers for all 105 values, frozen held-out corpus,
  verified parser metadata, and Tier R adjudication.
- **Recommended next task:** Tier H answers the questionnaire (starting with
  `policy_contract` and the ZFS/hyperfine `data_contract`), then Tier M wires
  the structured OOD rules and label-provenance checks to canonical records.
- **Required next-agent tier:** Tier H, then Tier M integration, then Tier R.
- **Recommended next model:** Claude Sonnet 5.5 or GPT-6.1 Sol for Tier H.
- **Fallback next model:** GPT-6.1 Terra for Tier H; MAI Code 2 for Tier M.
- **Escalation questions for Tier H:** Same six questions as the Tier H review
  export, plus: what is the deterministic expression grammar for
  `ood_rule.checks[].rule`?

## 2026-12-02: Offline-safe Phase-1 execution plan

- **Task:** Consolidate all work that is safe to execute without DFT software
  or approved production calibration, sequence it, and link it from the main
  Phase-1 roadmap.
- **Agent tier:** Tier M documentation and integration planning.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Added `OFFLINE_SAFE_WORK_PLAN.md` with eight dependency-ordered work
    packages covering baseline audit, synthetic end-to-end data, dry-run CLI,
    calibration-plumbing tests, mocked lifecycle hardening, existing-fixture
    parser contracts, packaging/CI compatibility, and independent offline
    review.
  - Added a review-gated preparation matrix for structure equivalence, isotope
    metadata, backend routing, OOD inputs, and host loading.
  - Linked the offline plan from `PHASE1_NEXT_STEPS.md` and `README.md`.
  - Explicitly separated the software/offline gate from real-data Phase-1
    scientific completion.
- **Files changed:** `OFFLINE_SAFE_WORK_PLAN.md`, `PHASE1_NEXT_STEPS.md`,
  `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** None; this is an executable work plan only.
- **Scientific assumptions and references:** No calibration value, backend
  convention, structure-equivalence rule, isotope migration, host structure,
  or parser-format interpretation was approved. Proposed scientific work is
  restricted to preparation and review inputs until the corresponding Tier H
  gate is closed.
- **Tests run and results:** Documentation-only change; Markdown references and
  formatting checked with `git diff --check`.
- **Tests not run / why:** No executable source was changed. Existing full-test
  and package-acceptance runs are WP0 requirements, not claimed as part of this
  planning change.
- **Known risks:**
  - The current worktree remains substantially uncommitted, so the plan starts
    with baseline audit rather than treating the current checkout as a
    reproducible release.
  - A successful offline package does not close real parser-corpus,
    calibration, real-corpus training, or live-provider gates.
- **Blocked by:** WP0 should be completed before substantial implementation so
  current changes are reviewed and anchored reproducibly.
- **Recommended next task:** Execute WP0, then start WP1 (deterministic synthetic
  corpus) and WP4 (mocked lifecycle hardening) as parallel Tier M packages.
- **Required next-agent tier:** Tier M for WP0/WP1/WP4 implementation; Tier R for
  the baseline and final offline reviews.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex for Tier M;
  an independent heavy model for Tier R.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5 for integration;
  GPT-6.1 Sol or another heavy scientific model for independent review.
- **Escalation questions for Tier H:** None before WP0/WP1 begin. Structure
  equivalence, isotope identity, backend routing, and calibration grammar remain
  review-gated preparation rather than immediate implementation assumptions.

## 2026-12-02: WP0 baseline audit and repository hygiene

- **Task:** Freeze and audit the current offline baseline before WP1
  implementation.
- **Reviewed baseline commit:** `9a7b48a` (`Establish offline-safe baseline`).
- **Agent tier:** Tier M implementation and validation; Tier R acceptance still
  required.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Inventoried tracked, ignored, generated, fixture, and package artifacts.
    No untracked source or credential-pattern match was present.
  - Added repository ignores and removed tracked virtual-environment files,
    editor-local settings, generated bytecode, and `egg-info` metadata from the
    index while preserving local ignored environments.
  - Added explicit fixture provenance and synthetic-data limitations for the
    VASP, ORCA, QPOD, ADAQ, and JARVIS-EFG test fixtures.
  - Added `MANIFEST.in` so source distributions contain the `configs/` YAML
    corpus and `tests/fixtures/` required by the shipped test modules.
  - Verified wheel and source-distribution installation outside the checkout,
    including the packaged isotope resource.
- **Files changed:** `.gitignore`, `MANIFEST.in`,
  `tests/fixtures/README.md`, and removal of generated `.venv/`, `.vscode/`,
  `*.egg-info`, and `__pycache__` content from version control; `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No scientific value, parser
  format interpretation, isotope rule, backend convention, or calibration
  policy was changed. Retained parser/database fixtures are explicitly
  synthetic and are not production parser or DFT validation evidence.
- **Tests run and results:**
  - Full checkout suite on Python 3.13.9: 162 passed, with three unrelated
    Torch deprecation/CUDA-capability warnings.
  - Full suite from the rebuilt source distribution: 162 passed with the same
    warnings.
  - Ruff: passed.
  - `git diff --check`: passed.
  - Python compilation: passed.
  - Wheel and source-distribution builds: passed.
  - Wheel and source installation/import outside the checkout: passed;
    `spinham_ml/resources/isotopes.yaml` was present.
  - Tracked-artifact audit: no tracked venv, bytecode, cache, or egg-info files
    remain in the proposed tree.
- **Tests not run / why:** A clean Python floor (3.10) and intended upper-bound
  matrix remains WP6. Base-only dependency isolation and independently
  repeated clean checkouts remain release-gate work. No live DFT, network
  service, or real-data validation was attempted or authorized.
- **Known risks:** The build emits a setuptools deprecation warning for the
  existing TOML-table license declaration. Installed Torch reports that the
  available GTX 1080 is outside its supported CUDA-kernel range, but all tests
  complete on the tested CPU path. Local ignored build, cache, and environment
  directories are intentionally retained on this workstation.
- **Blocked by:** Independent Tier R review and acceptance of this baseline;
  real parser-corpus and calibration gates remain unchanged.
- **Recommended next task:** Tier R audits this WP0 diff. In parallel after
  baseline acceptance, Tier M can execute WP1 (deterministic synthetic corpus)
  and WP4 (mocked lifecycle hardening).
- **Required next-agent tier:** Tier R for WP0 acceptance; Tier M for WP1/WP4.
- **Escalation questions for Tier H:** None for WP0. Scientific assumptions
  remain review-gated as recorded in the offline-safe plan.

## 2026-12-02: Quantum ESPRESSO backend planning note

- **Task:** Record the future QE backend and its end-to-end tool dependencies
  across the implementation and Phase-1 planning documents.
- **Agent tier:** Tier M documentation; Tier H required before scientific
  capability or routing claims are enabled.
- **Completed:**
  - Added `spinham_ml/dft_backends/qe.py` to the planned backend work package.
  - Recorded the intended QE task split: `pw.x` for relaxation/SCF, `gipaw.x`
    for hyperfine and EFG, and PyZFS for spin-spin ZFS from QE wavefunctions.
  - Recorded required supporting tools and evidence: compatible
    QE-GIPAW/PyZFS versions, reviewed PAW/GIPAW pseudopotentials, MPI/build and
    scheduler/runtime integration, ASE/pymatgen handling, real retained
    outputs, independent expected tensors, unit checks, and parser fixtures.
  - Explicitly limited the standard QE/PyZFS claim to implemented and
    validated targets; spin-orbit ZFS and unvalidated orbital/core corrections
    must remain unsupported or route to an approved backend.
- **Files changed:** `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  `PHASE1_NEXT_STEPS.md`, and `HANDOFFS.md`.
- **Scientific assumptions and references:** QE-GIPAW is treated as a
  hyperfine/EFG route and PyZFS as a DSS-only ZFS route. These are planning
  assumptions from the existing DFT comparison, not validation that a
  particular QE, GIPAW, pseudopotential, or PyZFS version supports all
  spin-defect cases in this project.
- **Tests run and results:** Documentation-only change; no runtime validation
  required.
- **Blocked by:** Tier-H approval of QE target coverage, exact executable and
  pseudopotential compatibility matrix, DSO routing, units, and
  core-polarization conventions; Tier M implementation of inputs, parsers,
  provider/scheduler integration, and tests.
- **Recommended next task:** In Phase-1 Step 2, perform the reviewed QE
  capability matrix and toolchain/version inventory before any QE calculation
  integration is attempted.
- **Required next-agent tier:** Tier H for scientific capability decisions;
  Tier M for the subsequently approved implementation package; Tier R for
  independent parser and live-fixture verification.
- **Escalation questions for Tier H:** Which QE/QE-GIPAW/PyZFS versions and
  pseudopotential families are approved; which hyperfine core and orbital
  contributions are in scope; and whether any DSO-capable QE research extension
  should be supported or explicitly excluded.

## 2026-12-02: QE offline-safe work boundary

- **Task:** Determine which Quantum ESPRESSO work can proceed without live DFT
  execution or calibration and add it to the offline-safe plan.
- **Agent tier:** Tier M documentation.
- **Completed:**
  - Added an offline QE workstream to WP5 covering the backend contract,
    static `pw.x`/`gipaw.x`/PyZFS validation, dry-run command generation,
    mocked executable/pseudopotential/MPI/scheduler checks, provenance,
    rejection tests, and synthetic parser-control fixtures.
  - Added explicit gates requiring Tier-H tool/version/target review and
    retained real outputs before production parser acceptance.
  - Kept live QE execution, pseudopotential convergence, calibration, and
    real-output scientific validation in the explicit exclusions.
- **Files changed:** `OFFLINE_SAFE_WORK_PLAN.md`, `HANDOFFS.md`.
- **Scientific assumptions and references:** No new QE capability is
  scientifically accepted. Synthetic offline fixtures test software behavior
  only and do not validate QE formats, units, pseudopotentials, or tensor
  conventions for a real release.
- **Tests run and results:** Documentation-only change; `git diff --check`
  passed.
- **Blocked by:** Tier H capability, version, pseudopotential, unit, and
  contribution decisions; real retained QE/GIPAW/PyZFS outputs for Tier R
  parser acceptance.
- **Recommended next task:** Implement the offline QE preparation as a WP5
  subpackage after the requested baseline review.
- **Required next-agent tier:** Tier M for offline scaffolding; Tier H for
  scientific gates; Tier R for independent real-fixture verification.
- **Escalation questions for Tier H:** Same QE matrix questions recorded in the
  preceding handoff; offline scaffolding does not require them if unsupported
  paths remain fail-closed.

## 2026-12-02: WP0 Tier R acceptance review

- **Task:** Independent Tier R review of the WP0 baseline (commit `9a7b48a`
  and the uncommitted offline-plan documentation) against the WP0 acceptance
  criteria in `OFFLINE_SAFE_WORK_PLAN.md`.
- **Agent tier:** Tier R independent review.
- **Agent model:** Copilot SDK model; exact model ID not exposed. The
  implementer's model is also not recorded, so independence from the WP0
  implementer could not be confirmed and must be checked by the reviewer of
  record.
- **Verdict:** Conditional PASS. The technical baseline is reproducible and
  meets the WP0 acceptance criteria. WP0 must not be closed until the blocking
  items below are resolved and re-reviewed.
- **Completed (verified by the reviewer):**
  - `git diff --check` passed on the working tree.
  - A fresh clone of HEAD (`9a7b48a`) with no dirty files was used for all
    build and test checks.
  - Full suite in a fresh `.[dev,ml]` environment: 162 passed, 3 warnings
    (GPU capability/Torch kernel-range warnings only).
  - `ruff check .`: passed. Python compilation: passed.
  - Wheel and sdist built. The wheel contains `spinham_ml/resources/isotopes.yaml`.
    The sdist contains `configs/`, `tests/fixtures/`, and `MANIFEST.in`.
  - Base-only wheel install in a clean venv (no torch, e3nn, ase, or pymatgen):
    imports succeed, the packaged isotope resource loads, and `spinham-ml --help`
    runs. Sdist install in a clean venv imports and loads the resource.
  - Tracked-file audit: no `.venv`, `.vscode`, bytecode, `egg-info`, or
    databases beyond `tests/fixtures/minimal_qpod.db`. Credential-pattern and
    personal-path scans found nothing sensitive.
  - `minimal_qpod.db` contents are obviously synthetic (IDs such as
    `qpod-hbn-vb-001`, `hbn/vb/001`).
  - Every fixture listed in `tests/fixtures/README.md` is tracked, and every
    fixture path referenced by the tests exists.
- **Files changed by this review:** `HANDOFFS.md` only. No source, test, packaging,
  or documentation content was changed.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** None changed. Retained fixtures
  remain synthetic and are not parser or DFT validation evidence.
- **Tests run and results:** See Completed above. Build outputs and the temporary
  clone were created under `/tmp` and removed afterwards.
- **Tests not run / why:**
  - Full suite from the rebuilt sdist was not re-run by this review; the
    implementer reports it passing, and the sdist contents were checked instead.
  - `ruff format --check` reports 30 files would be reformatted. The project
    configures only lint rules, so this is informational and not a WP0 gate.
  - Python 3.10 floor and upper-bound matrix remain WP6, as recorded.
- **Blocking findings (must be resolved before WP0 closure):**
  1. **No license file.** The repository has no LICENSE or license-file.
     `tests/fixtures/README.md` says fixtures are covered by "this repository's
     BSD-3-Clause licensing metadata", but `pyproject.toml` only declares
     `license = { text = "BSD-3-Clause" }`. That table form is deprecated, as
     the build warnings show. Add a LICENSE file and reference it in packaging,
     or reword the fixture claim.
  2. **Baseline commit not recorded.** WP0 step 7 requires recording the
     reviewed commit in the release/audit notes. The WP0 handoff above does not
     cite `9a7b48a`. Record it there.
  3. **Uncommitted scope mixing.** The worktree has uncommitted QE planning
     edits in `AI_AGENT_IMPLEMENTATION_PLAN.md`, `PHASE1_NEXT_STEPS.md`, and
     `OFFLINE_SAFE_WORK_PLAN.md`, plus this log. WP0 step 6 requires a focused
     baseline without unrelated edits. Either commit these as a separate
     documentation commit or split them out before the baseline is accepted.
- **Non-blocking findings:**
  - `minimal_qpod.db` is a tracked binary with no generator script or digest.
    WP1 requires a generation command and digest for committed binaries; add
    them now or when the fixture is regenerated.
  - Tracked reference PDFs (for example `DFT Software Comparison & Scientific
    Reference for Solid-State Spin Defects.pdf`) are not in the fixture
    provenance note. Inventory them under WP7 provenance.
  - The QE hyperfine and EFG rows added to `PHASE1_NEXT_STEPS.md` describe what
    external tools support. Their "Not implemented" column is accurate, but the
    external-support column should be marked as literature/tool capability, not
    repository evidence.
- **Blocked by:** Resolution of blocking findings 1–3 and re-review.
- **Recommended next task:** Tier M resolves findings 1–3 with a focused
  commit; Tier R re-verifies the license/packaging change and closes WP0.
  WP1 and WP4 may begin in parallel once WP0 is closed.
- **Required next-agent tier:** Tier M for the fixes above; Tier R for the
  re-review. Use a different model from the implementer for the re-review.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex for Tier M; an
  independent heavy model for Tier R.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5 for integration;
  GPT-6.1 Sol or Claude Sonnet 5.5 for review.
- **Escalation questions for Tier H:** None for WP0. The license choice
  (BSD-3-Clause, as the metadata states) should be confirmed by the repository
  owner before the LICENSE file is added.

## 2026-12-02: WP0 blocking-findings remediation

- **Task:** Resolve the three blocking findings from the WP0 Tier R acceptance
  review and prepare the baseline for re-review.
- **Agent tier:** Tier M implementation and validation; Tier R review still
  required.
- **Agent model:** Copilot SDK model; exact model ID not exposed.
- **Completed:**
  - Committed the unrelated QE planning work separately as `4ff14a7`
    (`Document QE offline preparation`), leaving the WP0 remediation focused
    on baseline acceptance.
  - Added the BSD-3-Clause `LICENSE` file and updated package metadata to use
    the SPDX license expression plus an explicit `license-files` entry.
  - Raised the isolated build requirement to `setuptools>=77`, the version
    family that supports the updated license metadata without the prior
    TOML-table deprecation warning.
  - Recorded reviewed baseline commit `9a7b48a` in the WP0 baseline handoff.
- **Files changed:** `LICENSE`, `pyproject.toml`, and `HANDOFFS.md`.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** None changed.
- **Tests run and results:**
  - `git diff --check`: passed.
  - Ruff: passed.
  - Python compilation: passed.
  - Full suite: 162 passed, with two unrelated Torch/Python 3.14 deprecation
    warnings.
  - Wheel and source-distribution builds: passed without the prior
    TOML-table license deprecation warning.
  - Fresh temporary wheel and source-distribution builds under `/tmp` were
    inspected and both contained `LICENSE`; ignored local `dist/` artifacts
    were not used as evidence.
- **Tests not run / why:** No clean Python 3.10 or upper-bound matrix was run;
  that remains WP6. No clean base-only installation was repeated for this
  metadata-only change.
- **Blocked by:** Independent Tier R re-review of the remediation and closure
  of WP0.
- **Recommended next task:** Tier R re-verifies the focused commits and
  license/package metadata, closes WP0, and releases WP1/WP4 for parallel
  implementation.
- **Required next-agent tier:** Tier R for re-review; Tier M for WP1/WP4 after
  closure.
- **Escalation questions for Tier H:** None. BSD-3-Clause matches the
  repository's existing declared license metadata.

## 2026-12-02: WP0 remediation review

- **Task:** Independently re-review the QE planning and WP0 remediation commits
  against the three blocking findings and the WP0 acceptance criteria.
- **Agent tier:** Tier R independent review.
- **Agent model:** Copilot SDK code-review agent; exact model ID not exposed.
- **Verdict:** Conditional PASS, with all three blocking findings resolved.
- **Completed (verified by the reviewer):**
  - Confirmed `LICENSE` is present and referenced by the SPDX license and
    explicit `license-files` package metadata.
  - Confirmed baseline commit `9a7b48a` is recorded in the WP0 handoff.
  - Confirmed QE planning is isolated in `4ff14a7` and remediation in
    `fcc278d`; the worktree was clean.
  - Re-ran `git diff --check`, Ruff, and the full test suite: 162 passed, with
    three warnings.
- **Files changed by this review:** `HANDOFFS.md` only.
- **Review finding:** The archive-evidence sentence did not state that fresh
  `/tmp` archives were used, while ignored local `dist/` artifacts were stale.
  The sentence is clarified in this handoff.
- **Blocked by:** Verification of the clarified evidence sentence in the final
  commit.
- **Recommended next task:** Re-review the final evidence-only commit, close
  WP0 on approval, and begin WP1/WP4 in parallel.
- **Required next-agent tier:** Tier R for final verification; Tier M for
  WP1/WP4 after closure.
- **Escalation questions for Tier H:** None.
- **Final verification:** The focused follow-up review of `97b8427` returned
  **PASS**; the temporary-archive evidence clarification resolves the sole
  remaining finding, and WP0 may be closed.

## 2026-12-02: WP1 and WP4 offline work packages

- **Task:** Add the deterministic synthetic end-to-end corpus (WP1) and harden
  the mocked offline job lifecycle (WP4) in parallel after WP0 closure.
- **Agent tier:** Tier M implementation and validation; Tier R independent
  review remains required for WP4 and for the completed offline integration.
- **Agent model:** Parent implementation and delegated WP4 implementation used
  Copilot SDK agents; exact model IDs were not exposed.
- **Completed:**
  - Added a fixed-seed, eight-record synthetic corpus covering periodic and
    cluster geometries, high/low fidelity, all canonical targets, partial atom
    masks, fully masked records, both inference modes, and multiple calculation
    families.
  - Added deterministic corpus and per-record fingerprints plus a JSON manifest
    writer. Every generated record and artifact is explicitly labelled
    `synthetic-software-validation-only`.
  - Added an end-to-end CPU test path through schema validation, HDF5 storage,
    leakage-safe split assignment, graphing, collation, training, checkpoint
    resume, two-member inference, prediction artifact, synthetic calibration
    plumbing, and MolSpin export.
  - Added finite retry limits, cooldown/backoff, terminal failure, transition
    reasons, persisted decision/executor/parser/target/config/policy
    fingerprints, and visibly synthetic provider provenance.
  - Made submit, parse, append, and fine-tune calls restart-safe and repeatable
    by persisted job/attempt state, added explicit concurrent-writer rejection,
    bounded inspection/recovery CLI commands, corruption handling, and job-store
    v1-to-v2 migration.
  - Documented synthetic corpus generation and local job-store operator
    inspection/recovery commands in `README.md`.
- **Files changed:** `spinham_ml/data/synthetic_corpus.py`,
  `spinham_ml/data/__init__.py`, `tests/test_synthetic_corpus.py`,
  `spinham_ml/inference/active_learning.py`, `spinham_ml/cli.py`,
  `tests/test_active_learning.py`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:**
  - `spinham_ml.data.generate_synthetic_corpus`,
    `write_synthetic_manifest`, `SyntheticCorpus`,
    `SYNTHETIC_CORPUS_VERSION`, and `DEFAULT_SYNTHETIC_SEED`.
  - `spinham-ml job-store-inspect` and `spinham-ml job-store-recover`.
  - The active-learning job store is version 2 and rejects unsupported or
    corrupted schemas while migrating version 1 stores.
- **Scientific assumptions and references:** No physical tensor convention or
  source-specific conversion changed. Synthetic tensors satisfy the existing
  schema constraints but are software-validation fixtures only and are not DFT
  evidence or scientific calibration data. Production result classes and
  calibrated acquisition/submission remain disabled.
- **Tests run and results:**
  - Full suite: 178 passed, with three existing Torch deprecation/GPU
    capability warnings.
  - Combined WP1/WP4/calibration suite: 53 passed.
  - WP4 lifecycle suite: 28 passed; delegated lifecycle and CLI regression:
    48 passed.
  - `ruff check .`: passed.
  - Python compilation: passed.
  - `git diff --check`: passed.
- **Tests not run / why:** No live DFT, scheduler, network, or production
  calibration test was run; those are intentionally outside WP1/WP4. No clean
  Python-version or package-install matrix was run; it remains WP6.
- **Known risks:** Fake-provider submit, parse, and fine-tune operations must
  remain idempotent by job and attempt. Migrated v1 fingerprints are recorded
  as unavailable rather than reconstructed. Concurrent lifecycle writers are
  rejected explicitly, and all SQLite/HDF5 crash-recovery guarantees depend on
  the tested local two-store sequence.
- **Blocked by:** Independent Tier R review of WP4 crash recovery, conflict
  handling, concurrency, migration, and the combined WP1 manifest/test evidence.
- **Recommended next task:** Tier R reviews the WP1/WP4 diff, then begin WP2
  (side-effect-free dry-run pipeline) using the synthetic corpus.
- **Required next-agent tier:** Tier R for review; Tier M for WP2 after review.
- **Escalation questions for Tier H:** None. WP1/WP4 intentionally make no new
  scientific-policy decisions and leave calibration values, parser evidence,
  provider routing, and real DFT approval unchanged.

## 2026-12-02: WP1/WP4 Tier R independent review

- **Task:** Tier R independent review of the WP1 synthetic corpus and WP4
  offline job lifecycle diff (crash recovery, conflict handling, concurrency,
  v1-to-v2 migration, and WP1 manifest/test evidence). Review only; no code
  changed.
- **Agent tier:** Tier R (independent review).
- **Agent model:** not recorded by prior agent; exact model ID not exposed to
  this reviewer.
- **Completed:**
  - Read the full `active_learning.py` lifecycle (plan, submit, complete,
    retry, parse, append, fine_tune, recover, connect, initialize, migrate).
  - Re-ran checks: `tests/test_active_learning.py`, `tests/test_synthetic_corpus.py`,
    `tests/test_calibration.py` (53 passed); `ruff check .` passed; full suite
    178 passed; `git diff --check` and compile clean.
  - Ran a throwaway probe (deleted afterwards) to verify four suspected edge
    cases. Results listed below.
- **Files changed:** `HANDOFFS.md` only.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** None reviewed or changed. Review
  is limited to software lifecycle semantics; no physics conventions assessed.
- **Tests run and results:** As listed under Completed. All passed.
- **Tests not run / why:** No hard-kill (SIGKILL) crash injection was run; the
  crash window was assessed by code reading only. No multi-process concurrency
  test was run beyond a single-process held-lock probe. No real v1 store built
  from the HEAD DDL was migrated through the full CLI path.
- **Verified findings:**
  1. **Medium, should fix before WP2:** A v2 store whose `jobs` table is
     missing is silently recreated empty (`_initialize_store` runs
     `CREATE TABLE IF NOT EXISTS jobs` for version 2). The v1 path rejects a
     missing table, so the checks are inconsistent. Probe confirmed the
     silent reopen. A data-loss-masking path should fail closed.
  2. **Medium, documentation/correctness of claim:** `append()` describes the
     `APPEND_PENDING` transition as a "durable append intent", but that
     transition shares an uncommitted SQLite transaction with `records.append`.
     It is committed only on a Python exception path (`db.commit()` in the
     `except`). After a hard kill, the row reverts to `VALIDATED`. The code is
     still recoverable: `append()` detects an equivalent existing record and
     marks `DUPLICATE`. The docstring and the reason string overstate
     durability and should be corrected. Crash-recovery tests should cover a
     SIGKILL-style interruption, which is not currently tested.
  3. **Low, accepted fail-closed limitation (document it):** Jobs migrated from
     v1 carry `migrated-v1-unavailable` fingerprints. Probe confirmed that
     `plan()` on such a job raises a deduplication conflict. `submit()` and
     `fine_tune()` raise on the executor fingerprint similarly. This is safe
     but means migrated jobs cannot be resumed by the normal API; operators need
     an explicit path or a documented recovery procedure.
  4. **Low, unverified:** Read-only `_connect()` uses `timeout=0.0`. A reader
     may raise a raw `sqlite3.OperationalError` if it coincides with a writer
     commit. The probe did not reproduce this (readers succeeded while a
     reserved lock was held), so treat it as a risk to test, not a confirmed
     bug.
- **Review checks that passed:** Retry arithmetic matches the documented policy
  (`max_retries` retries after the first attempt, terminal when
  `attempt >= max_retries`). Retry requires FAILED and an elapsed cooldown.
  Every transition is guarded by `state` and `attempt` in its `UPDATE` and
  writes a `job_transitions` row. `complete()` rejects mismatched attempt or
  external ID. `parse()` and `append()` check provenance job/attempt. `recover()`
  handles `APPEND_PENDING` with and without a stored record. The v1 migration
  runs inside the `BEGIN IMMEDIATE` transaction, and SQLite DDL is
  transactional. Concurrent writers receive an explicit "job store is busy"
  error.
- **Blocked by:** Nothing blocks the offline synthetic scope. Findings 1 and 2
  should be fixed or explicitly accepted before WP2 relies on the lifecycle.
- **Recommended next task:** Tier M fixes findings 1 and 2 (fail closed on
  missing v2 `jobs`; correct the `APPEND_PENDING` wording; add a
  subprocess SIGKILL test around `records.append`). Document finding 3 in
  `README.md`. Then Tier R re-reviews, and WP2 begins.
- **Required next-agent tier:** Tier M for fixes; Tier R for re-review.
- **Recommended next model:** MAI Code 2 for the Tier M fixes (per the routing
  table, Tier M row). Use a different heavy model (for example, GPT-6.2 Sol or
  Claude Opus 5.5) for the Tier R re-review.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5 for Tier M;
  GPT-6.1 Sol or Claude Sonnet 5.5 for Tier R.
- **Escalation questions for Tier H:** None. Findings are software-lifecycle
  issues. The policy question of whether migrated v1 jobs should be resumable
  is a product decision and can be raised with the Tier H owner if desired.

## 2026-12-02: WP1/WP4 Tier R delegated re-review

- **Task:** Re-review the prior WP1/WP4 Tier R findings against the current
  worktree, with no code changes.
- **Agent tier:** Tier R (independent delegated review).
- **Agent model:** not exposed to the reviewer.
- **Completed:**
  - Inspected the current lifecycle, migration, recovery, and README paths.
  - Re-ran 53 focused lifecycle, synthetic-corpus, and calibration tests;
    all passed.
  - Ran focused Ruff, Python compilation, and `git diff --check`; all passed.
  - Confirmed that the prior remediation work has not been applied.
- **Files changed:** `HANDOFFS.md` only.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** None reviewed or changed.
- **Verified findings:**
  1. **Medium:** A version-2 store missing its `jobs` table still reaches
     `CREATE TABLE IF NOT EXISTS jobs` and silently recreates empty persisted
     lifecycle state. The corresponding v2 fail-closed regression test is absent.
  2. **Medium:** The `APPEND_PENDING` "durable append intent" wording remains
     inaccurate. A normal exception commits it, but SIGKILL can roll it back.
     If the HDF5 side effect completed first, recovery can mark the job
     `DUPLICATE`; normal `fine_tune()` then rejects it because it requires
     `APPENDED`. No subprocess/SIGKILL append interruption test is present.
  3. **Medium:** `README.md` still omits the operational limitation that v1
     migrations receive `migrated-v1-unavailable` fingerprints and generally
     cannot resume through the normal lifecycle API, plus the required manual
     recovery procedure.
- **Review checks that passed:** Existing retry arithmetic and cooldowns,
  state/attempt guards, provenance checks, transition logging, migration
  transactionality, concurrent-writer rejection, and synthetic manifest tests.
- **Tests not run / why:** The delegated reviewer could not complete a
  full-suite rerun because collection was blocked by the unchanged
  `tests.test_storage` import in `tests/test_dataset.py`.
- **Blocked by:** The three unresolved findings above must be fixed or
  explicitly accepted before the lifecycle is relied on for WP2.
- **Recommended next task:** Tier M fixes all three findings, then Tier R
  re-reviews before WP2 begins.
- **Required next-agent tier:** Tier M for fixes; Tier R for re-review.
- **Escalation questions for Tier H:** None. A product owner may separately
  decide whether migrated v1 jobs should become resumable.

## 2026-12-02: WP1/WP4 lifecycle remediation and final Tier R review

- **Task:** Implement and independently re-review the three unresolved WP1/WP4
  lifecycle findings, including the migrated-v1 side-effect bypass found during
  the first implementation review.
- **Agent tier:** Tier M implementation followed by Tier R independent review.
- **Completed:**
  - Version-2 stores now fail closed when `jobs` or `job_transitions` is missing.
  - `APPEND_PENDING` is committed durably before the HDF5 append; the second
    writer transaction protects the side effect and final transition.
  - Added subprocess SIGKILL tests before and after the atomic HDF5 replacement.
  - Migrated v1 jobs are blocked before submit, retry, parse, or fine-tune
    side effects when any required fingerprint is unavailable.
  - Documented migrated-store archival and fresh-store operator recovery.
  - Final delegated Tier R review passed with no remaining high-confidence
    findings.
- **Files changed for this package:** `spinham_ml/inference/active_learning.py`,
  `tests/test_active_learning.py`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** No new public API. Migrated-v1 jobs now fail
  closed on continuation attempts instead of reaching provider operations.
- **Scientific assumptions and references:** None changed. This package remains
  limited to offline software lifecycle semantics.
- **Tests run and results:**
  - Active-learning lifecycle suite: 31 passed.
  - Combined lifecycle/synthetic-corpus/calibration suite: 56 passed, with two
    existing Torch/Python-3.14 deprecation warnings.
  - `ruff check` on changed Python files: passed.
  - Python compilation and `git diff --check`: passed.
- **Tests not run / why:** No live DFT, scheduler, network, production
  calibration, package-install matrix, or Python-version matrix was run; those
  remain outside this offline lifecycle package.
- **Known risks:** SQLite/HDF5 recovery still depends on the documented
  single-writer policy and idempotent synthetic providers. Operators must use
  the documented archive/new-store procedure for migrated v1 continuation.
- **Blocked by:** Nothing blocks the reviewed offline lifecycle package or
  beginning WP2.
- **Recommended next task:** Begin WP2 (side-effect-free dry-run pipeline) using
  the synthetic corpus, retaining the reviewed WP1/WP4 lifecycle semantics.
- **Required next-agent tier:** Tier M for WP2 implementation.
- **Escalation questions for Tier H:** None.

## 2026-12-02: WP2 side-effect-free dry-run pipeline

- **Task:** Implement the WP2 immutable, offline-only inference and decision
  report pipeline over the WP1 synthetic corpus and canonical record inputs.
- **Agent tier:** Tier M integration and validation.
- **Agent model:** Copilot SDK model; exact model ID not exposed by this
  runtime.
- **Completed:**
  - Added `spinham-ml dry-run` for canonical JSON, HDF5 record-store, and
    fixed-seed WP1 synthetic inputs, with one-record selection and explicit
    geometry-only or prior-assisted modes.
  - Added immutable prediction, decision, manifest, and optional
    MolSpin-compatible JSON/text outputs. Every output is SHA-256 linked to
    its model/config, record, isotope, calibration, and other main inputs.
  - Added the default `uncalibrated` decision state and fail-closed approved
    calibration integration: policy approval, corpus identity, model
    fingerprint, mode, task, unit, reduction, alpha, floor, sample minimum,
    and supported-stratum values must match before a joint calibrated result.
  - Added a public deterministic `dry_run_model_fingerprint` helper and lazy
    inference exports so calibration artifacts can bind to the exact dry-run
    checkpoint/config convention.
  - Kept the production planner disconnected; dry runs record no network,
    DFT, scheduler, training, or job-store side effects and never overwrite an
    existing artifact.
  - Documented a complete reproducible command, hashes, immutable-output
    policy, and calibration requirements in `README.md`.
  - Started WP5 in an isolated worktree as a parallel Tier M session; no WP5
    branch output was integrated into this handoff.
- **Files changed for WP2:** `spinham_ml/inference/dry_run.py`,
  `spinham_ml/cli.py`, `spinham_ml/inference/__init__.py`,
  `tests/test_dry_run.py`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `run_dry_run`, `DryRunError`,
  `DRY_RUN_ARTIFACT_VERSION`, and `dry_run_model_fingerprint`;
  `spinham-ml dry-run` and its `--geometry-only`/`--prior-assisted` modes.
- **Scientific assumptions and references:** No physical tensor, unit,
  source-backend, isotope, or calibration policy value changed. A supplied
  stratum is matched against the approved policy's support list, but the
  current questionnaire's structured OOD rule expressions are explicitly
  reported as not evaluated by WP2. All acquisition and production planning
  remain disabled.
- **Tests run and results:**
  - WP2/synthetic/calibration suite: 29 passed.
  - Final focused WP2/calibration suite after manifest hardening: 24 passed.
  - Full suite: 185 passed, with two existing Torch/Python-3.14 deprecation
    warnings.
  - `ruff check .`: passed.
  - Python compilation: passed.
  - `git diff --check`: passed.
- **Tests not run / why:** No clean-install Python matrix, live DFT/scheduler,
  network service, production calibration corpus, or external MolSpin run was
  used. Clean packaging and compatibility remain WP6; structured OOD rule
  evaluation remains separate calibration work.
- **Known risks:** Calibration currently treats the caller-supplied stratum as
  the support decision and does not interpret the policy's free-form structured
  `ood_rule.checks[].rule` expressions. The dry-run report therefore marks
  structured OOD evaluation as disabled and still prevents all production
  planning. Immutable outputs rely on the local filesystem's hard-link
  operation for atomic no-overwrite publication.
- **Blocked by:** Nothing blocks WP2's offline synthetic scope. WP5 remains in
  progress in its isolated worktree and requires review before integration.
- **Recommended next task:** Review and integrate the isolated WP5 backend/
  parser-contract work, then implement WP3 synthetic calibration/OOD fault
  plumbing without activating production acquisition.
- **Required next-agent tier:** Tier M for WP5 integration/WP3 implementation;
  Tier R for backend/parser review.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex for integration.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** None for WP2. The deterministic
  expression grammar and machine evaluation of approved OOD rules remain a
  Tier H/owner decision, not a WP2 implementation choice.

## 2026-12-02: WP5 integration and WP3 calibration fault plumbing

- **Task:** Independently review and integrate the isolated WP5 backend/parser
  package, then implement WP3 deterministic synthetic calibration fixtures and
  fail-closed dry-run integration.
- **Agent tier:** Tier M integration/implementation with a Tier R WP5
  independent review.
- **Agent model:** Copilot SDK model; exact model ID not exposed by this
  runtime.
- **Completed:**
  - Integrated the isolated WP5 package after two Tier R findings were fixed
    and re-reviewed: VASP output tables now require complete output-ion
    coverage, and parser fixture manifests/artifacts reject coerced JSON types.
  - Added explicit backend capability statuses, retained-parser evidence
    contracts, hardened VASP/ORCA parsing, and an offline-only QE planning
    backend whose execution and parser paths remain blocked.
  - Added strict calibration-artifact deserialization and contextual typed
    `human_review` results for stale, unknown-version, incomplete, unapproved,
    mismatched, missing-stratum, and unsupported-stratum dry-run bundles.
  - Added deterministic synthetic calibration populations with disjoint
    independent-family manifests for calibration, threshold selection, and
    independent-test plumbing checks. These fixtures are explicitly labeled as
    software validation only.
  - Kept all production planning, live DFT, scheduler, training, network, and
    job-submission paths disconnected.
  - Updated README calibration and dry-run behavior.
- **Files changed for WP5/WP3:** `spinham_ml/dft_backends/`,
  `spinham_ml/schema.py`, `spinham_ml/inference/calibration.py`,
  `spinham_ml/inference/dry_run.py`,
  `spinham_ml/inference/synthetic_calibration.py`,
  `spinham_ml/inference/__init__.py`, `tests/test_dft_backend_contracts.py`,
  `tests/test_calibration.py`, `tests/test_dry_run.py`,
  `tests/test_synthetic_calibration.py`, `pyproject.toml`, `README.md`, and
  `HANDOFFS.md`.
- **Public API added/changed:** Backend capability/evidence types and
  `QEBackend`; `SyntheticCalibrationPartition`,
  `SyntheticCalibrationPopulations`, `SYNTHETIC_CALIBRATION_VERSION`, and
  `generate_synthetic_calibration_populations`. `NormBound` and
  `JointCalibrationDecision` now include decision context. Calibrated dry-run
  bundle faults produce `human_review` artifacts rather than production
  exceptions, except malformed dry-run invocation arguments.
- **Scientific assumptions and references:** None changed. No real DFT output,
  calibration value, OOD grammar evaluation, or scientific policy was
  approved. QE remains prepared-only for DSS/PyZFS and GIPAW combinations, and
  synthetic residual populations are not scientific calibration evidence.
- **Tests run and results:**
  - WP5 Tier R final validation: 171 passed.
  - Combined WP3 calibration/dry-run/synthetic suite: 36 passed.
  - Full integrated suite: 206 passed, with two existing Torch/Python-3.14
    deprecation warnings.
  - `ruff check .`: passed.
  - Python compilation and `git diff --check`: passed.
- **Tests not run / why:** No clean-install/package matrix, live DFT/scheduler,
  network service, real retained-output parser corpus, production calibration
  corpus, structured OOD expression evaluation, or external MolSpin run was
  used. Packaging compatibility remains WP6; real QE/parser evidence and OOD
  semantics remain separately gated.
- **Known risks:** Structured `ood_rule.checks[].rule` expressions are still
  validated structurally but not executed. Synthetic calibration populations
  exercise software contracts only. Atomic dry-run publication still relies
  on local-filesystem hard-link semantics.
- **Blocked by:** Nothing blocks the reviewed offline WP3/WP5 packages or
  beginning WP6.
- **Recommended next task:** Begin WP6 offline CI, packaging, compatibility, and
  explicit version-rejection work, followed by Tier R acceptance.
- **Required next-agent tier:** Tier M for WP6 implementation; Tier R for
  packaging/compatibility acceptance.
- **Escalation questions for Tier H:** A deterministic structured OOD rule
  grammar/evaluation decision and any real QE parser-capability claim still
  require owner/Tier H approval.

## 2026-12-02: WP6 offline CI, packaging, and compatibility gate

- **Task:** Add the WP6 offline CI selections, clean wheel/sdist acceptance,
  package-data verification, persisted-version rejection coverage, and
  release compatibility/resource documentation.
- **Agent tier:** Tier M implementation; Tier R packaging/compatibility
  acceptance remains required.
- **Agent model:** Copilot SDK model; exact model ID not exposed by this
  runtime.
- **Completed:**
  - Added default-offline pytest guards for sockets and known DFT/scheduler
    executables, with automatic `unit` classification for unclassified tests
    and explicit `unit`, `model`, `integration`, and opt-in `live` CI lanes.
  - Added Python 3.10/3.14 CI matrices, separate base/dev and ML test jobs,
    wheel/source builds, clean-environment installs, and packaged isotope
    resource checks.
  - Added strict, actionable persisted-version rejection for records, stores,
    split manifests, caches, target scales, checkpoints, calibration,
    inference artifacts, MolSpin prediction input, and job stores.
  - Added a release compatibility table and measured synthetic
    training/inference/export resource expectation.
- **Files changed for WP6:** `.github/workflows/ci.yml`, `pyproject.toml`,
  `spinham_ml/compatibility.py`, schema/storage/model/inference lifecycle
  readers, `tests/conftest.py`, `tests/test_compatibility.py`,
  `tests/__init__.py`, `docs/compatibility.md`, `README.md`, and `HANDOFFS.md`.
- **Public API added/changed:** `validate_prediction_artifact` is exported by
  `spinham_ml.inference`; persisted readers now reject unsupported or
  coerced version values with explicit supported-version and migration text.
- **Scientific assumptions and references:** None changed. No production
  parser, calibration, OOD evaluation, DFT capability, or physical-data claim
  was added.
- **Tests run and results:**
  - Full suite: 212 passed after adding two inference-version cases; existing
    Torch/Python and local GPU-compatibility warnings remain.
  - Required selections: 145 unit, 48 model, 13 integration, and 12 synthetic
    plumbing tests passed; marker overlap is intentional.
  - `ruff check .`, Python compilation, and `git diff --check`: passed.
  - Wheel and source distributions built, installed in separate clean
    environments outside the checkout, and loaded the packaged isotope table.
  - Synthetic end-to-end smoke: 10.68 s wall time, 1,079,664 KiB peak RSS.
- **Tests not run / why:** The configured Python 3.10/3.14 GitHub Actions
  matrix has not executed in this local session. No live DFT, scheduler,
  network, production calibration corpus, or external MolSpin process was
  used. Base-only clean install was local Python 3.13, while the floor/upper
  matrix is delegated to CI.
- **Known risks:** Clean-package network installation remains dependent on
  upstream package availability for the selected Python versions, especially
  the ML extras. The resource test verifies package presence and loading but
  does not independently establish scientific isotope validity. The offline
  subprocess guard names known DFT/scheduler executables rather than proving
  process isolation for arbitrary tools.
- **Blocked by:** Nothing blocks Tier R review of WP6. CI execution and
  cross-version dependency resolution require the hosted workflow.
- **Recommended next task:** Perform Tier R acceptance of workflow/package
  output, then begin WP7 optional interfaces/provenance/limitations without
  activating production integrations.
- **Required next-agent tier:** Tier R for WP6 package/compatibility
  acceptance; Tier M for WP7.
- **Recommended next model:** MAI Code 2 or GPT-5.3-Codex for release review.
- **Fallback next model:** GPT-6.1 Terra or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** No WP6 scientific decision. Existing
  structured OOD grammar and real QE parser-capability decisions remain.

## 2026-12-02: WP6 Tier R acceptance review

- **Task:** Independently review the WP6 offline CI, packaging, compatibility,
  persisted-version rejection, tests, and release documentation.
- **Agent tier:** Tier R independent review.
- **Agent model:** Copilot SDK code-review model; exact model ID was not
  exposed by this runtime.
- **Result:** **PASS WITH CONDITIONS.** WP6 is implementation-complete and the
  required local validation passes, but the strict persisted-version and
  default-offline acceptance claims are not yet consistently enforced.
- **Blocking review findings:**
  - Persisted version readers still coerce or default unsupported inputs.
    JSON records accept `2.0`, HDF5 record/store/cache paths use `int(...)`
    coercion, training checkpoint resume accepts equal-but-non-integer values,
    and target-scale restore defaults a missing persisted version to 2.
    This contradicts the documented fail-closed/no-coercion contract.
  - MolSpin export validates the prediction schema version but neither requires
    nor validates `artifact_version`, allowing an unsupported inference
    artifact format to be exported.
  - The pytest subprocess guard ignores string, bytes, and `PathLike`
    commands and checks only the first token of sequence commands. Blocked
    tools can therefore be launched through normal shell/path forms.
- **Files requiring remediation:** `spinham_ml/schema.py`,
  `spinham_ml/data/storage.py`, `spinham_ml/data/dataset.py`,
  `spinham_ml/training/trainer.py`, `spinham_ml/training/losses.py`,
  `spinham_ml/export/molspin_adapter.py`, `tests/conftest.py`, and focused
  compatibility/guard regression tests.
- **Scientific assumptions and references:** None changed by this review. No
  scientific capability, calibration, isotope, OOD, parser, or DFT claim was
  approved.
- **Validation performed:**
  - `pytest -m unit`: 145 passed.
  - `pytest -m model`: 48 passed.
  - `pytest -m integration`: 13 passed.
  - `pytest -m synthetic_plumbing`: 12 passed.
  - Combined required selections: 212 passed.
  - `ruff check .`, Python compilation, and `git diff --check`: passed.
  - Wheel and source distribution builds included the packaged isotope table.
  - A direct probe confirmed `SpinHamRecord.from_numpy_dict` accepts
    `schema_version=2.0`.
- **Tests not run / why:** Hosted Python 3.10/3.14 matrix execution, dependency
  resolution on those hosted runners, live DFT/scheduler behavior, production
  calibration evidence, and external MolSpin execution remain outside local
  WP6 verification.
- **Known risks:** Existing upstream dependency availability for Python 3.14,
  ML-extra installation, and GPU/CUDA combinations remains delegated to CI.
- **Blocked by:** The listed WP6 acceptance findings must be remediated and
  covered by regression tests before WP6 is marked accepted.
- **Recommended next task:** Tier M should implement strict exact-version
  validation, require persisted version fields, validate MolSpin inference
  artifact versions, harden the offline subprocess guard, and add focused
  regressions. Tier R must then re-review the remediated package before WP7.
- **Required next-agent tier:** Tier M for remediation; Tier R for final WP6
  acceptance.
- **Escalation questions for Tier H:** None added by this review. Existing
  structured OOD grammar and real QE parser-capability questions remain.

## 2026-12-02: WP6 remediation and final Tier R acceptance

- **Task:** Remediate every blocking WP6 Tier R finding, add focused
  regressions, and independently re-review the package for final closure.
- **Agent tier:** Tier M remediation followed by Tier R independent review.
- **Agent model:** Copilot SDK implementation and code-review models; exact
  model IDs were not exposed by this runtime.
- **Result:** **PASS.** WP6 is accepted for offline CI, packaging,
  compatibility, persisted-version, and default-offline release work.
- **Completed:**
  - Added one exact persisted-version contract that accepts Python and NumPy
    integer scalars while rejecting floats, strings, booleans, and custom
    coercible values.
  - Applied exact, required version validation to NumPy/HDF5 records, record
    stores, split manifests, caches, checkpoints, and restored target scales.
    Missing versions now fail closed with supported-version and remediation
    text.
  - Required and validated `artifact_version` before MolSpin export in addition
    to the record `schema_version`.
  - Hardened the default-offline subprocess guard for string, bytes,
    `PathLike`, shell-command, and non-leading sequence command forms.
  - Added focused regressions for all remediated coercion, omission, export,
    and subprocess-command paths.
- **Files changed for remediation:** `spinham_ml/compatibility.py`,
  `spinham_ml/schema.py`, `spinham_ml/data/storage.py`,
  `spinham_ml/data/dataset.py`, `spinham_ml/training/losses.py`,
  `spinham_ml/training/trainer.py`, `spinham_ml/inference/predictor.py`,
  `spinham_ml/export/molspin_adapter.py`, `tests/conftest.py`,
  `tests/test_compatibility.py`, `tests/test_losses.py`,
  `tests/test_training_smoke.py`, `tests/test_molspin_adapter.py`,
  `tests/test_dry_run.py`, and `HANDOFFS.md`.
- **Public API added/changed:** No additional public API beyond the WP6
  additions. Persisted readers are intentionally stricter; MolSpin export now
  requires prediction artifacts containing the supported `artifact_version`.
- **Scientific assumptions and references:** None changed. No isotope,
  calibration, OOD, parser, DFT, scheduler, or external MolSpin scientific
  claim was approved.
- **Validation performed:**
  - Full suite: 242 passed.
  - Required marker lanes: 163 unit, 55 model, 18 integration, and 12
    synthetic-plumbing selections passed; overlap is intentional.
  - Focused WP6 final pass after the last validator adjustment: 39 passed.
  - `ruff check .`, Python compilation, and `git diff --check`: passed.
  - Fresh wheel and source distribution builds completed and both contained
    the packaged isotope resource.
  - Independent Tier R code review of the remediation reported no significant
    issues.
- **Tests not run / why:** Hosted Python 3.10/3.14 matrix execution and hosted
  dependency resolution still require GitHub Actions. No live DFT, scheduler,
  network service, production calibration corpus, real parser corpus, or
  external MolSpin process was used.
- **Known risks:** Upstream Python 3.14 and ML-extra dependency availability,
  GPU/CUDA compatibility, and hosted workflow execution remain release gates
  delegated to CI. The offline subprocess guard intentionally targets known
  DFT/scheduler executable names rather than arbitrary process isolation.
- **Blocked by:** Nothing blocks WP6 closure or beginning WP7.
- **Recommended next task:** Begin WP7 optional interfaces, provenance, and
  limitations without activating production integrations.
- **Required next-agent tier:** Tier M for WP7 implementation, with Tier R
  acceptance before production-facing claims.
- **Escalation questions for Tier H:** Existing structured OOD grammar and real
  QE parser-capability decisions remain unresolved and are not WP6 blockers.

## 2026-12-03: WP7 optional interfaces, provenance, and limitations

- **Task:** Add dependency-free PyCCE/QuTiP value contracts, reject lossy
  combinations, inventory fixture/data/interface provenance, and synchronize
  release limitations.
- **Agent tier:** Tier M implementation. Tier H sign-off for downstream adapter
  semantics and Tier R acceptance remain required before production-facing
  claims.
- **Agent model:** Copilot SDK model; exact model ID not exposed by this
  runtime.
- **Completed:**
  - Added version-1 typed PyCCE and QuTiP value contracts with explicit kHz/MHz
    units, row-major `xyz` order, atom indices, isotope identity, electron and
    nuclear spins, supported-term validation, and an execution capability
    report.
  - Kept PyCCE and QuTiP fully optional: base code does not import either
    package, and exports state that no downstream Hamiltonian or simulation was
    executed.
  - Added strict rejection for unsupported terms/orderings, unresolved
    isotopes, coercible spin/atom metadata, partial atom data, incompatible
    quadrupole spin, missing versions, and batched records without selection.
  - Added atomic JSON writing plus focused synthetic value, conversion,
    ordering, dependency-isolation, failure, and write tests.
  - Added a release-facing provenance/licensing and limitations inventory,
    synchronized README/roadmap/specification/compatibility claims, and listed
    exact hashes for retained reference PDFs and fixtures.
  - Added a deterministic generator for `minimal_qpod.db`, regenerated that
    binary fixture, and excluded bytecode from source distributions.
- **Files changed:** `spinham_ml/export/spin_dynamics.py`,
  `spinham_ml/export/__init__.py`, `tests/test_spin_dynamics.py`,
  `tests/fixtures/generate_minimal_qpod.py`,
  `tests/fixtures/minimal_qpod.db`, `tests/fixtures/README.md`,
  `docs/provenance_and_limitations.md`, `docs/compatibility.md`,
  `docs/pipeline_spec.md`, `README.md`, `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  `PHASE1_NEXT_STEPS.md`, `MANIFEST.in`, and `HANDOFFS.md`.
- **Public API added/changed:** Exported `build_pycce_values`,
  `build_qutip_values`, `write_spin_dynamics_values`,
  `spin_dynamics_capability_report`, `SpinDynamicsValues`,
  `SpinDynamicsAtom`, `SpinDynamicsTarget`, `SpinDynamicsExportError`, and
  `SPIN_DYNAMICS_CONTRACT_VERSION`.
- **Scientific assumptions and references:** No new physical constants,
  isotope values, tensor convention, or DFT claim was introduced. The
  adapters reuse existing canonical MHz tensors and the reviewed project
  `1 MHz = 2 pi x 1e-3 rad/ns` mapping. PyCCE kHz and QuTiP MHz ordering/unit
  semantics remain proposed value-interface contracts pending Tier H review;
  purpose-built synthetic fixtures are the only value-ordering evidence.
- **Tests run and results:**
  - Full suite: 250 passed, with two existing warnings.
  - Focused adapter/ingestor pass: 16 passed.
  - `ruff check .`, Python compilation, and `git diff --check`: passed.
  - Wheel and source distribution built successfully; the wheel contains the
    new module, the source distribution contains provenance documentation,
    and neither package artifact contains bytecode caches.
  - Regenerating `minimal_qpod.db` twice produced SHA-256
    `59d8d66536e58548b2e63a268ef57cf150f1b1375dadda1ba1265fe848ee0156`.
- **Tests not run / why:** No PyCCE, QuTiP, MolSpin, live DFT, scheduler, or
  network process was executed. Hosted multi-version CI and any external
  downstream parser/simulation validation remain outside this offline task.
- **Known risks:** QuTiP treats coefficients in MHz by repository contract,
  but actual downstream operator construction has not been executed. Tracked
  PDF rights/attribution still require owner review before redistribution
  outside this repository. No release claim should imply permission for
  external datasets or production validation from synthetic fixtures.
- **Blocked by:** WP7 implementation is complete, but production-facing
  adapter-acceptance claims are blocked on Tier H semantics review and Tier R
  acceptance. WP8 independent release review remains pending.
- **Recommended next task:** Tier H review the fixed PyCCE/QuTiP unit, spin,
  tensor-order, isotope, partial-data, and term contracts. Then Tier R should
  begin WP8 offline release acceptance.
- **Required next-agent tier:** Tier H for adapter semantics, followed by
  Tier R for WP7/WP8 acceptance.
- **Escalation questions for Tier H:** Confirm whether QuTiP operator
  coefficients in MHz, row-major `xyz`, and physical hyperfine/quadrupole tensor
  input are the approved minimum interface; confirm whether the contract must
  support any additional nuclear-term or spin convention before release.

## 2026-12-03: WP8 Tier H semantics review and offline release acceptance

- **Task:** Review WP7 PyCCE/QuTiP semantics, remediate fail-closed gaps, and
  perform the independent WP8 offline software-release review.
- **Agent tier:** Tier H semantics review followed by independent Tier R
  acceptance; Tier M implemented the accepted remediations.
- **Agent model:** Copilot SDK model; exact model ID not exposed by this
  runtime.
- **Completed:**
  - Confirmed against reviewed PyCCE documentation/source at
    `MICCoMpy/PyCCE` commit
    `d74d3cb683bf3caa07231654314e554f440833b4` that exported tensors use the
    `SDS + SAI + IPI` form in ordinary-frequency kHz and that PyCCE applies
    `2 pi` during propagation. Confirmed QuTiP is unit-agnostic and documented
    its caller-side `2 pi` conversion for angular-frequency Hamiltonians.
  - Version-1 output and capability reports now explicitly persist
    `H/h (ordinary frequency)`. README, pipeline, compatibility, provenance,
    and implementation-plan claims were synchronized.
  - Tightened isotope and batch identity validation: exact string record IDs,
    explicit batched atom record tags, known record tags, exact element symbol
    and isotope label consistency, complete non-gapped global atom indices,
    and exact tensor/availability cardinality.
  - Tier R found and this pass remediated two release-blocking semantics gaps:
    ZFS now requires electron spin at least 1 because spin-1/2 quadratic ZFS
    is ineffective, and extra available tensor rows can no longer be silently
    dropped by truncated atom metadata.
  - Rebuilt and inspected both distributions and verified clean installation
    from each artifact in separate non-checkout virtual environments.
- **Files changed:** Adds to the WP7 file set:
  `spinham_ml/physics.py`, `spinham_ml/__init__.py`, and all WP7 export, test,
  documentation, compatibility, roadmap, and handoff files listed in the
  preceding entry.
- **Public API added/changed:** Added public `element_symbol`; added
  `hamiltonian_convention` to version-1 `SpinDynamicsValues`; added explicit
  target unit-handling metadata to `spin_dynamics_capability_report`.
- **Scientific assumptions and references:** The reviewed minimum interface is
  row-major `xyz`, ordinary-frequency `H/h`, physical isotope-scaled
  hyperfine, and isotope-specific quadrupole `I P I` tensors. PyCCE receives
  kHz and supplies its own propagation `2 pi`; QuTiP receives MHz values and
  the caller supplies `2 pi` only when constructing angular-frequency
  coefficients. No additional nuclear terms are approved.
- **Tests run and results:**
  - Focused adapter suite: 16 passed.
  - Full offline suite: 258 passed with three warnings.
  - `ruff check .`, Python compilation, and `git diff --check`: passed.
  - Changed adapter file has no Pylance diagnostics. Workspace diagnostics
    remain limited to pre-existing test-only typing/unused-item reports.
  - Wheel and source distribution built successfully and contain the adapter;
    the source distribution contains the provenance document, and neither
    inspected artifact contains bytecode caches.
  - Wheel SHA-256:
    `4a9315a7643801553e3a7fbfb94c1292f20a3942c67b85d2defffb6b9a37d71f`.
  - Source-distribution SHA-256:
    `4eb59bff52ed900d203070b342b4f4437de3bd4787c2d6dc35d46fb7a50cb00f`.
  - Working-tree base revision was `238ba8d`; the artifact was built from the
    reviewed uncommitted WP7/WP8 changes, not a release commit or tag.
- **Tests not run / why:** No PyCCE, QuTiP, MolSpin, live DFT, scheduler, hosted
  multi-version CI, production corpus, real parser corpus, or network process
  was executed. QuTiP construction and PyCCE simulation remain external
  integration validation, not offline acceptance.
- **Known risks:** PyCCE and QuTiP semantics are source/doc reviewed rather
  than runtime-validated. A future downstream adapter must preserve the
  ordinary-frequency versus angular-frequency boundary. Synthetic fixtures do
  not validate real DFT, parser, calibration, or external-dataset rights.
  Tracked PDF attribution and redistribution still require owner review.
- **Blocked by:** No blocker remains for WP7 implementation, Tier H adapter
  semantics sign-off, or the WP8 software/offline gate. Production scientific
  claims remain blocked on live backend evidence, retained real outputs,
  an approved calibration corpus/policy, and executed downstream integrations.
- **Recommended next task:** Commit or otherwise checkpoint the reviewed
  WP7/WP8 work, run the hosted multi-version CI, then begin a safe
  review-gated preparation package such as the structure-equivalence decision
  table and synthetic adversarial test matrix.
- **Required next-agent tier:** Tier H for structure-equivalence, isotope,
  backend-routing, or calibration scientific decisions. Tier M may prepare
  typed offline fixtures and failure tests only.
- **Escalation questions for Tier H:** Approve the physical equivalence and atom
  mapping rules required by Step 7 before geometry deduplication expands
  beyond exact structural identity.

## 2026-12-03: Step 7 structure-equivalence preparation

- **Task:** Checkpoint the review-gated structure-equivalence boundary,
  decisions, and adversarial offline test matrix without implementing
  unapproved canonicalization.
- **Agent tier:** Tier M preparation only. Tier H approval remains required for
  every physical-equivalence and atom-mapping decision.
- **Agent model:** Copilot SDK model using the Python fact-grounded coding
  skill; exact model ID was not exposed by this runtime.
- **Result:** The preparation package passes locally. Physical-equivalence
  semantics remain deliberately open and fail closed.
- **Completed:**
  - Added a version-independent review table documenting the current exact
    geometry/target fingerprint, accepted non-geometric exclusions, signed-zero
    normalization, and every unresolved Step 7 decision.
  - Added typed synthetic variants covering provenance-only identity,
    translation, rotation, atom permutation, signed zero, periodic rewrapping,
    cell-basis change, near-tolerance coordinate/cell perturbation,
    defect-center displacement, and genuinely distinct geometry.
  - Proved the conservative baseline: only exact accepted identity
    deduplicates; every unresolved transformation receives a distinct job.
  - Linked the preparation artifact from the implementation and Phase-1 plans.
- **Files changed:** `docs/structure_equivalence_decision_table.md`,
  `tests/test_active_learning.py`, `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  `PHASE1_NEXT_STEPS.md`, and this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No equivalence, tolerance,
  symmetry, defect-center, charge/spin, isotope, tensor-frame, or atom-mapping
  rule was approved. The document is a decision inventory, not a scientific
  policy.
- **Tests run and results:**
  - Full offline suite on Python 3.14.1: 259 passed, with two existing PyTorch
    deprecation warnings.
  - Focused active-learning suite: 32 passed.
  - `ruff check .`, Pylance syntax/diagnostics inspection, and
    `git diff --check`: no new errors.
- **Tests not run / why:** Hosted Python 3.10/3.14 Actions were not yet run
  when the handoff entry was authored because the reviewed checkpoint was still
  uncommitted. No live DFT, scheduler, PyCCE, QuTiP, MolSpin, or production
  corpus was executed.
- **Known risks:** The exact key intentionally produces extra DFT jobs for
  physically equivalent representations. A future canonicalizer could reorder
  atom-local tensors incorrectly unless Tier H approves the map and frame
  transforms with collision tests.
- **Blocked by:** Tier H Step 7 decisions block any production geometry
  canonicalization. Hosted CI requires a pushed checkpoint.
- **Recommended next task:** Commit and push this checkpoint, verify the hosted
  multi-version CI results, then have Tier H resolve the decision table before
  any canonicalization implementation.
- **Required next-agent tier:** Tier M for checkpoint/CI inspection; Tier H for
  the equivalence and atom-mapping decisions.
- **Escalation questions for Tier H:** Decide the eight evidence groups listed
  in `docs/structure_equivalence_decision_table.md`, including the first
  approved invariant representation, tolerances, atom map, and tensor-frame
  transforms.

## 2026-12-03: Consolidated documentation and Phase-1 course of action

- **Task:** Review all Markdown documents and plans in `docs/` and the
  repository root, reconcile them with the latest handoff and hosted CI
  evidence, and establish one dependency-gated course of action.
- **Agent tier:** Tier M reconciliation and documentation. Tier H and project
  owner decisions are identified but not approved; Tier R acceptance of those
  future decisions is required.
- **Agent model:** Copilot SDK model; exact model ID was not exposed by this
  runtime.
- **Result:** The offline software gate is recorded as complete. Scientific
  Phase 1 remains open and is now separated into explicit backend, calibration,
  identity, corpus, training, integration, and final-review gates.
- **Completed:**
  - Added `docs/course_of_action.md` with a current capability ledger,
    documentation-precedence rule, Tier H/M/R ownership, dependency order,
    measurable acceptance evidence, and fail-closed stop conditions.
  - Reconciled the plans against all seven documents under `docs/`, the root
    implementation plans, the historical PDF companion claims, and the newest
    WP7/WP8 and Step 7 handoffs.
  - Recorded that checkpoint `9706f0f` passed hosted CI and that the latest
    local full offline suite passed 259 tests.
  - Linked the new course of action from `README.md` and marked
    `PHASE1_NEXT_STEPS.md` as the detailed historical inventory rather than
    the current status source.
  - Corrected stale Phase-1 statements that the offline review remained open
    or that only 250 tests had passed.
- **Files changed:** `docs/course_of_action.md`, `README.md`,
  `PHASE1_NEXT_STEPS.md`, and this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No scientific decision, backend
  capability, calibration policy, isotope rule, structure equivalence,
  tolerance, or downstream integration was approved. Older numerical policy
  proposals and broad backend specifications remain non-approved intent.
- **Validation performed:** All source documents were reviewed. Relative
  Markdown links and repository diff checks passed for this documentation
  package. Hosted CI run `47091079789` for `9706f0f` completed successfully.
- **Tests not run / why:** Documentation-only package. No source behavior
  changed, and no real DFT, scheduler, downstream simulator, network process,
  production corpus, or live integration was used.
- **Known risks:** The course of action depends on scientific-owner access,
  licensed real data, approved DFT compute, and Tier H/R availability. The
  historical root implementation plan and PDF remain useful design records but
  can still be mistaken for current capability evidence unless the new status
  document is followed.
- **Blocked by:** Scientific progress is blocked on Tier H/owner completion of
  the backend/protocol, calibration/OOD, and identity/metadata decision
  records, followed by authorized real parser and pilot data.
- **Recommended next task:** Tier H and the project scientific owner should
  complete the three work-package-B decision records, starting from the
  calibration review and structure-equivalence table and adding a versioned
  backend/protocol record. Tier M should not launch production calculations or
  implement non-exact canonicalization before those decisions.
- **Required next-agent tier:** Tier H for the decision package; Tier M for
  subsequent parser and schema implementation; Tier R for independent evidence
  acceptance.
- **Escalation questions for Tier H:** Approve the exact Phase-1 target/backend
  matrix and calculation protocol, all calibration/OOD questionnaire values,
  isotope/mass-number record identity, and the eight structure-equivalence
  evidence groups. Unresolved items must remain fail closed.

## 2026-12-03: Backend-module status added to course of action

- **Task:** Reconcile the existing ORCA and Quantum ESPRESSO modules with the
  consolidated Phase-1 course of action.
- **Agent tier:** Tier M documentation reconciliation; no scientific backend
  decision was approved.
- **Agent model:** Copilot SDK model; exact model ID was not exposed by this
  runtime.
- **Result:** The course now distinguishes module presence, implemented
  fixture-tested parsing, offline preparation, and production acceptance.
- **Completed:**
  - Recorded ORCA as an implemented cluster/input module with fixture-tested
    EFG parsing and unsupported hyperfine/ZFS targets.
  - Recorded Quantum ESPRESSO as a guarded offline `pw.x`, GIPAW, and
    DSS-only PyZFS planning module whose execution and parsers remain blocked.
  - Added backend-specific protocol and retained-output requirements to the
    scientific decision, parser-evidence, and pilot work packages.
- **Files changed:** `docs/course_of_action.md` and this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No ORCA or QE protocol, target,
  version, pseudopotential, tensor convention, cluster mapping, or DSS/DSO
  contribution was approved. Module presence is not production validation.
- **Validation performed:** Cross-checked the module capability declarations
  and focused backend contract tests; documentation diff checks passed.
- **Tests not run / why:** Documentation-only change. No backend code or
  runtime behavior changed.
- **Known risks:** ORCA remains fixture-conditioned and QE remains
  preparation-only; broader production claims would overstate current evidence.
- **Blocked by:** Tier H/backend-owner approval and retained complete outputs
  with independent expected tensors.
- **Recommended next task:** Add ORCA and Quantum ESPRESSO explicitly to the
  versioned backend/protocol decision, then select target-specific pilots for
  each approved route.
- **Required next-agent tier:** Tier H for protocol approval; Tier M and Tier R
  for parser implementation and independent evidence review.
- **Escalation questions for Tier H:** Decide the approved ORCA
  periodic-to-cluster scope and the QE/GIPAW and QE/PyZFS periodic scope,
  including versions, pseudopotentials, contributions, units, axes, and atom
  mapping.

## 2026-12-04: ORCA spin-orbit escalation proposal conversion

- **Task:** Convert the supplied ORCA spin-orbit escalation PDF to Markdown
  and integrate its useful guidance into the project plans.
- **Agent tier:** Tier M documentation reconciliation; no scientific decision
  was approved.
- **Result:** Added a Markdown companion that organizes the PDF's Stage 1/2/3
  split, candidate SO triggers, ORCA geometry and method choices, tensor
  handling, provenance, fallbacks, and references. The proposal is explicitly
  marked unvalidated and non-production.
- **Completed:**
  - Linked the proposal from the ORCA backend and active-learning sections of
    `AI_AGENT_IMPLEMENTATION_PLAN.md`.
  - Added the SO-routing decision and approval requirements to Step 2 of
    `PHASE1_NEXT_STEPS.md`.
  - Added the proposal review to the backend/protocol work package and
    production parser evidence gate in `docs/course_of_action.md`.
  - Preserved the current status: ORCA ZFS/hyperfine remain unsupported until
    approved scope, retained real outputs, independent expected tensors, and
    review evidence exist.
- **Files changed:** `docs/ORCA Spin-Orbit Escalation Rules.md`,
  `AI_AGENT_IMPLEMENTATION_PLAN.md`, `PHASE1_NEXT_STEPS.md`,
  `docs/course_of_action.md`, and this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** PDF recommendations, numerical
  benchmarks, thresholds, ORCA settings, unit conversions, and routing rules
  are preserved as candidate design input only. No routing trigger, method,
  tensor convention, backend capability, or schema field was approved.
- **Validation performed:** `git diff --check` passed; the Markdown companion
  path and references from the plans were checked; no trailing whitespace was
  found in the edited Markdown files.
- **Tests not run / why:** Documentation-only change. No source behavior or
  calculation workflow changed; no live ORCA, QE, DFT, or scheduler execution
  was performed.
- **Known risks:** The source contains proposed numerical and software claims
  that have not been independently verified. The converted document may be
  mistaken for an approved protocol unless its status notice is retained.
- **Blocked by:** Tier H/project-owner approval of the backend/protocol
  decision, then authorized pilots and retained parser evidence.
- **Recommended next task:** Include this proposal in the versioned
  backend/protocol decision; explicitly accept, revise, or reject each
  production-relevant trigger, ORCA setup, tensor-combination rule, unit
  convention, and fallback before implementation.
- **Required next-agent tier:** Tier H for protocol decisions; Tier M for
  accepted implementation and retained-output parsing; Tier R for independent
  evidence acceptance.
- **Escalation questions for Tier H:** Which defect/spin regimes require
  `D_SO`; which ORCA version, method, geometry bridge, and basis are approved;
  whether periodic `D_SS` may be combined with ORCA `D_SO`; and what exact
  provenance and partial-result behavior is required?

## 2026-12-04: Unified DFT setup and routing specification conversion

- **Task:** Convert the supplied Unified DFT Setup-Add-On Orchestration and
  Backend Routing PDF to Markdown and integrate its relevant design input into
  the implementation plan, Phase-1 roadmap, and current course of action.
- **Agent tier:** Tier M documentation reconciliation.
- **Agent model:** Exact model ID was not exposed by this runtime.
- **Completed:**
  - Added a Markdown companion covering executable discovery, QE
    pseudopotentials and add-ons, candidate backend routing, external datasets,
    proposed unit/export contracts, and implementation evidence gates.
  - Marked the converted material as unapproved design input; distinguished
    source claims from current repository capabilities and identified where
    Tier H/project-owner decisions and retained evidence are required.
  - Linked the specification from `AI_AGENT_IMPLEMENTATION_PLAN.md` and
    `PHASE1_NEXT_STEPS.md`, adding resolver and QE review requirements without
    changing source behavior.
  - Updated `docs/course_of_action.md` to identify the specification as a
    proposed reference and extend the backend decision/parser evidence gates.
- **Files changed:** `docs/Unified DFT Setup-Add-On Orchestration and Backend
  Routing Specification.md`, `AI_AGENT_IMPLEMENTATION_PLAN.md`,
  `PHASE1_NEXT_STEPS.md`, `docs/course_of_action.md`, and this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** Content is transcribed from the
  supplied PDF. No resolver behavior, QE version, UPF set, cutoff, functional,
  add-on capability, routing trigger, unit conversion, tensor convention, data
  source, or scientific protocol was approved or implemented.
- **Tests run and results:** `git diff --check` passed; a local Markdown-link
  check confirmed all local links in the four edited Markdown documents resolve.
- **Tests not run / why:** Documentation-only change; no test suite was needed.
- **Tests not run / why:** No code or runtime behavior changed; no DFT,
  scheduler, network, or external database was used.
- **Known risks:** The source contains proposed technical and numerical claims
  that have not been independently verified and could be mistaken for approved
  protocol if the status notice is removed.
- **Blocked by:** Tier H/project-owner backend/protocol decisions, followed by
  authorized pilots, retained real outputs, independent expected tensors, and
  Tier R review.
- **Recommended next task:** Include the proposed discovery contract, QE
  pseudopotential/add-on choices, routes, and unit conventions in the
  versioned backend/protocol decision; explicitly accept, revise, or reject
  production-relevant items.
- **Required next-agent tier:** Tier H for protocol decisions; Tier M for
  implementation of accepted decisions; Tier R for independent evidence
  acceptance.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5 for Tier H.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5 for Tier H.
- **Escalation questions for Tier H:** Which executable resolution rules and
  versions are supported? Which UPFs and convergence settings are approved for
  each species/target? Which PyZFS/GIPAW contributions are accepted? Which
  stage/backend routes, unit conversions, tensor conventions, and database
  sources are validated by retained evidence?

## 2026-12-04: Backend protocol decision draft

- **Task:** Execute the latest handoff's recommended backend/protocol review
  by producing a versionable Tier H decision proposal and preserving the
  remaining owner/evidence gates.
- **Agent tier:** Tier H-style delegated scientific review, integrated by Tier
  M; no owner approval was made.
- **Agent model:** The task agent's exact model ID was not exposed by this
  runtime.
- **Completed:**
  - Added `docs/backend_protocol_decision.md` as
    `DFT-PROTOCOL-DECISION-v0.1-draft`.
  - Separated existing repository facts from proposed accept/revise/reject
    dispositions and explicit owner-input items.
  - Covered executable resolution and versions, backend/target routing,
    spin-orbit triggers, ORCA geometry/methods, tensor/frame/unit conventions,
    QE pseudopotentials/add-ons, fallback behavior, provenance, and pilot
    evidence.
  - Linked the draft from `docs/course_of_action.md`.
- **Files changed:** `docs/backend_protocol_decision.md`,
  `docs/course_of_action.md`, and this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** All dispositions remain proposed.
  Exact software capability claims, ORCA syntax, triggers, relativistic
  settings, pseudopotential compatibility, convergence, units, tensor frames,
  spin-contamination limits, and mixed DSS/DSO compatibility require external
  validation or retained pilot evidence.
- **Validation performed:** `git diff --check` passed; the new decision-record
  path exists and the local link from `docs/course_of_action.md` was verified.
- **Tests not run / why:** Documentation-only work; no source or runtime
  behavior changed, and no live DFT, scheduler, or network operation was
  performed.
- **Known risks:** A draft matrix could be mistaken for approved protocol
  unless the status and approval checklist remain visible.
- **Blocked by:** Scientific owner/Tier H approval of the matrix, followed by
  authorized pilots, retained real outputs, independent expected tensors, and
  Tier R acceptance.
- **Recommended next task:** Have the scientific owner/Tier H edit the draft
  record to approve, revise, or reject every row, then implement only accepted
  rows and first acquire the minimal evidence package for one approved pilot
  per distinct route.
- **Required next-agent tier:** Tier H/project owner for decisions; Tier M for
  accepted implementation; Tier R for independent evidence acceptance.
- **Escalation questions for Tier H:** Which rows are approved; what exact
  software/build and UPF matrix applies; which host/defect/spin regimes require
  `D_SO`; whether periodic `D_SS` may be combined with ORCA `D_SO`; and what
  VASP/ORCA/QE pilot is authorized first?

## 2026-12-04: Tier H rulings on the backend protocol draft

- **Task:** As Tier H, approve/revise/reject every row of the backend/protocol
  draft and write instructions for a Tier M implementer.
- **Agent tier:** Tier H (fallback model).
- **Agent model:** Claude Sonnet 5.5, at the project owner's request.
- **Completed:**
  - Preserved the draft as `docs/backend_protocol_decision_v0.1_draft.md`
    (marked superseded).
  - Rewrote `docs/backend_protocol_decision.md` as
    `DFT-PROTOCOL-DECISION-v0.2`: every row is Approved, Revised, or
    Revised (data slot); no row was rejected.
  - Key rulings: ambient `PATH` lookup off by default and no backend
    substitution; VASP hyperfine/EFG/ZFS-`D_SS` and ORCA EFG/hyperfine are
    pilot candidates; VASP and standard QE tools are never `D_SO` routes;
    ORCA ZFS and all QE/GIPAW/PyZFS work stay blocked and outside the first
    wave; spin strain is periodic-only; defects with an explicit spin-orbit
    flag are out of Phase-1 production scope and fail closed; `implemented`
    means fixture-conditioned; Cartesian tensor combination only.
  - Wrote Tier M instructions M-1 to M-9 (evidence level, executable
    resolver, backend profile loader, production manifest fields, non-production
    marking, tensor-combination helpers, regime guard, documentation sync, pilot
    checklist) with ground rules, validation commands, and stop conditions.
  - Updated `docs/course_of_action.md` to point at v0.2.
- **Files changed:** `docs/backend_protocol_decision.md`,
  `docs/backend_protocol_decision_v0.1_draft.md`, `docs/course_of_action.md`, and
  this handoff.
- **Public API added/changed:** None.
- **Scientific assumptions and references:** No new value, version, threshold,
  pseudopotential, or protocol parameter was introduced. Rows needing owner data
  are recorded as empty, fail-closed slots. Source-document claims remain
  unvalidated until retained pilot evidence exists.
- **Validation performed:** Documentation only; repository code was inspected
  to align the instructions with `BackendCapability`, `_tool_available`, and
  `zfs_to_scalars`.
- **Tests not run / why:** No source or behavior changed; no DFT, scheduler, or
  network use.
- **Known risks:** Tier H rulings were made by a fallback-tier model and the
  project owner has not yet ratified the data slots. Tier M must not treat the
  record as authorization to run calculations.
- **Blocked by:** Owner ratification and data slots (ED-02, TR-06, TM-11,
  UN-03, relevant OR/QE rows), then authorized pilots and Tier R acceptance.
- **Recommended next task:** Tier M implements M-1 to M-8 offline from
  `docs/backend_protocol_decision.md`; in parallel the owner fills the data
  slots needed for a first VASP periodic pilot and one ORCA EFG cluster pilot.
- **Required next-agent tier:** Tier M for M-1 to M-9; owner for the data
  slots; Tier R for later evidence acceptance.
- **Recommended next model:** GPT-6.1 Terra for Tier M.
- **Escalation questions for the owner:** Which exact VASP/ORCA builds and
  host/defect/spin states form the first pilots? Which strain points apply?
  Which defects carry a spin-orbit review flag? Is the Tier H fallback-model
  ruling acceptable, or should a primary Tier H model re-review it?

## 2026-12-04: Owner amendment — Quantum ESPRESSO as primary route

- **Task:** Apply the owner's direction that QE, already installed, is the main
  periodic target rather than VASP.
- **Agent tier:** Tier H (fallback model), Claude Sonnet 5.5.
- **Completed:**
  - Raised `docs/backend_protocol_decision.md` to
    `DFT-PROTOCOL-DECISION-v0.3`, recording owner ratification of v0.2 with
    this single amendment.
  - Route priority is now QE periodic, then ORCA cluster, then VASP (deferred;
    TM-01 to TM-03 revised, rule text retained). TM-08, TM-09, TM-11, and PG-01
    now make QE-GIPAW (hyperfine/EFG), DSS-only QE-PyZFS (ZFS), and QE
    relaxation the primary periodic candidates.
  - Updated ED-02 with the owner-declared QE 7.6 `pw.x` candidate; QE-01 (UPFs)
    is the top-priority owner data. Adjusted M-2, M-3, M-5, M-8, and M-9 and
    ground rules 5 and 6 for QE-first work.
- **Verified facts (read-only):** the site module
  `quantum-espresso/7.6/...fftw-3.3.10` provides `pw.x` but **no `gipaw.x`**;
  `pyzfs` is not installed; no VASP executable is visible; ORCA 6.0.1, 6.1.0,
  and 6.1.1 modules exist; `ESPRESSO_PSEUDO` is unset; the module sets
  `QUES_BIN`, not `QE_BIN`.
- **Files changed:** `docs/backend_protocol_decision.md`,
  `docs/course_of_action.md`, and this handoff.
- **Public API added/changed:** None. Tests not run (documentation only).
- **Known risks:** QE is the primary route, but hyperfine, EFG, and ZFS on QE
  cannot be validated until `gipaw.x` (compatible with 7.6) and PyZFS are
  installed and UPFs are approved. Until then those targets stay
  `prepared_unsupported`; the Tier M work in M-1 to M-8 is unaffected.
- **Blocked by:** Owner/ops installing `gipaw.x` and PyZFS; owner supplying
  QE-01, QE-04, TR-06, TM-11, and UN-03 values; then authorized pilots and Tier
  R acceptance.
- **Recommended next task:** Tier M implements M-1 to M-8 (QE-first) offline;
  the owner installs the QE add-ons and chooses a GIPAW-compatible UPF set.
- **Required next-agent tier:** Tier M for M-1 to M-9; owner/ops for
  installation and data slots.

## 2026-12-04: Tier M backend protocol implementation (M-1 to M-8)

- **Task:** Execute the latest QE-first handoff by implementing the offline
  Tier M instructions M-1 through M-8 in
  `DFT-PROTOCOL-DECISION-v0.3`, while preserving all owner data slots and
  evidence boundaries.
- **Agent tier:** Tier M implementation and documentation synchronization.
- **Agent model:** Copilot SDK model using the Python fact-grounded coding
  skill; exact model ID was not exposed by this runtime.
- **Completed:**
  - Added `BackendEvidenceLevel` and fail-closed production guards to backend
    capabilities. `implemented` now explicitly defaults to
    `fixture_conditioned`, and no production capability can be constructed in
    this release.
  - Added an injectable executable resolver, `BackendNotFoundError`,
    `ResolvedExecutable`, strict versioned backend-profile loading, and an empty
    `profiles: {}` configuration. QE tool checks now route through the resolver;
    ambient lookup is opt-in and there is no backend/version substitution.
  - Extended parser-fixture manifests with evidence and optional production
    blocks. Synthetic fixtures remain compatible; a production declaration is
    rejected even when it supplies all required PF-02 fields.
  - Marked prepared QE, VASP, and ORCA inputs/manifests as non-production
    scaffolding without changing numerical presets or caller values.
  - Added in-memory ZFS contribution provenance, proper Cartesian frame
    transforms, symmetric-traceless projection, Cartesian-only combination, and
    a DSS-only total-ZFS guard.
  - Added the pure TR-04 regime classifier and wired its fail-closed ZFS checks
    into backend preparation without inferring flags from elements, uncertainty,
    or SCF state.
  - Added focused resolver, profile, manifest, regime, non-production, and
    tensor-combination tests. Existing adversarial parser tests cover missing,
    truncated, duplicate, wrong-unit, non-finite, and wrong-atom-order cases
    that are expressible with current synthetic fixtures.
  - Synchronized `README.md`, provenance, compatibility, course of action,
    pipeline specification, Phase-1 Step 2, and the v0.3 approval checklist.
- **Files changed:** `spinham_ml/dft_backends/base.py`,
  `spinham_ml/dft_backends/resolver.py`, `spinham_ml/dft_backends/qe.py`,
  `spinham_ml/dft_backends/vasp.py`, `spinham_ml/dft_backends/orca.py`,
  `spinham_ml/dft_backends/__init__.py`, `spinham_ml/physics.py`,
  `spinham_ml/__init__.py`, `configs/dft_backends.yaml`,
  `spinham_ml/resources/dft_backends.yaml`, focused backend/physics tests,
  `docs/backend_protocol_decision.md`, and the required status documents.
- **Public API added/changed:** Added evidence-level, resolver/profile, regime,
  and in-memory ZFS helper APIs. `prepare_calculation` accepts an optional
  explicit `tr04_flags` sequence with a backwards-compatible default. Canonical
  records, units, masks, and parser scopes were not changed.
- **Scientific assumptions and references:** No data slot was populated. No
  backend version, UPF, cutoff, k-mesh, strain point, regime threshold, ORCA
  method, unit/sign convention, or tensor-contribution compatibility was
  inferred. QE remains `prepared_unsupported` for all three targets; VASP is
  deferred; VASP ZFS, ORCA hyperfine, and ORCA ZFS remain unsupported.
- **Tests run and results:** Python 3.14.1 full offline suite: 264 passed, with
  two existing PyTorch deprecation warnings. Focused backend/physics suite:
  49 passed. `ruff check .`, `python -m compileall -q spinham_ml tests`,
  `git diff --check`, and Pylance/VS Code diagnostics all passed.
- **Tests not run / why:** No live DFT, executable/version probe, scheduler,
  network operation, software installation, module load, real retained output,
  or production parser/pilot was run. All resolver behavior was mocked.
- **Known risks:** The empty profile file is deliberately unusable. Real QE
  readiness still requires `gipaw.x` and PyZFS, while all owner data slots and
  production evidence remain absent. Current VASP/ORCA parser evidence is still
  synthetic and fixture-conditioned.
- **Cases needing real retained data:** Complete real VASP/ORCA/QE outputs for
  backend/version banners, unit/sign/component order, truncation and duplicate
  blocks, failed SCF/spin collapse, species/atom/cap mapping, finite-value
  validation, contribution separation, and independently checked expected
  tensors. Existing synthetic cases cannot validate software-version semantics.
- **Blocked by:** Owner data and approved installations (ED-02, QE-01, QE-04,
  TR-06, TM-11, UN-03), followed by authorized pilots, retained outputs,
  independent tensors, and Tier R evidence acceptance.
- **Recommended next task:** Do not implement a QE parser yet. Have the owner
  supply the M-9 pilot request checklist below and install/fill approved
  evidence; then prepare one QE hyperfine/EFG periodic request offline before a
  separate authorized pilot/parser-evidence task.
- **Required next-agent tier:** Owner/ops for data and software; Tier M for
  accepted pilot request preparation; Tier R for later evidence acceptance.
- **Owner pilot checklist (M-9, no execution):**
  1. **QE periodic hyperfine/EFG:** QE 7.6-compatible `gipaw.x`; GIPAW-compatible
     UPFs with hashes; host, defect, charge, spin, relaxed geometry; approved
     cutoffs, k-mesh, smearing, SCF thresholds, and hybrid settings.
  2. **QE periodic `D_SS` ZFS:** installed PyZFS version and wavefunction
     interface; an eligible `S >= 1`, collinear defect with no TR-04 flag.
  3. **ORCA EFG cluster:** selected 6.0.1/6.1.0/6.1.1 build, cluster carve/cap
     map, approved method, and basis. VASP pilots are not requested.

## 2026-12-04: Tier M external dependency bootstrap

- **Task:** Convert the supplied external dependency bootstrap PDF to
  Markdown and implement its Tier M offline-safe audit, opt-in installation,
  reporting, profile-draft, and CLI requirements.
- **Agent tier:** Tier M integration from an approved external-tooling
  specification.
- **Agent model:** Copilot SDK coding model; exact model ID was not exposed by
  this runtime.
- **Completed:**
  - Converted the PDF specification to
    `docs/spinham_ml External Dependency Bootstrap & Installation Guide.md`.
  - Added `scripts/bootstrap_dependencies.py` as a Python 3.10+ stdlib-only,
    read-by-default external operator tool with explicit pip/data installation
    groups.
  - Added Python version/import audits, strict QE `pw.x` plus `gipaw.x`
    co-location checks, ORCA/VASP/QPOD/MolSpin manual detection, opt-in HPC
    module discovery, SHA-256 digests, JSON reports, safe SSSP archive
    extraction, and non-production profile drafts.
  - Added `spinham-ml doctor` as a strictly read-only CLI wrapper and made
    unrelated CLI imports lazy so the command does not initialize predictor,
    storage, or export code itself.
  - Packaged the standalone script for the console entry point, documented the
    operator workflow in `README.md`, and added offline mocked coverage.
- **Files changed:** `scripts/bootstrap_dependencies.py`, `scripts/__init__.py`,
  `tests/test_bootstrap_dependencies.py`, `spinham_ml/cli.py`, `pyproject.toml`,
  `README.md`,
  `docs/spinham_ml External Dependency Bootstrap & Installation Guide.md`,
  and this handoff.
- **Public API added/changed:** Added the `spinham-ml doctor` command with
  read-only audit flags. Existing CLI commands remain behaviorally unchanged
  and their heavy imports are now delayed until command dispatch.
- **Scientific assumptions and references:** No Tier H data slot was filled.
  The implementation enforces the existing QE-first, fail-closed v0.3
  boundaries, records only discovered paths/hashes, and marks emitted profiles
  non-production. The SSSP download is limited to the official Materials Cloud
  v1.3.0 PBE efficiency archive; GIPAW-specific UPFs remain owner/Tier H
  approved manual data.
- **Tests run and results:** Python 3.14.1 full offline suite: 274 passed with
  two existing PyTorch deprecation warnings. `ruff check scripts spinham_ml
  tests`, `python -m compileall -q scripts spinham_ml tests`,
  `git diff --check`, Pylance/VS Code diagnostics, direct
  `scripts/bootstrap_dependencies.py --check`, and `spinham-ml doctor` checks
  passed. Direct and doctor JSON reports were byte-identical; a wheel build and
  wheel-origin doctor invocation also passed.
- **Tests not run / why:** No network package installation, pseudopotential
  download, module load, DFT executable run, scheduler operation, or licensed
  software access was performed. These operations require explicit operator
  opt-in or owner authorization and are intentionally outside offline pytest.
- **Known risks:** The audit reports optional missing software without
  failing unless `--strict` is selected; required base dependencies still
  gate the default exit code. The SSSP archive contains a standard PBE set, not
  an assertion that every UPF is approved for a particular GIPAW calculation.
  Emitted drafts require Tier H review and are not production profiles.
- **Blocked by:** Owner/ops installation of a QE 7.6-compatible `gipaw.x`,
  PyZFS/MPI, an approved GIPAW UPF set, and the remaining protocol data slots
  (QE-01, QE-04, TR-06, TM-11, UN-03 and ORCA method/basis choices). ORCA/VASP
  remain licensed/site-managed.
- **Recommended next task:** Tier R independently reviews the bootstrap
  fail-closed and packaging behavior; then the owner/ops may use the audit to
  install only approved open-source groups and supply the first explicit QE
  profile inputs without enabling production.
- **Required next-agent tier:** Tier R for implementation review; owner/ops for
  explicit software/data installation; Tier H for profile and scientific data
  approval.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5 for Tier R.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** Which exact QE-GIPAW build, PyZFS/MPI
  interface, GIPAW-compatible UPF family, and hashes are approved; and whether
  the first discovered profile may be copied into a reviewed non-production
  profile document before pilot evidence exists?

## 2026-12-04: Tier M resilient per-package dependency installation

- **Task:** Make `--install` resilient to package-specific build and install
  failures, while preserving offline auditing and reporting transparent
  outcomes.
- **Agent tier:** Tier M integration.
- **Agent model:** Copilot SDK coding model; exact model ID was not exposed by
  this runtime.
- **Completed:**
  - Replaced the combined pip batch with isolated per-package pip invocations
    for every selected auto-installable dependency.
  - Added structured `installed`, `already_satisfied`, and `failed` outcomes
    with command, exit code, bounded stderr/stdout summary, and remediation.
  - Kept attempt-all as the default, while adding explicit `--fail-fast`.
  - Added immediate failure warnings, a concise final installation summary, and
    JSON-report serialization of install outcomes.
  - Re-audits all dependencies after installation and returns non-zero if a
    requested auto-install fails, without suppressing status for later
    packages.
  - Added HTTK/Python 3.14-specific guidance for `--no-build-isolation`, verbose
    retry, external/supported installation, and Python 3.11/3.12 environments.
- **Files changed:** `scripts/bootstrap_dependencies.py`,
  `tests/test_bootstrap_dependencies.py`,
  `docs/spinham_ml External Dependency Bootstrap & Installation Guide.md`,
  and this handoff.
- **Public API added/changed:** `install_python_dependencies` now returns a
  list of structured per-package outcomes; CLI `--install` gained `--fail-fast`.
  Default behavior remains attempt-all rather than aborting.
- **Scientific assumptions and references:** No scientific or Tier H data was
  changed. HTTK failure guidance is operational compatibility guidance only
  and does not claim support on an otherwise incompatible interpreter.
- **Tests run and results:** Python 3.14.1 full offline suite: 278 passed with
  two existing PyTorch deprecation warnings. Added focused tests for all
  selected packages succeeding, one package failing while later packages still
  run, mixed main-loop exit/report behavior, and summary/remediation formatting.
  `ruff check scripts spinham_ml tests`, `python -m compileall -q scripts
  spinham_ml tests`, and `git diff --check` passed.
- **Tests not run / why:** No actual pip installation or network access was
  performed; subprocess execution was mocked to keep the suite offline and
  deterministic.
- **Known risks:** A package can return zero from pip and still fail a later
  import/version re-check; the refreshed audit exposes that as a remaining
  `MISSING_AUTO`, `PARTIAL`, or `VERSION_MISMATCH`, but the install outcome
  itself records pip's successful return. Legacy packages may still require a
  separate supported Python environment or external site configuration.
- **Blocked by:** Upstream package compatibility for Python 3.14, and operator
  access where system MPI/compiler dependencies or externally maintained
  environments are required.
- **Recommended next task:** Tier R reviews the per-package failure boundaries,
  diagnostics, and exit behavior, then operators may retry failed optional
  packages in supported isolated environments.
- **Required next-agent tier:** Tier R for review; operator/Tier M for
  environment-specific installation follow-up.
- **Recommended next model:** GPT-6.2 Sol or Claude Opus 5.5 for Tier R.
- **Fallback next model:** GPT-6.1 Sol or Claude Sonnet 5.5.
- **Escalation questions for Tier H:** None; package compatibility and
  remediation are operational rather than scientific decisions.
