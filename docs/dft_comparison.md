# DFT Software Comparison & Scientific Reference for Solid-State Spin Defects

Companion reference to [Production Pipeline, Backend Rules, & Active-Learning
Specification](pipeline_spec.md).

This document records the physical and numerical trade-offs among the
electronic-structure codes considered for solid-state spin-defect
calculations. It is a project specification and should not be treated as
evidence that every listed capability has already been implemented or
validated in `spinham_ml`.

## 1. Foundational DFT concepts

### 1.1 Periodic supercells versus finite or embedded clusters

- **Periodic supercells** model a defect in a repeating three-dimensional
  crystal box. VASP, Quantum ESPRESSO (QE), GPAW, CP2K, WIEN2k, Elk, FHI-aims,
  ABINIT, and CASTEP support periodic calculations. Periodic boundaries
  naturally represent bulk band structure, dielectric screening, long-range
  relaxation, lattice strain, and elastic stress.
- **Finite and embedded clusters** are required by molecular quantum-chemistry
  packages such as ORCA. A finite cluster must constrain or passivate its outer
  region to approximate the bulk, or a quantum-mechanical region must be
  embedded in classical point charges. Uniform crystal strain and bulk elastic
  stress are therefore indirect in ORCA.

### 1.2 PAW or pseudopotentials versus all-electron methods

- **Plane-wave plus PAW/pseudopotentials:** core electrons are replaced by
  smoother functions in the bonding region while PAW reconstructs the
  wavefunction inside atom-centered spheres. This is efficient for large
  periodic supercells, but near-nuclear properties rely on the reconstruction.
- **All-electron methods:** ORCA, WIEN2k, Elk, FHI-aims, and CP2K in GAPW mode
  treat core electrons explicitly. This avoids a PAW reconstruction
  approximation at the nuclear coordinate where hyperfine and EFG interactions
  originate, but usually at increased cost.

### 1.3 Semilocal, hybrid, and multireference methods

- **Semilocal DFT (for example PBE):** suitable for fast baseline geometries
  and qualitative spin densities, but it can underestimate band gaps and
  delocalize defect spin density. It is the Stage 1 rough-prior method in the
  production pipeline.
- **Hybrid DFT (for example HSE06 or B3LYP):** exact exchange improves spin
  localization and spectroscopic splittings at substantially higher cost. It
  is the target accuracy for residual learning and proper-DFT fallback.
- **Multireference wavefunction theory (CASSCF, NEVPT2, or MRCI):** required
  when single-reference DFT is inadequate, including some open-shell singlets,
  dynamic Jahn-Teller manifolds, and excited-state or intersystem-crossing
  problems. These methods are available in ORCA.

### 1.4 Target spin-Hamiltonian observables

| Observable | Physical meaning | Principal origin | Main DFT sensitivity |
| --- | --- | --- | --- |
| Zero-field splitting `D` and scalar `D`, `E` | Splitting of `S >= 1` electron-spin sublevels at zero field | Spin-spin dipolar coupling (DSS) and spin-orbit contribution (DSO) | Unpaired-spin spatial distribution and heavy-atom spin-orbit mixing |
| Hyperfine tensor `A_I` | Coupling between defect electron spin and nuclear spin | Fermi-contact, spin-dipole, and orbital SOC terms | Core polarization and spin density at the nucleus |
| Electric-field gradient `V_I` | Curvature of the electrostatic potential at a quadrupolar nucleus | Second spatial derivative of the potential | Atomic coordinates, nonspherical valence density, and near-core potential |
| Spin-strain `M` and spin-stress `g` | Shift of spin-Hamiltonian frequencies under mechanical deformation | Tensor derivative with respect to strain or stress | Strained supercell relaxation and bulk stiffness |

## 2. Capability matrix

| Software | Basis/core treatment | Periodic | ZFS DSS | ZFS DSO | Hyperfine | EFG | Spin strain |
| --- | --- | --- | --- | --- | --- | --- | --- |
| VASP | Plane wave + PAW | Native | `LDMATRIX` | No | `LHYPERFINE` plus core-polarization handling | `LEFG` | Native supercells plus stiffness |
| ORCA | All-electron Gaussian orbitals | Cluster/QMMM | `%eprnmr`, including wavefunction-based routes | `ssandso`, CP-SCF, or CASSCF | `aiso`, `adip`, `aorb`, DKH2 | `fgrad`, DKH2 | Indirect through deformed clusters |
| QE + GIPAW/PyZFS | Plane wave + PAW/pseudopotential | Native | PyZFS/GIPAW-tree | Research GIPAW-tree | GIPAW | GIPAW | Native supercells plus stiffness |
| GPAW | PW, FD, or LCAO + PAW | Native | `zfs()`/PyZFS | Not standard | Yes | Limited | Native through ASE |
| CP2K | Gaussian + plane wave; GAPW | Native | Not standard | Not standard | GAPW all-electron | GAPW all-electron | Native supercells |
| WIEN2k/Elk | Full-potential LAPW, all-electron | Native | Impractical for large supercells | Not standard | Full Dirac-core treatment | Gold standard/benchmark | Distortion scans |
| FHI-aims | Numeric atom-centered orbitals, all-electron | Native plus clusters | Not standard | Not standard | NMR/SPINACH workflows | All-electron radial grids | Native supercells |
| ABINIT/CASTEP | Plane wave + PAW/GIPAW | Native | Not standard | Not standard | GIPAW, notably CASTEP | Supported | Native supercells |

## 3. Package evaluation

### 3.1 VASP

**Strengths**

- Mature three-dimensional periodic-supercell workflows and common PAW
  conventions across defect databases.
