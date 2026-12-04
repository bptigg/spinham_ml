# Automated ORCA Escalation for Spin-Orbit Zero-Field Splitting

> **Status: proposal, not an approved protocol.** This document transcribes and
> organizes the recommendations in
> [`ORCA Spin-Orbit Escalation Rules.pdf`](ORCA%20Spin-Orbit%20Escalation%20Rules.pdf).
> Its numerical thresholds, software capabilities, method choices, and cited
> benchmark values have not been independently validated for this repository.
> They must not be treated as implemented backend behavior or production
> calculation instructions until Tier H/project-owner approval and the evidence
> gates in [`course_of_action.md`](course_of_action.md) are complete.

The central architectural recommendation is to keep routine Stage 1 calculations
periodic and reserve ORCA for Stage 3 high-fidelity escalation. This protects
the periodic geometry, graph, and electronic-descriptor contract while
providing a route for regimes in which spin-orbit (SO) zero-field splitting
(ZFS) may be important. The PDF also proposes deterministic physics-regime
routing because a spin-spin-only training objective cannot detect a missing SO
contribution from ensemble variance alone.

## 1. Stage separation and model limitation

### Stage 1: periodic light-DFT priors

Use periodic PBE calculations (the proposal names VASP or Quantum ESPRESSO) for
relaxation and local descriptors, including coordinates, magnetic moments,
orbital occupations, and optional baseline tensors. Periodic supercells are
needed for long-range relaxation, dielectric screening, symmetry-breaking
distortions, and the strained cells used for bulk spin-strain calculations.
ORCA's finite molecular clusters do not replace these periodic tasks.

### Stage 2: do not infer missing SO physics

The PDF describes the Phase 1 ZFS labels as spin-spin-only labels derived from
VASP `LDMATRIX`. On that premise, a Stage 2 model trained on those labels does
not represent the SO ZFS tensor (`D_SO`) in its inputs or targets. Modality
dropout does not add that missing target physics, and ensemble members sharing
the same objective may have low spread on a heavy-element defect despite a
large omitted contribution.

Therefore, for a defect that meets an approved SO trigger, bypass Stage 2 ZFS
inference and route that target to a validated Stage 3 SO-capable method.
Continue to use periodic calculations for geometry and bulk strain. This is a
proposed policy; the actual current training-label contract and approved
trigger matrix must be established by the backend/protocol decision.

## 2. Candidate deterministic routing rules

These are the PDF's proposed heuristics, not thresholds already implemented in
`spinham_ml`. The PDF restricts ZFS to `S >= 1`.

The source uses a near-zero spin expectation, `|<S_z>| < 10^-3`, as an example
of spin collapse in its trigger table. It does not define a general numerical
threshold for “non-trivial” local spin density, so neither criterion is ready
to become a production guard without Tier H review.

| Candidate regime | Proposed routing |
| --- | --- |
| Light-element center without spin-active heavy dopants or transition-/rare-earth metals | Periodic spin-spin ZFS may be sufficient, subject to the approved target scope. |
| Period 3 or heavier impurity with `Z >= 14` and non-trivial Stage 1 spin density | Flag for SO verification. Examples given: SiV in diamond and ClV in 4H-SiC. |
| Period 4 or heavier defect core, such as Ge, Sn, or Pb | Mandatory Stage 3 SO-ZFS evaluation. |
| 3d/4d/5d transition-metal or rare-earth impurity | Route to ORCA for SO-ZFS and orbital hyperfine (`A_orb`), bypassing spin-spin-only VASP `LDMATRIX`. |
| Multireference character, dynamic Jahn-Teller degeneracy, open-shell singlet, or near-degenerate excited states | Use an ORCA multireference route such as SA-CASSCF/NEVPT2 with QDPT, if approved and feasible. |

The proposal's numerical examples (all in `cm^-1`) are:

