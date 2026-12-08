# Unified DFT Resolution, QE Ecosystem, and Backend Routing Policy

> **Status:** Converted from the supplied PDF as a design proposal. Its
> numerical values, software claims, backend routes, and scientific procedures
> have not thereby been approved or independently validated. Current
> implementation status and blockers are recorded in
> [the course of action](course_of_action.md). Treat each production-relevant
> item as a candidate for the versioned Tier H/project-owner backend decision;
> tests or this document alone do not establish production support.

**Source:** [Unified DFT Setup-Add-On Orchestration and Backend Routing Specification.pdf](Unified%20DFT%20Setup-Add-On%20Orchestration%20and%20Backend%20Routing%20Specification.pdf)

This document transcribes the source specification's intended operational
reference for executable discovery, Quantum ESPRESSO pseudopotentials and
companion add-ons (PyZFS and QE-GIPAW), VASP/QE/ORCA routing, external datasets,
and canonical units. The source proposes that these rules govern a future
orchestrator, parsers, physics converters, and site configuration. The paths
and contracts below describe proposed interfaces, not necessarily files or
capabilities that currently exist.

## 1. DFT executable and module discovery

The source reports Quantum ESPRESSO 7.6 and ORCA 6.0.1/6.1.1 modulefiles under
`/shared/modulefiles/qc_software`, with VASP absent from that module tree. It
proposes resolving each executable in this strict precedence order:

| Priority | Mechanism | Proposed inputs and behavior |
| --- | --- | --- |
| 1 (highest) | Explicit binary path | `--vasp-bin /path/to/vasp_std`, `--qe-bin /opt/qe-7.6/bin/pw.x`, or `--orca-bin /shared/orca/6.1.1/orca`. Overrides other sources for a specific executable. |
| 2 | Installation/prefix directory | `--vasp-home`, `--qe-home`, or `--orca-home`. Resolve expected sibling executables, e.g. `pw.x`/`gipaw.x`, `orca`/`orca_crystalprep`, or `vasp_std`/`vasp_gam`. |
| 3 | Persistent site profile | `configs/dft_backends.yaml` fields such as `bin_path`, `home_dir`, `module_name`, `pseudo_dir`, and `pyzfs_bin`. |
| 4 | Environment variables | Proposed names: `VASP_BIN`, `VASP_HOME`, `QE_BIN`, `QE_HOME`, `ESPRESSO_PSEUDO`, `ORCA_BIN`, and `ORCA_DIR`. |
| 5 | Optional Linux environment module | Examples include `--qe-module quantum-espresso/7.6/...` and `--orca-module orca/6.1.1_openmpi`; load only when configured for a module-enabled environment. |
| 6 (lowest) | Ambient `PATH` | `shutil.which("vasp_std")`, `shutil.which("pw.x")`, or `shutil.which("orca")`, e.g. when a parent job already loaded a module. |

### Pre-flight and failure contract

Before launching a calculation, verify that the resolved path is a file and
executable (`os.path.isfile(path)` and `os.access(path, os.X_OK)`). The source
requires retaining VASP support through explicit paths even when VASP is not
available as a local module. If resolution fails, it proposes a structured
`BackendNotFoundError` for VASP that lists the locations checked and suggests
Quantum ESPRESSO as an alternative.

### Proposed typed resolver

The source proposes representing each backend with:

```python
bin_path: Path | None
home_dir: Path | None
module_name: str | None
env_prefix: str
supports_periodic: bool
supports_bulk_stress: bool
supports_soc_zfs: bool
```

The resolution order, checking behavior, and error reporting should be
deterministic and unit-testable without access to live HPC modules.

## 2. Quantum ESPRESSO assets and companion add-ons

The source distinguishes the standard QE plane-wave executable (`pw.x`),
external UPF pseudopotential files, and companion tools. It proposes the
following setup and technical constraints:

| Component | Acquisition/configuration described by the source | Proposed role and constraint |
| --- | --- | --- |
| Solid-state UPF libraries (SSSP, PSlibrary, PseudoDojo, GBRV) | Acquire once per site; e.g. install SSSP with `aiida-pseudo install sssp` or download an archive into `pseudo_dir`. | Map each element to a filename in `ATOMIC_SPECIES`; set `ecutwfc` and `ecutrho` appropriately. The source suggests `ecutrho` of 8–12 times `ecutwfc` for ultrasoft and 4 times for norm-conserving potentials. |
| Exchange-correlation (PBE/HSE06) | No separate per-element HSE06 UPF database; use QE/Libxc support. | Reuse PBE UPFs and set `input_dft = 'HSE'`, with Fock q-mesh values `nqx1`, `nqx2`, `nqx3` for proposed Stage 3 hybrid calculations. |
| PyZFS | Install as a Python/MPI package, optionally with NVIDIA CuPy acceleration. | Fast FFT evaluation of spin-spin ZFS (`D_SS`) from QE `qeh5`/HDF5 wavefunctions or `.cube` files. The source states standard PyZFS lacks PAW on-site reconstruction and omits spin-orbit ZFS (`D_SO`). |
| QE-GIPAW (`gipaw.x`) and GIPAW UPFs | Build a compatible add-on; obtain PAW/GIPAW sets from PSlibrary or the GIPAW collection associated with Davide Ceresoli. | Reconstructs hyperfine (`A_I`) and electric-field-gradient (`V_I`) tensors. The source specifies `.rel-UPF` files for relativistic SOC. Extended GIPAW-tree builds are proposed for periodic PAW `D_SS` plus perturbative `D_SO`, with a stated scale up to about 640 atoms. |