- Python workflow integrations for `doped`, ShakeNBreak, atomate2, and
  Custodian.
- Native spin-spin ZFS through `LDMATRIX`, hyperfine through `LHYPERFINE`, EFG
  through `LEFG`, and stiffness calculations.

**Limitations and required guards**

- `LDMATRIX` provides spin-spin dipolar ZFS only and is incompatible with the
  spin-orbit/noncollinear VASP route.
- Hyperfine core polarization must be added explicitly where required:
  `Aiso = Atot + A1c`, then `A_I = Aiso I_3 + A_dip`.
- EFG precision should be protected by reviewed PAWs, `PREC = Accurate`,
  `LASPH`, energy convergence, plane-wave cutoff, and k-point convergence.
- The current `spinham_ml` parser implements fixture-conditioned hyperfine and
  EFG paths; VASP ZFS remains an open implementation and validation item.

### 3.2 ORCA

**Strengths**

- Evaluates DSS and DSO routes through `dtensor ssandso`, coupled-perturbed
  response, and restricted-open-shell or multireference references.
- Treats all electrons explicitly and supports scalar-relativistic DKH2,
  picture-change corrections, orbital hyperfine terms, CASSCF, NEVPT2, and MRCI.

**Limitations and required guards**

- It does not provide periodic Bloch boundary conditions or native bulk
  elastic tensors.
- Ionic-host workflows require an embedding construction such as
  `IONIC-CRYSTAL-QMMM`; covalent hosts require carefully passivated,
  constraint-relaxed clusters.
- Standard basis sets are generally insufficient for near-nuclear properties;
  core-property or decontracted basis sets must be reviewed.
- The current `spinham_ml` parser only implements fixture-conditioned EFG.
  ORCA hyperfine and ZFS remain open implementation and validation items.

### 3.3 Quantum ESPRESSO plus GIPAW or PyZFS

QE is the principal open-source periodic counterpart to VASP. PyZFS can
evaluate spin-spin ZFS from normalized wavefunctions, while QE-GIPAW computes
PAW-reconstructed hyperfine and EFG tensors. Research GIPAW-tree extensions have
also evaluated perturbative spin-orbit ZFS, but standard PyZFS does not add
PAW on-site corrections or DSO.

### 3.4 GPAW, CP2K, WIEN2k, Elk, FHI-aims, ABINIT, and CASTEP

- **GPAW** exposes plane-wave, finite-difference, and LCAO PAW modes through ASE,
  including `gpaw.zero_field_splitting.zfs()`. ZFS calculation should avoid
  spin parallelization where required by the chosen implementation.
- **CP2K QUICKSTEP** combines Gaussian orbitals with an auxiliary plane-wave
  density grid and AIMD support. GAPW supports atom-centered core fidelity, but
  turnkey spin-defect tensor workflows are less standardized.
- **WIEN2k and Elk** are all-electron FP-LAPW benchmarks. They are useful for
  core-property validation but are generally too expensive for routine large,
  hybrid-functional supercells.
- **FHI-aims** uses all-electron numeric atom-centered orbitals and supports
  large periodic systems and SOC.
- **ABINIT and CASTEP** provide useful EFG cross-validation, especially through
  GIPAW-based CASTEP workflows.

## 4. When spin-orbit contribution matters

The spin-spin-only VASP route is not a complete ZFS method when DSO is
non-negligible. The source reference gives the following benchmark values for
selected `S = 1` group-IV vacancy defects in diamond.

| Defect | DSO (cm^-1) | DSS (cm^-1) | Total D (cm^-1) | Experimental D (cm^-1) | Routing consequence |
| --- | ---: | ---: | ---: | ---: | --- |
| NV- | 0.0002 | 0.0908 | 0.0910 | 0.096 | VASP `LDMATRIX` captures most of the value |
| SiV0 | 0.016 | 0.019 | 0.035 | 0.031 | VASP misses a substantial part of the total |
| GeV0 | 0.049 | 0.021 | 0.070 | 0.075 | VASP misses roughly 70% |
| SnV0 | 0.359 | 0.021 | 0.380 | -- | SOC dominates; spin-spin-only VASP is qualitatively insufficient |
| PbV0 | 4.832 | 0.022 | 4.854 | -- | SOC dominates; an SO-capable backend is mandatory |

These values motivate chemical-regime routing, but the exact production
thresholds and approved target/backend combinations require Tier H review.

## 5. Spin-strain and spin-stress workflow

Spin-strain `M_ijkl` and spin-stress `g_ijkl` require a periodic
finite-difference workflow.

1. Relax pristine-host and unstrained-defect reference structures. Use
   symmetry-breaking perturbations before relaxation to avoid Jahn-Teller
   saddle points where relevant.
2. Apply homogeneous Voigt strains at small amplitudes, proposed as plus/minus
   0.5% and plus/minus 1.0%, along
   `eps_xx`, `eps_yy`, `eps_zz`, `2eps_yz`, `2eps_zx`, and `2eps_xy`.
3. Relax internal coordinates while holding the strained cell fixed.
4. Fit linear slopes directly on Cartesian tensor components, not only on
   principal values, to avoid discontinuities near an axial-symmetry crossing.
5. Calculate the bulk stiffness tensor `C` and convert strain and stress through
   `epsilon = C^-1 sigma`. For VASP, the finite-difference route uses
   `IBRION = 5, 6` with `ISIF = 3`; `IBRION = 7, 8` is not a strain-response
   substitute.

The implementation in `spinham_ml.data.strain_generator` follows the
six-component generation requirement. The complete relaxed-ion DFT campaign and
spin-strain labels remain separate scientific campaign deliverables.