| Diamond defect (`S = 1`) | `D_SO` | `D_SS` | Total `D` | Experiment | PDF's interpretation |
| --- | ---: | ---: | ---: | ---: | --- |
| NV- (`Z = 7`) | 0.0002 | 0.0908 | 0.0910 | 0.096 | Spin-spin captures over 99%; periodic `D_SS` may suffice. |
| SiV0 (`Z = 14`) | 0.016 | 0.019 | 0.035 | 0.031 | Omitting SO misses about 46% of total; borderline, escalate for quantitative ZFS. |
| GeV0 (`Z = 32`) | 0.049 | 0.021 | 0.070 | 0.075 | Omitting SO misses about 70%; mandatory SO escalation. |
| SnV0 (`Z = 50`) | 0.359 | 0.021 | 0.380 | — | SO is about 17 times `D_SS`; mandatory SO escalation. |
| PbV0 (`Z = 82`) | 4.832 | 0.022 | 4.854 | — | SO is about 220 times `D_SS`; mandatory SO escalation. |

The source attributes these values to benchmark work in its reference [2].
They are context for a Tier H review, not validated acceptance thresholds.

### Candidate trigger-to-action matrix

| Trigger | Proposed action |
| --- | --- |
| Stage 1 SCF failure or spin collapse for a light-element center | Retry periodic PBE with a controlled convergence/spin-state strategy (the PDF names Custodian/ShakeNBreak and `MAGMOM`/`NUPDOWN`); if unresolved, consider an approved periodic hybrid route. |
| Stage 1 SCF failure or spin collapse for a heavy-SOC, transition-metal, or rare-earth center | Retain/stabilize periodic geometry; do not accept a spin-contaminated or collapsed single-reference result as a label. Escalate the spin calculation to an approved ORCA ROKS or multireference route. |
| High Stage 2 uncertainty for a light-element case | Acquire an approved high-fidelity periodic label; this is ordinary uncertainty escalation, not evidence that the case needs SO. |
| Approved physics-regime SO trigger | Preserve periodic structure and strain cells; override Stage 2 ZFS and evaluate SO-ZFS (and any requested orbital hyperfine) with ORCA or an explicitly validated SO-capable periodic implementation. |
| Multireference or excited-state request | Carve/embed the relaxed periodic geometry and use an approved ORCA SA-CASSCF/NEVPT2 + QDPT workflow. |

The PDF proposes ORCA as the default SO-ZFS backend unless a specific
SO-capable QE-GIPAW build is explicitly configured. Standard PyZFS is not
described as an SO-ZFS route. Repository routing, however, remains blocked on a
reviewed backend/protocol decision; module presence or a configuration entry
alone is not evidence of capability.

## 3. Periodic-to-cluster geometry bridge

ORCA uses finite molecular clusters, so the proposed Stage 3 workflow starts
from a converged periodic geometry and prepares a local model. The preferred
model depends on the host:

### Ionic crystals and polar insulators

The PDF proposes ORCA CrystalPrep/ORCA_MM ionic-crystal QM/MM embedding:

- A central QM cluster is surrounded by optional Hartree-Fock buffer shells,
  capped-ECP boundary layers, and electrostatic MM point charges.
- The source assigns the QM, buffer, ECP, MM, and outer charge-balancing
  populations to ORCA CrystalPrep occupancy classes 1, 2, 3, 0, and 4,
  respectively.
- It gives example defaults of `ECPLayerECP = "SDD"` and three ECP layers,
  with charge-convergence settings described as up to 50 cycles and a 0.01
  threshold.
- It says Lennard-Jones QM-MM/MM-MM interactions are omitted and mentions
  `! FMM-QMMM` for more than 10,000 point charges; the source itself notes that
  exact FMM settings were not established.
- It recommends explicit charge-neutrality handling and validation of generated
  force-field parameter files.
- The PDF notes that ORCA has no cECP for hydrogen, which can make this route
  unsuitable when hydrogen lies in the boundary/structure. It proposes a
  hydrogen-passivated cluster as a fallback.

The exact ORCA version behavior, embedding parameters, charge model, and
applicability to each host require verification against the installed version
and approved protocol.

### Covalent semiconductors

For diamond, SiC, and silicon, the PDF recommends a hydrogen-passivated finite
cluster rather than ionic point-charge/cECP embedding:

1. Carve a stoichiometric, symmetry-preserving cluster around the defect from a
   converged 216–512 atom periodic supercell.
2. Terminate severed host bonds with hydrogens placed along the broken-bond
   vectors at approved X–H distances. If using additive QM/MM link atoms,
   restrict them to suitable non-polarized single bonds.
