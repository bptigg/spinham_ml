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
