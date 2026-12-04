# Phase-1 Backend and Calculation Protocol Decision

Record: `DFT-PROTOCOL-DECISION-v0.1-draft`

> **Superseded** by [`backend_protocol_decision.md`](backend_protocol_decision.md)
> (`DFT-PROTOCOL-DECISION-v0.2`), which records the Tier H rulings on every row
> below. This file is retained only for traceability.

## Status and authority

This record is a **Tier H-style proposal awaiting scientific-owner approval**.
It is not approved production policy, does not authorize live DFT or scheduler
submission, and does not replace retained calculation evidence. No item marked
`Owner input` may be inferred from software defaults or test fixtures.

Each production-relevant row must be changed to `Approved`, `Revised`, or
`Rejected` by the scientific owner. An approved row must name the approving
owner, rationale, affected code/configuration, and required evidence.

## Current evidence baseline

The repository currently supports:

- VASP hyperfine and EFG parsing against representative fixtures;
- ORCA cluster/input preparation and EFG parsing against a representative
  fixture;
- blocked offline Quantum ESPRESSO `pw.x`, GIPAW, and DSS-only PyZFS planning;
- no production VASP or ORCA ZFS parser, no ORCA hyperfine parser, and no
  Quantum ESPRESSO target parser.

The existing fixtures are software-contract evidence, not validation of units,
frames, contributions, methods, or complete production outputs.

## Draft decisions

### Executable and route resolution

| ID | Proposed disposition | Decision |
| --- | --- | --- |
| ED-01 | Revise | Prefer an explicit binary path or versioned site profile. Any environment, module, or `PATH` fallback must be explicitly enabled and recorded. Do not silently select between equivalent-looking installations. |
| ED-02 | Owner input | Approve exact VASP, ORCA, Quantum ESPRESSO, GIPAW, PyZFS, MPI, and accelerator versions/builds. Names in the source specifications are not an approved matrix. |
| ED-03 | Accept | Record executable source, version/banner, binary hash where practical, module/runtime environment, command, and selected capability profile. Reject production parsing when version identity is unavailable. |
| ED-04 | Reject | Do not automatically substitute another backend after a missing executable. A route change is a protocol change requiring explicit selection and an approved capability. |

Required tests after approval:

- source precedence, collisions, missing/non-executable paths, stale
  configuration, and deterministic diagnostics;
- exact binding of a resolved executable to a backend/version capability;
- no fallback from a requested route without an explicit new request.

### Phase-1 target and backend matrix

| ID | Proposed disposition | Target route | Boundary |
| --- | --- | --- | --- |
| TM-01 | Accept with evidence gate | VASP hyperfine, periodic pilot route | Approve only after complete `LHYPERFINE` outputs verify units, `NGYROMAG`, isotope identity, contribution summation, atom map, and spin-state guards. |
| TM-02 | Accept with evidence gate | VASP EFG, periodic pilot route | Verify the output frame, atom map, PAW treatment, conversion, and target convergence. |
| TM-03 | Accept with evidence gate | VASP ZFS, `D_SS` only | Approved for pilot consideration in eligible spin states only. It must never be labeled total `D`; complete `LDMATRIX` evidence is required. |
| TM-04 | Reject | VASP `D_SO` | No current evidence or implementation supports a production route. Reconsider only through a new versioned decision. |
| TM-05 | Accept with evidence gate | ORCA EFG, restricted cluster route | Requires an approved geometry bridge, complete `%eprnmr` output, property frame, nucleus/cap map, and cluster-convergence evidence. |
| TM-06 | Accept with evidence gate | ORCA hyperfine, restricted cluster route | Requires approved version, method, isotope identity, relativistic/picture-change settings, requested blocks, and complete retained output. |
| TM-07 | Accept with evidence gate | ORCA ZFS for `D_SO`/multireference escalation | Requires approved triggers, method, active-space policy, separate contributions, frame mapping, and parser evidence. |
| TM-08 | Owner input | QE-GIPAW hyperfine and EFG | Keep as a candidate alternative until exact build, UPFs, PAW compatibility, units, axes, and retained outputs are approved. |
| TM-09 | Owner input | QE-PyZFS `D_SS` | Keep as a DSS-only candidate. No on-site reconstruction or `D_SO` claim may be inferred. |
| TM-10 | Reject | Standard QE-GIPAW/PyZFS as `D_SO` | No standard-component capability establishes a spin-orbit route. |
| TM-11 | Owner input | Spin strain | Select strain points, relaxation constraints, target combination, and periodic backend by host/defect family. A finite cluster must not silently produce bulk spin-strain labels. |

### Spin-orbit escalation

| ID | Proposed disposition | Rule |
| --- | --- | --- |
| TR-01 | Accept | Select escalation from defect physics and requested targets, not from ML uncertainty or benchmark percentages. |
| TR-02 | Accept with owner scope | `S < 1` does not carry an ordinary ZFS target; owner must define any effective-spin or non-collinear exceptions. |
| TR-03 | Revise | Treat atomic-number, period, element-family, and spin-density categories as escalation flags, not universal numerical thresholds. Proposed cutoffs are not validated. |
| TR-04 | Accept | Transition-metal/rare-earth centers, heavy-atom spin density, orbital degeneracy, open-shell singlet, near-degenerate states, and multireference character require SO/method review. |
| TR-05 | Reject | Do not use spin collapse, failed SCF, or low model uncertainty as a physical label or proof that `D_SO` is negligible. |
| TR-06 | Owner input | Approve a host/defect/spin regime matrix with mandatory, candidate, and out-of-scope outcomes and treatment of boundary cases. |

### ORCA geometry and electronic structure

