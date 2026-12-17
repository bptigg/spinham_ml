# Phase-1 Backend and Calculation Protocol Decision

Record: `DFT-PROTOCOL-DECISION-v0.3`
Supersedes: [`DFT-PROTOCOL-DECISION-v0.1-draft`](backend_protocol_decision_v0.1_draft.md)
and the earlier v0.2 rulings, which made VASP the first periodic pilot route.

## Status and authority

- **Ruling authority:** Tier H, recorded 2026-12-04 by Claude Sonnet 5.5 (a Tier H
  fallback model) at the project owner's request. Rulings are limited to
  approving, revising, or rejecting the v0.1 rows. No new scientific value,
  software version, threshold, pseudopotential, or protocol parameter was
  invented.
- **Owner ratification (2026-12-04):** the project owner approved the v0.2
  rulings with one amendment: Quantum ESPRESSO, which is already installed, is
  the **primary periodic route**, ahead of VASP. This version applies that
  amendment. The remaining data slots are still open.
- **Observed environment (read-only check, 2026-12-04):** the site module
  `quantum-espresso/7.6/gcc-14.2.0/ompi-4.1.6/scalapack-2.2.0/openblas-3.30/fftw-3.3.10`
  provides `pw.x`, but its `bin` directory contains **no `gipaw.x`**, and no
  `pyzfs` is importable or on `PATH`. No VASP executable is visible. ORCA
  6.0.1, 6.1.0, and 6.1.1 modules exist. `ESPRESSO_PSEUDO` is unset. The module
  sets `QUES_BIN`, not the `QE_BIN` name proposed in the source specification,
  and `pw.x` is only on `PATH` after the module is loaded. Hyperfine, EFG, and
  ZFS on QE therefore require add-ons that are not yet installed.
- **Subsequent status (2026-12-10):** explicit-path inspection finds the
  QE 7.6 `pw.x` and separately built QE-GIPAW 7.6 `gipaw.x`. Their pair passed
  GP-02 interchange for the retained C/N smoke and is conditionally accepted
  for that non-production purpose only. The current `$ESPRESSO_PSEUDO` tree is
  partial; no approved per-species production profile, independent expected
  tensor, QE-04 protocol, or GP-07 reconstruction validation exists. See the
  [current handoff](../HANDOFFS.md) for the distinction between the root UPF
  set and additional nested candidates.
- **What this record does:** fixes the rules Tier M may implement offline.
- **What it does not do:** it does not authorize live DFT, scheduler submission,
  data acquisition, or any production-support claim. Production support requires
  the evidence gates in this record and Tier R acceptance.
- **Open owner data:** rows marked `Revised (data slot)` define a rule and an
  empty slot. The slot stays empty, and the route fails closed, until the project
  owner supplies the data in a later versioned amendment.

### Ruling vocabulary

| Ruling | Meaning |
| --- | --- |
| Approved | The v0.1 disposition and its rule text are binding as written. For a v0.1 row that rejected a source-proposal item, the item stays excluded. |
| Revised | The rule text in this record replaces the v0.1 text. |
| Revised (data slot) | The rule is binding; the required owner data is absent. The route is blocked until an amendment fills the slot. |
| Rejected | The v0.1 row itself is not adopted. No row received this ruling. |

## Current evidence boundary (updated 2026-12-10)

- VASP hyperfine and EFG parse against a representative fixture; ORCA cluster
  preparation and EFG parsing against a representative fixture.
- QE target execution remains blocked for production use, and all three target
  parsers remain unaccepted. The one retained GP-02 `pw.x`-to-`gipaw.x` smoke
  is a non-production interchange exception, not parser or target validation.
- VASP/ORCA ZFS and ORCA hyperfine are unsupported.
- `implemented` in `BackendCapabilityStatus` means **fixture-conditioned parser
  implemented**, not production supported (see ruling PF-05).

## Rulings

### Executable and route resolution

