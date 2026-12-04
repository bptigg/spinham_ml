# spinham_ml Production Pipeline, Backend Rules, & Active-Learning Specification

Companion specification to [DFT Software Comparison & Scientific
Reference](dft_comparison.md).

This document defines the intended production architecture, DFT routing
rules, parser units, silent-failure guards, and active-learning fallback
triggers. It is normative for future implementation, but it does not imply that
unimplemented modules or backend combinations are production-ready.

The current implementation boundary is governed by
[DFT-PROTOCOL-DECISION-v0.3](backend_protocol_decision.md), not by the
prospective route tables below. `implemented` means fixture-conditioned only;
QE is the primary periodic candidate but every QE target is
`prepared_unsupported`; VASP is deferred; VASP ZFS, ORCA hyperfine, and ORCA ZFS
are unsupported. No production capability is claimed while the ED-02, QE-01,
QE-04, TR-06, TM-11, and UN-03 data slots remain open.

## 1. Repository module mapping

| Module | Intended responsibility |
| --- | --- |
| `configs/isotopes.yaml` | Authoritative nuclear spin, signed `g_n`, and quadrupole moments in mb |
| `spinham_ml/data/dft_orchestrator.py` | Calculation input generation, guarded job routing, recovery, and provider integration |
| `spinham_ml/data/strain_generator.py` | Six-component Voigt-strained structures for spin-strain and spin-stress labels |
| `spinham_ml/data/parsers.py` | Common parser orchestration and canonical tensor/unit normalization |
| `spinham_ml/data/graph_builder.py` | Periodic radius graph and decomposition of PBE priors into irreducible representations |
| `spinham_ml/physics.py` | Canonical units, axis conventions, isotope scaling, and spin-dynamics conversions |
| `spinham_ml/inference/active_learning.py` | Calibrated uncertainty decisions, high-fidelity fallback, and retraining lifecycle |
| `spinham_ml/export/` | MolSpin value export plus versioned PyCCE/QuTiP value contracts; downstream simulations remain unexecuted |

The common parser/orchestrator remains a specification target. QE now has an
offline, blocked preparation module; GPAW remains a specification target, and
QE target parsers remain blocked.

## 2. Production and active-learning pipeline

### Stage 0: Structure generation

The user or structure provider supplies a doped crystal supercell for diamond,
4H-SiC, monolayer hBN, MgO, or a future host. Enumeration must preserve
charge, spin, substitution/vacancy recipe, and structure-family identity.
ShakeNBreak-style perturbations are applied where required to avoid a
high-symmetry Jahn-Teller saddle point.

### Stage 1: Rough baseline DFT

Run a fast periodic PBE calculation to obtain relaxed coordinates, local
magnetic moments, orbital occupations, and available rough tensors:
`D_PBE`, `A_I,PBE`, and `V_I,PBE`.

- Build a periodic radius graph with a 5.5 Angstrom default cutoff and the
  reviewed interaction-depth configuration.
- Encode available PBE priors through `O(3)` irreps rather than flattened
  Cartesian values.
- Treat rough priors as optional. A geometry-only path must remain valid.

### Stage 2: Equivariant residual inference

Run a four-member `O(3)`-equivariant GNN ensemble to predict the
PBE-to-high-fidelity residual:

`Delta T = T_HSE06 - T_PBE`.

Training uses record-level prior modality dropout, proposed at 25%, to preserve
geometry-only inference. Reconstruct:

- global ZFS `D` in MHz;
- per-atom nuclear-independent hyperfine
  `A_tilde_I = A_I / g_n,I` in the canonical project convention;
- per-atom EFG `V_I` in V/m2;
- global spin-strain `M_ijkl` in MHz per strain.

Isotope scaling occurs after inference, not in the learned target.

### Stage 3: Gate checks, fallback, and active learning

A rough-to-proper fallback is required if any reviewed trigger fires:

1. **Epistemic uncertainty:** the calibrated ensemble error bound or approved
   score exceeds its target/mode policy.