3. Freeze passivating hydrogens and the outer host shell to preserve the
   periodic bulk geometry and strain.

The PDF cites example cluster sizes from published calculations, but they are
not universal size recommendations. Before any production calculation, the
cluster protocol must validate atom mapping, stoichiometry, charge, spin,
passivation, and convergence with cluster size.
The examples quoted in the source include 86 C + 78 H for diamond, 43 C + 37
Si + 78 H for 3C-SiC, and a 217-atom HSE06-relaxed Si cluster.

### Proposed geometry and embedding checks

- Require at least two or three intact host shells around the spin-carrying
  center and check that capping atoms have negligible spin population.
- Check that incomplete passivation or cluster confinement has not distorted
  orbital gaps relevant to second-order SO terms.
- Apply approved finite-size/charge corrections to charged periodic defects
  before carving.
- For ionic embedding, explicitly check charge neutrality and generated
  embedding/force-field files.
- For link atoms, avoid inappropriate multiple/aromatic bonds and enforce
  sufficient separation between neighboring links.

These checks are recommendations in the source; thresholds and implementation
details need review.

## 4. Candidate ORCA electronic-structure settings

The PDF proposes the following ORCA 6.x configuration for a ZFS calculation.
This table is a review checklist, not a validated input template.

| Area | PDF recommendation | Review point |
| --- | --- | --- |
| ZFS/SO response | `%eprnmr` `DTensor ssandso`, `DSOC cp` | Verify exact syntax and requested output sections against the chosen ORCA release. |
| Spin reference | `DSS uno`, or an approved ROKS alternative; `DSOC qro` is also mentioned | Check spin contamination and method compatibility; the PDF cautions against `DSS uno` with coupled-cluster methods. |
| SOC/scalar relativity | `SOMF(1X)` and DKH2; consider `PictureChange true` for hyperfine/EFG | Validate operator, relativistic treatment, and property-specific picture-change requirements. |
| Basis/grid | DKH-def2-TZVP or DKH-def2-QZVPP; decontract for EFG; EPR-II/III or CP(PPP) for hyperfine; `defgrid3`, `VERYTIGHTSCF` | Approve element-specific basis coverage, auxiliary basis, convergence, and property settings. |
| Multireference fallback | SA-CASSCF + NEVPT2 + QDPT (`soc DTensor true`) | Define active space, state averaging, root selection, and convergence before use. |
| Hybrid functional | LibXC(HSE06), PBE0, or B3LYP; RIJCOSX with an auxiliary basis such as `def2/J` | Verify functional equivalence and numerical behavior for the selected property and cluster. |

For an EFG requested in the same hybrid job, the source recommends checking
RIJCOSX numerical noise against a NORI calculation. This comparison, like the
other basis/grid suggestions, requires an approved test case before use.

The source recommends a calibration calculation on the actual ORCA installation
before implementing output parsing. It specifically warns that exact ORCA 6.1
ASCII table labels were not established in the source document. Consequently,
parser regular expressions must be based on retained complete outputs, not on
this proposal's paraphrase. Its example calibration input is a triplet using
`! BP86 def2-SVP SOMF(1X)` with `%eprnmr DTensor ssandso DSOC cp DSS uno end`;
the exact syntax and requested blocks must be confirmed on the selected ORCA
release before treating this as an executable recipe.

## 5. Tensor frames, combination, and units

The PDF distinguishes two candidate output strategies:

1. **Composite periodic + cluster tensor:** combine periodic `D_SS` with
   cluster `D_SO`, only when both computations represent a compatible
   single-reference state and have matched functional/geometry conventions:

   `D_hybrid = D_SS(periodic) + R D_SO(ORCA) R^T`

2. **Full ORCA tensor:** use ORCA's total tensor when a multireference
   calculation is used, or when the periodic route omits required
   reconstruction/physics. This avoids combining contributions from
   incompatible wavefunctions.

Do not add scalar ZFS parameters or principal values directly. The proposal
requires matrix-frame alignment first, followed by tensor operations:

- Keep ORCA in the input frame or compute a proper Kabsch rotation `R` mapping
  the ORCA cluster back to the periodic frame.
