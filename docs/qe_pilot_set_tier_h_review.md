# Tier H Review: QE 7.6 / QE-GIPAW / UPF Pilot Set

Record: `QE-PILOT-SET-REVIEW-v0.1`
Superseded for the UPF set by
[`QE-UPF-SET-REVIEW-v0.2`](qe_upf_set_v2_tier_h_review.md).
Amends: [`DFT-PROTOCOL-DECISION-v0.3`](backend_protocol_decision.md) rows ED-02
and QE-01. Reviewed 2026-12-07 from the retained non-production doctor
artifacts and a read-only inspection of the site installation. Nothing was
executed: no `module load`, no `pw.x`/`gipaw.x` run, no network.

This record rules on the escalation question left by the site-validation
handoffs. It invents no cutoff, k-mesh, tolerance, or tensor convention.

> **Subsequent status:** The GP-02 smoke was run and reviewed on 2026-12-08.
> Its retained C/N evidence is conditionally accepted for non-production
> executable interchange only. It does not validate tensor accuracy,
> convergence, GP-07, QE-04, or the full UPF set. See
> [the current handoff](../HANDOFFS.md) and
> [the retained evidence](../evidence/gp02-c-n-smoke/EVIDENCE_SUMMARY.md).

## Evidence examined

| Item | Observation |
| --- | --- |
| Site `pw.x` | QE 7.6 module build, GCC 14.2.0, OpenMPI 4.1.6, ScaLAPACK 2.2.0, OpenBLAS 3.30, system FFTW3. Not linked to HDF5 (the only HDF5 strings are the DMFT "not implemented without HDF5" messages). SHA-256 `ccd7ece5…78e3a`. |
| `gipaw.x` | `qe-gipaw` master at commit `02e76b670b7c298c2f9be6bae87a9094d13225c9` (2026-09-24, not a release tag), `configure --with-qe-source=$HOME/software/q-e-qe-7.6`, version string 7.6, GCC 14.2.0, same OpenMPI 4.1.6, OpenBLAS and system FFTW3, no ScaLAPACK. SHA-256 `12ef40a9…20d35`. |
| GIPAW's QE source | `$HOME/software/q-e-qe-7.6`, `version_number = '7.6'`, tarball `q-e-qe-7.6.tar.gz` SHA-256 `945c8f16ab330c8f0b30f4de1a9a088b85038476fcd819394e641f4d2d8b7d51`. It is a separately built local tree, **not** the source of the site `pw.x`. |
| Runtime linkage | Without the site module loaded, both `pw.x` and `gipaw.x` report `libopenblas.so.0 => not found`. `gipaw.x` needs the same module environment as `pw.x`. |
| UPF set | 103 files; `SHA256SUMS` verified (103/103). Per-species `PP_GIPAW` presence was checked directly in each file. |
| GIPAW source behavior | `gipaw_setup.f90` calls `set_paw_upf`; for a species whose UPF has no `PP_GIPAW`, `paw_recon` keeps `paw_nbeta = 0` and `vloc_present = .false.`, and the reconstruction loops simply skip it. A static read found **no error path**, so such a species silently loses its all-electron reconstruction. Not confirmed by execution. |
| PyZFS | Doctor reports `pyzfs 2.5` importable. Its wavefunction interface and compatibility with this `pw.x` were not reviewed here. |

## Rulings

| ID | Ruling | Binding rule |
| --- | --- | --- |
| GP-01 | Conditionally approved (pilot candidate only) | The site `pw.x` plus the separately built `gipaw.x` is accepted as the **provisional** QE/GIPAW pair for the first controlled pilot. Supporting evidence: identical QE version string (7.6), identical compiler and MPI stack, no HDF5 in the site build (so the standard XML plus binary wavefunction exchange applies), and a GIPAW commit that is pinned. It is **not** a production approval: the two builds come from different source trees, and nothing proves their save-directory formats interoperate until a run does. |
| GP-02 | Required gate | Before any GIPAW tensor is trusted, a retained smoke run must show that the site `pw.x` output is read by this `gipaw.x` end to end: same species order, same atom count, finite hyperfine/EFG blocks, normal termination. Use the smallest system built only from GIPAW-capable species (GP-04). Any read, format, or version error rejects the pair. The run is an owner-authorized pilot step, never an implicit Tier M action. |
| GP-03 | Approved | The profile must pin: the absolute `pw.x` and `gipaw.x` paths with SHA-256; the `module` name (the draft currently has `module: null`, which is insufficient because `libopenblas` resolves only inside the module); the `qe-gipaw` commit hash; and the QE source tarball SHA-256 above. A missing library at preflight fails closed. The resolver still never runs `module load`. |
| GP-04 | Approved | **A species may be used for a hyperfine or EFG target only if its UPF contains `PP_GIPAW`, and every species in the cell must be GIPAW-capable.** Missing reconstruction on a neighbor also biases the dipolar and EFG terms for the target nucleus, and GIPAW will not warn. This matches the existing check in [qe.py](../spinham_ml/dft_backends/qe.py) (`gipaw_compatible` for all atomic numbers), which is therefore correct and must not be relaxed. The per-species flag must be derived from the file, not typed by hand. |
| GP-05 | Approved | The 103-file collection is approved **for integrity and provenance only**. It is not approved as a whole. Approval is per species, per hash, and per target, under QE-01 and QE-02. |
| GP-06 | Approved | Mixed generator versions (`psl` 0.1, 0.3.0, 1.0.0) are acceptable as pilot candidates because all three GIPAW species are PBE, scalar-relativistic PAW with `has_so="F"`. The pilot tensors must record the exact files. Cross-species consistency is a convergence-evidence item (QE-05), not an assumed property. |
| GP-07 | Approved | `PP_GIPAW` presence is necessary, not sufficient. GIPAW reconstruction quality against all-electron references has not been validated for these files here. Production labels need independent expected tensors (PF-03). |

