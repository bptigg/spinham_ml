# Release compatibility and offline acceptance

## Supported execution

The Phase-1 package supports Python 3.10 through the CI-tested Python 3.14
upper bound. Dependency groups are intentionally separate:

- base: canonical records, physics, storage, DFT preparation/parsing, and
  offline lifecycle tools;
- `ml`: CPU PyTorch/e3nn/PyG model, training, and inference tools;
- `dev`: lint, build, and test tooling.

## Persisted-format matrix

| Surface | Supported version | Unsupported-data action |
| --- | ---: | --- |
| Canonical JSON/HDF5 record schema | 2 | Migrate explicitly, then re-export. |
| Record store and split manifest storage | 1 | Re-export from a compatible record corpus. |
| Dataset cache | 1 | Delete only the incompatible cache and regenerate it. |
| Training checkpoint and target scales | 1 / 2 | Retrain or refit and re-export. |
| Calibration artifact | 2 | Recompute approved calibration and re-export. |
| Prediction/inference artifact | 1 (record schema 2) | Re-run inference and export again. |
| Offline job store | 2 (version 1 migrates) | Restore a supported backup or use a reviewed migration. |
| Dry-run artifact | 1 | Re-run the immutable offline workflow. |
| Isotope configuration | 1 | Use a reviewed isotope table of the supported schema. |
| PyCCE/QuTiP value-export contract | 1 | Re-export values with the supported adapter contract. |

All readers fail closed. They do not silently coerce, downgrade, or reinterpret
an unsupported persisted version. An accepted version still requires the
artifact's unit, configuration, fingerprint, and provenance checks.
Spin-dynamics contracts are numerical value exports, not compatibility claims
for a runnable PyCCE or QuTiP simulation. Their persisted semantics are
ordinary-frequency `H/h` tensors in target-specific kHz or MHz units; target
construction or simulation is outside the contract.

## Offline CI gate

## DFT evidence compatibility

`implemented` is a fixture-conditioned parser claim only. It does not mean a
backend target is production compatible. The binding route is
[DFT-PROTOCOL-DECISION-v0.3](backend_protocol_decision.md):

- QE is the primary periodic route, but GIPAW hyperfine/EFG and DSS-only PyZFS
  ZFS remain `prepared_unsupported` until approved profiles, add-ons, real
  outputs, independent tensors, and Tier R acceptance exist.
- A retained GP-02 QE/GIPAW smoke is conditionally accepted for non-production
  executable interchange on its C/N case only; it does not close those target
  acceptance gates.
- VASP is deferred; its hyperfine/EFG parsers are fixture-conditioned and VASP
  ZFS remains unsupported.
- ORCA EFG is fixture-conditioned and restricted to the cluster route; ORCA
  hyperfine and ZFS remain unsupported.
- Open ED-02, QE-01, QE-04, TR-06, TM-11, and UN-03 data slots fail closed.

Default `unit`, `model`, `integration`, and `synthetic_plumbing` selections are
guarded against socket connections and known DFT/scheduler subprocesses.
`live` tests are opt-in and are not required CI checks.

The synthetic end-to-end path is CPU-only and expected to remain small-memory.
On the WP6 validation host, the single-process training/inference/export smoke
test completed in 10.68 seconds wall time with 1,079,664 KiB peak RSS. CI should
treat 30 seconds and 1.5 GiB peak RSS as review thresholds for the equivalent
CPU-only workload, not as scientific performance requirements. Correctness
tests do not substitute for those resource measurements. No DFT executable,
scheduler, network endpoint, or GPU is required.

## Package acceptance

CI builds a wheel and source distribution, installs each into a clean
environment outside the checkout, and verifies import plus the packaged isotope
resource. Unit tests use base plus development dependencies; model tests use
the `ml` group; integration tests exercise retained parser/storage fixtures and
the deterministic synthetic path.