- Rotate the Cartesian tensor, then symmetrize and remove numerical trace:

  `D_sym = 0.5 * (D + D^T) - (Tr(D) / 3) I`

- Diagonalize the final tensor, order principal components consistently, and
  derive `D` and `E` only after combination and diagonalization.
- The source proposes ordering the principal values by
  `|D_zz| >= |D_yy| >= |D_xx|`, then computing
  `D = 3/2 D_zz` and `E = 1/2 (D_xx - D_yy)` only after the final
  diagonalization.
- Validate the printed spin expectation against the intended `S(S+1)` and
  reject spin-contaminated UKS results under a reviewed criterion; the PDF
  separately mentions checking `|<S_z>| >= 10^-3`. Consider ROKS or
  multireference methods when the approved check fails.

The PDF states that ORCA values are in `cm^-1` and gives:

`1 cm^-1 = 29,979.2458 MHz`

Its proposed downstream conversions are:

| Destination | Proposed conversion from ORCA `cm^-1` | Output convention |
| --- | --- | --- |
| `spinham_ml` internal tensor | Multiply by 29,979.2458 | Symmetric traceless 3x3 tensor in MHz. |
| MolSpin (`quadraticspin`) | Multiply by 29,979.2458 and `2 pi x 10^-3` | Angular-frequency tensor in rad/ns. |
| PyCCE | Multiply by 29,979,245.8 | Coupling tensor in kHz; source notes PyCCE also supports `read_orca`. |
| EasySpin | Multiply by 29,979.2458 | Spin-Hamiltonian ZFS tensor in MHz. |

Confirm these transformations against the repository's canonical units and
each downstream package's documented convention before enabling any export.

## 6. Provenance and training-data separation

The PDF warns against mixing spin-spin-only labels and total
`D_SS + D_SO` labels in a single training target without explicit decomposition.
It proposes preserving at least:

- `d_ss_mhz`;
- nullable `d_so_mhz`;
- `d_total_mhz`;
- `includes_soc`;
- `zfs_backend` (examples: `vasp_ldmatrix`, `qe_pyzfs`, `qe_gipaw_so`,
  `orca_dft_cp`, `orca_casscf_nevpt2`);
- `geometry_regime` (examples: `periodic_supercell`, `passivated_cluster`,
  `ionic_crystal_qmmm`);
- `functional_level` (examples: `PBE`, `HSE06`, `PBE0`, `CASSCF_NEVPT2`).

It recommends that a spin-spin-only training set filter for `d_ss_mhz` or
`includes_soc == false`, while SO results accumulate separately for a future
relativistic benchmark/head. These field names and filtering rules are proposed
schema changes, not current repository schema.

If every SO-capable route fails on a heavy-SO trigger, the proposal is to return
periodic spin-spin ZFS only with explicit `includes_soc = false` and
`soc_escalation_failed = true`; never represent that partial result as total
ZFS. Whether partial results may be emitted at all requires project-owner and
Tier H approval.

## 7. Proposed fallback sequence

The source suggests a four-step recovery sequence:

1. **SCF/embedding recovery:** retry once with controlled damping or a reviewed
   ROKS alternative. If ionic QM/MM charge convergence or cECP assignment
   fails, fall back to a suitable H-passivated finite cluster.
2. **Method/basis downgrade:** if a high-cost NEVPT2, large basis, or NORI
   calculation exceeds resource limits, try an explicitly approved lower-cost
   hybrid route and update provenance. A downgrade must not be presented as
   equivalent fidelity.
3. **Periodic SO alternative:** use a research QE-GIPAW SO-ZFS route only when
   the exact executable/build and its scientific capability have been
   independently validated and registered.
4. **Explicit partial-physics result:** if every SO-capable route fails, either
   return a clearly marked spin-spin-only result or fail closed, according to
   the approved contract.

Retries, route changes, terminal failures, and provenance must be persisted.
The existing offline lifecycle and backend gates remain authoritative until
this proposal is approved.

## 8. Required approval and evidence before implementation

Before using any rule here in production, the backend/protocol decision should
resolve:

1. Which spin, elements, defect families, and targets activate each route;
   define “non-trivial spin density” and treatment of boundary cases.
2. Which ORCA versions, methods, basis sets, relativistic operators, embedding
   models, and multireference settings are approved.