| ID | Ruling | Binding rule |
| --- | --- | --- |
| ED-01 | Revised | Resolution order is: (1) explicit executable path in the request; (2) a named, versioned site profile; (3) environment/module/`PATH` lookup **only when explicitly enabled**. Ambient `PATH` lookup is disabled by default. The winning source is recorded. Two sources that resolve to different files are an error, not a precedence tie-break, unless the higher-precedence source is an explicit path. |
| ED-02 | Revised (data slot, partly filled) | Supported builds are data in a versioned backend profile; an empty or absent profile means no production capability. **Filled by the owner:** QE 7.6 `pw.x` from the site module named in the status section is the primary periodic candidate. Its profile entry must use the explicit absolute `bin` path (the resolver never runs `module load` and must not rely on `QE_BIN`/`QUES_BIN`), and must record the module name and the version banner from the first retained output. A separately built QE-GIPAW 7.6 `gipaw.x` has passed the GP-02 interchange smoke for one C/N case only. **Still open:** the production profile and evidence for the GIPAW build, PyZFS version/interface, MPI settings, the ORCA build to use among 6.0.1/6.1.0/6.1.1, and any VASP build. |
| ED-03 | Approved | Resolution records source, version/banner, binary hash where practical, module/runtime environment, command, and selected capability profile. Production parsing is rejected when version identity is unavailable. |
| ED-04 | Approved | Never substitute another backend, version, or method after a missing or unsupported executable. Return a structured not-found error. A route change requires a new explicit request against an approved capability. |

### Target and backend matrix

**Route priority (owner direction):** (1) Quantum ESPRESSO periodic route;
(2) ORCA restricted cluster route; (3) VASP, deferred. VASP rows keep their
conditions, but VASP is outside the first pilot wave. It re-enters only if the
owner confirms an executable and licence and amends this record.

| ID | Ruling | Binding rule |
| --- | --- | --- |
| TM-01 | Revised | VASP hyperfine is deferred and not a first-wave pilot. If it re-enters, it remains fixture-conditioned until complete `LHYPERFINE` outputs verify units, `NGYROMAG` semantics, isotope identity, contribution summation, atom map, and spin-state guards. |
| TM-02 | Revised | VASP EFG is deferred and not a first-wave pilot. If it re-enters, output frame, atom map, PAW treatment, unit conversion, and convergence must first be verified. |
| TM-03 | Revised | VASP ZFS is deferred. If it re-enters it is `D_SS` only, in eligible collinear spin states (`S >= 1`), never labelled total `D`, and no VASP ZFS parser is written before its evidence package exists. |
| TM-04 | Approved | VASP is excluded as a `D_SO` route. |
| TM-05 | Approved | ORCA EFG is a restricted cluster route, not a replacement for periodic EFG. It requires an approved geometry bridge, complete `%eprnmr` output, property frame, nucleus/cap map, and cluster-convergence evidence. |
| TM-06 | Approved | ORCA hyperfine is a restricted cluster pilot candidate. It remains unsupported until an approved version, method, isotope identity, relativistic settings, requested blocks, and complete retained output exist. |
| TM-07 | Revised | ORCA ZFS is the candidate route for `D_SO` and multireference ZFS, but **no Phase-1 production label may use it** until the trigger matrix (TR-06), method (OR-06 to OR-08), and combination compatibility (TZ-03) are filled and a pilot is accepted. Implementing a parser for it is out of scope for the first Tier M wave. |
| TM-08 | Revised | QE-GIPAW hyperfine and EFG are the **primary periodic route** for those targets. They stay `prepared_unsupported` until GIPAW-compatible UPFs are approved (QE-01), and complete retained `pw.x` plus `gipaw.x` outputs with independent expected tensors exist. The available separate GIPAW build has only the non-production GP-02 interchange result, not an independent expected tensor. GIPAW is hyperfine/EFG only. |
| TM-09 | Revised | QE-PyZFS `D_SS` is the **primary periodic ZFS route**, DSS-only and never total `D`. It stays `prepared_unsupported` until PyZFS is installed, its version and wavefunction interface (for example `qeh5`/HDF5 or cube) are recorded, and complete retained outputs with an independent expected tensor exist. It carries no on-site-reconstruction or `D_SO` claim. |
| TM-10 | Approved | Standard QE-GIPAW/PyZFS is not a `D_SO` route. |
| TM-11 | Revised | Spin strain is restricted to **periodic relaxed** routes. A finite ORCA cluster never produces bulk spin-strain labels. The first pilot backend is QE `pw.x` (relaxation) with the QE add-ons above for the strained targets. The strain points, relaxation constraints, and target-combination rule are data slots filled per host/defect family by the owner; Tier M must not introduce new strain values. |