2. **Rough-DFT failure:** SCF non-convergence or magnetic-spin collapse, with
   the specification's proposed criterion `abs(<Sz>) < 1e-3`.
3. **Physics-regime mismatch:** a heavy dopant or strong-SOC defect, or an
   excited-state/multireference problem for which the rough method or selected
   backend cannot represent the target.

Raw, uncalibrated ensemble standard deviation must not be the production
decision criterion.

### Backend routing decision table

| Target defect/property | Stage 1 rough route | Stage 3 proper fallback | Rationale |
| --- | --- | --- | --- |
| Light-element ZFS, hyperfine, EFG | VASP PBE, QE-GIPAW, or GPAW | VASP HSE06 with target-specific tags | Periodic supercell; DSO is negligible only where reviewed |
| Spin-strain and spin-stress | VASP PBE Voigt-strain series | VASP HSE06 strained cells plus stiffness | Periodic strain and bulk elasticity |
| Heavy-atom defect with strong SOC | VASP or QE PBE | ORCA `ssandso`/`aorb`/DKH2 or an SO-capable periodic backend | VASP `LDMATRIX` omits DSO |
| Excited state or multireference Jahn-Teller case | PBE plus symmetry-breaking perturbations | ORCA CASSCF/NEVPT2 on a cluster/QMMM model | Single-reference DFT can fail |
| High-precision EFG or core-hyperfine validation | VASP PBE with reviewed PAWs and `LASPH` | WIEN2k/Elk FP-LAPW, CASTEP, or ORCA with a reviewed core-property basis | Cross-validation independent of PAW and standard-Gaussian core error |

All routes above are decisions to be implemented and reviewed, not claims about
current `spinham_ml` support.

## 3. Backend implementation rules and silent-failure guards

### 3.1 VASP

#### ZFS

- Require `ISPIN = 2`, `ISYM = 3`, and an initialized spin/magnetic-moment
  state.
- Block `ISYM = 1` or `2` for `LDMATRIX` calculations.
- Block `LNONCOLLINEAR = .TRUE.` and `LSORBIT = .TRUE.` for the spin-spin-only
  `LDMATRIX` route.
- HSE06 must explicitly retain `HFSCREEN = 0.2` and `AEXX = 0.25`; `AEXX`
  must not be silently reset by the `LDMATRIX` path.
- Parse the dedicated `Spin-spin contribution to zero-field splitting tensor
  (MHz)` block.
- State clearly in metadata and documentation that this is DSS, not total
  DSS+DSO.

#### Hyperfine

- Require `ISPIN = 2` and reviewed ordered `NGYROMAG` values.
- Compute total physical hyperfine according to
  `Aiso = Atot + A1c` and `A_I = Aiso I_3 + A_dip`.
- Normalize to electronic `A_tilde_I = A_I / g_n`, with the reviewed
  `NGYROMAG` conversion.
- Reject hyperfine combined with `LNONCOLLINEAR = .TRUE.`
- Reject a physically collapsed spin rather than accepting a reset or
  success-shaped result.

#### EFG

- Require `PREC = Accurate`, `LASPH = .TRUE.`, `EDIFF = 1E-8`, and reviewed
  cutoff, k-mesh, and PAW settings.
- Convert V/Angstrom2 to V/m2 using `1e20`.
- Ignore any source-printed asymmetry convention that is not independently
  checked. Diagonalize the raw tensor, order
  `abs(Vzz) >= abs(Vyy) >= abs(Vxx)`, and calculate
  `eta = (Vxx - Vyy) / Vzz`.

#### Spin strain and stress

- Fit Cartesian components over plus/minus 0.5% and plus/minus 1.0% Voigt
  strains.
- Relax internal coordinates at fixed strained cells.
- Compute stiffness using `IBRION = 5, 6` and `ISIF = 3`.
- Do not substitute `IBRION = 7, 8` as a strain-perturbation route.

### 3.2 ORCA

#### Solid-state embedding

