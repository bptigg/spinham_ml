# spinham_ml

`spinham_ml` is an in-progress Python package for predicting hybrid-DFT-quality
solid-state defect spin-Hamiltonian quantities from atomic structures and
optional low-fidelity DFT priors.

For current ground-truth status, see [HANDOFFS.md](HANDOFFS.md); it links to
the preserved chronological history in [HANDOFFS_OLD.md](HANDOFFS_OLD.md).
The actionable, dependency-ordered queue is
[docs/next_steps.md](docs/next_steps.md), with policy boundaries in
[docs/course_of_action.md](docs/course_of_action.md). The older
[PHASE1_NEXT_STEPS.md](PHASE1_NEXT_STEPS.md) and
[OFFLINE_SAFE_WORK_PLAN.md](OFFLINE_SAFE_WORK_PLAN.md) are historical plans,
not the current task queue.

Scientific and production references:

- [DFT-PROTOCOL-DECISION-v0.3](docs/backend_protocol_decision.md) — the
  binding offline Tier M scope and evidence boundaries
- [DFT Software Comparison & Scientific Reference](docs/dft_comparison.md)
- [Production Pipeline, Backend Rules, & Active-Learning
  Specification](docs/pipeline_spec.md)

The offline software path is tested, but the scientific Phase-1 model and
production DFT gates are not complete. A retained QE 7.6 / GIPAW 7.6 run
demonstrates non-production executable interchange for one C/N smoke case
only ([evidence](evidence/gp02-c-n-smoke/EVIDENCE_SUMMARY.md)); it does not
validate tensor accuracy, convergence, UPF-set quality, or a production route.

This implementation covers T0/T1, T2 physics, the T3 integration scaffold, and
T4-T9 data, graph, model, training, inference, and open-database ingestion
plumbing from
`AI_AGENT_IMPLEMENTATION_PLAN.md`:

- a versioned canonical `SpinHamRecord`
- strict structural and tensor-shape validation
- per-target and per-atom availability masks
- explicit array-unit metadata
- stable source/fidelity enums and deterministic record IDs
- atomic HDF5 round trips
- source-independent ZFS, EFG, hyperfine scaling, Voigt, and spin-strain
  tensor primitives
- strict VASP/ORCA preparation and fixture-conditioned parsing
- deterministic periodic cluster carving, defect recipes, and six-mode Voigt
  strain generation
- atomic, versioned multi-record HDF5 storage and metadata queries
- leakage-safe train/validation/test split manifests
- PyG-compatible variable-atom datasets, dense availability masks, and
  versioned canonical caches
- periodic and cluster radius graphs with image-aware edge shifts
- host-agnostic continuous atom descriptors and trainable atom embeddings
- multi-fidelity O(3)-equivariant message passing and constrained tensor heads
- offline-first QPOD, ADAQ, and JARVIS-EFG ingestion with explicit provenance,
  source units, partial atom masks, and duplicate detection
- masked, record-balanced multi-task losses, train-only target normalization,
  physical metrics, deterministic curriculum training, checkpoints, and
  independent-seed ensemble calibration
- strict checkpoint-bundle inference, uncalibrated ensemble variance, isotope
  scaling, reproducible JSON/HDF5 artifacts, MolSpin-compatible value export,
  and versioned PyCCE/QuTiP value contracts
- preliminary Phase 2 geometry-provider contracts and an offline adapter for
  existing defect recipes
- a seeded synthetic corpus and manifest for the offline end-to-end software
  path; its values are never scientific calibration data

## Phase 2 status

`spinham_ml.data.DeNovoComplexGenerator` and `AIMDRattler` are provider
interfaces, not implementations of novel-defect discovery or AIMD.
`RecipeComplexGenerator` adapts the existing explicit substitution/vacancy
recipes to the generator interface and produces `StructureData`, not training
labels. It requires no DFT executable.

`spinham_ml.inference.active_learning.ActiveLearningOrchestrator` provides an
offline-only SQLite job lifecycle. Callers explicitly supply simulated
decisions and executors; the workflow neither calculates calibrated
uncertainties nor authorizes real submissions. It validates synthetic
high-fidelity target records before appending them to a `RecordStore` and
allows fine-tuning only after a new append.

Deduplication covers exact ordered geometries and target, including cell,
defect center, charge, and spin, but not translated, rotated, permuted, or
otherwise equivalent structures. The SQLite database and HDF5 store require a
single writer. Simulated submission and fine-tuning providers must be
idempotent for each job and attempt, including after a crash. See
[tests/test_active_learning.py](tests/test_active_learning.py) for a complete
mocked lifecycle. Parsed records must bind to the exact job ID and attempt
through provenance before they can become labels.

