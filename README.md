# spinham_ml

`spinham_ml` is an in-progress Python package for predicting hybrid-DFT-quality
solid-state defect spin-Hamiltonian quantities from atomic structures and
optional low-fidelity DFT priors.

This initial implementation covers the T0/T1 foundation from
`AI_AGENT_IMPLEMENTATION_PLAN.md`:

- a versioned canonical `SpinHamRecord`
- strict structural and tensor-shape validation
- per-target and per-atom availability masks
- explicit array-unit metadata
- stable source/fidelity enums and deterministic record IDs
- atomic HDF5 round trips

It does **not** yet contain tensor physics, DFT parsers, graph construction, or a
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

The tensor conventions and numerical unit conversions require Tier H
scientific approval before this schema is consumed by T2-T5.

## Tests

```bash
pytest
```

Standard tests are CPU-only, do not contact a network, and never launch VASP or
ORCA.
