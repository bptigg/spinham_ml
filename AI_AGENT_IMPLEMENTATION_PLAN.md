# spinham_ml Multi-Agent Implementation Plan

## 1. Purpose

Build `spinham_ml`, a Python package that predicts hybrid-DFT-quality
spin-Hamiltonian quantities from atomic structures and optional low-fidelity DFT
priors. Phase 1 targets doped or defective supercells in diamond, 4H-SiC,
monolayer hBN, and MgO. Phase 2 must be extensible to new defect complexes,
thermal structures, and active learning without changing trained model weights.

This document is the execution plan for subsequent AI coding agents. Agents
must follow its task order, model-tier assignments, dependency gates, handoff
requirements, and verification criteria.

Authoritative companion specifications:

- [DFT Software Comparison & Scientific Reference](docs/dft_comparison.md)
- [Production Pipeline, Backend Rules, & Active-Learning
  Specification](docs/pipeline_spec.md)

## 2. Non-Negotiable Scientific Targets

The model and data pipeline must represent:

1. A global symmetric, traceless zero-field splitting (ZFS) tensor
   `D` in MHz, plus MolSpin scalars `D` and `E`.
2. Per-atom electronic hyperfine tensors `A_tilde_I = A_I / g_n,I` in
   MHz/T/µN-equivalent project units. Isotope scaling must happen after model
   inference using `A_I = g_n,I * A_tilde_I`.
3. Per-atom symmetric, traceless electric-field-gradient (EFG) tensors `V_I`
   in V/m², plus isotope-dependent MolSpin quadrupole scalar values.
4. A global rank-4 spin-strain coupling tensor `M_ijkl` in MHz/strain, obeying
   the required first-pair, second-pair, and trace constraints.

Engineering mandates:

- Phase 1 supports periodic VASP and carved-cluster ORCA workflows.
- The production route is Stage 1 rough DFT, Stage 2 equivariant residual
  inference, and Stage 3 guarded proper-DFT fallback. Geometry-only inference
  and prior-assisted inference remain separate modes.
- Coarse DFT and the reviewed paired high-fidelity VASP/ORCA campaign are part
  of Phase 1 for the defined host/defect supercell population. DFT software is
  excluded from ordinary unit/model tests, but live controlled calculations are
  required for the scientific Phase-1 model gate.
- Input generation, file submission metadata, and output parsing are hidden
  behind a common backend interface.
- All public data is normalized into one canonical schema before training.
- The graph/model is host-agnostic and continuously parameterized; do not
  hard-code one-hot host or defect classes into the model core.
- Geometry-only inference remains valid. Low-fidelity priors are optional.
- Predicted values retain physically meaningful units through parsing,
  training normalization, inverse transformation, and export.
- No real DFT job should be launched during ordinary unit tests.

## 3. Model-Tier Policy

Every agent must announce and record its tier at handoff time.

### Tier L — Lightweight implementation agent

Use for:

- Package scaffolding, `__init__.py`, packaging metadata, directory creation.
- Straightforward dataclasses, enums, registries, YAML loading, and CLI wiring.
- Constants tables, formatting helpers, documentation, and simple fixtures.
- Mechanical refactors, lint cleanup, and boilerplate test additions.

Do not use for:

- Tensor conventions, equivariance, rank-4 representations, DFT parsing
  semantics, loss design, or training architecture.

### Tier M — Midweight software/integration agent

Use for:

- HDF5 and PyG serialization, validation, masks, and dataset classes.
- ASE/pymatgen structures, graph construction, periodic neighbor selection.
- DFT input-file writers, parser orchestration, CLI/workflow integration.
- Most VASP/ORCA format tests, MolSpin export, config loading, and evaluation
  reports.

Escalate scientific or ambiguous format decisions to Tier H.

### Tier H — Heavy scientific/modeling agent

Use for:

- Physics conversions and tensor conventions.
- Equivariant e3nn architecture and irrep selection.
- Multi-fidelity fusion and modality dropout.
- Rank-4 tensor reconstruction and training losses.
- O(3)/SO(3) equivariance and parity behavior.
- VASP core-polarization hyperfine interpretation and ORCA tensor/unit
  semantics.
- Spin-strain fits, uncertainty calibration, and active-learning decisions.

Tier H must provide focused review gates after T3, T6, and T8. Scientific code
must not be delegated to a Tier L agent.

### Tier R — Independent reviewer

Use a separate Tier R agent after major milestones. It must inspect code and
tests but must not simply accept the implementing agent's summary. Use Tier R
for:

- Review of schema/model assumptions.
- Physics/tensor correctness review.
- Equivariance and data-leakage review.
- DFT parser and unit-conversion review.
- Final integration and acceptance review.

### Copilot Pro model selection

GitHub's model catalogue and credit pricing change over time, and some models
can be hidden by account, organization, region, or IDE policy. Before starting a
task, the agent should use the best **available** model in the assigned tier. Do
not block work solely because the preferred model label has changed; select its
documented role-equivalent from the model picker and record the actual model in
the handoff.

As of 2026-12-01, the following is the recommended Copilot Pro mapping:

| Tier | Preferred | Lower-cost fallback | Use for | Never assign |
| --- | --- | --- | --- | --- |
| **Tier L** | GPT-6 Luna or Claude Haiku 5.5 | MAI-Code-1.1-Flash or MAI Code 2 Flash | Scaffolding, constants, formatting, boilerplate tests, mechanical edits, concise documentation | Scientific conventions, tensor algebra, parser semantics, model/loss design |
| **Tier M** | GPT-5.3-Codex or GPT-6.1 Terra | Claude Sonnet 5.5 or MAI Code 2 | Multi-file implementation, data/storage, graph code, CLI wiring, backend integration, test fixtures | Decisions that can change scientific meaning or irrep/tensor representation |
| **Tier H** | GPT-6.2 Sol or Claude Opus 5.5 | GPT-6.1 Sol or Claude Sonnet 5.5 | Physics, e3nn architecture, rank-4 reconstruction, equivariance, training/losses, VASP/ORCA scientific parsing, uncertainty calibration | Mechanical work if a lower tier can perform it reliably; reserve credits for correctness-critical work |
| **Tier R** | A strong model different from the implementer — a different model family (e.g. GPT-6.2 Sol/Claude Opus 5.5 or Claude Opus 5.5/GPT-6.2 Sol), or a different tier within the same family (e.g. Claude Opus 5.5 implementer/Claude Sonnet 5.5 reviewer, or the reverse), both qualify | GPT-6.1 Sol or Claude Sonnet 5.5 | Independent review of physics, units, test oracles, data leakage, and model correctness | Merely summarizing or approving the implementation without reading code and tests; the identical model id as the implementer (no tier or family difference) |

Selection notes:

- **Avoid using Tier L or its fallback models for T2, T3's scientific parsing,
  T6, T8, or T10's uncertainty/active-learning policy.** A cheap agent may write
  the surrounding code, but Tier H must define the convention and own the
  final review.
- Prefer **GPT-5.3-Codex, GPT-6.1 Terra, or MAI Code 2** for ordinary agentic
  implementation where tool use and repository-wide editing dominate.
- Prefer **GPT-6.2 Sol or Claude Opus 5.5** when a wrong design is expensive:
  tensor irreps, Voigt conventions, core-polarization handling, rank-4
  symmetries, and uncertainty thresholds.
- For Tier R, use a different model family, or a different tier within the
  same family (e.g. Opus authoring with Sonnet reviewing, or vice versa), to
  reduce correlated blind spots; either satisfies independence. Only the
  identical model id for both implementer and reviewer fails to establish
  independence. The reviewer must inspect the actual diff and independently
  reason about tests.
- Copilot **Auto** or **Fusion Standard** is acceptable for Tier L/M tasks. For
  Tier H/R, explicitly select a heavy model when available; do not rely on
  automatic selection for scientific decisions.
- Copilot Pro currently includes model selection but has limited monthly AI
  credits. Use light models for iteration and reserve heavy-model calls for
  design decisions, implementation of scientific kernels, and review gates.
- If a preferred heavy model is unavailable or too expensive, use the Tier H
  fallback for the scientific implementation and require a second Tier H
  review by an available model after T3, T6, and T8.
- Do not select Anthropic Fable-family models for this project unless the
  project's data-handling policy explicitly permits their retention settings.
  The supported-model documentation notes different retention behavior for
  those models.

Task-specific guide:

| Tasks | Implementer | Reviewer |
| --- | --- | --- |
| T0, scaffolding portions of T1, fixtures/docs/cleanup | Tier L | Tier M |
| T1 schema/storage integration, T4, T5, T7, T9 | Tier M | Tier H for scientific contracts |
| T2, T6, T8 | Tier H | Tier R, also H-capable |
| T3 and T10 | Tier M for integration plus Tier H for physics/policy | Tier R |
| T11 | Tier M | Tier H + Tier R |