Lifecycle stores expose bounded local operator commands:

```bash
spinham-ml job-store-inspect --job-store jobs.sqlite \
  --record-store records.h5 --limit 100
spinham-ml job-store-recover --job-store jobs.sqlite \
  --record-store records.h5 --limit 100
```

Retries are finite and cooldown-gated. The store records transition reasons,
component fingerprints, and visibly synthetic provider provenance. Concurrent
writers are rejected rather than silently coordinated; recovery verifies local
side effects and reports unknown external state without submitting another job.
Opening a migration target with a version-2 marker fails closed if either the
`jobs` or `job_transitions` table is missing, rather than replacing persisted
state with an empty table.

Version-1 job stores are migrated without attempting to reconstruct fingerprints
that the old schema did not preserve. Every unavailable component receives the
`migrated-v1-unavailable` sentinel, so normal planning, submission, parsing, and
fine-tuning reject fingerprint mismatches rather than resume a job under an
unverified configuration. This is intentional: operators must inspect the
migrated jobs and keep an external record of which provider/configuration is
authoritative. Use `job-store-recover` only to reconcile local HDF5 append
side effects. To continue the same calculation, preserve the migrated database
and HDF5 file as an audit archive, then explicitly create a new job store with
new record-store and current-configuration paths. Do not edit sentinel
fingerprints in SQLite or point normal lifecycle operations at the migrated
store.

PyCCE and QuTiP adapters export versioned numerical values without importing
either optional package. Both expose ordinary-frequency `H/h` tensors in
row-major `xyz` order: PyCCE uses kHz and QuTiP uses MHz. PyCCE applies `2 pi`
during propagation; QuTiP callers must apply `2 pi` themselves when the solver
uses angular frequencies. Partial isotope/atom data, inconsistent isotope
identity, and unsupported terms fail closed. These contracts distinguish value
export from a runnable simulation: no PyCCE or QuTiP simulation is constructed
or executed.