### Spin-orbit escalation

| ID | Ruling | Binding rule |
| --- | --- | --- |
| TR-01 | Approved | Escalation is chosen from defect physics and requested targets, never from model uncertainty or benchmark percentages. |
| TR-02 | Approved | `S < 1` carries no ZFS target (`mask_zfs` false). Effective-spin or non-collinear exceptions are a data slot for the owner. |
| TR-03 | Approved | Atomic-number, period, element-family, and spin-density categories are escalation flags, not numerical production thresholds. The source's cutoffs and benchmark percentages are unvalidated and unused. |
| TR-04 | Approved | Transition-metal or rare-earth centers, substantial heavy-atom spin density, orbital degeneracy, open-shell singlet, near-degenerate states, and multireference character are escalation-review flags. |
| TR-05 | Approved | Spin collapse, failed SCF, or low model uncertainty is never a physical label or proof that `D_SO` is negligible. |
| TR-06 | Revised (data slot) | The host/defect/spin regime matrix is a data slot. Until filled, Phase-1 production ZFS labels are limited to defects with **no** TR-04 flag; a flagged defect is out of Phase-1 production scope and fails closed with a `requires_so_review` reason. Tier M must not decide which defects are flagged beyond the explicit TR-04 categories. |

### ORCA geometry and electronic structure

| ID | Ruling | Binding rule |
| --- | --- | --- |
| OR-01 | Approved | The converged periodic structure and approved strain state are the geometry source. Finite-cluster relaxation never replaces periodic relaxation. |
| OR-02 | Approved | Covalent-host clusters require a reviewed passivation/cap map and preserved defect-center geometry. |
| OR-03 | Approved | Cluster size, shells, cap lengths, and frozen shells are per-host/defect and need size, charge, spin, cap-spin, gap, and tensor convergence evidence. |
| OR-04 | Revised (data slot) | The ionic CrystalPrep/QM/MM route is out of Phase-1 scope. Admitting it requires an amendment that fixes embedding classes, charge model, neutrality correction, ECP/layers, and force-field provenance. |
| OR-05 | Approved | The source's ORCA radius, method, basis, ECP, embedding, and grid values are not cross-host production defaults. |
| OR-06 | Revised (data slot) | ORCA DSS/DSO method, ROKS/UKS policy, SOC operator, DKH/X2C choice, and picture-change treatment are blocked data slots. |
| OR-07 | Revised (data slot) | Basis, relativistic, auxiliary-basis, and grid choices per target and element are blocked data slots. |
| OR-08 | Revised (data slot) | CASSCF/NEVPT2/QDPT active spaces, state averaging, roots, and acceptance criteria are blocked data slots. Multireference routes are out of the first Tier M wave. |
| OR-09 | Approved | A method, basis, or route downgrade is a distinct fidelity state and never inherits the original route's status. |

### Tensor combination, units, and fallback

| ID | Ruling | Binding rule |
| --- | --- | --- |
| TZ-01 | Approved | Keep `D_SS`, optional `D_SO`, and total tensors, with contribution provenance. |
| TZ-02 | Approved | Combine Cartesian tensors. Never add scalar `D`/`E` or independently ordered principal values. |
| TZ-03 | Approved | Periodic `D_SS` plus ORCA `D_SO` is permitted only after a demonstrated compatibility check of electronic state, spin, charge, geometry/strain, subspace, and frame. Multireference cases default to the full ORCA tensor. |
| TZ-04 | Approved | Frame mapping uses a proper rotation `R D R^T`, determinant `+1`, cap-free anchor atoms, then symmetrization and trace removal. The untransformed source tensor is preserved. |
| TZ-05 | Revised | Scalarization uses the repository's reviewed `zfs_to_scalars` convention in [physics.py](../spinham_ml/physics.py). For a traceless tensor its `D` equals `3/2 D_zz`; the project convention is kept because it also fixes axis selection and ordering. Pilot evidence must confirm consistency. |
| TZ-06 | Revised (data slot) | Spin-contamination, state-mismatch, and rerouting thresholds are blocked data slots. Until filled, any contamination or mismatch indicator fails closed. |
| UN-01 | Approved | Canonical storage stays MHz for ZFS/hyperfine and V/m² for EFG. Angular-frequency conversion happens only at the documented downstream export boundary. |
| UN-02 | Revised | Wavenumber-to-MHz and a.u./V/Å²-to-V/m² constants stay candidate primitives. Each approved software/version/block must show the emitted unit and sign in retained output before the primitive is used for production. |
| UN-03 | Revised (data slot) | ORCA output signs, component ordering, EFG constants, `NGYROMAG`/isotope semantics, and principal-axis tie behavior are blocked until retained output verifies them. |
| FB-01 | Approved | Fail closed on a failed or incomplete calculation, missing required block, wrong unit or frame, failed SCF, spin collapse, or parser uncertainty. |
| FB-02 | Approved | A partial atom-local result requires an explicit eligible-nucleus request and faithful masks. An incidental missing atom is not a partial success. |
| FB-03 | Revised | A failed SO route may retain `D_SS` and a failure artifact, but not as canonical total ZFS. Until a decomposed-result schema is approved by Tier H, such results stay outside `SpinHamRecord`. |
| FB-04 | Approved | No automatic method, basis, backend, or target downgrade is presented as equivalent fidelity. |

