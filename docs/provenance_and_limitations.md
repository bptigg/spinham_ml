# Provenance, licensing, and release limitations

This document is the release inventory for software, data, fixtures, and
downstream interfaces. It distinguishes repository licensing from permission
to retain or redistribute third-party scientific data.

## Licensing boundaries

- The `spinham_ml` source package is distributed under the BSD-3-Clause terms
  in [LICENSE](../LICENSE). That license does not grant rights to
  third-party data, reference documents, DFT outputs, host structures, or
  external software.
- A value exported for another program is not a simulation performed by that
  program. No external downstream process is launched by the base test suite.
- Data ingestors are offline parsers. Their availability does not establish
  that a source dataset may be downloaded, retained, trained on, or
  redistributed.

## Package and reference inventory

| Category | Retained or referenced assets | Provenance and redistribution status |
| --- | --- | --- |
| Package code | Python modules under `spinham_ml/` and tests | Repository-owned for this project and covered by `LICENSE`, subject to retained-history attribution. |
| Isotope metadata | `configs/isotopes.yaml`, `spinham_ml/resources/isotopes.yaml` | Numeric values are attributed in YAML to IAEA nuclear-moment reports. They are scientific reference data, not a claim that the IAEA reports or an entire database can be redistributed under the package license. |
| QPOD | `tests/fixtures/minimal_qpod.db` | Purpose-built ASE-SQLite-shaped fixture with synthetic values. It is not a QPOD row and its named parser format is not source evidence. |
| ADAQ | `tests/fixtures/adaq/records.json` | Purpose-built synthetic adapter input. No upstream ADAQ project data is retained. |
| JARVIS-EFG | `tests/fixtures/jarvis_efg/records.json` | Purpose-built synthetic adapter input. No JARVIS project data is retained. |
| VASP/ORCA parser evidence | `tests/fixtures/vasp_OUTCAR.txt`, `tests/fixtures/orca.out` | Hand-authored minimal format snippets. They are not retained production outputs and provide no production parser or scientific validation evidence. |
| Host structures | `configs/hosts/*.yaml` | Placeholders only. No reviewed host structure or third-party crystal geometry is included. |
| Materials Project | None | Ingestion remains disabled. No source data or redistribution grant is implied. |
| MolSpin interface | Pinned `big_merge-1` reference in the MolSpin adapter | The adapter preserves a documented source branch and commit. It emits values only; no MolSpin executable result is retained or claimed. |
| PyCCE interface | `spinham_ml/export/spin_dynamics.py` | Versioned, dependency-free values follow the PyCCE `H = S D S + S A I + I P I` form and ordinary-frequency kHz convention reviewed against upstream docs/source at `MICCoMpy/PyCCE` commit `d74d3cb683bf3caa07231654314e554f440833b4`. PyCCE applies `2 pi` internally during propagation. No upstream package is imported, vendored, or executed here. |
| QuTiP interface | `spinham_ml/export/spin_dynamics.py` | Versioned, dependency-free `H/h` values use ordinary-frequency MHz. QuTiP defines no coupling units; stable dynamics documentation uses angular-frequency coefficients such as `2 pi * 0.1`, so callers must perform the `2 pi` conversion when their time unit is inverse MHz. No QuTiP package is imported or executed here. |
| Planning references | Four tracked PDF companions and their Markdown source companions at the repository root or under `docs/` | Repository planning/reference artifacts, not scientific data. Confirm authorship and any externally sourced figures or quotations before redistribution outside the project. |

The synthetic fixture inventory, reproduction commands, and SHA-256 values are
recorded in [the fixture provenance note](../tests/fixtures/README.md).

### Tracked reference PDFs

These are development reference/plan companions, not package data or scientific
fixtures. Their presence in Git does not itself establish third-party
redistribution permission for any copied quotation or figure.

| File | SHA-256 |
| --- | --- |
| `DFT Software Comparison & Scientific Reference for Solid-State Spin Defects.pdf` | `3b61c98607ec49fd16a1f47816e4c5bbcabff43744b664c6f64ba757c29f3997` |
| `Spin Defect Parameter Predictor Implementation Plan (1).pdf` | `29be1846556c08760cf56e3b56aab322fb584293f6426be89e78837fd6087ff3` |
| `Spinhamml Conformal Calibration Policy Study.pdf` | `42357ff055c01eedb4c34c36c6d3bea96179e66a1865df67c83dd95e59e3e5e1` |
| `spinham_ml Production Pipeline, Backend Rules, & Active-Learning Specification.pdf` | `71ab946635ba02c7a6807180c104e40e54f10f423b295a762b84589d79d991f4` |

## Current release limitations

1. **Backend scope:** [DFT-PROTOCOL-DECISION-v0.3](backend_protocol_decision.md)
   is the current route and evidence rule. `implemented` means
   fixture-conditioned only: VASP hyperfine/EFG and ORCA EFG have no production
   evidence. QE is the primary periodic route, but GIPAW hyperfine/EFG and
   DSS-only PyZFS ZFS are all `prepared_unsupported`; VASP is deferred; VASP
   ZFS, ORCA hyperfine, and ORCA ZFS remain unsupported. No capability is
   production-supported.
2. **Parser evidence:** retained snippets are synthetic control-flow fixtures.
   Production parser acceptance requires complete outputs from supported
   versions plus independent expected tensors and controlled pilot runs.
3. **Calibration:** ensemble spread remains uncalibrated. Production decisions
   require an approved policy and a compatible frozen-corpus calibration
   artifact. Synthetic calibration exercises software contracts only.
4. **Active learning:** the orchestrator is synthetic/offline. It does not
   authorize scheduler submission, real DFT execution, or production
   acquisition. Parsed records remain source-restricted and exact-geometry
   deduplication is an explicit limitation.
5. **Open data:** Materials Project ingestion is deferred. QPOD hyperfine
   principal values are an auxiliary masked target, not full physical tensors
   with orientation. External datasets require their own provenance and
   redistribution review.
6. **Isotope identity:** schema v2 does not embed per-atom isotope mass
   numbers. Inference requires explicit isotope metadata; unknown or unresolved
   isotopes fail downstream physical export.
7. **Downstream dynamics:** both targets export ordinary-frequency `H/h`
   tensors in row-major `xyz` order with explicit atom indices. PyCCE uses kHz
   and supplies the `2 pi` propagator factor internally. QuTiP uses MHz, but
   leaves units to the caller; the caller must multiply by `2 pi` when its
   solver uses angular frequencies with inverse-MHz time. Partial or untagged
   batch atom data, unresolved or inconsistent isotopes, unsupported
   Hamiltonian terms, and spin-incompatible terms fail closed. The adapters
   emit values only; no PyCCE or QuTiP Hamiltonian or simulation has been
   executed.
8. **Scientific completion:** no real Phase-1 DFT campaign, real-data
   checkpoint ensemble, approved calibration population, or live
   scheduler/DFT validation is supplied by the offline package.

The open v0.3 data slots are backend/add-on identities, QE-01 UPFs, QE-04
calculation settings, TR-06 regime data, TM-11 strain data, and UN-03
unit/sign/component evidence. Empty slots fail closed and must not be populated
from implementation defaults.

These limitations must remain synchronized with the implemented capabilities in
[README.md](../README.md), [the compatibility matrix](compatibility.md), and
[the Phase-1 roadmap](../PHASE1_NEXT_STEPS.md).