| ID | Proposed disposition | Rule |
| --- | --- | --- |
| OR-01 | Accept | A converged periodic structure and approved strain state are the geometry source. Do not replace periodic relaxation with finite-cluster relaxation. |
| OR-02 | Accept | Covalent-host clusters require a reviewed passivation/cap map and preservation of the mapped defect-center geometry. |
| OR-03 | Revise | Cluster radii, shells, cap lengths, frozen shells, and example structures are host/defect-specific. Require size, charge, spin, cap-spin, gap, and tensor convergence. |
| OR-04 | Owner input | Approve any ionic CrystalPrep/QM/MM route, embedding classes, charge model, neutrality correction, ECP/layer choices, and force-field provenance. |
| OR-05 | Reject | Do not make the proposed ORCA radius, method, basis, ECP, embedding, or grid defaults universal. |
| OR-06 | Owner input | Approve ORCA version-specific DSS/DSO method, ROKS/UKS policy, SOC operator, DKH/X2C choice, and picture-change treatment. |
| OR-07 | Owner input | Approve basis/relativistic grids by target and element, including property bases, auxiliary bases, grid, and RI/convergence tests. |
| OR-08 | Owner input | Approve CASSCF/NEVPT2/QDPT active spaces, state averaging, roots, and acceptance criteria for multireference cases. |
| OR-09 | Accept | A method, basis, or route downgrade is a distinct fidelity/result state and cannot inherit the original route status silently. |

### Tensor combination, units, and fallback

| ID | Proposed disposition | Rule |
| --- | --- | --- |
| TZ-01 | Accept | Retain separate `D_SS`, optional `D_SO`, and total/contribution provenance. |
| TZ-02 | Accept | Combine Cartesian tensors. Never add scalar `D/E` values or independently ordered principal axes. |
| TZ-03 | Revise | Periodic `D_SS` plus ORCA `D_SO` is permitted only after compatibility of electronic state, spin, charge, geometry/strain, subspace, and frame is demonstrated. Default to a full-tensor route for multireference cases. |
| TZ-04 | Accept | Use a proper rotation `R D R^T`, cap-free atom anchors, determinant `+1`, symmetrization, and trace removal. Preserve the untransformed source tensor. |
| TZ-05 | Revise | Use the repository's reviewed ZFS scalarization convention; confirm its consistency in the retained-output pilot before production. |
| TZ-06 | Owner input | Approve spin-contamination, state mismatch, and failed-route rerouting thresholds. |
| UN-01 | Accept | Canonical storage remains MHz for ZFS/hyperfine and V/m² for EFG; destination angular-frequency conversions remain explicit. |
| UN-02 | Accept with evidence gate | Wavenumber-to-MHz and V/Å²-to-V/m² primitives are candidates; verify the unit and sign emitted by every approved software/version/block. |
| UN-03 | Owner input | Confirm ORCA output signs, component ordering, EFG constants, NGYROMAG/isotope semantics, and principal-axis tie behavior. |
| FB-01 | Accept | Fail closed on failed/incomplete calculation, missing required block, wrong unit/frame, failed SCF, spin collapse, or parser uncertainty. |
| FB-02 | Accept | Partial atom-local output requires an explicit eligible-nucleus request and faithful masks; incidental missing atoms are not partial success. |
| FB-03 | Revise | A failed SO route may retain DSS and a failure artifact, but not as canonical total ZFS. Add a decomposed-result schema before enabling this behavior. |
| FB-04 | Reject | No automatic method, basis, backend, or target downgrade may be presented as equivalent fidelity. |

### QE pseudopotentials and companion tools

| ID | Proposed disposition | Rule |
| --- | --- | --- |
| QE-01 | Owner input | Approve UPF family, species/mass, functional, scalar/relativistic variant, GIPAW/PyZFS compatibility, source, and license for every host/defect species. |
| QE-02 | Accept | Bind pseudopotential filename, source, and SHA-256. Reject changed or unlisted files in an approved production profile. |
| QE-03 | Reject | Universal `ecutrho/ecutwfc` ratios are not acceptance rules. They may be initialization hints only. |
| QE-04 | Owner input | Approve target-specific cutoffs, k-mesh, smearing, SCF, hybrid/Fock q-mesh, magnetization, and charged-cell protocol. |
| QE-05 | Accept | Demonstrate target-tensor convergence, not only total-energy convergence. |
| PG-01 | Owner input | Decide whether QE/GIPAW and PyZFS enter Phase 1 or remain blocked pilot candidates. |
| PG-02 | Accept | Standard PyZFS is DSS-only; GIPAW is hyperfine/EFG only unless a separately reviewed build proves more. |

## Production evidence requirements

For every approved backend/version/target entry:

1. retain complete inputs, geometry, outputs, software/build identity, commands,
   module/MPI environment, pseudopotentials, and hashes;
2. provide independent expected tensors, atom maps, units, frames, signs,
   component ordering, spin/electron identity, and contribution attribution;
3. include missing/truncated/duplicate block, wrong unit, wrong atom order,
   non-finite value, failed SCF, spin collapse, cap atom, and contribution
   mismatch cases;
4. run at least one authorized controlled pilot before corpus-scale use;
5. obtain independent Tier R acceptance of the manifest and expected values.

No capability is production-supported merely because preparation or synthetic
parsing succeeds.

## Approval checklist

- [ ] Scientific owner approves or revises every row above.
- [ ] Owner supplies the exact executable/version/build and host/defect/target
      matrix.
- [ ] Tier H signs the geometry, method, tensor, unit, fallback, and UPF rules.
- [ ] Minimal authorized pilots and complete retained outputs exist.
- [ ] Tier R accepts independent parser evidence.
- [ ] Code, configuration, tests, README, compatibility, provenance, limitations,
      and capability records are synchronized.