### QE pseudopotentials and companion tools

| ID | Ruling | Binding rule |
| --- | --- | --- |
| QE-01 | Revised (data slot) | The UPF family, species mass, functional, scalar/relativistic variant, GIPAW/PyZFS compatibility, source, and license per species are blocked data slots. They remain the **highest-priority owner data**: `$ESPRESSO_PSEUDO` is configured, but its generated root set is partial and no per-species production profile is approved. |
| QE-01a | Amended 2026-12-07 | See [QE-PILOT-SET-REVIEW-v0.1](qe_pilot_set_tier_h_review.md). The site `pw.x` plus the separately built `gipaw.x` is a conditionally approved pilot candidate. Only C, O and Mg among the original 103-file host set had `PP_GIPAW`; the later 154-file set is addressed in QE-01b and QE-01c. Every species in a cell must be GIPAW-capable. |
| QE-01b | Amended 2026-12-07 | See [QE-UPF-SET-REVIEW-v0.2](qe_upf_set_v2_tier_h_review.md). The regenerated 154-file PSlibrary set (all with `PP_GIPAW`) is rejected as built: every GIPAW reconstruction radius is 0 and 110 files have an invalid GIPAW core-orbital block. The generator must also set `use_paw_as_gipaw=.true.`, and the doctor gate must validate radii and core occupancy before the set is reconsidered. |
| QE-01c | Status update 2026-12-10 | UP-02/03/04 have since been implemented and the root 154-file set regenerated. A static recheck found 88 UP-03 passes and 66 failing variants across 55 elements; two Au inputs failed generation. Additional nested fallback collections make the recursive aggregate doctor result partial. No whole set is approved. The GP-02 C/N run was conditionally accepted for non-production interchange only; QE-04 and GP-07 remain open. See [the current handoff](../HANDOFFS.md) and [next steps](next_steps.md). |
| QE-01d | Added 2026-12-10, amended v0.3 (QE01-12 user-supplied intake) | See [QE-01-SPECIES-POLICY-v0.3](qe01_species_policy_tier_h_decision.md). Family is the root PSlibrary 1.0.0 PBE PAW set only; one hash-pinned file per element, non-`l` variants; the 66 UP-03 failures stay excluded; eight pilot species (C, N, B, O, Mg, Si, P, H) are pinned in `configs/qe_species_pins.yaml`; each QE species type binds UPF hash, isotope, mass, g-factor and Q. Species interchange smokes pass for C, N, B, O, Mg, Si, P and fail for H (NaN Fermi contact), so H is blocked for GIPAW targets. QE target capabilities remain `prepared_unsupported`. |
| QE-02 | Approved | An approved profile binds each pseudopotential's filename, source, and SHA-256. Changed or unlisted files are rejected. |
| QE-03 | Approved | Universal `ecutrho/ecutwfc` ratios are initialization hints only, never acceptance rules. |
| QE-04 | Revised (data slot) | Target-specific cutoffs, k-mesh, smearing, SCF, hybrid/Fock q-mesh, magnetization, and charged-cell protocol are blocked data slots. |
| QE-05 | Approved | Convergence is shown on the target tensor, not on total energy alone. |
| PG-01 | Revised | QE (`pw.x`, GIPAW, DSS-only PyZFS) is the Phase-1 primary periodic route, as a candidate. It is not production-supported until add-ons are installed and the evidence gates pass. Tier M may prepare offline request layouts and readiness checks now, but writes a QE target parser only from retained real outputs supplied by the owner, never from invented formats. |
| PG-02 | Approved | Standard PyZFS is `D_SS`-only and GIPAW is hyperfine/EFG-only, unless a separately reviewed build proves more. |