3. Whether a validated periodic QE SO route exists; do not infer it from
   standard QE-GIPAW or PyZFS support.
4. Whether periodic `D_SS` may be combined with ORCA `D_SO`, and the required
   state, geometry, functional, frame, and contribution checks.
5. Tensor conventions, unit conversions, spin-contamination rejection, and
   parser block requirements, supported by complete retained outputs and
   independent expected tensors.
6. Geometry cutout, cap/link-atom, embedding, charge correction, and cluster
   convergence requirements for each host family.
7. Provenance schema, training-set separation, fallback semantics, and
   whether partial SO-failure results are permissible.
8. A minimal authorized pilot and Tier R review before corpus-scale use.

Until then, current ORCA support remains as recorded in
[`course_of_action.md`](course_of_action.md): cluster/input preparation and
fixture-conditioned EFG parsing; ORCA ZFS and hyperfine are unsupported in the
repository. Do not launch calculations or claim production parser support
based only on this document.

## References

The numbered citations below preserve the bibliography supplied with the PDF.
Their relevance and technical claims have not been independently rechecked in
this conversion.

1. *DFT Software Resolution & Backend Routing Specification.pdf*.
2. *Solid state defect - parameter tool* (uploaded reference named in source).
3. “Spin-orbit driven electrical manipulation of the zero-field splitting in,”
   https://www.researchgate.net/publication/340897443_Spin-orbit_driven_electrical_manipulation_of_the_zero-field_splitting_in_high-spin_centers_in_solids
4. *The case of divacancy defect*, DiVA portal,
   https://www.diva-portal.org/smash/get/diva2:1192479/FULLTEXT01.pdf
5. “Ab initio investigation of the Cr substitutional defect in alpha-quartz for,”
   https://pubs.aip.org/aip/jap/article-pdf/doi/10.1063/5.0303245/20835339/224403_1_5.0303245.pdf
6. ORCA manual, “Electron Paramagnetic Resonance (EPR) Parameters,”
   https://orca-manual.mpi-muelheim.mpg.de/contents/spectroscopyproperties/epr.html
7. “Direct Determination of a Giant Zero-Field Splitting of 5422 cm,”
   https://pubs.acs.org/jacsat/article/147/1/84/3735651/Direct-Determination-of-a-Giant-Zero-Field
8. “Quantum Defects in 2D Transition Metal Dichalcogenides for,”
   https://pubs.acs.org/ancac3/article/19/41/36204/3756512/Quantum-Defects-in-2D-Transition-Metal
9. “Spin-dependent optical activity of the telecom range ClV center in SiC,”
   https://real.mtak.hu/247845/1/s41535-026-00888-2.pdf
10. US10734069B2, Google Patents, https://patents.google.com/patent/US10734069B2/en
11. “Cluster-configurational study of G-center in Silicon,” arXiv,
    https://arxiv.org/html/2607.14083v1
12. “A CASSCF-NEVPT2 study of the NV defect in diamond,” arXiv,
    https://arxiv.org/html/2406.05092v1
13. ORCA 6.0 tutorial, “Ionic-Crystal-QM/MM,”
    https://www.faccts.de/docs/orca/6.0/tutorials/multi/ionic_crystal.html
14. ORCA manual, “QM/MM Crystal,”
    https://orca-manual.mpi-muelheim.mpg.de/contents/multiscalesimulations/qmmm-crystal.html
15. “Application of electrostatic and multi-layer embedding in Hirshfeld,”
    https://journals.iucr.org/j/issues/2026/05/00/ui5039/
16. “Calculation of spin-spin zero-field splitting within periodic boundary,”
    https://link.aps.org/doi/10.1103/PhysRevB.97.115135
17. ORCA 6.1 manual, “Overview on ORCA's Multiscale Implementation,”
    https://orca-manual.mpi-muelheim.mpg.de/contents/multiscalesimulations/qmmm-general.html
18. ORCA 6.0 manual, “ORCA MM Module,”
    https://www.faccts.de/docs/orca/6.0/manual/contents/typical/qmmm.html
19. “First principles calculation of spin-related quantities for point defect,”
    https://d-nb.info/1176254006/34
20. ORCA 6.1 manual, “Electron Paramagnetic Resonance (EPR) Parameters,”
    https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/epr.html