Active-learning calibration plumbing is implemented, but it is intentionally
isolated from job submission.
Existing ensemble variance is uncalibrated and must not be used as an
acquisition threshold. The remaining offline steps and separate live-DFT
prerequisites are documented in
[AI_AGENT_IMPLEMENTATION_PLAN.md](AI_AGENT_IMPLEMENTATION_PLAN.md#t10-execution-path-without-dft-software).

`NormConformalCalibration` provides isolated calibration plumbing for the
reviewed Frobenius-norm approach. It requires explicit coverage, spread floor,
minimum-sample, frozen-corpus identifier and fingerprint, defect-family
identifier, model fingerprint, mode, unit, and reduction inputs rather than
choosing defaults. Duplicate
families are rejected, and calibration artifacts retain both raw sample and
independent-family counts. Multi-target marginal decisions can be combined
with a fail-closed Bonferroni bound through `combine_calibration_decisions`.
It can return calibrated accept/trigger decisions or `human_review` for
unsupported strata. Calibrated dry-run adapters also return `human_review`
with explicit failure context for stale, unknown-version, incomplete,
unapproved, mismatched, or missing-stratum artifacts. Artifact JSON is
validated without coercing booleans, strings, or malformed collections into
apparently valid scientific metadata. The supplied
`generate_synthetic_calibration_populations` helper creates reproducible,
disjoint independent-family fixtures for software-plumbing tests only. None of
these paths is connected to the job orchestrator or production DFT submission.

The editable
[calibration policy questionnaire](configs/calibration_policy_questionnaire.yaml)
and the supplied
[Phase-1 conformal calibration policy study](docs/Spinhamml%20Conformal%20Calibration%20Policy%20Study.md),
plus the
[Tier H calibration-policy review](docs/calibration_policy_tier_h_review.md),
contain policy decisions and review findings. Copy or edit the questionnaire
without code changes, then use `load_calibration_policy` for one target/mode or
`unanswered_calibration_questions` to list every remaining answer. Questionnaire
version 2 adds a `policy_contract` (frozen corpus, family identity, OOD grammar,
joint-decision rule), per-target `data_contract` sections (ZFS label source,
isotope routing, EFG/spin-strain fixture checks), and per-mode
`stratum_dimensions`, structured `ood_rule`, and `heldout_validation` fields.
All remain unanswered Tier H decisions; the loader validates the structured
rule (including `missing_data_behavior: human_review`) and folds every answer
into the policy fingerprint. The default
file deliberately stays at `review_status: awaiting_tier_h`; a usable policy
cannot be loaded until that value is explicitly changed to `approved`.

To inspect edit points from the command line:

```bash
spinham-ml calibration-policy --config configs/calibration_policy_questionnaire.yaml
```

It exits nonzero while questions remain and prints every YAML `value` path
that still needs an answer.

## Installation

Python 3.10 through 3.14 is the documented CI-tested range. The base
installation is CPU-safe and does not require PyTorch, VASP, ORCA, or network
access.

```bash
python -m pip install -e .
python -m pip install -e '.[dev]'
```

The optional dependency groups are intentionally separated:

- `ml`: PyTorch, torch-geometric, and e3nn
- `dft`: ASE and pymatgen for periodic structure workflows
- `dev`: pytest and lint tooling

Before installing optional external tooling, run the read-only dependency audit:

```bash
spinham-ml doctor
# or, directly from a source checkout in a bare base environment:
python scripts/bootstrap_dependencies.py --check
```

The audit does not modify the environment or load HPC modules. Open-source
Python/data installation requires an explicit `--install` flag on the direct
script; licensed and system-compiled DFT software is always manual. See the
[external dependency bootstrap guide](docs/spinham_ml%20External%20Dependency%20Bootstrap%20%26%20Installation%20Guide.md)
for all flags, report formats, and operator instructions.

## Basic usage

```python
import numpy as np

from spinham_ml import (
    Fidelity,
    Source,
    SpinHamRecord,
    make_record_id,
)

record = SpinHamRecord(
    record_id=make_record_id(
        structure_id="example-001",
        source=Source.SYNTHETIC,
        fidelity=Fidelity.HIGH,
    ),
    structure_id="example-001",
    source=Source.SYNTHETIC,
    fidelity=Fidelity.HIGH,
    is_periodic=False,
    atomic_numbers=np.array([6], dtype=np.int64),
    positions=np.zeros((1, 3)),
    cell=None,
    charge=0,
    spin_multiplicity=1,
    defect_center=np.zeros(3),
)
```

To generate the compact reproducible corpus used by the offline path:

```python
from spinham_ml.data import (
    generate_synthetic_corpus,
    write_synthetic_manifest,
)

corpus = generate_synthetic_corpus()
write_synthetic_manifest(corpus, "synthetic-manifest.json")
```

The default seed is fixed. The manifest records the corpus and per-record
fingerprints, and every record and artifact explicitly identifies itself as
synthetic software-validation data.

## Schema conventions

- Cartesian positions, cell vectors, and defect centers use Angstrom.
- Cell vectors are stored row-wise: `cell[i]` is lattice vector `i`.
- Periodic records require a finite, nonsingular 3 x 3 cell.
- Non-periodic cluster records require `cell=None`.
- Bulk pretraining records may use `defect_center=None`. Dataset examples mark
  this explicitly with `available_defect_center`; graph defect offsets are zero
  placeholders behind that mask.
- ZFS and EFG targets must be symmetric and traceless.
- Spin-strain tensors must be symmetric in each tensor pair and traceless over
  the first pair.
- Labels marked available by a global mask must be present. Full hyperfine
  tensors, hyperfine eigenvalues, and EFG records additionally use per-atom
  masks for partial labels.
- Hyperfine principal eigenvalues are a separate `(N, 3)` target and are never
  zero-padded into synthetic full matrices. They use the same MHz unit as full
  hyperfine tensors.

Tier H reviewed and approved the schema-level tensor conventions and units.
Source-specific numerical conversions remain gated on representative output
fixtures and authoritative software references.

## Physics primitives

`spinham_ml.physics` provides source-independent operations on the canonical
tensor units:

- ZFS extraction selects the eigenvalue with the largest absolute magnitude
  for z; near ties prefer the larger eigenvalue. The remaining eigenvalues are
  ordered so `E >= 0`.
- EFG principal values satisfy `|Vzz| >= |Vyy| >= |Vxx|`. The x/y order makes
  `eta = (Vxx - Vyy) / Vzz` non-negative; eta is `None` for a zero tensor.
- Tensorial Voigt order is `xx, yy, zz, yz, xz, xy`; the separate engineering
  strain conversion doubles the three shear components. The rank-4 coefficient
  matrix contracts with engineering strain components. Rank-4 mapping enforces
  pair symmetries and first-pair trace, but not major pair-exchange symmetry.
  Full spin-strain contraction operates on the rank-4 tensor.
- Electronic hyperfine `A_tilde` is stored in MHz and isotope scaling applies
  `A = g_n A_tilde`. The quadrupole scalar
  helper implements the approved project expression `e Q Vzz / h`, with Q in
  millibarns and output in MHz.
- MolSpin conversion helpers map MHz tensors to angular-frequency rad/ns
  using `2 pi * 1e-3`. The nuclear quadrupole tensor is
  `e Q V / (2 I (2I - 1) h)` and requires `I >= 1`; quadrupole scalar
  outputs remain project-level summaries rather than MolSpin input syntax.
- VASP and ORCA unit helpers implement approved `LHYPERFINE`, `LEFG`, and
  `%eprnmr` conversion constants for subsequent parser integration.

The bundled [isotope configuration](configs/isotopes.yaml) contains the
approved Phase-1 set and cites IAEA INDC(NDS)-0658 (2014) and
INDC(NDS)-0794 (2019). The 67Zn quadrupole value uses the later
INDC(NDS)-0833 recommendation (`+122(10) mb`) rather than the older
INDC(NDS)-0658 value. Loader validation requires complete, internally
consistent, cited values. VASP and ORCA parsers currently support representative
golden layouts and the approved conversion constants; real-version coverage is
still conditional.

## DFT backends

`spinham_ml.dft_backends` provides a common `StructureData` contract, strict
registry registration, VASP/ORCA/QE preparation, and parser-to-`SpinHamRecord`
normalization. Under
[DFT-PROTOCOL-DECISION-v0.3](docs/backend_protocol_decision.md), **implemented**
means fixture-conditioned parser implementation, never production support.
VASP hyperfine/EFG and ORCA EFG have that evidence level only. VASP is deferred.
VASP ZFS, ORCA hyperfine, and ORCA ZFS remain unsupported.

QE is the primary periodic route. The retained GP-02 smoke run shows that the
pinned site `pw.x` and separately built `gipaw.x` can exchange save data for
that C/N case; its evidence is explicitly non-production. QE target
capabilities remain `prepared_unsupported`: no independent expected tensor,
convergence study, approved QE-04 protocol, or GP-07 reconstruction validation
exists, and the external UPF directory is partial rather than an approved
profile. PyZFS availability depends on the Python environment, and its
version/interface and independent `D_SS` evidence remain open. QE preparation
records execution as blocked and its presets as non-production scaffolding.
Requested targets must produce at least one eligible source atom, parser
failures identify the file/block, and invalid charged VASP requests require an
explicit `NELECT` setting.

These are limitations of the current backend implementation, not of VASP or
ORCA. VASP provides hyperfine (`LHYPERFINE`), EFG (`LEFG`), and a spin-spin ZFS
tensor (`LDMATRIX`); ORCA provides hyperfine, EFG, and ZFS through `%eprnmr`.
VASP `LDMATRIX` is specifically the collinear spin-spin contribution and has
documented incompatibility with noncollinear magnetic calculations. The missing
VASP-ZFS and ORCA-ZFS/hyperfine combinations still require input generation,
output parsing, convention review, and real-output validation here.

Official references: [VASP
`LDMATRIX`](https://vasp.at/wiki/index.php/LDMATRIX), [VASP
`LHYPERFINE`](https://vasp.at/wiki/index.php/LHYPERFINE), [VASP
`LEFG`](https://vasp.at/wiki/index.php/LEFG), and [ORCA EPR
parameters](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/epr.html).

Periodic ORCA cluster carving uses a minimum-image search for skewed cells,
records output-to-source mappings, and caps detected severed bonds.
`spinham_ml.data` enumerates deterministic single/multi-site defect recipes,
nearby dopants, charge/spin states, and all six engineering-shear Voigt modes.

The retained VASP and ORCA outputs are representative conversion fixtures.
Production parsing remains gated on complete retained outputs, independent
expected tensors, Tier R acceptance, and the open owner data slots in v0.3:
backend builds, QE-01 UPFs, QE-04 settings, TR-06 regimes, TM-11 strain data,
and UN-03 unit/sign evidence.

## HDF5 datasets

`spinham_ml.data.RecordStore` stores canonical schema-v2 records in one
versioned HDF5 file. Single-record and batch appends are copy-on-write: a
temporary database is validated and flushed before an atomic replacement, so a
failed append cannot partially overwrite the existing file.

```python
from spinham_ml.data import RecordStore, SpinHamDataset

store = RecordStore("records.h5")
store.extend(records, group_by="group_id")
dataset = SpinHamDataset(
    store,
    cache_dir="processed-cache",
    cache_version=1,
)
```

Split manifests assign complete groups exactly once. The default
`structure_id` grouping prevents low/high-fidelity, strain, and other sibling
records with the same structure identifier from leaking across sets; use
`group_id` or a `provenance.<key>` selector when a broader calculation-family
definition is required. Dataset examples retain explicit global and per-atom
availability masks, use dense zero placeholders behind those masks, and convert
to the configured tensor dtype only at the model boundary. The cache always
remains canonical schema-v2 HDF5 with float64 arrays.

## Graphs and atom embeddings

`SpinHamDataset(graph_config=GraphConfig(...))` adds graph fields directly to
the T4 dataset contract, and both custom mapping collation and PyG collation
offset edge indices across variable-atom batches. The graph convention is:

- `edge_index = [source, target]`.
- `positions[source] + edge_shift @ cell - positions[target]` is the edge
  displacement into the target atom's frame.
- Cell vectors remain row-wise, and image enumeration works for skew cells.
- Self-image periodic edges are disabled by default.
- `max_neighbors` is a soft cap: all neighbors tied at the boundary distance
  are retained so truncation cannot discard one species by atom index.
- Defect-center information is represented only by invariant node-local
  nearest-image offsets and distances, not raw global coordinates.

`AtomicEmbedding` combines a learned atomic-number embedding with normalized
period, group, valence, covalent-radius, electronegativity, and optional
low-fidelity magnetic-moment features. A separate descriptor-validity channel
distinguishes tabulated chemical values from periodic-trend estimates for
elements outside the initial Phase-1 table.

## Equivariant model

`SpinHamPredictor` consumes graph examples from
`SpinHamDataset(graph_config=GraphConfig(...))`. It uses three configurable
tensor-product interactions by default, radial Bessel functions, scalar
attention over defect-local node features, and one record-level modality-dropout
decision for low-fidelity tensors and magnetic moments. Passing
`geometry_only=True` suppresses every prior in a batch.

Cartesian priors are decomposed into O(3) irreps before projection into the
hidden feature space and are also available as residual corrections at the
heads. ZFS and EFG are symmetric-traceless `2e` outputs; hyperfine uses
`0e + 1e + 2e`. The schema spin-strain constraint is not major-symmetric:
first-pair tracelessness and pair symmetries leave 30 Cartesian components.
The head therefore uses the exact `2e x (0e + 2e)` product decomposition,
including the even `1e` and `3e` sectors, rather than the 21-dimensional
major-symmetric expression in the research PDF.

The bundled Phase-1 model defaults are in
[configs/phase1_default.yaml](configs/phase1_default.yaml).

## Training

`spinham_ml.training` keeps target scales separate from model weights. Call
`TargetScales.fit` (or `SpinHamTrainer.fit_scales`) with training batches only;
scales are stored with checkpoints and are re-applied to low-fidelity priors
before their hidden-space projection. Losses use masked Huber errors normalized
by task scale and reduce node-local labels per atom, per record, and then across
records so an atom-rich task cannot dominate a record-global task.

Stage 1A uses geometry-only batches. Stage 1B retains paired low/high records
with configured record-level modality dropout, and Stage 1C trains independent
checkpoint seeds. When a low-fidelity prior is retained, residual tasks compare
the explicit delta; otherwise they fall back to full absolute-target
supervision, so Stage 1A and dropout records are never silently untrained.
Checkpoints are atomically written and include strict schema, model, optimizer,
loss, scaler, curriculum, RNG, and target-scale state.

Validation reports unnormalized physical-unit MAE/RMSE, Frobenius error, and
ZFS `D`/`E`, grouped by source, host, and fidelity. EFG `Q_scalar` metrics are
reported when per-node `quadrupole_moment_mb` metadata is attached to the
batch; otherwise the output explicitly marks `Q_scalar` unavailable rather
than fabricating isotope data. Ensemble evaluation reports ensemble mean,
variance, MAE/RMSE, Gaussian negative log likelihood, interval coverage, and
calibration error.

QPOD principal hyperfine values remain a separate auxiliary target. They are
not compared with the model's nuclear-decoupled full hyperfine head unless a
caller explicitly supplies a convention-matched prediction and
`hyperfine_convention` metadata. Current QPOD fixtures use physical values, so
they remain unsupervised for this head until isotope/mass-number identity is
available.

## Inference and export

`spinham_ml.inference.InferencePredictor` validates checkpoint version,
schema, model configuration, training loss contract, and target scales before
loading one or more ensemble members. Stage 1A defaults to geometry-only
inference; callers can explicitly request geometry-only mode or retain
available low-fidelity priors. Results include canonical tensors and units,
member predictions, ensemble variance, and isotope-resolved physical
hyperfine/quadrupole values. Ensemble spread remains explicitly marked as
uncalibrated.

```bash
spinham-ml predict \
  --config configs/phase1_default.yaml \
  --checkpoint checkpoints/final.pt \
  --record-store records.h5 \
  --record-id shmr_... \
  --isotope-mass-numbers isotopes.json \
  --artifact prediction.json \
  --molspin molspin-values.msd
```

`--checkpoint` can be repeated for an ensemble. JSON and HDF5 artifacts and the
MolSpin-compatible value output are written atomically. Isotope entries are
kept in atom order; unknown or missing mass numbers remain explicitly
unavailable and are never zero-filled as if physically known. The MolSpin value
contract follows the upstream `big_merge-1` examples and quadratic-spin test at
commit `c287e6ae2af8950f9ead6d197e9c9d087a7c8c94`; the output is not required
to be a complete runnable `.msd` simulation.

For an offline, side-effect-free end-to-end check, `dry-run` can select a record
from the deterministic WP1 synthetic corpus and write immutable prediction,
decision, and input/output-hash artifacts:

```bash
spinham-ml dry-run \
  --config configs/phase1_default.yaml \
  --checkpoint checkpoints/member-1.pt \
  --checkpoint checkpoints/member-2.pt \
  --synthetic \
  --synthetic-index 0 \
  --geometry-only \
  --isotope-mass-numbers isotopes.json \
  --molspin \
  --output-dir artifacts/wp2-run-001
sha256sum artifacts/wp2-run-001/prediction.json \
  artifacts/wp2-run-001/prediction.msd \
  artifacts/wp2-run-001/decision.json
```

The command never reads a network, starts DFT or a scheduler, writes a job
store, fine-tunes, or overwrites an existing output directory artifact. Without
calibration arguments its decision status is always `uncalibrated`. A
calibrated decision additionally requires every repeated
`--calibration-artifact`, an explicitly approved `--calibration-policy`,
matching corpus identity/fingerprint, a stratum, and exact model, mode, task,
and unit compatibility. Unsupported or mismatched calibration is rejected
as `human_review` with structured failure context rather than converted into a
production plan. The output `manifest.json`
records SHA-256 fingerprints for the model inputs, record, prediction,
decision, and optional MolSpin values; use a new output directory for each
repeat run. `dry_run_model_fingerprint(checkpoints, config)` exposes the exact
model/config identity that an offline calibration artifact must bind.

## Open-database ingestion

`spinham_ml.data` provides `ingest_qpod`, `ingest_adaq`, and
`ingest_jarvis_efg`. The base implementation is offline-first and consumes
cached fixtures rather than contacting external services. QPOD uses the ASE
SQLite `systems` table without importing ASE; ADAQ access is isolated behind
the `ADAQAdapter` protocol; JARVIS-EFG JSON records must carry explicit,
supported EFG unit metadata. Labeled hyperfine inputs must also declare
whether they are physical/source values or already nuclear-decoupled.

Each ingestor records source-record identity, method, fidelity basis, raw
location, and source-label limitations in canonical provenance. Per-atom
targets preserve unavailable labels behind explicit masks. QPOD hyperfine
principal eigenvalues remain an independent masked task because source records
do not provide full tensors or eigenvector orientation. Materials Project
ingestion is deliberately unsupported until an offline fixture and reviewed
EFG/elasticity-to-target mapping are available.

## Tests

```bash
pytest -m "unit"
pytest -m "model"
pytest -m "integration"
pytest -m "synthetic_plumbing"
```

Standard tests are CPU-only, do not contact a network, and never launch VASP or
ORCA. `live` tests are opt-in and excluded from the required offline CI gate.
Persisted-format versions, supported Python/dependency combinations, clean
package installation, and resource expectations are documented in
[the compatibility matrix](docs/compatibility.md).

## Release provenance and limitations

See [provenance and limitations](docs/provenance_and_limitations.md) for the
release-facing inventory of package, isotope, open-data, parser-fixture, host,
and downstream-interface licensing and evidence. The offline package does not
include production DFT outputs, a real-data trained model, approved
calibration, or executed downstream spin-dynamics simulations.