- Use an ionic-crystal QMMM preparation route for ionic hosts when explicitly
  reviewed; use a passivated and constrained cluster for covalent hosts.
- Preserve source-atom mapping and identify hydrogen/covalent caps.
- Validate that electrostatic embedding scales use an appropriate fast
  multipole method for large point-charge sets.

#### ZFS, hyperfine, and EFG

- Use `%eprnmr` with `dtensor ssandso`, coupled-perturbed response rather than
  an unreviewed `pk` route, and an appropriate ROKS or multireference method.
- Request only the approved nuclear properties: `aiso`, `adip`, `aorb`, and
  `fgrad` as applicable.
- Use core-property or decontracted basis sets, `VERYTIGHTSCF`, `defgrid3`,
  reviewed RIJCOSX settings, and DKH2/picture-change settings where required.
- Convert `1 cm^-1 = 29979.2458 MHz`.
- Convert one EFG atomic unit
  `Eh / (e a0^2)` to `9.7173624292e21 V/m2`.
- Reject missing, duplicate, incomplete, or atom-mapping-inconsistent blocks.

## 4. Nuclear constants, units, and export

### Authoritative data

- Quadrupole moments: IAEA `INDC(NDS)-0658` (2014), with
  `1 mb = 1e-31 m2`.
- Magnetic dipole moments and signed `g_n = mu / I`: IAEA
  `INDC(NDS)-0794` (2019).
- Elementary charge and Planck constant: NIST CODATA 2022.
- Project quadrupole summary:
  `Qscalar = e Q Vzz / h` in MHz, with the ordered/asymmetric EFG convention.
  This is a project metric, not a generic MolSpin input syntax.

### Downstream unit mapping

- MolSpin quadratic/double-spin interactions use rad/ns:
  `1 MHz = 2 pi x 1e-3 rad/ns`.
- Electron ZFS:
  `T_ZFS[rad/ns] = 2 pi x 1e-3 D[MHz]`.
- Nuclear quadrupole (`I >= 1`):
  `T_Q = 2 pi x 1e-3 [eQ / (2I(2I - 1)h)] V`.
- Hyperfine:
  `T_hf[rad/ns] = 2 pi x 1e-3 A[MHz]`.
- The spin-dynamics value contract exports ordinary-frequency `H/h` tensors:
  PyCCE in kHz and QuTiP in MHz. PyCCE applies `2 pi` during propagation.
  QuTiP callers must add that factor when constructing an angular-frequency
  Hamiltonian for a matching inverse-time unit.
- Any request for quadrupole conversion with `I < 1` must fail explicitly.

## 5. Pretraining ingestors and fixture validation

### Open databases

- QPOD: local ASE SQLite records.
- ADAQ: adapter-based HTTK/project ingestion.
- JARVIS-EFG: retained JARVIS EFG records.
- QuantumDefects.com: no bulk public API is assumed and it is excluded.

### Golden fixtures

Parser validation must not depend on installed DFT binaries. Retain complete,
version-labelled VASP and ORCA outputs and test:

- source-unit conversion;
- Cartesian component and axis order;
- tensor symmetry and tracelessness;
- SO(3) rotation equivariance;
- isotope `g_n` scaling;
- MolSpin Hamiltonian equivalence for representative integer and half-integer
  nuclear spins;
- malformed/missing blocks;
- atom ordering and cap mapping;
- repeated blocks and version-specific output variants.

## 6. Active-learning decision contract

The production decision provider must return one of:

- `calibrated_accept`;
- `calibrated_trigger`;
- `human_review`.

It must be bound to target, inference mode, checkpoint fingerprints,
calibration artifact, physical units, policy version, domain stratum, tolerance,
and OOD/support result. A trigger is not permission to launch an arbitrary
calculation: submission remains subject to reviewed backend capability,
authorization, resource policy, and persistent lifecycle state.

Failed, incomplete, spin-collapsed, source-mismatched, or incorrectly mapped
DFT outputs are never training labels.

