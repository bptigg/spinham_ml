# AI-Driven Solid-State Defect Spin-Hamiltonian Predictor (`spinham_ml`)

## Comprehensive Deep-Research Synthesis, Data Sourcing Strategy, and Coding Blueprint

### Multi-Fidelity O(3)-Equivariant Architecture for MolSpin & Spin Dynamics

## Abstract

This document consolidates the full scientific design, training data sourcing
strategy, and software engineering specification for `spinham_ml`—a Python
deep-learning package that predicts hybrid-DFT-quality solid-state
spin-Hamiltonian parameters from atomic structures and optional low-cost GGA/PBE
priors. The framework prioritizes Phase 1 doping and substitution in existing
host supercells (diamond, 4H-SiC, monolayer hBN, MgO) while maintaining
host-agnostic O(3) equivariance for seamless Phase 2 generalization to de novo
defect complexes and active-learning workflows. All predicted tensors map
directly into MolSpin-compatible scalar formats (`D`, `E`, and \(Q_{\rm
scalar}\)) as well as full tensor representations.

## Contents

1. [Mission, Physical Targets & MolSpin Conventions](#1-mission-physical-targets--molspin-conventions)
   1. [The Four Spin-Hamiltonian Targets](#11-the-four-spin-hamiltonian-targets)
   2. [Core Engineering Mandates](#12-core-engineering-mandates)
2. [Training Data Sourcing & Generation Strategy](#2-training-data-sourcing--generation-strategy)
   1. [Tier 1: Open Point-Defect Databases](#21-tier-1-open-point-defect-databases-pretraining-backbone)
   2. [Tier 2: Open Bulk Crystal Databases](#22-tier-2-open-bulk-crystal-databases-efg--rank-4-pretraining)
   3. [Tier 3: Paired DFT, Strain, and AIMD Data](#23-tier-3-self-generated-paired-dft-strain-and-aimd-calibration-data)
   4. [Tier 4: Active-Learning Data Collection](#24-tier-4-active-learning-incremental-data-collection)
3. [Repository Layout & Canonical Data Schema](#3-repository-layout--canonical-data-schema)
   1. [Package Directory Structure](#31-package-directory-structure)
   2. [Canonical `SpinHamRecord` Schema](#32-canonical-spinhamrecord-schema-schemapy)
4. [DFT-Agnostic Backend Architecture](#4-dft-agnostic-backend-architecture-dft_backend)
   1. [Abstract Interface](#41-abstract-interface-dft_backendsbasepy)
   2. [VASP Periodic Backend](#42-vasp-periodic-backend-dft_backendsvasppy)
   3. [ORCA Cluster Backend](#43-orca-cluster-backend-dft_backendsorcapy)
5. [Equivariant GNN Architecture & Training Curriculum](#5-equivariant-gnn-architecture--training-curriculum)
   1. [Periodic Graph & Host-Agnostic Embeddings](#51-periodic-graph--host-agnostic-embeddings-graph_builderpy-embeddingspy)
   2. [Multi-Fidelity Prior Fusion & Backbone](#52-multi-fidelity-prior-fusion--equivariant-backbone-fusionpy-backbonepy)
   3. [Irrep Output Heads & MolSpin Mapping](#53-irrep-output-heads--molspin-mapping-tensor_headspy)
   4. [Loss & Training Curriculum](#54-loss-function--three-stage-training-curriculum-training)
6. [MolSpin Export Adapter & Phase 2 Hooks](#6-molspin-export-adapter--phase-2-extension-hooks)
   1. [MolSpin Input Serialization](#61-molspin-input-serialization-exportmolspin_adapterpy)
   2. [Verification Tests & Phase 2 Hooks](#62-mandatory-verification-tests--phase-2-hooks)

## 1. Mission, Physical Targets & MolSpin Conventions

Predicting spin-Hamiltonian parameters from first principles requires expensive
hybrid-functional Density Functional Theory (DFT) calculations—for example,
HSE06 in periodic supercells or B3LYP/PBE0 in clusters—with tight electronic
convergence and core-polarization corrections. `spinham_ml` bridges low-cost
DFT (or pure atomic geometry) to hybrid-DFT accuracy through a multi-fidelity
delta-learning O(3)-equivariant Graph Neural Network (GNN).

### 1.1. The Four Spin-Hamiltonian Targets

Given a defect-containing atomic structure and optional low-fidelity GGA/PBE
baseline priors, the network predicts four equivariant tensorial quantities.

#### 1. Zero-field splitting tensor and MolSpin scalars

For electronic spin \(S \ge 1\), the global ZFS interaction is governed by a
symmetric, traceless \(3 \times 3\) tensor \(\mathbf D\), with
\(\operatorname{Tr}(\mathbf D)=0\), in MHz.

Diagonalizing \(\mathbf D\) into principal axes ordered so that
\(\left|\lambda_z-\frac{1}{2}(\lambda_x+\lambda_y)\right|\) is maximized gives
the scalar parameters required by MolSpin:

\[
D = \lambda_z-\frac{1}{2}(\lambda_x+\lambda_y),
\qquad
E = \frac{1}{2}(\lambda_x-\lambda_y).
\]

#### 2. Nuclear-decoupled electronic hyperfine tensor

To allow instantaneous isotopic substitution, such as
\({}^{14}\mathrm N \leftrightarrow {}^{15}\mathrm N\),
\({}^{13}\mathrm C\), \({}^{29}\mathrm{Si}\), or \({}^{73}\mathrm{Ge}\),
without retraining, the model predicts the nuclear-independent electronic
hyperfine tensor \(\widetilde{\mathbf A}_I\), in MHz·T/\(\mu_N\), for every atom
\(I\). It incorporates Fermi-contact, spin-dipolar, and core spin-polarization
(\(\mathbf A_{I,1c}\)) contributions.

Physical hyperfine tensors are recovered after inference through:

\[
\mathbf A_I = g_{n,I}\widetilde{\mathbf A}_I.
\]

#### 3. Electric field gradient tensor and quadrupole scalar

For every atomic site \(I\), the model predicts the symmetric, traceless
\(3 \times 3\) EFG tensor \(\mathbf V_I\), in V/m². Diagonalizing
\(\mathbf V_I\) with eigenvalues sorted by magnitude,
\(|V_{zz}| \ge |V_{yy}| \ge |V_{xx}|\), yields the scalar nuclear quadrupole
coupling for a quadrupolar isotope (\(I \ge 1\)) with quadrupole moment \(Q\),
in millibarns, where \(1\ \mathrm{mb}=10^{-31}\ \mathrm{m^2}\):

\[
Q_{\rm scalar}=\frac{eQ V_{zz}}{h},
\qquad
\eta=\frac{V_{xx}-V_{yy}}{V_{zz}}.
\]

#### 4. Spin-strain coupling tensor

A global rank-4 tensor \(M_{ijkl}\), with shape \(3\times3\times3\times3\),
is symmetric under \(i\leftrightarrow j\) and \(k\leftrightarrow l\), satisfies
\(\sum_i M_{iikl}=0\), and is expressed in MHz/strain. It governs the linear
shift of the ZFS tensor under lattice strain \(\boldsymbol\varepsilon\):

\[
\Delta D_{ij}=\sum_{k,l=1}^{3}M_{ijkl}\varepsilon_{kl}.
\]

### 1.2. Core Engineering Mandates

- **Phase 1 priority—doped existing supercells:** Support combinatorial
  substitutional/interstitial doping and vacancy complexes in established host
  templates (diamond, 4H-SiC, monolayer hBN, MgO), open-database pretraining,
  paired low/high-fidelity DFT workflows, and multi-task training.
- **MolSpin-native compatibility:** Export predicted parameters directly into
  MolSpin C++ or configuration syntax using scalar `D`, scalar `E`, hyperfine
  matrices \(\mathbf A_I\), and scalar \(Q_{\rm scalar}\).
- **DFT-backend agnosticism:** Abstract all input generation and output parsing
  behind `BaseDFTBackend`, with full Phase 1 support for VASP periodic
  supercells and ORCA hydrogen-passivated clusters.
- **Phase 2 zero-refactor extensibility:** Use host-agnostic continuous atomic
  features, periodic radius graphs, and clean extension interfaces for
  `DeNovoComplexGenerator`, `AIMDRattler`, and `ActiveLearningOrchestrator`, so
  Phase 2 requires no core model-weight changes.

## 2. Training Data Sourcing & Generation Strategy

No single off-the-shelf dataset contains all four spin-Hamiltonian tensors—ZFS,
core-polarization-corrected hyperfine, EFG, and rank-4 spin-strain—at uniform
hybrid-DFT accuracy. Training data is therefore assembled from four tiers
combining open computational repositories with targeted internal DFT and AIMD
generation.

| Tier / source | Scope and scale | DFT level | Available labels | Access method |
|---|---|---|---|---|
| ADAQ (`defects.anyterial.se`) | 47,403 defects across 79 hosts, including SiC, diamond, BN, and MgO | VASP PBE, low fidelity | Structures, ZPL, ZFS `D`, hyperfine parameters | HTTK library and local projects |
| QPOD (`2dhub.org/qpod`) | More than 1,900 systems, including 503 defects in 82 2D hosts | GPAW PBE, low fidelity | 2D structures, ZFS `D`, hyperfine eigenvalues, \(T_2\) | Single SQLite file, `qpod.db` |
| QuantumDefects.com | More than 50,000 defects in Si, SiC, and diamond | Stage II PBE; Stage III HSE06 | Structures, DOS, ZFS, hyperfine couplings | Web portal; no public bulk export |
| JARVIS-EFG (`JARVIS-EFG4`) | Bulk inorganic crystals from NIST-JARVIS | VASP PBE, low fidelity | Pristine structures and \(3\times3\) EFG tensors | Automatic `jarvis-tools` access |
| Materials Project NMR/EFG & Elasticity | More than 8,000 EFG entries and 10,276 elasticity tensors | VASP PBE, low fidelity | Bulk EFG tensors and rank-4 elasticity tensors | MP API and Materials Project releases |
| Internal calibration | 400–800 doped supercells plus about 60 Voigt-strain and AIMD core datasets | Paired PBE with HSE06/B3LYP | Full ZFS, corrected hyperfine, EFG, and rank-4 spin-strain | Automated VASP/ORCA workflows |

### 2.1. Tier 1: Open Point-Defect Databases (Pretraining Backbone)

1. **ADAQ (Automatic Defect Analysis and Qualification):** Hosted through
   `httk.org/adaq/` and `defects.anyterial.se`, ADAQ provides 47,403 screened
   defects across 79 semiconductors and insulators in its Beta database. This
   includes 8,355 single and double intrinsic defects in 4H-SiC, 21,607
   defects in diamond, and additional data for MgO, CaO, and c-BN. Records are
   computed with VASP PBE and ingested through the High-Throughput Toolkit
   (HTTK).
2. **QPOD (Quantum Point Defects Database):** Distributed as a lightweight ASE
   SQLite file (`qpod.db`) through DTU Data and 2DHub. QPOD covers more than
   1,900 defect systems—over 2,000 rows when charge states are counted—spanning
   503 intrinsic vacancies and antisites in 82 2D hosts, including monolayer
   hBN. Calculations use GPAW PBE with an 800 eV cutoff and a 0.01 eV/Å force
   threshold. QPOD reports hyperfine principal values rather than full tensors,
   so training must accommodate sorted-eigenvalue masks.
3. **QuantumDefects.com:** Covers more than 50,000 point defects across diamond,
   SiC, and silicon through a multi-stage workflow of Stage II PBE charge-state
   screening followed by Stage III HSE06 relaxations, ZFS, and hyperfine
   calculations. Since its portal does not expose bulk programmatic downloads,
   it is primarily a benchmark reference; ADAQ and QPOD supply bulk pretraining
   graphs.

### 2.2. Tier 2: Open Bulk Crystal Databases (EFG & Rank-4 Pretraining)

Public defect databases do not systematically include EFG or rank-4 strain
couplings, so bulk crystal databases supplement pretraining:

- **JARVIS-EFG (`JARVIS-EFG4`):** Fetch automatically in Python through
  `jarvis.db.figshare.data`, providing DFT-computed \(3\times3\) EFG tensors
  across bulk crystals to pretrain the EFG head's local-coordination
  sensitivity.
- **Materials Project NMR/EFG and Elasticity datasets:** Supply additional bulk
  EFG tensors and 10,276 rank-4 elasticity tensors, including releases used
  with MatTen, to pretrain symmetric rank-4 heads and support conversion from
  spin-strain to spin-stress couplings.

### 2.3. Tier 3: Self-Generated Paired DFT, Strain, and AIMD Calibration Data

To supply missing EFG and spin-strain labels, enforce uniform HSE06/B3LYP
fidelity, and include core spin polarization \(\mathbf A_{I,1c}\), the codebase
should include an automated data-generation engine.

1. **Paired low/high-fidelity doped supercells, 400–800 structures:**
   `data/supercell_doper.py` and `data/dataset_builder.py` use doped and
   ShakeNBreak workflows to capture Jahn-Teller symmetry-broken ground states.
   The generator enumerates substitutional dopants, vacancies, and nearby
   nuclear neighbors in diamond, 3C/4H-SiC, MgO, and 2D hBN. Each structure is
   evaluated at low fidelity (PBE/BP86) and high fidelity (HSE06/B3LYP) for
   ZFS, corrected hyperfine, and EFG.
2. **Relaxed-ion Voigt-strained supercells, about 60 core defects:** Apply the
   six independent Voigt strain modes at
   \(\delta\in\{-1.0\%,-0.5\%,+0.5\%,+1.0\%\}\), producing 24 strained
   configurations per defect. Full internal atomic relaxation is mandatory;
   clamped-ion distortions omit relaxation-mediated spin-strain coupling, as
   demonstrated for carbon-doped boron vacancies in monolayer hBN.
3. **AIMD thermal snapshots, Phase 2:** Following the May 2026 diamond
   NV\(^{-}\) ZFS neural-network workflow (arXiv:2605.04294), short
   Born-Oppenheimer AIMD trajectories at 1000–2500 K in 64- and 512-atom cells
   should teach the GNN local tensor gradients \(\partial T/\partial r_i\)
   across thermal distortions.

### 2.4. Tier 4: Active-Learning Incremental Data Collection

During deployment, a four-model ensemble evaluates each candidate defect. When
the epistemic ensemble variance \(\sigma_{\rm ens}\) exceeds a calibrated
threshold \(\tau\), the system triggers a high-fidelity VASP or ORCA
calculation, appends the resulting `SpinHamRecord` to the HDF5 dataset, and
fine-tunes the ensemble.

## 3. Repository Layout & Canonical Data Schema

### 3.1. Package Directory Structure

```text
spinham_ml/
|-- pyproject.toml
|-- README.md
|-- configs/
|   |-- isotopes.yaml
|   |-- hosts/
|   `-- phase1_default.yaml
|-- spinham_ml/
|   |-- __init__.py
|   |-- schema.py
|   |-- physics.py
|   |-- dft_backends/
|   |   |-- __init__.py
|   |   |-- base.py
|   |   |-- vasp.py
|   |   `-- orca.py
|   |-- data/
|   |   |-- __init__.py
|   |   |-- open_db_ingestors.py
|   |   |-- supercell_doper.py
|   |   |-- strain_generator.py
|   |   |-- dataset_builder.py
|   |   |-- graph_builder.py
|   |   `-- phase2_hooks.py
|   |-- models/
|   |   |-- __init__.py
|   |   |-- embeddings.py
|   |   |-- backbone.py
|   |   |-- fusion.py
|   |   `-- tensor_heads.py
|   |-- training/
|   |   |-- __init__.py
|   |   |-- losses.py
|   |   `-- trainer.py
|   |-- inference/
|   |   |-- __init__.py
|   |   |-- predictor.py
|   |   `-- active_learning.py
|   `-- export/
|       |-- __init__.py
|       `-- molspin_adapter.py
`-- tests/
    |-- test_equivariance.py
    |-- test_physics.py
    |-- test_dft_backends.py
    `-- test_open_ingestors.py
```

Key responsibilities are:

- `configs/isotopes.yaml`: atomic number, mass number, spin \(I\), \(g_n\), and
  quadrupole moment \(Q\) in millibarns.
- `configs/hosts/`: converged pristine host templates for diamond, 4H-SiC, hBN,
  and MgO.
- `configs/phase1_default.yaml`: model, loss, training, and DFT-backend
  configuration.
- `schema.py`: canonical `SpinHamRecord` and HDF5/PyG serialization.
- `physics.py`: isotope scaling, ZFS-to-`D,E`, EFG-to-\(Q_{\rm scalar}\), and
  Voigt mathematics.
- `base.py`: `BaseDFTBackend` and registry.
- `vasp.py` and `orca.py`: backend input generation and output parsing.
- `open_db_ingestors.py`: QPOD, ADAQ, and JARVIS-EFG ingestion.
- `supercell_doper.py`: doped-supercell and ShakeNBreak enumeration.
- `strain_generator.py`: six-component Voigt strain generation.
- `dataset_builder.py`: paired DFT orchestration and HDF5 dataset creation.
- `graph_builder.py`: periodic radius graphs and PyTorch Geometric data.
- `phase2_hooks.py`: typed extension stubs for de novo generation and AIMD.
- `embeddings.py`: host-agnostic atomic and low-DFT feature encoders.
- `fusion.py`: multi-fidelity irrep-prior injection.
- `backbone.py`: e3nn O(3)-equivariant message passing.
- `tensor_heads.py`: heads for ZFS, hyperfine, EFG, and spin-strain.
- `losses.py`: masked normalized Huber loss and tensor-constraint penalties.
- `trainer.py`: training, checkpoints, and multi-seed ensembles.
- `predictor.py`: single-model and ensemble inference with MolSpin processing.
- `active_learning.py`: variance-triggered DFT calculation hook.
- `molspin_adapter.py`: MolSpin input-block generation.

### 3.2. Canonical `SpinHamRecord` Schema (`schema.py`)

Every ingested or newly computed calculation is normalized into a
`SpinHamRecord` before HDF5 serialization:

```python
@dataclass
class SpinHamRecord:
    record_id: str
    source: str                     # "qpod", "adaq", "jarvis_efg", "vasp", "orca"
    fidelity: str                   # "low" (PBE/BP86) or "high" (HSE06/B3LYP)
    is_periodic: bool               # True for supercells, False for ORCA clusters
    atomic_numbers: np.ndarray      # (N,), int64
    positions: np.ndarray           # (N, 3), float64, Cartesian Angstroms
    cell: Optional[np.ndarray]      # (3, 3), float64; None for clusters
    charge: int                     # Defect charge state q
    spin_multiplicity: int          # 2S + 1
    defect_center: np.ndarray       # (3,), float64, Cartesian Angstroms

    magmoms_low: Optional[np.ndarray] = None

    # High-fidelity ground-truth targets
    zfs_D_matrix: Optional[np.ndarray] = None       # (3, 3), MHz
    hyperfine_elec: Optional[np.ndarray] = None     # (N, 3, 3), A_I / g_n,I
    efg_V_matrix: Optional[np.ndarray] = None       # (N, 3, 3), V/m^2
    spin_strain_M: Optional[np.ndarray] = None      # (3, 3, 3, 3), MHz/strain

    # Paired low-fidelity priors
    zfs_D_matrix_low: Optional[np.ndarray] = None
    hyperfine_elec_low: Optional[np.ndarray] = None
    efg_V_matrix_low: Optional[np.ndarray] = None

    # Validity masks
    mask_zfs: bool = False
    mask_hyperfine: bool = False
    mask_efg: bool = False
    mask_strain: bool = False
```

## 4. DFT-Agnostic Backend Architecture (`dft_backends/`)

### 4.1. Abstract Interface (`dft_backends/base.py`)

All DFT input generation and output parsing is routed through
`BaseDFTBackend(ABC)` and a decorator-based `DFTBackendRegistry`:

```python
class BaseDFTBackend(ABC):
    def __init__(self, config: dict):
        self.config = config

    @abstractmethod
    def prepare_calculation(
        self,
        structure: Structure,
        charge: int,
        spin_multiplicity: int,
        fidelity: str,
        compute_tensors: list[str],
        work_dir: Path,
    ) -> Path:
        """Write required input files and return the submission entrypoint."""

    @abstractmethod
    def parse_outputs(
        self,
        work_dir: Path,
        fidelity: str,
    ) -> SpinHamRecord:
        """Parse a calculation directory into a canonical record."""
```

Here `fidelity` is `"low"` or `"high"`, and `compute_tensors` is a subset of
`["zfs", "hyperfine", "efg"]`.

### 4.2. VASP Periodic Backend (`dft_backends/vasp.py`)

- **Input generation:** Wrap `doped.vasp.DefectsSet` and
  `pymatgen.io.vasp`.
  - Low fidelity: `GGA = PE`, `EDIFF = 1e-6`.
  - High fidelity: HSE06, `LHFCALC = .TRUE.`, `HFSCREEN = 0.2`,
    `ALGO = All`, `EDIFF = 1e-8`.
  - Enable `LDMATRIX = .TRUE.` for ZFS, `LHYPERFINE = .TRUE.` for
    hyperfine, and `LEFG = .TRUE.` for EFG.
- **Hyperfine output parsing:** Parse both the valence Fermi-contact/dipolar
  block and the core-polarization block. Sum
  \(\mathbf A_{I,{\rm tot}}+\mathbf A_{I,1c}\) before dividing by VASP's
  internal \(g_n\). Omitting \(\mathbf A_{I,1c}\) can produce approximately
  50% systematic errors for \({}^{13}\mathrm C\) and \({}^{14}\mathrm N\).
- **ZFS and EFG output parsing:** Extract the \(3\times3\) spin-spin dipolar
  tensor in MHz and the EFG tensor from `OUTCAR` or `vasprun.xml`. Convert EFG
  from V/Å² to V/m²:

\[
1\ {\rm V/\mathring A^2}=10^{20}\ {\rm V/m^2}.
\]

### 4.3. ORCA Cluster Backend (`dft_backends/orca.py`)

- **Automated cluster carving and H-passivation:** Given a periodic supercell,
  carve a sphere of radius \(R_{\rm cluster}=9.0\) Å around
  `defect_center`. Cap severed covalent bonds with hydrogen atoms positioned
  along the original bond vectors:
  - C–H: 1.09 Å
  - Si–H: 1.48 Å
  - B–H: 1.19 Å
  - N–H: 1.01 Å
- Constrain capping hydrogens during relaxation.
- **ORCA input:** Use UKS BP86/def2-SVP at low fidelity and UKS B3LYP-D3BJ/
  def2-TZVPP at high fidelity, with EPR-II/CP(PPP) core-flexible basis sets.
  Generate an `%eprnmr` block using `DTensor ssandso`, `DSS uno`,
  `DSOC cp`, and `Nuclei = all { aiso, adip, aorb, fgrad, rho }`.
- **ORCA output parsing:** Parse `orca.out`. Convert ZFS from cm\(^{-1}\) to
  MHz by 29,979.2458 and EFG from atomic units to V/m² by
  \(9.717362\times10^{21}\).

## 5. Equivariant GNN Architecture & Training Curriculum

### 5.1. Periodic Graph & Host-Agnostic Embeddings (`graph_builder.py`, `embeddings.py`)

- **Periodic neighbor graph:** Construct with
  `ase.neighborlist.neighbor_list` and \(r_{\rm cut}=5.5\) Å. Handle
  `pbc=True` supercells and `pbc=False` ORCA clusters through the same graph
  interface.
- **Node features (`0e`):**
  - Learned atomic-number embedding \(Z_i\).
  - Continuous periodic-table descriptors such as covalent radius, Pauling
    electronegativity, valence count, period, and group.
  - Optional low-fidelity local magnetic moment \(m_{i,\rm low}\).

### 5.2. Multi-Fidelity Prior Fusion & Equivariant Backbone (`fusion.py`, `backbone.py`)

- **Irrep prior injection:** Decompose low-fidelity tensors
  \(\mathbf D_{\rm low}\), \(\widetilde{\mathbf A}_{I,\rm low}\), and
  \(\mathbf V_{I,\rm low}\) with e3nn `o3.ReducedTensorProducts` into:
  - `2e` channels for ZFS and EFG.
  - `0e ⊕ 1e ⊕ 2e` channels for hyperfine.
  Project these channels into hidden feature space.
- **Modality dropout:** With probability \(p=0.25\), zero low-fidelity priors
  during training. This provides peak accuracy with PBE priors while retaining
  geometry-only screening capability.
- **Message passing:** Use three interaction layers, an effective receptive
  field of 16.5 Å, 16 Bessel radial basis functions, spherical harmonics
  \(Y_{\ell m}(\widehat{\mathbf r}_{ij})\) through \(\ell_{\max}=4\),
  `o3.FullyConnectedTensorProduct`, and `e3nn.nn.Gate` nonlinearities.

### 5.3. Irrep Output Heads & MolSpin Mapping (`tensor_heads.py`)

1. **ZFS MolSpin head:** Attention-pool nodes within 6.5 Å of `defect_center`,
   apply `o3.Linear` to `1x2e`, then `o3.ToCartesian` to obtain a symmetric,
   traceless \(\mathbf D\), and diagonalize into MolSpin scalars `D` and `E`.
2. **Hyperfine head:** Per-node `o3.Linear` to
   `1x0e + 1x1e + 1x2e`, followed by `o3.ToCartesian`, produces
   \(3\times3\) \(\widetilde{\mathbf A}_I\). Scale by \(g_{n,I}\) after
   inference.
3. **EFG/quadrupole head:** Per-node `o3.Linear` to `1x2e`, followed by
   `o3.ToCartesian`, produces a symmetric, traceless \(\mathbf V_I\). Map it
   after inference to
   \(Q_{\rm scalar}=eQ V_{zz}/h\).
4. **Spin-strain head:** Apply attention pooling over the defect region and
   `o3.Linear` to `2x0e + 2x2e + 1x4e`, representing 21 independent Voigt
   components, then reconstruct Cartesian \(M_{ijkl}\).

### 5.4. Loss Function & Three-Stage Training Curriculum (`training/`)

Minimize a masked, scale-normalized multi-task Huber loss across available
targets \(k\in\{\mathbf D,\widetilde{\mathbf A},\mathbf V,\mathbf M\}\):

\[
\mathcal L_{\rm total}
=\sum_k w_k\frac{1}{N_{{\rm valid},k}}
\sum_b I_{b,k}\,
\mathcal L_{\rm Huber}\left(
\frac{\widehat T_{b,k}-T_{b,k}}{\sigma_k},
\delta=1.0
\right).
\]

Additional penalties should enforce trace and required symmetry constraints.

#### Stage 1A — Open-database pretraining

Pretrain on ingested QPOD, ADAQ, and JARVIS-EFG records for 100 epochs with
`modality_dropout=1.0`.

#### Stage 1B — Doped-supercell delta fine-tuning

Fine-tune on paired low/high-fidelity VASP and ORCA doped-supercell records with
`modality_dropout=0.25` and cosine-annealed learning rate from
\(3\times10^{-4}\) to \(10^{-6}\).

#### Stage 1C — Ensemble packaging

Train four independent seeds (`--num-models 4`) to provide calibrated epistemic
uncertainty for Phase 2 active learning.

## 6. MolSpin Export Adapter & Phase 2 Extension Hooks

### 6.1. MolSpin Input Serialization (`export/molspin_adapter.py`)

```python
def write_molspin_input(prediction: dict, output_path: str) -> None:
    """
    Serialize ZFS (D, E), hyperfine matrices (A_I), and nuclear
    quadrupole scalars (Q_scalar) into MolSpin input syntax.
    """
    with open(output_path, "w") as f:
        f.write("// Auto-generated MolSpin input via spinham_ml\n")
        f.write("SpinSystem system;\n")
        f.write("// Zero-Field Splitting scalars (MHz)\n")
        f.write(
            f"system.add_zfs(D_scalar={prediction['D']:.4f}, "
            f"E_scalar={prediction['E']:.4f});\n\n"
        )
        f.write(
            "// Nuclear Spin Bath: Hyperfine Tensors & "
            "Quadrupole Scalars (MHz)\n"
        )
        for idx, (A, Q) in enumerate(
            zip(
                prediction["hyperfine_tensors"],
                prediction["quadrupole_scalars"],
            )
        ):
            f.write(
                f"system.add_nucleus(index={idx}, A_tensor={A.tolist()}, "
                f"Q_scalar={Q:.4f});\n"
            )
```

### 6.2. Mandatory Verification Tests & Phase 2 Hooks

The automated suite should enforce:

- **Equivariance:** O(3) rotation and parity equivariance to below
  \(10^{-5}\) across all four output heads in `test_equivariance.py`.
- **Physical conversions:** Tracelessness, diagonalization, MolSpin
  conversion accuracy for `D`, `E`, and \(Q_{\rm scalar}\), isotope scaling,
  and Voigt mathematics in `test_physics.py`.
- **DFT backends:** VASP \(\mathbf A_{1c}\) summation and ORCA unit
  conversions in `test_dft_backends.py`, plus mocked input generation and
  output parsing.
- **Open databases:** Canonical-schema ingestion tests for QPOD, ADAQ, and
  JARVIS-EFG in `test_open_ingestors.py`.

Phase 2 extension modules should provide typed stubs for:

- `DeNovoComplexGenerator`: multi-vacancy, interstitial, and novel-host
  complexes.
- `AIMDRattler`: thermal snapshot generation.
- `ActiveLearningOrchestrator`: ensemble-variance trigger
  \(\sigma_{\rm ens}>\tau\) for automated high-fidelity VASP or ORCA jobs.
- Additional exporters for PyCCE and QuTiP spin dynamics.

## Scientific References and Data Sources

- ADAQ / HTTK: `httk.org/adaq/`, `defects.anyterial.se`
- QPOD: `2dhub.org/qpod`
- QuantumDefects.com
- JARVIS-EFG / NIST-JARVIS
- Materials Project NMR/EFG and Elasticity datasets
- arXiv:2303.16283 for QuantumDefects
- arXiv:2605.04294 for the cited diamond NV\(^{-}\) ZFS neural-network
  workflow