### Presets, provenance, and fixtures

| ID | Ruling | Binding rule |
| --- | --- | --- |
| VA-01 | Approved | The VASP presets (400/520 eV, Gamma-only k-points, high/low tags) are scaffolding. Prepared inputs and manifests must mark them non-production. |
| OR-10 | Approved | The ORCA BP86/B3LYP templates are fixture scaffolding. Prepared inputs and manifests must mark them non-production. |
| PF-01 | Approved | Keep the existing fixture-manifest concepts. |
| PF-02 | Approved | Production manifests additionally bind input files, geometry hash, charge/spin, source atom map and caps, executable/build identity, command/MPI/scheduler, UPFs and hashes, functional/basis/relativity, requested blocks, units/frame, contributions, calculation status, and parser version. |
| PF-03 | Approved | Every backend/version/target claim needs complete real outputs and independently computed expected tensors. |
| PF-04 | Approved | Parser fixtures include missing, truncated, and duplicate blocks; wrong units; wrong atom/species order; non-finite values; failed SCF; spin collapse; cap atoms; and contribution mismatch. |
| PF-05 | Approved | `implemented` means fixture-conditioned. Add an explicit evidence level so documentation and APIs cannot read it as production support. |
| PF-06 | Approved | Preparation or synthetic parsing success never makes a capability production-supported. |

## Tier M implementation instructions

**Audience:** a Tier M model (for example GPT-6.1 Terra or MAI Code 2 working from
this record). Implement only what is listed. Everything is offline and
deterministic.

### Ground rules

1. Read `HANDOFFS.md` first, then this record. Append a handoff when finished.
2. Do not run live DFT, a scheduler, network access, or any probing of real
   executables in tests. Executable and version probes must be injectable and
   mocked.
3. Do not populate any `data slot`. Do not invent versions, UPFs, cutoffs,
   thresholds, strain values, or regime lists. Ship empty/absent defaults that
   fail closed.
4. Do not change `SpinHamRecord`, schema units, tensor conventions, or masks. A
   decomposed-ZFS schema, structure-equivalence, and isotope identity are
   separate Tier H decisions.
5. Do not add a VASP ZFS, ORCA hyperfine, ORCA ZFS, or VASP parser. Do not
   write any QE target parser from an assumed output format; QE parsers are
   written only after the owner supplies retained real `pw.x`, `gipaw.x`, or
   PyZFS output, and then as a separate reviewed task.
6. QE is the primary route. Where a task below says "backend", implement and test
   QE first; keep VASP and ORCA behavior unchanged.
6. Keep all existing tests passing and keep existing fixtures valid (the new
   fields below must default so current manifests and capabilities still load).
7. Add only focused tests that would fail without the change. Prefer the
   existing test files `tests/test_dft_backend_contracts.py`,
   `tests/test_dft_backends.py`, and `tests/test_physics.py`.

### M-1: Evidence level on capabilities (PF-05, PF-06)

In [base.py](../spinham_ml/dft_backends/base.py), add an evidence-level enum
(for example `fixture_conditioned`, `pilot_pending`, `production`) and an
optional `evidence_level` field on `BackendCapability` with a default of
`fixture_conditioned` for `IMPLEMENTED` targets. Validate it in
`__post_init__`. Rules:

- No capability may be `production` in this change.
- A `BLOCKED` or `PREPARED_UNSUPPORTED` target must not carry a production
  evidence level.

Tests: default value, invalid value rejected, production not constructible
without an approved profile, existing VASP/ORCA/QE capabilities unchanged in
status.

### M-2: Executable resolver (ED-01 to ED-04, ED-03)

Create `spinham_ml/dft_backends/resolver.py` with:

- a frozen `ResolvedExecutable` (path, source, optional version string, optional
  SHA-256, command) and a `BackendNotFoundError` deriving from `DFTConfigError`;
