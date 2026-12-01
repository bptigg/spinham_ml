# spinham_ml

`spinham_ml` is an in-progress Python package for predicting hybrid-DFT-quality
solid-state defect spin-Hamiltonian quantities from atomic structures and
optional low-fidelity DFT priors.

This implementation covers T0/T1, T2 physics, and the T3 integration scaffold
from `AI_AGENT_IMPLEMENTATION_PLAN.md`:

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

It does **not** yet contain HDF5 indexing, graph construction, training, or a
model.

## Installation

Python 3.10 or newer is supported. The base installation is CPU-safe and does
not require PyTorch, VASP, ORCA, or network access.

```bash
python -m pip install -e .
python -m pip install -e '.[dev]'
```

The optional dependency groups are intentionally separated:

- `ml`: PyTorch, torch-geometric, and e3nn
- `dft`: ASE and pymatgen for periodic structure workflows
- `dev`: pytest and lint tooling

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

## Schema conventions

- Cartesian positions, cell vectors, and defect centers use Angstrom.
- Cell vectors are stored row-wise: `cell[i]` is lattice vector `i`.
- Periodic records require a finite, nonsingular 3 x 3 cell.
- Non-periodic cluster records require `cell=None`.
- ZFS and EFG targets must be symmetric and traceless.
- Spin-strain tensors must be symmetric in each tensor pair and traceless over
  the first pair.
- Labels marked available by a global mask must be present. Hyperfine and EFG
  records additionally use per-atom masks for partial labels.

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
registry registration, VASP/ORCA preparation, and parser-to-`SpinHamRecord`
normalization. VASP accepts implemented `hyperfine` and `efg` targets; ORCA
currently accepts EFG. Requested targets must produce at least one eligible
source atom, parser failures identify the file/block, and invalid charged VASP
requests require an explicit `NELECT` setting.

Periodic ORCA cluster carving uses a minimum-image search for skewed cells,
records output-to-source mappings, and caps detected severed bonds.
`spinham_ml.data` enumerates deterministic single/multi-site defect recipes,
nearby dopants, charge/spin states, and all six engineering-shear Voigt modes.

The retained VASP and ORCA outputs are representative conversion fixtures.
Production parsing remains gated on complete retained outputs from multiple
real VASP and ORCA releases with executable expected-tensor oracles.

## Tests

```bash
pytest
```

Standard tests are CPU-only, do not contact a network, and never launch VASP or
ORCA.