## Species approved as GIPAW pilot candidates (host-relevant)

| Element | File | Type | `PP_GIPAW` | SHA-256 |
| --- | --- | --- | --- | --- |
| C | `C.pbe-n-kjpaw_psl.1.0.0.UPF` | PAW, scalar-rel., PBE | yes | `9900d1ef…f3d7` |
| O | `O.pbe-n-kjpaw_psl.0.1.UPF` | PAW, scalar-rel., PBE | yes | `7c4b6ed5…29aa` |
| Mg | `Mg.pbe-n-kjpaw_psl.0.3.0.UPF` | PAW, scalar-rel., PBE | yes | `f057a22e…639f` |

Other `PP_GIPAW` species present (Al, Ga, Fe, Pb, K, Ba, Nb, I, Rn, and the
lanthanide/actinide PAW sets) are **not** reviewed. Fe, Nb, Pb and the f-block
sets raise TR-04 spin-orbit review flags, so they carry no Phase-1 production
ZFS label.

## Species that fail GP-04 (no `PP_GIPAW`)

`N`, `Si`, `B`, `H`, `P`, `Ge`, `Sn`, `V` and every other file not listed above.
Hosts in [`configs/hosts/`](../configs/hosts) then resolve as follows.

| Host | Elements | GIPAW-ready for hyperfine/EFG? |
| --- | --- | --- |
| MgO | Mg, O | Yes for host-only and Mg/O-only defects |
| Diamond | C | Yes for C-only defects (for example C-13 hyperfine). **No** for NV (N) or SiV (Si) |
| 4H-SiC | Si, C | **No**: Si lacks `PP_GIPAW` |
| hBN | B, N | **No**: neither B nor N has `PP_GIPAW` |

The commonly cited NV, SiV, VSi and VB- pilots are therefore **blocked for QE
hyperfine/EFG** until GIPAW-capable UPFs for N, Si and B exist. `D_SS` ZFS via
PyZFS does not use `PP_GIPAW`, but it is a separate gate (PG-02) and is not
approved here.

## Decision for the first QE hyperfine/EFG pilot

1. Choose a defect in **MgO or diamond built only from C, Mg and O**. This is
   the only choice that satisfies GP-04 with the current set.
2. Defect, charge, spin state, geometry, cutoffs, k-mesh, smearing and SCF
   thresholds stay **owner data slots** (QE-01, QE-04). This record does not
   propose values.
3. Run the GP-02 smoke run as the first pilot step. Retain the full outputs.
4. Tier R accepts the retained outputs and an independent expected tensor
   before anything leaves `prepared_unsupported`.

## Acquiring GIPAW data for N, Si, B (owner decision)

Two paths exist. Neither is performed or approved here.

- Obtain a published GIPAW-enabled UPF set for those elements, with license,
  provenance and SHA-256 recorded under QE-01/QE-02. The upstream
  `gipaw-pseudopotentials` repository describes itself as work in progress, so
  coverage and quality must be checked per species.
- Generate GIPAW data with the site `ld1.x`. This is a pseudopotential
  generation task needing its own Tier H protocol, all-electron validation, and
  Tier R review. It must not be done ad hoc.

## Escalation answers

**Are this QE 7.6 site `pw.x`, the separate GIPAW build, and the 103-file UPF
collection an approved compatible pilot set?**

- `pw.x` plus `gipaw.x`: **conditionally approved** as a pilot candidate
  (GP-01), subject to the GP-02 smoke run and the GP-03 profile pins.
- 103-file UPF collection: **not approved as a set.** Only C, O and Mg are
  approved GIPAW candidates, and only for hosts and defects built from them
  (GP-04, GP-05).

## Follow-ups

| Owner | Action |
| --- | --- |
| Tier M | Add a read-only preflight that parses each UPF for `PP_GIPAW`, derives `gipaw_compatible` from the file, and fails closed on a missing library. Record the module name, GIPAW commit, and QE tarball hash in the profile draft. Offline tests only. |
| Owner | Pick an all-C/Mg/O pilot defect and fill QE-04 values; decide how to source N/Si/B GIPAW data; authorize the GP-02 smoke run. |
| Tier R | Review this record and, later, the retained smoke-run output. |