21. ORCA embedding-cluster tutorial forum thread (Chinese),
    http://bbs.keinsci.com/thread-34443-1-1.html
22. ORCA manual, “Nuclear Magnetic Resonance (NMR) Parameters,”
    https://orca-manual.mpi-muelheim.mpg.de/contents/spectroscopyproperties/nmr.html
23. *OrcaManual 2.7.0*, Scribd,
    https://www.scribd.com/document/125397174/OrcaManual-2-7-0
24. ORCA 5.0.4 manual, Max Planck Institute for Chemical Energy Conversion,
    https://www.kofo.mpg.de/970316/orca_manual_5_0_4.pdf
25. ORCA 3.0.0 manual, https://wild.life.nctu.edu.tw/~jsyu/orca_manual_3_0_0.pdf
26. ORCA 6.1 manual, “Detailed change log,”
    https://www.faccts.de/docs/orca/6.1/manual/contents/appendix/detailedchangelog.html
27. ORCA manual, “Quasi Degenerate Perturbation Theory (QDPT) in a nutshell,”
    https://orca-manual.mpi-muelheim.mpg.de/contents/spectroscopyproperties/qdpt_magnetic_properties.html
28. ORCA manual, “Multireference Configuration Interaction and Perturbation,”
    https://orca-manual.mpi-muelheim.mpg.de/contents/modelchemistries/mrci.html
29. “Assessment of the Accuracy of Density Functionals for Calculating,”
    https://pubs.acs.org/jctcce/article/17/10/6405/873643/Assessment-of-the-Accuracy-of-Density-Functionals
30. “Substituent-Controlled Charge Transfer in Donor-pi-Acceptor Thieno[2,3-d]pyrimidines,”
    https://www.researchgate.net/publication/414553585_Substituent-Controlled_Charge_Transfer_in_Donor-p-Acceptor_Thieno23-dpyrimidines_A_Computational_Study_of_Electronic_Structure_Nonlinear_Optical_Response_and_EGFR_Binding
31. “Theoretical Calculations on the Thermal Properties,”
    https://pmc.ncbi.nlm.nih.gov/articles/PMC8877117/
32. ORCA 6.1.1 manual, “Detailed changelog,”
    https://orca-manual.mpi-muelheim.mpg.de/contents/appendix/detailedchangelog.html
33. “Paramagnetic NMR Shifts for Triplet,”
    https://pubs.acs.org/jpcafh/article-split/128/3/670/167123/Paramagnetic-NMR-Shifts-for
34. “Paramagnetic NMR Shifts for Triplet Systems and ...,” ChemRxiv,
    https://chemrxiv.org/doi/pdf/10.26434/chemrxiv-2023-w2db0-v2?onload=true
35. “Isostructural M(ii) complexes (M = Mn, Fe, Co) with field-induced,”
    https://pubs.rsc.org/dt/article/48/32/12023/602424/Isostructural-M-ii-complexes-M-Mn-Fe-Co-with-field
36. “High-spin intermediates of the photolysis of 2,4,6-triazido-3-chloro-5,”
    https://pmc.ncbi.nlm.nih.gov/articles/PMC3678571/
37. Electronic Supplementary Information,
    https://pubs.rsc.org/cp/article-supplement/559692/pdf/c7cp02781h1_suppl/
38. “Spin-orbit driven electrical manipulation of the zero-field splitting in,”
    https://link.aps.org/pdf/10.1103/PhysRevResearch.2.023071
39. “First-principles calculations of zero-field splitting parameters,”
    https://www.researchgate.net/publication/6936447_First-principles_calculations_of_zero-field_splitting_parameters
40. “Theoretical Analysis of the Spin Hamiltonian Parameters in Co(II)S4,”
    https://pubs.acs.org/doi/abs/10.1021/ic200299y
41. *Orca Manual 3.0.3*, Scribd,
    https://www.scribd.com/document/275028300/orca-manual-3-0-3
42. *Orca Manual 4.0.1*, Scribd,
    https://www.scribd.com/document/369794241/orca-manual-4-0-1
43. “Moving from ORCA,” vibe-qc documentation,
    https://vibyverse.com/vibe-qc/docs/user_guide/from_orca.html