This mapping follows GitHub's published recommendations: Luna/Haiku/Flash models
for fast small tasks, Codex/Terra/MAI Code/Sonnet for general agentic coding,
and Sol/Opus-class models for deep reasoning and long-running work. Recheck
[GitHub's supported models](https://docs.github.com/en/copilot/reference/ai-models/supported-models)
and
[model comparison](https://docs.github.com/en/copilot/reference/ai-models/model-comparison)
when starting a new milestone because exact availability changes.

## 4. Required Handoff Contract

An agent stopping before a downstream task is complete must leave a machine- and
human-readable handoff in its final response and in
`HANDOFFS.md` if that file has been created. Each handoff must contain:

```text
Task:
Agent tier:
Completed:
Files changed:
Public API added/changed:
Scientific assumptions and references:
Tests run and results:
Tests not run / why:
Known risks:
Blocked by:
Recommended next task:
Required next-agent tier:
Escalation questions for Tier H:
```

Do not place “TODO” comments for significant unresolved scientific decisions.
Record them in the handoff and create a concrete follow-up task instead.

## 5. Dependency Map

Execute in this order unless independent tasks are explicitly marked parallel:

```text
T0 baseline audit
 ├─ T1 scaffold/schema
 │   ├─ T2 physics primitives
 │   ├─ T3 structures + DFT backends
 │   └─ T4 HDF5 / datasets
 ├─ T5 graph / embeddings
 │   └─ T6 equivariant model + heads
 │       └─ T8 training + evaluation
 ├─ T7 open-data ingestors
 └─ T9 inference / export
      └─ T10 Phase 2 interfaces
          └─ T11 final integration review
```

T2, T3, and T4 may proceed in parallel after T1. T5 may begin from T1 but must
not be considered complete until T2/T4 contracts are final. T6 requires T4 and
T5. T8 requires T6. T9 requires T2 and T6.

## 6. Task Plan

## T0 — Establish baseline and test environment

**Agent tier:** M

1. Confirm that the repository contains no existing implementation beyond this
   plan and the source PDF. Avoid overwriting user work without inspection.
2. Select and document supported Python versions, CPU/GPU strategy, and package
   management.
3. Choose dependency groups. Separate core data dependencies from heavy ML and
   optional DFT workflow dependencies.
4. Create a CPU-capable test configuration; scientific model tests must be
   runnable without VASP or ORCA installations.
5. Decide how checkpoint/device serialization will be tested in CI.

**Gate:** A clean environment can install the project and import
`spinham_ml` without invoking external DFT software.

## T1 — Scaffold repository, schema, and configuration

**Agent tier:** L for scaffolding; M for schema details.

Create:

```text
pyproject.toml
README.md
configs/isotopes.yaml
configs/phase1_default.yaml
configs/hosts/
spinham_ml/__init__.py
spinham_ml/schema.py
tests/test_schema.py
```

Implement a versioned, validated `SpinHamRecord` corresponding to the PDF, but
do not freeze it before resolving these points:

- Include explicit array unit metadata rather than relying only on comments.
- Include per-target availability masks at record and, for atom-local targets,
  per-atom level where partial labels exist.
- Preserve cell-vectors convention and require it to be documented.
- Store a reversible structure identifier and optional provenance/calculation
  metadata.
- Add `schema_version`.
- Validate shapes, finite values, integer atomic numbers, valid multiplicity,
  and symmetric/traceless targets within numerical tolerances.
- Do not silently coerce invalid scientific data; raise a typed validation
  error.

Provide:

- NumPy/HDF5 conversion.
- Equality/round-trip helpers for testing.
- Stable record IDs and source/fidelity enums.

**Tests:** Shape validation, optional labels, mask consistency, periodic versus
cluster cell rules, HDF5 round-trip, and invalid non-finite tensor rejection.

**Gate:** Tier H validates the schema's units, tensor conventions, and masks
before dependent agents start consuming it.

## T2 — Physics primitives and isotope data

**Agent tier:** H

Implement `spinham_ml/physics.py` and focused tests. Include:

- Symmetrization and traceless projection.
- Stable `D -> (D_scalar, E_scalar)` extraction with explicitly defined
  eigenvector/axis convention and a deterministic degeneracy policy.
- EFG convention: `|Vzz| >= |Vyy| >= |Vxx|`, quadrupole scalar, and asymmetry
  `eta`.
- Isotope lookup and isotope-specific hyperfine/EFG conversion.
- Symmetric Voigt conversions and full rank-4 mapping.
- Spin-strain contraction `delta D_ij = M_ijkl epsilon_kl`.
- Unit conversions and normalizations used by backends/export.

Scientific constraints to resolve in implementation and document:

- The sign/factor conventions for `Q_scalar` must match MolSpin, including the
  exact `e/h` and mb-to-m² constants and expected unit.
- `D_tilde` axis selection must be deterministic for degenerate/near-axial
  tensors.
- Hyperfine dimensions described in the PDF (`MHz*T/µN`) must be reconciled
  with VASP's internal `g_n` and stored units using representative real output.
- Rank-4 irrep decomposition and the exact symmetries of the elastic-coupling
  analog cannot be assumed identical to spin-strain coupling without a test.

**Tests:** Analytical diagonal tensors, rotated tensors, axis degeneracy, known
isotopes, Voigt round-trips, tensor strain contraction, constants with
independent references, and finite-difference consistency for equivariant
conversions where useful.

**Gate:** Tier R signs off on all constants, conventions, and test oracles.

## T3 — Structure workflow and DFT backends

**Agent tier:** M for file I/O; H for format interpretation and corrections.

Create:

```text
spinham_ml/dft_backends/base.py
spinham_ml/dft_backends/vasp.py
spinham_ml/dft_backends/orca.py
spinham_ml/dft_backends/qe.py
spinham_ml/dft_backends/registry.py
spinham_ml/data/supercell_doper.py
spinham_ml/data/strain_generator.py
spinham_ml/data/parsers.py
spinham_ml/data/dft_orchestrator.py
tests/test_dft_backends.py
```

Backend contract:

```python
prepare_calculation(structure, charge, spin_multiplicity, fidelity,
                    compute_tensors, work_dir) -> Path
parse_outputs(work_dir, fidelity, expected_structure) -> SpinHamRecord
```

Requirements:

- A registry with clear duplicate-registration behavior.
- Typed configuration validation before writing files.
- VASP input generation using pymatgen/doped-vasp interfaces as optional
  dependencies; low/high presets must remain configurable rather than silently
  overriding a user's scientific settings.
- VASP parsing must handle the valence Fermi-contact/dipolar and core
  polarization contributions explicitly. Determine from VASP fixture outputs
  whether summation is by full tensor or scalar contact component; do not infer
  this from the prose alone.
- ORCA cluster carving must preserve periodic-image geometry, carve
  deterministically, detect and cap only severed bonds, record the mapping from
  cluster atoms to source atoms, and provide configurable cap radii/bond
  lengths.
- ORCA parsing must support enough real-version variants to be testable with
  representative fixtures.
- Do not describe unimplemented target combinations as software limitations.
  VASP supports hyperfine through `LHYPERFINE`, EFG through `LEFG`, and the
  spin-spin contribution to ZFS through `LDMATRIX`; ORCA supports hyperfine,
  EFG, and ZFS through `%eprnmr`. A backend target is "unsupported" until this
  project implements and validates its input and parser path. VASP
  `LDMATRIX` ZFS is restricted to its documented collinear spin-spin treatment
  and must not be represented as a complete SOC-plus-spin-spin calculation.
  Sources: [VASP
  `LDMATRIX`](https://vasp.at/wiki/index.php/LDMATRIX), [VASP
  `LHYPERFINE`](https://vasp.at/wiki/index.php/LHYPERFINE), [VASP
  `LEFG`](https://vasp.at/wiki/index.php/LEFG), and [ORCA EPR
  parameters](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/epr.html).
- Backend parser failures must identify the missing or malformed block and file.
- Never use broad exception handling that returns empty or success-shaped
  records.
- `parsers.py` is the common normalization boundary for VASP, ORCA, and any
  later QE-GIPAW/GPAW hooks. Source-specific parsing must remain isolated from
  canonical schema conversion.
- Add a Quantum ESPRESSO backend work package rather than treating QE as a
  parser-only or input-writer-only hook. The planned capability covers
  supercell relaxation and self-consistent calculations with `pw.x`, hyperfine
  and EFG calculations with a compatible QE-GIPAW `gipaw.x`, and spin-spin ZFS
  through PyZFS from retained QE wavefunction outputs. End-to-end execution
  also requires version-compatible MPI/build/runtime support, reviewed
  GIPAW/PAW pseudopotentials for every species, ASE/pymatgen structure and
  unit handling, optional scheduler/provider integration, and representative
  retained outputs with independently checked tensors and units.
- The candidate six-tier executable-resolution precedence, QE
  pseudopotential/add-on setup, backend-routing table, and unit/export proposals
  are transcribed in [the unified DFT setup and routing specification](docs/Unified%20DFT%20Setup-Add-On%20Orchestration%20and%20Backend%20Routing%20Specification.md).
  Treat these as design input only: the current capability ledger and approved
  backend/protocol decision take precedence. Do not copy its scientific
  settings, element/spin triggers, or conversion values into production without
  Tier H/project-owner approval and retained evidence.
- For any future resolver implementation, preserve the proposed precedence:
  explicit binary path, install prefix, persistent profile, environment
  variables, optional environment module, then ambient `PATH`. Pre-flight
  checks must verify file existence and execute permission; failures should
  report attempted sources. Keep VASP available through explicit paths even
  when it is absent from a site module tree. Test all of this with mocked
  environment/configuration and no live module dependency.
- The QE backend must expose target-level capabilities. Standard QE-GIPAW and
  PyZFS routes must not be represented as providing the spin-orbit contribution
  to ZFS or every near-nuclear core correction; requests requiring a reviewed
  DSO, orbital-hyperfine, or other unsupported route must fail clearly or route
  to an approved backend. Any additional QE tools or research forks must be
  separately versioned, installed, scientifically reviewed, and covered by
  retained fixtures before enabling that capability.
- `dft_orchestrator.py` must route by target and physics regime rather than by
  backend availability alone. Light-element periodic properties can use VASP;
  strong-SOC, orbital-hyperfine, excited-state, or multireference cases may
  require ORCA or another reviewed SO-capable backend. QE-GIPAW and GPAW remain
  typed extension hooks until their preparation/parser paths and required
  toolchain are implemented and validated.
- A backend must reject conflicting input tags before submission. VASP
  `LDMATRIX` requires spin-polarized, symmetry-preserving input and excludes
  `LNONCOLLINEAR`/`LSORBIT`; VASP hyperfine requires `LHYPERFINE` with reviewed
  `NGYROMAG` ordering and explicitly combined core polarization; VASP EFG
  requires the raw matrix and reviewed convergence/PAW settings rather than
  trusting a printed scalar convention.
- ORCA magnetic-property inputs must request the target's exact `%eprnmr`
  properties, use a reviewed core-property basis, and preserve cap/source atom
  mapping. A completed SCF is not sufficient: requested blocks must exist and
  be complete.
- Keep Stage 1 periodic; ORCA is a candidate Stage 3 escalation backend, not a
  routine prior-generation path. The candidate deterministic heavy-SOC,
  transition-metal/rare-earth, and multireference bypass rules are summarized
  in [the ORCA SO-ZFS escalation proposal](docs/ORCA%20Spin-Orbit%20Escalation%20Rules.md).
  They are not approved routing policy: do not infer triggers, ORCA ZFS support,
  or an SO-capable QE route from the proposal. Require the Tier H/project-owner
  backend/protocol decision, retained real outputs, independent expected
  tensors, and Tier R acceptance before enabling those routes.

Structure generation:

- Enumerate charge/spin states, substitutions, vacancies, and nearby dopants via
  deterministic recipes.
- ShakeNBreak or a substitute symmetry breaking strategy must be optional and
  dependency-gated.
- Voigt strain generation must use six independent components and preserve the
  engineering-shear convention tested by T2.

**Tests:** Golden text fixtures, unit conversion, malformed parser failures,
atom mapping, deterministic periodic cluster carving, H passivation, no
duplicate atoms, and all requested high/low input tags.

**Gate:** Tier H executes a parser review using at least one representative
VASP `OUTCAR` and one ORCA output fixture if available. If no fixtures exist,
task remains conditional and must not claim production parsing coverage.

## T4 — HDF5 storage, indexing, and PyG dataset

**Agent tier:** M

Create:

```text
spinham_ml/data/storage.py
spinham_ml/data/dataset.py
tests/test_storage.py
tests/test_dataset.py
```

Requirements:

- Append records atomically; do not partially overwrite HDF5.
- Store canonical data without lossy float32 conversion. PyG collation may cast
  model inputs to the configured dtype.
- Support split manifests by record/group to prevent structure/DFT-family
  leakage between train, validation, and test.
- Do not randomly split strained configurations, low/high pairs, or thermal
  snapshots from the same calculation family across sets.
- Expose masks and available priors explicitly.
- Cache only after validating the source record; include cache versioning.
- Support partial labels, variable atom counts, cell data, defect centers, and
  periodic flags.

**Gate:** Round-trip 10 mixed records containing every label/mask combination and
collate them through a DataLoader without shape or mask errors.

## T5 — Periodic graph and host-agnostic embeddings

**Agent tier:** M; Tier H reviews physical equivariance assumptions.

Create:

```text
spinham_ml/data/graph_builder.py
spinham_ml/models/embeddings.py
tests/test_graph_builder.py
```

Requirements:

- Build both periodic (`pbc=True`) and cluster (`pbc=False`) graphs from the
  same code path.
- Use configurable radius, maximum neighbors, and minimum-image or neighbor-list
  handling appropriate for arbitrary cells.
- Preserve edge shift/image indices; verify translation invariance.
- Node embeddings use atomic number, period/group, valence, covalent radius,
  electronegativity, and optional normalized magnetic moment.
- Provide a geometry-only path when no low-fidelity prior exists.
- Avoid hard-coded host identifiers in the core graph or embeddings.
- Define how global defect-center features are represented without breaking
  translation equivariance.

**Tests:** Periodic crossing, triclinic cells, duplicates, self-image edges as
explicit policy, empty graph safety, translation invariance, and graph
isomorphism for equivalent host representations.

**Gate:** Tier H accepts the graph conventions and irreps consumed by T6.

## T6 — Multi-fidelity O(3) equivariant model and tensor heads

**Agent tier:** H

Create:

```text
spinham_ml/models/fusion.py
spinham_ml/models/backbone.py
spinham_ml/models/tensor_heads.py
spinham_ml/models/predictor_model.py
tests/test_equivariance.py
tests/test_tensor_heads.py
```

Architecture:

- Represent all tensor priors by the correct irreps rather than flattening
  matrices into scalar channels.
- Inject optional low-fidelity priors as decomposable residual inputs.
- Modality dropout must support both:
  - A strict geometry-only batch in Stage 1A.
  - Independent record-level prior dropping in paired fine-tuning.
- Use a 3-layer equivariant message-passing network initially, with radial
  basis and `l_max` configurable. The PDF's 16 Bessel bases, `l_max=4`, and
  5.5 Å cutoff are defaults, not immutable magic values.
- Use equivariant gates and explicit normalization suitable for tensor heads.
- Output:
  - ZFS: global `2e`.
  - Hyperfine: per node `0e + 1e + 2e`.
  - EFG: per node `2e`.
  - Spin strain: the exact rank-4 irrep decomposition required by all intended
    symmetries, not automatically the simplified expression in the PDF.
- Reconstruct Cartesian tensors by constraints/projection, then assert shape,
  symmetry, and trace.
- Defect-region pooling must be O(3)-equivariant and cannot use raw global atom
  order as a learned feature.

Scientific risk:

- Verify parity: symmetric even tensors should behave as `e` irreps under
  improper transformations; the antisymmetric part of hyperfine is a `1e`
  pseudovector only if the physical convention confirms it.
- Confirm that the rank-4 spin-strain output dimension and irrep decomposition
  yield exactly the independent components supported by physical symmetries.

**Tests:** Rotation equivariance for all four outputs, reflection/parity checks,
batch-size invariance, input permutation invariance, geometry-only fallback,
fixed prior injection, traceless projection, rank-4 symmetries, and rotation of
priors alongside positions.

Acceptance thresholds:

- Numerical equivariance error `< 1e-5` on a normalized double-precision test
  fixture where backend support allows.
- No target changes when atom order is permuted, after unpermuting node-local
  outputs.
- A missing prior cannot cause shape-dependent behavior or NaN.

**Gate:** Tier R performs an independent scientific review before T8 starts.

## T7 — Open-database ingestors

**Agent tier:** M; Tier H reviews source-label conventions.

Create:

```text
spinham_ml/data/open_db_ingestors.py
tests/test_open_ingestors.py
tests/fixtures/minimal_qpod.db
tests/fixtures/adaq/
tests/fixtures/jarvis_efg/
```

Implement QPOD, ADAQ, JARVIS-EFG, and later optional Materials Project
interfaces. Do not require network access in the base tests.

Requirements:

- Keep source-specific parsing isolated from schema normalization.
- Record raw-source provenance, source-level method/fidelity, and known label
  limitations.
- QPOD hyperfine eigenvalues are not full tensors. Store them in an
  eigenvalue-target field or separate masked task rather than padding zero
  off-diagonal entries and treating them as complete matrices.
- JARVIS EFG labels and units must be verified on fixture records.
- ADAQ access must remain adapter-based; the current implementation consumes
  cached JSON without a live external client.
- Handle missing targets atom-by-atom. Do not fabricate spin-strain labels from
  elasticity tensors without an explicit scientifically justified mapping.
- Use cached fixtures and optional live smoke tests marked separately.

**Tests:** Canonical validation, duplicate IDs, partial labels, unit conversion,
QPOD eigenvalue targets, missing source fields, and ingestion reproducibility.

**Gate:** Every claimed dataset source has either an offline test fixture or a
clearly documented unsupported/deferred status.

## T8 — Losses, curriculum, trainer, and evaluation

**Agent tier:** H

Create:

```text
spinham_ml/training/losses.py
spinham_ml/training/trainer.py
spinham_ml/training/metrics.py
tests/test_losses.py
tests/test_training_smoke.py
```

Requirements:

- Scale-normalized masked Huber loss by available label, atom, and record.
- Compute scale values from training data only and store them in checkpoints.
- Prevent a task with many atom labels from dominating record-global tasks.
- Add symmetry/trace losses only as diagnostics or soft constraints; prefer
  exact head parameterization.
- Add explicit residual learning against low-fidelity priors without confusing a
  delta target with a full absolute target.
- Stage configuration:
  - Stage 1A: open databases, no required low-fidelity model priors.
  - Stage 1B: paired low/high records, configured modality dropout.
  - Stage 1C: four independent seeds/checkpoint ensemble.
- Support mixed target batches, deterministic seeds, gradient clipping,
  AMP/device policy, fault-tolerant checkpoints, and resume.
- Metrics must be reported as MAE/RMSE in physical units per target and by source
  host/fidelity. Also report scalar MolSpin `D`, `E`, `Q_scalar`, and full
  tensor/Frobenius metrics.
- Build ensemble uncertainty for the same physical convention and evaluate
  calibration, not only ensemble variance.

**Tests:** Mask isolation, missing all tasks behavior, scale inversion, gradient
finite-difference, checkpoint round-trip, identical initialized model on fixed
seed, and a one-batch overfit smoke test.

**Gate:** A tiny synthetic batch can overfit; physical-unit metrics match manual
calculations; no loss uses test-set scale or invalid masked elements.

## T9 — Inference, uncertainty, and MolSpin export

**Agent tier:** M, with Tier H review of physics and uncertainty.

Create:

```text
spinham_ml/inference/predictor.py
spinham_ml/export/molspin_adapter.py
spinham_ml/cli.py
tests/test_inference.py
tests/test_molspin_adapter.py
```

Requirements:

- Load config, model, preprocessing scalers, and schema version together.
- Reject incompatible checkpoints explicitly.
- Single and ensemble inference accept geometry-only or optional prior records.
- Return uncertainty and tensor/scalar outputs with units.
- Apply isotope scaling only after electronic tensor prediction.
- Export MolSpin-compatible values must be based on an actual MolSpin
  interface/version sample. A standalone `.msd` run file is not required; the
  exported numerical convention must be directly reusable by that interface.
  Do not assume the illustrative pseudocode from the PDF is valid C++ or
  configuration syntax.
- Include atom/isotope metadata so exported hyperfine entries cannot be
  silently misordered.
- Write atomically to avoid partial output files.
- Support JSON or HDF5 prediction artifacts for reproducibility in addition to
  text export.

**Tests:** Golden MolSpin output, zero/unknown isotope handling, ordering,
ensemble mean/variance, checkpoint mismatch, geometry-only call, and direct
scalar-versus-exported-value equality.

**Gate:** A documented sample can be parsed or independently validated by the
MolSpin owner/version used by the project.

## T10 — Phase 2 interfaces and active learning

**Agent tier:** H for trigger/scientific policy; M for orchestration.

Create typed interfaces and dry-run implementations:

```text
spinham_ml/data/phase2_hooks.py
spinham_ml/inference/active_learning.py
spinham_ml/export/spin_dynamics.py
tests/test_active_learning.py
```

Interfaces:

- `DeNovoComplexGenerator`
- `AIMDRattler`
- `ActiveLearningOrchestrator`
- PyCCE/QuTiP exporters as explicitly optional adapters

Requirements:

- Active learning consumes calibrated per-target uncertainty, not raw
  uncalibrated ensemble standard deviation.
- A fallback provider must distinguish three trigger classes from the pipeline
  specification: calibrated epistemic uncertainty, rough-DFT/SCF or spin
  collapse failure, and a target/backend physics-regime mismatch. Each reason
  and every skipped or blocked route must be persisted.
- A physics-regime mismatch may require a deterministic SO-ZFS bypass rather
  than waiting for ensemble uncertainty, but only after its approved trigger
  matrix is encoded. The Stage 2 model must not be presented as predicting
  `D_SO` when its accepted training targets contain only spin-spin ZFS.
- Thresholds are task/target-specific and configured from validation data.
- A dry-run planner must be testable without scheduler or DFT credentials.
- DFT job launch, completion parsing, record append, and retraining are separate
  state transitions with persistent job metadata.
- Failed or incomplete calculations are not training labels.
- Deduplicate candidates by canonical structure and target.
- Keep side effects behind explicit providers/executors.

**Gate:** A mocked candidate crosses threshold, creates one deduplicated DFT job,
handles failure, and only triggers fine-tuning after a validated new record.

### T10 execution path without DFT software

T10 is not complete. Separate the offline implementation from production
calculations; do not install or run VASP/ORCA merely to develop or test it.

1. **Offline structure hooks (started):** `DeNovoComplexGenerator` and
   `AIMDRattler` define label-free geometry-provider contracts.
   `RecipeComplexGenerator` adapts the existing substitution/vacancy
   enumerator, without claiming interstitial discovery or AIMD sampling.
   Implement other providers only with an explicit sampling/provenance
   contract; `StructureData` currently requires a defect center.
2. **Tier H calibration gate:** Specify per-target calibration and threshold
   fitting from held-out validation labels, units, atom/record reduction,
   provenance, leakage prevention, and out-of-domain behavior. T9 ensemble
   variance and T8 calibration metrics are not a calibrated prediction
   provider. No acquisition trigger may treat them as one. Offline
   `NormConformalCalibration` plumbing now implements explicit floored
   split-conformal fitting, finite-sample checks, stratum support, three-way
   decisions, artifact serialization, and model/mode binding. It requires all
   unresolved policy values from callers and is intentionally disconnected
   from `ActiveLearningOrchestrator`.
3. **Offline orchestration (started):** The SQLite job state machine uses
   explicit simulated decision, submission, parsing, and fine-tuning providers
   and a `RecordStore`. Synthetic decisions are test inputs, not calibrated
   triggers. The scaffold uses one writer and requires submission/fine-tuning
   providers to be idempotent by job ID and attempt. It deduplicates exact
   ordered geometry and target, not geometric equivalence under atom
   permutations, translation, rotation, or periodic rewrapping.
   Integrate a real calibration/decision provider only after Tier H approval.
   Parsed records must carry the exact SQLite `job_id` and string `attempt` in
   provenance; otherwise stale or mismatched parser output is rejected. The
   dedup key includes `defect_center`, so two candidates that differ only in
   that graph-feature field become separate (duplicate) DFT jobs. Retries are
   finite and cooldown-gated. Source is hard-coded to `SYNTHETIC`; widening it
   to VASP/ORCA is a deliberate, reviewed step.
   Define and test the remaining structure-equivalence and atom-mapping rules;
   the review-gated baseline and adversarial matrix are recorded in
   `docs/structure_equivalence_decision_table.md`. Do not assume
   `structure_id` alone proves geometric identity. The simulated
   workflow requires a validated, matching, target-bearing synthetic record
   before fine-tuning and tests failure, incomplete output, retries, duplicate
   records, and side-effect crash recovery. The full T10 gate above remains
   open until calibrated per-target uncertainty is implemented and approved.
4. **Optional downstream adapters:** `spinham_ml.export.spin_dynamics` provides
   versioned, dependency-free ordinary-frequency `H/h` value contracts: PyCCE
   in kHz and QuTiP in MHz. PyCCE supplies its own `2 pi` propagator factor;
   QuTiP callers must convert to angular frequency for matching inverse-time
   units. Tests preserve `xyz` ordering and reject unresolved or inconsistent
   isotopes, untagged batch atoms, partial atom data, unsupported terms, and
   incompatible spins. These are value exports only; neither a downstream
   Hamiltonian nor a PyCCE/QuTiP simulation has been executed or validated.
5. **Live calculation gate requiring external resources:** Before real Phase-1
   campaign calculations,
   obtain licensed/access-controlled VASP or ORCA and scheduler access,
   reviewed calculation settings and atom mapping, and at least two complete
   retained outputs from distinct releases of each backend used. Resolve the
   T3 real-format parser gate with expected-tensor tests. Validate submission,
   monitoring, recovery, provenance, parsing and append on explicitly
   authorized calculations, then validate calibration on independent held-out
   labels before enabling acquisition or retraining. Real DFT is not needed
   for offline development of steps 1-4; it is required during Phase 1 for the
   pilot/parser corpus, paired training labels, and a completed real-data
   Stage 1A/1B/1C model. T10 production active-learning submission remains a
   later, separately authorized capability.

Until Tier H approves the calibration/acquisition contract and the offline gate
passes, there is no production active-learning trigger. A real DFT output is
not automatically a valid training label merely because a job completed.

### Proposed calibration policy — user-accepted direction

A GPT-6.1 Terra policy subagent (user-confirmed) reviewed the current
uncertainty code. The user accepted the subsequent Claude Sonnet 5.5 fallback
review and recommendations. The remaining policy parameters and production
gates below are unresolved. Explicit policy-parameterized conformal calibration
plumbing is now implemented, but it is intentionally disconnected from job
submission and cannot become a production decision provider until those
parameters, held-out labels, and artifact integration gates are complete:

- Calibrate each canonical tensor target separately in its schema units,
  using an ensemble bound to the exact checkpoints and preprocessing metadata.
  A candidate method is split-conformal scaling of ensemble spread from
  held-out calibration labels. Global-tensor scores use Frobenius residual
  divided by Frobenius ensemble spread per record. For atomwise tasks, use
  the maximum valid-atom Frobenius residual/spread score per record. Quantile
  selection must use the finite-sample conformal rule at a predeclared coverage
  level, with explicit handling of insufficient samples and zero spread.
- This yields a norm bound, not independently calibrated components. Coverage
  relies on exchangeability and does not guarantee validity under distribution
  shift. Calibrate electronic hyperfine in its canonical convention; physical
  isotope bounds require known isotope metadata and scale by `abs(g_n)`.
  Derived scalars and principal-value targets require separate approved
  calibration rather than an implicit conversion.
- Separate structure-grouped training, calibration, threshold-selection, and
  final test splits. Select target-specific physical-unit thresholds only on
  the policy-selection split using a predeclared error tolerance or budget.
  Record split IDs, masks, checkpoint hashes, seeds, schema, units, isotope
  data if applicable, calibration parameters, thresholds, and code versions.
  Invalidate artifacts when their model or relevant conventions change.
- Missing calibration, nonfinite values, inadequate sample size, degenerate
  spread, unsupported domains or unknown required isotope metadata must fail
  closed. Ensemble agreement alone is not an out-of-domain detector.
- Independently verify per-target held-out coverage, uncertainty/error
  relationships, group leakage, physical units, permutation/batching
  invariance, mask and isotope handling, and artifact mismatch rejection.
  Report sample counts, uncertainty intervals, and unsupported strata.

**Owner/Tier H decisions before implementation:** coverage and minimum sample
size, error tolerances or acquisition budgets, accepted atom-count/domain
stratification, whether norm bounds are sufficient, and an approved
out-of-domain support test. Require independent Tier H/R review before a
production trigger is enabled.

#### Tier H/R review of the proposal (Claude Sonnet 5.5)

Reviewer: Claude Sonnet 5.5, a Tier H *fallback* model from a different family
than the GPT-6.1 Terra author. The user accepted this review and its
recommendations without a further preferred-model review. Apply the amendments
below, subject to the correction to the guarantee in item 3 and the unresolved
owner decisions. The production trigger remains blocked.

Sound as proposed: per-target calibration in schema units; split-conformal
scaling of a normalized residual (finite-sample quantile gives marginal
coverage under exchangeability); Frobenius reduction rather than treating
tensor components as independent; scaling physical hyperfine bounds by
`abs(g_n)`; refusing to calibrate derived `D`/`E`, `Q_scalar`, and
principal-value targets implicitly.

Required amendments:

1. **Do not drop degenerate-spread calibration records.** Failing closed on
   zero ensemble spread *at calibration time* removes the hardest cases and
   voids the conformal guarantee. Keep them by flooring the spread
   (`s' = sqrt(s^2 + eps^2)`, `eps` fixed in physical units before looking at
   test data). Fail closed only at *inference* time for missing/invalid
   calibration. This matters because T8 ensembles have ~4 members (3 degrees of
   freedom), so spread is noisy and often tiny.
2. **Define the spread.** `s = sqrt(sum of per-component sample variances)`
   (ddof=1, as in T9 `_ensemble_moments`), member count bound into the artifact.
3. **State the actual guarantee.** Let `b(x) = q * s'(x)` be the calibrated
   norm bound and let `tau` be a fixed error tolerance. If the bound has
   marginal coverage `P(error <= b) >= 1 - alpha`, then
   `P(error > tau and b <= tau) <= alpha`. This bounds the joint probability of
   a missed above-tolerance error across the exchangeable population, not the
   conditional missed fraction among above-tolerance errors. It does not imply
   conditional coverage for selected records. `tau` should be an owner-chosen
   scientific tolerance; the policy-selection split may estimate trigger rates.
4. **Acquired labels must never enter calibration, threshold, or test
   splits.** They are selected by uncertainty and are not exchangeable. They go
   to training only. The calibration set must also be disjoint from any
   early-stopping/checkpoint-selection data. Every fine-tune changes the model
   and invalidates the artifact, so recalibrate on the frozen held-out set after
   each fine-tune.
5. **Calibrate against the target label distribution.** Open-database labels
   (QPOD/ADAQ/JARVIS) use different functionals/conventions than hybrid VASP/
   ORCA. Calibration labels must be high-fidelity paired labels from the same
   population as acquisition targets; the bound is a bound on error versus
   hybrid DFT, not versus experiment. Real labels suitable for this purpose have
   not yet been established in the project; the T3 real-format parser gate
   remains open. Synthetic data can exercise calibration plumbing meanwhile.
6. **Atomwise tasks need a floor and stratification.** Per-atom score ratios on
   near-zero far-field tensors are unstable; use the floored spread. A maximum
   over atoms grows with atom count, so calibrate within atom-count bins (or
   with a per-atom score and a stated record-level rule). Coverage applies to
   labelled atoms only; partial per-atom masks are not missing-at-random, so the
   bound must not be extrapolated to unlabelled atoms.
7. **Separate calibrators by mode.** Geometry-only and prior-assisted inference
   have different error distributions and need separate calibration keys.
8. **Resolve the fail-closed ambiguity.** The proposal's "no trigger" for
   unsupported domains would block acquisition for exactly the Phase 2 cases
   (novel hosts/complexes, AIMD snapshots) where calibration is least valid.
   Use three outcomes: calibrated-accept, calibrated-trigger, and
   *uncalibrated -> human review* (never a silent drop and never an automatic
   launch unless the owner explicitly approves). The OOD support test remains an
   owner decision.
9. **Document norm conventions.** The spin-strain Frobenius norm is taken over
   the Cartesian `(3,3,3,3)` tensor, not Voigt/engineering coefficients.

Practical defaults to propose to the owner (not decisions): alpha = 0.1
(90 % coverage); require at least a few hundred grouped calibration records per
stratum for stable quantiles, with the finite-sample minimum
`ceil(1/alpha) - 1` only as a hard floor.

## T11 — End-to-end integration and final review

**Agent tier:** M integrates; H/R verify.

Provide:

- Synthetic dataset generator for end-to-end CPU tests.
- A command-line dry-run pipeline:
  `structure -> graph -> optional prior -> model -> prediction -> export`.
- A short real/synthetic training example.
- README installation and dependency-group instructions.
- Reproducible report of test coverage and known limitations.
- Model/config/schema compatibility table.
- License and data-provenance notes for ingested datasets.

Final acceptance:

1. Package installs and imports in a clean CPU environment.
2. Unit and smoke tests pass without external DFT/network access.
3. Tensors and MolSpin quantities match analytical physics tests.
4. Mandatory rotation/permutation/translation tests pass at the agreed
   tolerance.
5. VASP and ORCA unit conversion tests are backed by stored parser fixtures.
6. Geometry-only and prior-assisted inference both pass.
7. A checkpoint can be resumed and exported reproducibly.
8. No external DFT jobs, network calls, or expensive GPU assumptions occur in
   the standard test suite.
9. All unresolved scientific assumptions are in release notes, not hidden as
   untracked TODOs.
10. The delivered Phase-1 model has been trained and evaluated on the reviewed
    real coarse-DFT/prior and paired high-fidelity supercell corpus. Passing
    only synthetic CPU smoke tests is necessary but insufficient.

## 7. Scientific Claims That Require Validation Before Coding

Agents must not treat every numerical value in the PDF as authoritative:

1. VASP hyperfine output semantics, especially core-polarization summation and
   the exact isotope-independent conversion.
2. VASP and ORCA EFG sign/unit conventions.
3. ZFS sign and the spin-Hamiltonian normalization used by MolSpin.
4. MolSpin syntax and scalar quadrupole conventions.
5. Irrep mapping for general unsymmetric hyperfine and constrained rank-4
   spin-strain tensors.
6. Converting bulk elasticity tensors into spin-strain labels, which is not
   supported by a generic physical mapping.
7. The 6 × 6 spin-strain Voigt representation and engineering-shear factors.
8. Dataset availability/licensing and programmatic access details, which may
   differ from the PDF snapshot.

Tier H must validate each applicable item against source-format fixtures,
official software documentation, or an independently derived reference before
marking the related task complete.

## 8. Testing and CI Strategy

Use separate test groups:

- `unit`: no network, DFT, or GPU.
- `model`: e3nn/PyTorch CPU smoke and equivariance tests.
- `integration`: local parser fixtures and HDF5/training smoke.
- `live`: manually invoked source download or DFT checks; excluded by default.

Minimum automated tests:

- `test_schema.py`
- `test_physics.py`
- `test_graph_builder.py`
- `test_dft_backends.py`
- `test_open_ingestors.py`
- `test_equivariance.py`
- `test_tensor_heads.py`
- `test_losses.py`
- `test_inference.py`
- `test_molspin_adapter.py`

CI should run lint/type checks plus CPU tests. GPU tests are optional until model
size and CUDA assumptions are established.

## 9. Recommended Agent Assignment

| Work package | Implementing tier | Required reviewer |
| --- | --- | --- |
| T0 environment audit | M | M/R |
| T1 scaffold/schema | L + M | H |
| T2 physics | H | R/H |
| T3 DFT backends | M + H | R/H |
| T4 storage/dataset | M | M/R |
| T5 graph/embeddings | M | H |
| T6 equivariant model | H | R/H |
| T7 ingestors | M | H/R |
| T8 losses/training | H | R/H |
| T9 inference/export | M | H/R |
| T10 active learning | M + H | R/H |
| T11 integration | M | H + R |

## 10. First Agent Prompt

Use the following as the initial prompt for the next coding agent:

> Work in the current repository and read `AI_AGENT_IMPLEMENTATION_PLAN.md`
> before editing. Execute only T0 and T1. Act as Tier M, using Tier L-style
> changes for mechanical scaffolding only. Inspect the empty/current repository
> state, choose a conservative Python packaging strategy, implement the
> versioned canonical schema, and add focused schema tests. Do not implement
> the model or DFT parsers. Record unresolved scientific decisions rather than
> guessing. Leave the required handoff and specify that the T1 schema requires
> Tier H approval before T2-T5 consume it.