- a resolver taking, in precedence order, an explicit path, a profile mapping,
  and an `allow_ambient_lookup` flag that defaults to `False`;
- injectable `which`, `is_executable`, `version_probe`, and `hash_file`
  callables so tests need no real binaries;
- the source recorded on every result, and a conflict error when two enabled
  sources resolve to different files without an explicit path;
- no fallback to a different backend or version;
- QE specifics: `pw.x`, `gipaw.x`, and `pyzfs` resolve independently. A missing
  add-on yields a structured error naming the missing tool and leaves that
  target `prepared_unsupported`; it never downgrades to another method. The
  resolver must not execute `module load` or read `QUES_BIN`/`QE_BIN` implicitly.

Then route [qe.py](../spinham_ml/dft_backends/qe.py) availability checks
(`_tool_available` and the `tool_probe` argument, around lines 239 and 549)
through the resolver while preserving the injectable `tool_probe` contract used
by existing tests. Ambient `PATH` lookup in QE must remain behavior-compatible
only where existing tests require it; if a test depends on implicit `PATH`
lookup, make it opt in explicitly rather than reverting the default.

Tests: precedence, collision, missing path, non-file, non-executable, stale
profile, deterministic message text, ambient lookup off by default, source
recorded, and no substitution.

### M-3: Backend profile loader (ED-02, QE-02)

Add a versioned `configs/dft_backends.yaml` and a loader (in the resolver module
or a sibling) that:

- ships with `profiles: {}` (no approved version) and a schema version; the
  repository must not hard-code site paths. The owner supplies a site profile
  (for the QE 7.6 module this is the explicit `pw.x` path plus the module name);
- validates a profile entry shape (backend, exact version/build string,
  executable path per tool, optional module name, optional pseudopotential
  name/source/SHA-256 entries), allowing a tool such as `gipaw.x` to be
  explicitly absent. For QE, a runtime-eligible GIPAW entry additionally binds
  the isotope mass number, atomic mass, nuclear g-factor, quadrupole moment,
  UPF origin, intake provenance when user-supplied, and interchange evidence
  status. One profile must not mix pseudopotential origins;
- rejects unknown keys, empty versions, non-hex or wrong-length hashes, and
  duplicate profile names;
- requires a live pseudopotential hash to match the profile pin before QE
  preparation; a missing, drifted, unbound-isotope, pending, or failed pin is
  rejected for a GIPAW target;
- exposes "no approved profile" as a deterministic fail-closed result.

Package the file in the same way as the existing resources if loaded at
runtime, and update `MANIFEST.in`/`pyproject.toml` package data only as needed.
Tests: empty file means no capability, malformed entries rejected, hash
validation.

### M-4: Production manifest fields (PF-02, PF-04)

Extend the fixture-manifest validation in
[base.py](../spinham_ml/dft_backends/base.py) with an optional production block
containing the PF-02 fields. Rules:

- Existing synthetic manifests validate unchanged.
- A manifest declaring a production evidence level must supply every PF-02 field
  and an approved profile reference, otherwise it is rejected.
- No manifest may be accepted at a production level in this change; the check
  must exist and be tested with synthetic negative cases.

Add the PF-04 adversarial cases that are already expressible against the
current VASP/ORCA fixtures (missing, truncated, and duplicate blocks; wrong
units; non-finite values; wrong atom order). Do not fabricate real outputs.
List the cases that need real data in the handoff.

### M-5: Non-production marking (VA-01, OR-10)

Make prepared QE, VASP, and ORCA inputs and their manifests state that the preset
settings are non-production scaffolding. For QE, which already marks its request
as offline-only, add the explicit non-production marker without changing any
caller-supplied cutoff or k-grid. Add a regression test that the marker is
present in the prepared provenance. Do not change any numerical preset.

### M-6: Tensor-combination helpers (TZ-01 to TZ-04, TZ-05)

First inspect [physics.py](../spinham_ml/physics.py) for existing rotation,
symmetrization, and trace-removal helpers; reuse them. Add only what is missing:

- an in-memory contribution container holding `D_SS`, optional `D_SO`, optional
  total, plus a frame and provenance label (not a `SpinHamRecord` field);