These are source recommendations, not a validated installation guide or an
approved version/pseudopotential matrix. The project's current QE boundary and
acceptance gate are in the [course of action](course_of_action.md#4-capability-boundary)
and [Phase-1 Step 2](../PHASE1_NEXT_STEPS.md#step-2--decide-and-document-the-phase-1-dft-backend-scope).

## 3. Candidate scientific backend routing

The source proposes separating periodic solid-state engines (VASP and QE) from
molecular or embedded-cluster calculations (ORCA):

| Regime | Candidate route in the source | Proposed processing |
| --- | --- | --- |
| Non-periodic molecule (zero lattice vectors) | ORCA | All-electron GTO calculation; the source names DKH2 scalar relativity, isotropic/anisotropic/orbital hyperfine (`aiso`, `adip`, `aorb`), `fgrad`, and `ssandso` ZFS. |
| Stage 1: rough periodic DFT / ML input features | VASP PBE, with QE PBE plus PyZFS or GIPAW as an alternative | Periodic relaxation, potentially with ShakeNBreak Jahn-Teller distortions; `D_SS`, hyperfine, EFG, and Voigt spin-strain cells at ±0.5% and ±1.0%. The source says routine Stage 1 should not invoke ORCA. |
| Stage 3: light-element full DFT | VASP HSE06, or QE HSE06 plus `gipaw.x` | The source names VASP `LDMATRIX`, `LHYPERFINE` plus manual `A_1c` core sum, `LEFG` with `LASPH=.TRUE.`, and finite-difference stiffness (`IBRION=5,6`); or QE HSE with GIPAW. |
| Stage 3: heavy SOC or multireference | ORCA, or a separately validated perturbative QE-GIPAW SO route | Retain Stage 1 periodic geometry/strain cells; carve a passivated cluster or an `IONIC-CRYSTAL-QMMM` cutout and use ORCA ROKS or CASSCF/NEVPT2 to obtain the proposed `D_SS + D_SO`. The source calls out spin `S ≥ 1`, Period 4+ elements, transition metals/rare earths, and excited states as candidate regimes. |

This routing table is **not approved policy**. In particular, its element/spin
heuristics and thresholds must not be used to bypass Stage 2 until the
project's backend/target/protocol decision approves exact triggers. Standard
PyZFS and QE-GIPAW must not be assumed to provide `D_SO`; the current software
capability ledger remains authoritative.

### ORCA tensor combination and provenance proposal

The source proposes that scalar `D_SS` and `D_SO` values must not be added
directly. Instead, align the ORCA cluster frame to the Stage 1 supercell using
a Kabsch rotation `R`, rotate the ORCA tensor as
`D_SO_aligned = R D_SO_ORCA R^T`, sum and tracelessly symmetrize before
diagonalization, and check spin contamination (`<S^2>`). It proposes storing
decomposed `d_ss_mhz`, `d_so_mhz`, and `d_total_mhz` with an `includes_soc`
boolean to distinguish spin-spin training labels from SOC-containing labels.

Frame alignment, physical compatibility of the calculations, tensor
recombination, spin-contamination acceptance, and the proposed schema fields
require explicit scientific review before implementation or use.

## 4. External datasets, units, and exports

### Dataset acquisition ideas in the source

- **QPOD:** Download once as a local SQLite database (`qpod.db`) and query via
  ASE.
- **JARVIS-EFG:** Fetch on demand using
  `jarvis.db.figshare.data("efg")`.
- **ADAQ:** Ingest cached JSON records through the swappable
  `ADAQAdapter` interface.
- **QuantumDefects.com:** The source says not to scrape it because it has no
  bulk API.

These are candidate ingestion mechanisms; data licensing, provenance,
availability, and parser semantics still require review.

### Canonical unit and adapter proposals

The source proposes canonical internal units and downstream conversions:

| Quantity/path | Proposed conversion or convention |
| --- | --- |
| VASP ZFS | Read directly in MHz. |
| ORCA ZFS | Convert from cm⁻¹ using `1 cm⁻¹ = 29979.2458 MHz`. |
| VASP EFG | Convert using `1 V/Å² = 10²⁰ V/m²`. |
| ORCA EFG | Convert from atomic units using `1 a.u. = 9.7173624292 × 10²¹ V/m²`. |
| EFG principal values | Re-diagonalize the raw 3×3 tensor so `|Vzz| ≥ |Vyy| ≥ |Vxx|`; use `η = (Vxx − Vyy)/Vzz`. |
| EasySpin | Export coupling tensors in MHz. |
| PyCCE | Export coupling tensors in kHz (`10³ × MHz`). |
| MolSpin | Export coupling tensors in rad/ns (`2π × 10⁻³ × MHz`). |

These values and conventions are reproduced from the source and are not
independently verified here. Confirm source-output units, tensor component
ordering, principal-axis conventions, and downstream adapter expectations
against retained outputs and approved references before making them canonical.

## 5. Implementation and evidence boundary

The source names `data/dft_orchestrator.py`, `data/parsers.py`, `physics.py`,
and `configs/dft_backends.yaml` as intended implementation locations. These
names are design references: consult the repository capability ledger before
assuming any path or behavior exists.

Before any proposed production route is enabled:

1. Approve a versioned backend, target, method, and routing matrix.
2. Record software versions, executable resolution, build/runtime requirements,
   pseudopotential identity and hashes, inputs, and calculation provenance.
3. Validate input guards and resolution order with offline/mocked tests.
4. Retain complete real outputs and independently checked expected tensors for
   each claimed target and software version.
5. Review units, axes, atom mapping, tensor contributions, failure behavior,
   and parser output independently.
6. Require Tier R acceptance and update code capabilities, tests, limitations,
   the Phase-1 roadmap, and the current course of action consistently.

Until those gates are met, use this conversion as an index of candidate
requirements only. It does not authorize live DFT, scheduler submission, data
acquisition, or production claims.