- a proper-rotation transform (`R D R^T`) that rejects `det(R) != +1`,
  non-orthogonal `R`, and non-finite input, and returns a symmetric traceless
  tensor while leaving the source tensor untouched;
- a combiner that adds Cartesian tensors only and rejects scalar `D`/`E` input;
- a guard that refuses to present a `D_SS`-only object as total ZFS.

Tests: rotation round trip, determinant and orthogonality rejection, trace and
symmetry enforcement, equal result to adding Cartesian tensors, scalar input
rejected, DSS-only not total, and `zfs_to_scalars` giving the same `D` as
`3/2 D_zz` on a traceless tensor.

### M-7: Regime guard (TR-02, TR-05, TR-06)

Add a pure function that classifies a request from explicit inputs (spin
multiplicity, TR-04 category flags supplied by the caller) into: `no_zfs_target`
(`S < 1`), `requires_so_review` (any TR-04 flag), or `eligible_dss_pilot`. It
must not infer flags from element lists or thresholds, and it must not consume
model uncertainty or SCF status. Wire it into backend target validation only as
a fail-closed check on ZFS requests. Tests: each outcome, no inference from
element numbers, uncertainty ignored.

### M-8: Documentation synchronization

In the same change, update `README.md`, `docs/provenance_and_limitations.md`,
`docs/compatibility.md`, `docs/course_of_action.md`,
`docs/pipeline_spec.md`, and `PHASE1_NEXT_STEPS.md` Step 2 so that:

- `implemented` is described as fixture-conditioned;
- this record's id and rulings are cited, with the open data slots listed;
- QE is the primary periodic route but remains `prepared_unsupported` for all
  three targets (GIPAW and PyZFS not installed, no retained outputs); VASP is
  deferred; VASP ZFS, ORCA hyperfine, and ORCA ZFS stay unsupported;
- no document claims a production capability.

### M-9: Pilot preparation (no execution)

Do not run anything, install software, or load modules. Produce a pilot request
checklist in the handoff, in this priority order, listing what the owner must
supply before Tier M can prepare input requests:

1. **QE periodic pilot, hyperfine/EFG:** `gipaw.x` built for QE 7.6; a
   GIPAW-compatible UPF set with hashes (QE-01); host, defect, charge, spin
   state, relaxed geometry; cutoffs, k-mesh, smearing, SCF thresholds, and any
   hybrid settings (QE-04).
2. **QE periodic pilot, `D_SS` ZFS:** PyZFS installed with its version and
   wavefunction interface (HDF5 or cube) recorded; an eligible `S >= 1`,
   collinear defect with no TR-04 flag.
3. **ORCA EFG cluster pilot (second route):** the ORCA build to use among the
   installed 6.0.1/6.1.0/6.1.1 modules, cluster carving and cap map, method,
   and basis.

Choose pilots that exercise the periodic and cluster workflows rather than
duplicating the same fixture. VASP pilots are not requested.

### Validation

Run from the repository root with the project's configured Python:

```bash
python -m pytest -q
ruff check .
python -m compileall -q spinham_ml tests
git diff --check
```

Report the pass counts. The previous offline baseline was 259 passing tests; new
tests add to it, and no existing test may be removed or weakened.

### Stop and escalate

Stop and write a handoff instead of working around any of these:

- a change would require a `SpinHamRecord`, units, tensor-convention, or mask
  change;
- a test would need a real executable, network access, or real DFT output;
- a rule needs a value that is a `data slot` here;
- an existing test depends on behavior that contradicts a ruling above;
- a requested route is outside the approved matrix.

## Approval checklist

- [x] Tier H rulings recorded for every v0.1 row (no row rejected).
- [x] Project owner ratified the v0.2 rulings, amended to make QE the primary
      periodic route (2026-12-04).
- [ ] Owner fills the remaining data slots for the first QE pilots: QE-01,
      QE-04, ED-02 (`gipaw.x`, PyZFS), TR-06, TM-11, UN-03.
- [ ] Owner/ops installs a QE 7.6-compatible `gipaw.x` and PyZFS (Tier M does not
      install software).
- [x] Tier M completes M-1 to M-8 with focused tests and synchronized documents.
- [ ] Owner authorizes minimal pilots; complete retained outputs and independent
      expected tensors exist.
- [ ] Tier R accepts parser evidence before any capability reaches `production`.
