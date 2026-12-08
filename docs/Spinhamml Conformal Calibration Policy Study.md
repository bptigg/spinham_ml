# Spinhamml Conformal Calibration Policy Study

Source: [Spinhamml Conformal Calibration Policy Study.pdf](Spinhamml%20Conformal%20Calibration%20Policy%20Study.pdf)

Conversion: direct text extraction from the supplied PDF.

    Phase-1 Conformal Calibration Policy Specification and
           Parameter Justification for spinham_ml
                 Solid-State Defect Parameter Tool — Calibration Policy Reference

                             Version 1 (Pre-Approval Gate: awaiting_tier_h)



Executive Summary

This study specifies concrete Phase-1 values and deterministic decision rules for all 56 mode-level fields in
calibration_policy_questionnaire.yaml across zfs_D_matrix, hyperfine_elec, efg_V_matrix,
and spin_strain_M (both geometry_only and prior_assisted modes), while retaining review_status:
awaiting_tier_h until formal Tier H sign-off. The parameter design couples finite-sample split Mon-
drian conformal calibration with domain-calibrated physical tolerances to separate coarse geometry_only
screening from tight PBE-to-HSE06 delta-learning (prior_assisted) active-learning triggers. For static
spin-Hamiltonian targets, prior_assisted inference enforces a stricter false-coverage probability (α =
0.05, minimum_samples = 50 grouped defect families per stratum) and 2–3.3× tighter tolerances than
geometry_only inference (α = 0.10, minimum_samples = 30). For spin_strain_M, where each cal-
ibration record requires a 6-component Voigt strain sweep at ±0.5% and ±1.0% (up to 24 strained DFT
runs per defect, or 12 for a two-point sweep), Phase 1 adopts α = 0.10 and minimum_samples = 25
in both modes to keep HSE06 generation tractable, paired with a planned Phase-2 upgrade to α = 0.05
(minimum_samples = 40).
Two evidentiary boundaries qualify this specification. First, internal spinham_ml runtime scripts and de-
sign notebooks beyond the YAML schema and architectural pipeline documentation could not be inspected
directly, so the stratum rules and ood_support_test predicates are anchored to the documented Phase-
1 host templates (diamond, 4H-SiC, hBN, MgO), periodic rcut = 5.5 Å radius-graph builder, and 4-member
ensemble design. Second, no independent machine-learning benchmark exists in the literature for full
81-component Cartesian (3, 3, 3, 3) spin-strain tensors; spin_strain_M tolerances are therefore derived
from Udvarhelyi et al.’s diamond NV− ab initio parameter uncertainties, SiC divacancy couplings, and hBN
PBE-versus-HSE06 functional slope shifts.


         Table 1: Phase-1 Conformal Calibration Policy Summary Across Targets and Inference Modes
Target (Unit)                Mode              α     Spread Floor   nmin (nfloor )   Beta Mean (5th–95th)     Tolerance    Stratum Rule (Count)

zfs_D_matrix (MHz)           geometry_only    0.10        5.0            30 (9)      0.9032 (0.8047–0.9722)      75.0      host:atom_count_bin (4)
zfs_D_matrix (MHz)           prior_assisted   0.05        2.0           50 (19)      0.9608 (0.9086–0.9928)      35.0      host:atom_count_bin (4)
hyperfine_elec (MHz)         geometry_only    0.10        0.50           30 (9)      0.9032 (0.8047–0.9722)       5.0      host:labelled_atom_count_bin (4)
hyperfine_elec (MHz)         prior_assisted   0.05        0.25          50 (19)      0.9608 (0.9086–0.9928)       2.0      host:labelled_atom_count_bin (4)
efg_V_matrix (V/m2 )         geometry_only    0.10    5.0 × 1019         30 (9)      0.9032 (0.8047–0.9722)   1.0 × 1021   host:labelled_atom_count_bin (4)
efg_V_matrix (V/m2 )         prior_assisted   0.05    2.5 × 1019        50 (19)      0.9608 (0.9086–0.9928)   3.0 × 1020   host:labelled_atom_count_bin (4)
spin_strain_M (MHz/strain)   geometry_only    0.10       100.0           25 (9)      0.9231 (0.8239–0.9856)     1500.0     host:atom_count_bin:strain_regi
spin_strain_M (MHz/strain)   prior_assisted   0.10        50.0           25 (9)      0.9231 (0.8239–0.9856)      500.0     host:atom_count_bin:strain_regi




1     Finite-Sample Split Mondrian Conformal Framework

Split conformal prediction wraps an already-trained ensemble to convert heuristic spread estimates into
distribution-free, finite-sample error bounds without Gaussian error assumptions. Deep ensembles on
their own frequently fail nominal calibration; for example, physics-operator benchmarks report 52.44% em-
pirical coverage from raw deep ensembles against a 90% target, whereas normalized conformal calibration
achieves 89.11%. In spinham_ml, an ensemble of 4 models predicts tensor outputs T1 , . . . , T4 with mean



                                                                    1

T̄ and record-level Frobenius residual Ei = kT̄(xi ) − Ttrue,i kF (or maxa∈V(xi ) kT̄a (xi ) − Ttrue,i,a kF for atom-
level max_valid_atom targets). Using the component-wise unbiased sample variance sum stabilized by
 = spread_floor, the score denominator is:
                                                           v
                             s                             u
                                                           u1 X   4
                               X     4
                      0
                     s (x) =     Var
                                  d
                                     m=1 (Tm,c (x)) +  2 =t         kTm (x) − T̄(x)k2F + 2 .                     (1)
                               c
                                                               3 m=1

Numerical checks on 4-member ensembles of traceless symmetric matrices confirm exact equivalence be-
tween the summed component sample variances and the Frobenius spread, keeping s0 (x) in identical phys-
ical units to Ei . Defining nonconformity scores ri = Ei /s0i , each Mondrian stratum g with ng held-out cali-
bration records yields the finite-sample conformal quantile:
                                                                                    
                                                                   d(ng + 1)(1 − α)e
                               q̂g = Quantile {r1 , . . . , rng };                     .                  (2)
                                                                          ng

At inference, any candidate passing ood_support_test receives calibrated upper bound B(xnew ) = q̂g s0 (xnew )
and triggers high-fidelity DFT fallback (calibrated_trigger) whenever B(xnew ) > tolerance.


1.1   Beta Coverage Variance and Minimum Sample Floors

For q̂g to exist below +∞, the quantile rank must satisfy d(ng + 1)(1 − α)e ≤ ng , which holds for ng ≥ d1/αe − 1
(giving nfloor = 9 for α = 0.10 and nfloor = 19 for α = 0.05). However, calibrating right at the mathematical
floor induces substantial draw-to-draw coverage volatility across random calibration splits. Conditional on
a calibration sample of size ng , true test coverage Cg is distributed as Beta(k, l) with l = b(ng + 1)αc and
k = ng + 1 − l.
At α = 0.10, the bare floor ng = 9 has mean coverage 0.9000, but its 5th percentile drops to 0.7169. Setting
minimum_samples = 30 tightens the Beta distribution to mean 0.9032, standard deviation 0.0523, and 5th–
95th percentile band 0.8047–0.9722. For prior_assisted static targets at α = 0.05, ng = 19 yields a 5th
percentile of 0.8541, whereas minimum_samples = 50 produces mean coverage 0.9608, standard deviation
0.0269, and 5th percentile 0.9086 (95th percentile 0.9928), keeping empirical coverage above 90.8% across
95% of calibration draws. For spin_strain_M (α = 0.10), minimum_samples = 25 achieves mean 0.9231
and 5th percentile 0.8239 while saving roughly 300–600 strained DFT runs per host relative to a 50-sample
target. Both α = 0.10 and α = 0.05 align with standard operating points in conformal active learning for ML
interatomic potentials and dense prediction.


1.2   Denominator Stabilization via Spread Floor

Normalized conformal prediction requires  > 0 (spread_floor) to prevent score explosion when ensem-
ble variance collapses near zero. This pathology is most severe on hyperfine_elec (where far-field nu-
clear bath couplings fall below 25 kHz) and efg_V_matrix (where high-symmetry bulk sites have near-zero
electric field gradients). Conversely, an oversized spread_floor flattens local adaptivity and degrades nor-
malized bounds back toward constant-width split conformal intervals. Fixing spread_floor at 5.0–12.5%
of each mode’s tolerance (0.050 ≤ /tol ≤ 0.125) stabilizes small-spread sites while preserving dynamic
range near the acquisition boundary. As required by the policy schema, spread_floor must be fixed be-
fore held-out calibration evaluation to prevent threshold leakage.


1.3   Bonferroni Multi-Target Union Bounds

When spinham_ml exports all four tensor families together into downstream spin-dynamics simulations,
simultaneous correctness across all four bounds is governed by Bonferroni union     P4bounds. If four tar-
gets each hold marginal coverage 1 − αt , joint coverage is bounded below by 1 − t=1 αt . Consequently,
geometry_only (α = 0.10 across all four targets) carries a 60.00% worst-case joint union bound (65.61%
under independence), while prior_assisted (three static targets at α = 0.05 and spin_strain_M at
α = 0.10) carries a 75.00% joint union bound (80.00% in the uniform α = 0.05 case). Achieving a 90% or
95% joint Bonferroni guarantee across four targets would require per-target α = 0.025 (nfloor = 39, requir-
ing roughly 80–100 records per stratum) or α = 0.0125 (nfloor = 79, requiring 150–200 records per stratum).


                                                          2

Because Phase-1 HSE06 budgets cannot populate 150+ defect families per stratum, Phase 1 enforces per-
target guarantees and logs the joint Bonferroni bound as an explicit caveat.


1.4      Grouped Defect-Family Exchangeability and Mondrian Stratification

Split conformal validity depends on exchangeability between calibration and test draws. Including multi-
ple ShakeNBreak rattled geometries, charge-compensation motifs, or strained configurations of the same
parent defect complex as independent points violates exchangeability and causes coverage over-optimism.
Drawing on clustered/family-level conformal theory, minimum_samples must count grouped defect-family
records (one representative or family-aggregated score per distinct defect topology and dopant motif), re-
moving the need for within-family exchangeability.
Mondrian stratification calibrates q̂g separately by pre-specified group so high-count hosts (such as dia-
mond) do not mask under-coverage on minority hosts (such as hBN or 4H-SiC). Over-partitioning, how-
ever, fractures sample counts below nfloor , and searching for partitions after inspecting test residuals in-
validates coverage. For hyperfine_elec and efg_V_matrix, the max_valid_atom reduction introduces
extreme-value growth with the number of labelled sites Neff : for independent half-normal standardized
residuals, the 90th percentile of maxa≤Neff ri,a increases from 2.311 standard deviations at Neff = 5 to
3.075 at 50, 3.526 at 250, and 3.706 at 500 (95th percentile: 2.569 to 3.884). Stratifying these two targets by
labelled_atom_count_bin prevents shell-only labels from under-covering full-supercell records.



2      Domain Grounding Across DFT Benchmarks and Spin-Dynamics Ex-
       ports

Each physical tolerance, spread_floor, and ood_support_test gate maps directly to cross-code DFT
benchmarks and unit requirements in MolSpin (rad/ns, via 2π × 10−3 × value [MHz]), PyCCE (kHz), and
EasySpin (MHz).


2.1      Zero-Field Splitting Tensor (zfs_D_matrix)

For a symmetric traceless 3 × 3 ZFS tensor D with axial and rhombic parameters D = Dzz − 12 (Dxx + Dyy )
                                                             q
                                                                                       −
and E = 12 (Dxx − Dyy ), the Frobenius norm obeys kDkF =       2 2      2
                                                               3 D + 2E . Diamond NV (D = 2870 MHz,
E = 0) gives kDkF = 2343.35
                       p      MHz, and in an aligned eigenframe
                                                        √          any Frobenius residual k∆DkF bounds
scalar shifts by |∆D| ≤ 3/2 k∆DkF and |∆E| ≤ k∆DkF / 2.


          Table 2: Reference ZFS Benchmarks Motivating Light-Element Gates and Physical Tolerances
Defect / Regime                 PBE / Uncorrected Value           HSE06 / Decontaminated / Expt       Discrepancy / Physical Mechanism

Diamond NV− (S = 1)             DSS = 2722.1 MHz; raw PAW +3–6%   DSO = 6.0 MHz; Expt 2878.0 MHz      Light sp defect; spin contamination +3–6%
4H-SiC qubits (V V 0 , VSi− )   Raw PAW ∼ 30% overestimate        Decontaminated residual < 100 MHz   Spin contamination hundreds of MHz on ∼ 1.3 GHz V V 0
hBN CN –CN -3 dimer             PBE D = 446.2, E = +35.8 MHz      HSE06 D = 680.1, E = −103.0 MHz     Functional shift +233.9 MHz (D), −138.8 MHz (E)
hBN VB− defect                  PBE D = 3084 MHz                  HSE06 lit. 3471 MHz (or 2844 MHz)   240–387 MHz PBE-vs-HSE06 spin-density gap
Diamond SiV0 (Z = 14)           VASP LDMATRIX: DSS = 569.6 MHz    DSO = 479.7 MHz; Expt 929.4 MHz     LDMATRIX omits 45.7% of total ZFS
Diamond GeV0 , SnV0 , PbV0      DSS = 629.6–659.5 MHz             DSO = 1.469, 10.763, 144.860 GHz    LDMATRIX fails catastrophically for heavy Z


Because VASP LDMATRIX evaluates only first-order DSS and cannot run with LNONCOLLINEAR = .TRUE.
or LSORBIT = .TRUE., Phase-1 ood_support_test restricts automatic ZFS calibration to light elements
(max Z ≤ 18), routing heavy dopants and transition metals to human_review until Phase-2 strata incorpo-
rate ORCA (dtensor ssandso, CP-SOC, DKH2, or CASSCF/NEVPT2) or QE-GIPAW DSO data. Setting prior_assisted
tolerance = 35.0 MHz (0.2199 rad/ns in MolSpin; 35,000 kHz in PyCCE) constrains aligned |∆D| ≤ 42.9 MHz
and |∆E| ≤ 24.7 MHz—comparable to ∼ 28 MHz (1 mT) EPR linewidths in EasySpin and well inside the <
100 MHz spin-decontaminated floor and 234–387 MHz PBE-to-HSE06 shifts. Setting geometry_only tolerance =
75.0 MHz (0.4712 rad/ns; |∆D| ≤ 91.9 MHz) catches PBE delocalization and spin-contamination errors while
providing a ∼ 3.2% screening tolerance on NV− -scale tensors. Corresponding spread_floor values of 2.0
and 5.0 MHz stabilize small-ZFS centers such as SiC silicon vacancies (∼ 10 MHz ground-state splitting).



                                                                      3

2.2   Electronic Hyperfine Tensor (hyperfine_elec)

To factor out nuclear-isotope dependence, spinham_ml predicts the nuclear-independent electronic hy-
perfine tensor ÃI = AI /gn,I in MHz per unit signed gn , rescaling by IAEA INDC(NDS)-0794 gn,I = µI /I upon
export. For reference, NV− 14 N (gn = +0.40376, couplings around −2.70 and −2.14 MHz) corresponds to
kÃkF ≈ 10.84 MHz, whereas first-shell 13 C (gn = +1.40482, couplings ∼ 123–199.7 MHz) reaches kÃkF ≈
188.52 MHz.
Two VASP benchmark behaviors drive the hyperfine_elec rules. First, VASP outputs valence Atot sep-
arately from core-electron spin polarization A1c ; omitting A1c shifts 13 C Fermi-contact terms by up to ∼
50% (e.g., from 182.5 MHz down to 86.1 MHz against 107.4 MHz experiment in VASP tutorials, and from
209 MHz to 174 MHz in GeV− ). Second, PBE severely over-delocalizes spin density relative to HSE06 in deep
                                                      −
defects: for nearest-neighbor 13 C in GeV− and PbV , PBE (with A1c ) gives Azz = 68 and 60 MHz versus
HSE06 values of 174 and 163 MHz—discrepancies exceeding 100 MHz in A (> 70 MHz in Ã)—whereas well-
localized defects like neutral VN exhibit PBE errors under 10 MHz. Accordingly, prior_assisted requires
an explicit A_tot + A_1c verification in ood_support_test (plus LNONCOLLINEAR = .FALSE. and non-
collapsed spin checks) and enforces tolerance = 2.0 MHz in Ã (2.81 MHz / 0.0177 rad/ns for 13 C; 0.81 MHz
/ 0.0051 rad/ns for 14 N), while geometry_only uses tolerance = 5.0 MHz (7.02 MHz for 13 C; 2.02 MHz for
14
   N).
Downstream PyCCE spin-bath simulations resolve weakly coupled bath spins down to cutoffs of 10–25 kHz
(0.010–0.025 MHz), equivalent to kÃkF = 0.018 MHz for 13 C and 0.062 MHz for 14 N. Setting spread_floor to
0.25 MHz (prior_assisted) and 0.50 MHz (geometry_only) stabilizes far-field near-zero tensors. Impor-
tantly, MHz-scale calibration applies strictly to labelled first- and second-shell EPR/ENDOR nuclei; distant
bath spins below ∼ 0.1 MHz must use PyCCE’s point-dipole fallback (hyperfine='pd') rather than ML ten-
sor extrapolation.


2.3   Electric Field Gradient Tensor (efg_V_matrix)

For any traceless symmetric EFG tensor V ordered |Vzz | ≥ |Vyy | ≥ |Vxx | with asymmetry η = (Vxx −Vyy )/Vzz ∈
                                          p                 √
[0, 1], Cauchy–Schwarz gives kVk                      2
                               pF = |Vzz | 1.5 + 0.5η ≥ 1.5|Vzz |. Every Frobenius error bound k∆VkF
therefore guarantees |∆Vzz | ≤ 2/3 k∆VkF , bounding both the project quadrupole coupling error |∆Cq | =
(e|Q|/h)|∆Vzz | and MolSpin’s nuclear quadraticspin tensor error |∆TQ | = |∆Cq |/[2I(2I − 1)] (I ≥ 1).
Across 15,187 bulk crystals in JARVIS-EFG (VASP OptB88vdW), DFT-versus-experiment MAE is 1.17×1021 V/m2
(28.91% MAPD; Pearson R = 0.999, spanning 0.0445 × 1021 V/m2 in Be to 185.93 × 1021 V/m2 in S(IO3 )2 ).
Geometry-only GNNs trained on JARVIS-EFG achieve Max-EFG MAEs of 19.12 × 1021 V/m2 (ALIGNN) and
24.7 × 1021 V/m2 (CGCNN) against a 43.90 × 1021 V/m2 baseline MAD. Within light defect hosts, EFG norms
span 1.228 × 1021 V/m2 (hBN VB− 14 N, Cq = 0.47 MHz, η = 0.58) to 1.225 × 1022 V/m2 (diamond NV− 14 N,
|Cq | = 4.945–5.01 MHz). In crystalline 27 Al benchmarks, VASP and CASTEP achieve R = 0.96 and 0.95 against
experimental |Cq | and cross-code R = 0.95 on ηQ (R2 = 0.99 on σiso ), while VASP convergence benchmarks
establish that LASPH = .TRUE. and ENCUT >= 400--500 eV are required to converge 14 N Cq within ∼
0.01 MHz (∼ 2 × 1019 V/m2 ).
Setting spread_floor to 2.5×1019 V/m2 (prior_assisted) and 5.0×1019 V/m2 (geometry_only) matches
the VASP PAW numerical convergence floor and retains near-zero symmetric lattice sites. Setting prior_assisted
tolerance = 3.0 × 1020 V/m2 (∼ 4× tighter than JARVIS-DFT’s bulk experimental MAE) caps |∆Vzz | ≤ 2.45 ×
1020 V/m2 , bounding worst-case |∆Cq | at 0.121 MHz (|∆TQ | ≤ 0.0605 MHz) for 14 N, 0.240 MHz (0.0401 MHz) for
11
   B, 0.152 MHz (0.0076 MHz) for 17 O, and 0.868 MHz (0.0434 MHz) for 27 Al. The geometry_only tolerance =
1.0 × 1021 V/m2 aligns with JARVIS-DFT’s bulk experimental MAE, capping 14 N |∆Cq | ≤ 0.404 MHz.


2.4   Cartesian Spin-Strain Tensor (spin_strain_M)

For
P spin_strain_M, spinham_ml uses the full                 Cartesian rank-4 (3, 3, 3, 3) tensor M satisfying ∆Dij =
                                                      1
      M      ε    with symmetric   pure strain ε    = 2 l uk + ∂k ul ) and index symmetries Mijkl = Mjikl = Mijlk ,
                                                        (∂
Pk,l ijkl kl                               −
                                                 kl

   i M iikl =  0.  Mapping all six C 3v NV   parameters    from Udvarhelyi et al. (h43 = 2300 ± 200, h41 = −6420 ±
90, h25 = −2600 ± 80, h26 = −2830 ± 70, h15 = 5700 ± 200, h16 = 19660 ± 90 MHz/strain) into the 81-
element Cartesian tensor yields kMNV kF = 16,594.25 MHz/strain with propagated DFT fitting RMS uncer-
tainty 259.17 MHz/strain. Neutral divacancies in 3C-SiC and 4H-SiC show similar scales (h43 = 2530 ± 30


                                                        4

and 3110 ± 30 MHz/strain), whereas hBN CN –CN -3 slopes are 3,000–4,500 MHz/strain and exhibit 13–26%
PBE-versus-HSE06 magnitude shifts while preserving sign (for hBN VB− , spin-stress coupling matches ex-
periment closely at 49 ± 2 vs 48 ± 1 MHz/GPa).
Setting prior_assisted tolerance = 500.0 MHz/strain equals 3.01% of kMNV kF (∼ 2× the 259.17 MHz/strain
ab initio fitting uncertainty) and bounds induced ZFS shifts at ≤ 0.050 MHz under typical device strain (ε =
10−4 ) and ≤ 0.50 MHz at 0.1% strain (ε = 10−3 ). Setting geometry_only tolerance = 1500.0 MHz/strain
(9.04% of kMNV kF ; ≤ 0.150 MHz at ε = 10−4 ) cleanly flags the 13–26% PBE-to-HSE06 slope discrepancy. Be-
cause Cartesian (3, 3, 3, 3) Frobenius norms weight (axial, axial) entries 1×, (axial, shear) entries 2×, and
(shear, shear) entries 4× relative to unique Voigt entries—and engineering shear γxy = 2εxy introduces
factor-of-2 mismatches if confused—spread_floor (50.0 and 100.0 MHz/strain) and ood_support_test
strictly enforce Cartesian (3, 3, 3, 3) pure-strain conventions.



3    Deterministic Stratification and OOD Support Rules

Stratum assignments and ood_support_test predicates are fully deterministic and identical at calibration
and inference. Across all targets:

    • host maps to {diamond, 4H-SiC, hBN, MgO, other}.
    • atom_count_bin bins total supercell atom count into le_128 (≤ 128), 129_300 (129–300), 301_600
      (301–600), and gt_600 (> 600).
    • labelled_atom_count_bin bins valid_mask == True site count into 1_64, 65_128, 129_300,
      301_600, and gt_600.
    • strain_regime separates linear_elastic_le_0p01 (kεkF ≤ 0.01, matching Phase-1 ±0.5% and
      ±1.0% Voigt sweeps) from nonlinear_gt_0p01 (kεkF > 0.01).

Open pretraining datasets—QPOD (qpod.db), ADAQ (cached JSON), and JARVIS-EFG—are excluded from Phase-1
supported_strata because bulk or 2D PBE pretraining distributions are not exchangeable with Phase-1
HSE06 doped-supercell calibration streams. Likewise, MgO is omitted from Phase-1 spin_strain_M.supported_stra
(routing to human_review) until 25 MgO Voigt-strained defect families are computed, because available
spin-strain DFT benchmarks cover diamond, SiC, and hBN. In prior_assisted modes, ood_support_test
supplements structural and host/spin checks with prior-integrity rules trapping silent DFT errors: LDMATRIX
ISPIN=2/ISYM=3, LHYPERFINE A_tot + A_1c summation and non-zero spin, LEFG LASPH=.TRUE. and
ENCUT >= 400 eV, and spin_strain_M linear-fit R2 ≥ 0.98 across ≥ 12 Voigt-strained runs.



4    Pre-Approval Calibration Policy YAML Specification

The complete YAML specification below populates all 56 mode-level fields in calibration_policy_questionnaire.y
while preserving every schema key, description, and the review_status: awaiting_tier_h approval
gate.
questionnaire_version: 1
review_status:
  description: >-
    Approval gate for using these values. Keep "awaiting_tier_h" while
    collecting answers. Change to "approved" only after Tier H/owner approval;
    loading a usable policy rejects every other value.
  value: awaiting_tier_h

targets:
  zfs_D_matrix:
    unit: MHz
    reduction: frobenius
    modes:
      geometry_only:
        alpha:
           description: >-
             Allowed false-coverage probability for the record-level
             ZFS Frobenius norm under geometry-only inference. For example,
             alpha 0.10 asks for 90% marginal coverage; the value must be chosen,
             not inferred.



                                                          5

    value: 0.10
  spread_floor:
    description: >-
      Positive epsilon floor in MHz used as
      s' = sqrt(sum(component sample variances) + epsilon^2). It retains
      zero/near-zero ensemble-spread calibration records.
    value: 5.0
  minimum_samples:
    description: >-
      Minimum grouped calibration records required in every stratum for
      this target and mode. It must be at least ceil(1/alpha)-1, and may
      be set higher for quantile stability.
    value: 30
  tolerance:
    description: >-
      Physical ZFS Frobenius-error tolerance in MHz. A calibrated bound
      above this value is classified as calibrated_trigger.
    value: 75.0
  stratum_definition:
    description: >-
      Rule that maps a structure to a calibration stratum, including
      atom-count bins and any host/domain feature. Use a reproducible
      string such as "host:atom_count_bin".
    value: >-
      "host:atom_count_bin" where host in {diamond, 4H-SiC, hBN, MgO,
      other} and atom_count_bin is le_128 (N<=128), 129_300
      (129<=N<=300), 301_600 (301<=N<=600), or gt_600 (N>600).
  supported_strata:
    description: >-
      Explicit list of stratum IDs for which calibration is supported.
      Unlisted strata return human_review and never automatic acceptance.
    value:
      - "diamond:301_600"
      - "4H-SiC:301_600"
      - "hBN:129_300"
      - "MgO:129_300"
  ood_support_test:
    description: >-
      Approved deterministic test for deciding whether a record is
      outside the exchangeable calibration support. State the inputs,
      thresholds, and pass/fail rule.
    value: >-
      Inputs: structure (species Z, coords, periodic cell), spin
      multiplicity 2S+1, radius graph (r_cut=5.5 A), ensemble spread s'.
      Pass iff ALL hold: (1) periodic 3D supercell with min_interatomic_dist
      >= 1.0 A and connected defect-core graph (min_degree >= 2); (2)
      mapped stratum_id in supported_strata; (3) total spin S >= 1.0
      (2S >= 2); (4) max(Z) <= 18 across defect and host atoms (excludes
      uncalibrated heavy-atom D_SO >= 480 MHz); (5) s' <= 225.0 MHz
      (3 * tolerance). Fail on any violation -> human_review / ood.
prior_assisted:
  alpha:
    description: >-
      Allowed false-coverage probability for the record-level ZFS
      Frobenius norm under low-fidelity-prior-assisted inference. Choose
      independently from the geometry-only value when appropriate.
    value: 0.05
  spread_floor:
    description: >-
      Positive epsilon floor in MHz for prior-assisted ZFS ensemble
      spread, fixed before evaluation on held-out data.
    value: 2.0
  minimum_samples:
    description: >-
      Minimum grouped prior-assisted ZFS calibration records per
      stratum, at least the finite-sample conformal floor.
    value: 50
  tolerance:
    description: >-
      Physical ZFS Frobenius-error tolerance in MHz for
      prior-assisted acquisition decisions.
    value: 35.0
  stratum_definition:
    description: >-
      Reproducible stratum mapping for prior-assisted ZFS calibration,
      including host/domain and atom-count treatment.
    value: >-
      "host:atom_count_bin" where host in {diamond, 4H-SiC, hBN, MgO,
      other} and atom_count_bin is le_128 (N<=128), 129_300
      (129<=N<=300), 301_600 (301<=N<=600), or gt_600 (N>600).
  supported_strata:
    description: >-
      Explicit supported prior-assisted ZFS stratum IDs; unlisted
      records require human review.
    value:
      - "diamond:301_600"
      - "4H-SiC:301_600"
      - "hBN:129_300"
      - "MgO:129_300"




                                                   6

      ood_support_test:
        description: >-
          Deterministic out-of-support rule for prior-assisted ZFS
          candidates, including all inputs and thresholds.
        value: >-
          Inputs: geometry_only OOD inputs plus PBE ZFS prior D_PBE (MHz) and
          DFT metadata (ISPIN, ISYM, S_expected, S_calc). Pass iff ALL
          geometry_only OOD checks hold AND: (1) D_PBE is finite 3x3 with
          |tr(D_PBE)| <= 1e-4 MHz and ||D_PBE - D_PBE^T||_F <= 1e-4 MHz;
          (2) collinear VASP LDMATRIX tags valid (ISPIN=2, ISYM=3) and
          |S_calc - S_expected| <= 0.10; (3) ||D_PBE||_F <= 5000.0 MHz;
          (4) s' <= 105.0 MHz (3 * tolerance). Fail -> human_review / ood.

hyperfine_elec:
  unit: MHz
  reduction: max_valid_atom
  modes:
    geometry_only:
      alpha:
         description: >-
           Allowed false-coverage probability for the maximum labelled-atom
           electronic-hyperfine Frobenius score under geometry-only
           inference.
         value: 0.10
      spread_floor:
         description: >-
           Positive epsilon floor in MHz for each labelled atom's
           electronic-hyperfine Frobenius spread. It controls instability on
           near-zero far-field tensors.
         value: 0.50
      minimum_samples:
         description: >-
           Minimum grouped geometry-only hyperfine calibration records in
           each atom-count/domain stratum, at least the conformal hard floor.
         value: 30
      tolerance:
         description: >-
           Physical electronic-hyperfine Frobenius-error tolerance in MHz
           used for the maximum labelled-atom acquisition decision.
         value: 5.0
      stratum_definition:
         description: >-
           Reproducible hyperfine stratum rule. Include atom-count bins
           because a maximum over atoms grows with atom count.
         value: >-
           "host:labelled_atom_count_bin" where labelled_atom_count_bin counts
           atoms with valid_mask==True and isotope in configs/isotopes.yaml:
           1_64 (1<=N_valid<=64), 65_128 (65<=N_valid<=128), 129_300
           (129<=N_valid<=300), 301_600 (301<=N_valid<=600), gt_600 (>600).
      supported_strata:
         description: >-
           Explicit supported geometry-only hyperfine stratum IDs. Coverage
           applies only to labelled atoms and must not be extrapolated to
           unlabelled atoms.
         value:
           - "diamond:301_600"
           - "4H-SiC:301_600"
           - "hBN:129_300"
           - "MgO:129_300"
      ood_support_test:
         description: >-
           Deterministic domain-support test for geometry-only hyperfine
           records, accounting for host, atom count, and label availability.
         value: >-
           Inputs: structure, valid_mask, isotope IDs, spin multiplicity,
           max valid-atom spread s'_max. Pass iff ALL hold: (1) periodic 3D
           supercell, min_interatomic_dist >= 1.0 A; (2) N_valid >= 1 and
           mapped stratum_id in supported_strata; (3) all valid-mask atoms
           have Z <= 18 and registered signed g_n != 0 in configs/isotopes.yaml;
           (4) total spin S >= 0.5 (2S >= 1); (5) s'_max <= 15.0 MHz (3 *
           tolerance). Coverage restricted strictly to valid_mask==True atoms.
    prior_assisted:
      alpha:
         description: >-
           Allowed false-coverage probability for the maximum labelled-atom
           electronic-hyperfine score under prior-assisted inference.
         value: 0.05
      spread_floor:
         description: >-
           Positive epsilon floor in MHz for each prior-assisted hyperfine
           atom spread, fixed before held-out testing.
         value: 0.25
      minimum_samples:
         description: >-
           Minimum grouped prior-assisted hyperfine calibration records in
           every stratum, at least the finite-sample hard floor.
         value: 50
      tolerance:
         description: >-




                                                        7

          Physical prior-assisted electronic-hyperfine Frobenius-error
          tolerance in MHz.
        value: 2.0
      stratum_definition:
        description: >-
          Reproducible prior-assisted hyperfine stratum mapping, including
          atom-count bins and domain/host features.
        value: >-
          "host:labelled_atom_count_bin" where labelled_atom_count_bin counts
          atoms with valid_mask==True: 1_64 (1<=N_valid<=64), 65_128
          (65<=N_valid<=128), 129_300 (129<=N_valid<=300), 301_600
          (301<=N_valid<=600), gt_600 (>600).
      supported_strata:
        description: >-
          Explicit supported prior-assisted hyperfine stratum IDs; unsupported
          strata require human review.
        value:
          - "diamond:301_600"
          - "4H-SiC:301_600"
          - "hBN:129_300"
          - "MgO:129_300"
      ood_support_test:
        description: >-
          Deterministic out-of-support rule for prior-assisted hyperfine
          candidates, including prior availability/convention checks.
        value: >-
          Inputs: geometry_only OOD inputs plus PBE hyperfine priors
          A_tilde_PBE (MHz) per valid atom and DFT metadata (A_1c_included,
          LNONCOLLINEAR, NGYROMAG, S_calc). Pass iff ALL geometry_only OOD
          checks hold AND: (1) finite A_tilde_PBE = (A_tot + A_1c + A_dip)/g_n
          present for every valid_mask==True atom with ||A_dip - A_dip^T||_F
          <= 1e-4 MHz; (2) A_1c_included==True, LNONCOLLINEAR==False, and
          S_calc >= 0.45 (no silent S->0 denominator reset); (3) NGYROMAG
          matches IAEA g_n * 7.622593285 MHz/T within 1e-3; (4) max valid-atom
          ||A_tilde_PBE||_F <= 500.0 MHz and s'_max <= 6.0 MHz. Fail -> ood.

efg_V_matrix:
  unit: V / m^2
  reduction: max_valid_atom
  modes:
    geometry_only:
      alpha:
         description: >-
           Allowed false-coverage probability for the maximum labelled-atom
           EFG Frobenius score under geometry-only inference.
         value: 0.10
      spread_floor:
         description: >-
           Positive epsilon floor in V/m^2 for per-atom EFG Frobenius
           ensemble spread.
         value: 5.0e19
      minimum_samples:
         description: >-
           Minimum grouped geometry-only EFG calibration records in every
           atom-count/domain stratum.
         value: 30
      tolerance:
         description: >-
           Physical EFG Frobenius-error tolerance in V/m^2 for
           acquisition decisions.
         value: 1.0e21
      stratum_definition:
         description: >-
           Reproducible geometry-only EFG stratum rule, including atom-count
           bins and host/domain support.
         value: >-
           "host:labelled_atom_count_bin" where labelled_atom_count_bin counts
           atoms with valid_mask==True: 1_64 (1<=N_valid<=64), 65_128
           (65<=N_valid<=128), 129_300 (129<=N_valid<=300), 301_600
           (301<=N_valid<=600), gt_600 (>600).
      supported_strata:
         description: >-
           Explicit supported geometry-only EFG stratum IDs; only labelled
           atoms are covered.
         value:
           - "diamond:301_600"
           - "4H-SiC:301_600"
           - "hBN:129_300"
           - "MgO:129_300"
      ood_support_test:
         description: >-
           Deterministic OOD/support test for geometry-only EFG candidates.
         value: >-
           Inputs: structure, valid_mask, isotope IDs, max valid-atom spread
           s'_max (V/m^2). Pass iff ALL hold: (1) periodic 3D supercell with
           min_interatomic_dist >= 1.0 A and r_cut=5.5 A graph connectivity;
           (2) N_valid >= 1 and mapped stratum_id in supported_strata; (3) all
           valid-mask atoms have Z <= 18 (Phase-1 light-host regime; excludes
           heavy-Z actinide/bulk JARVIS distributions); (4) s'_max <= 3.0e21




                                                        8

          V/m^2 (3 * tolerance). Fail -> human_review / ood.
    prior_assisted:
      alpha:
        description: >-
          Allowed false-coverage probability for the maximum labelled-atom
          EFG score under prior-assisted inference.
        value: 0.05
      spread_floor:
        description: >-
          Positive epsilon floor in V/m^2 for prior-assisted per-atom EFG
          ensemble spread.
        value: 2.5e19
      minimum_samples:
        description: >-
          Minimum grouped prior-assisted EFG records in every stratum,
          satisfying the finite-sample hard floor.
        value: 50
      tolerance:
        description: >-
          Physical prior-assisted EFG Frobenius-error tolerance in V/m^2.
        value: 3.0e20
      stratum_definition:
        description: >-
          Reproducible prior-assisted EFG stratum mapping, including
          atom-count and host/domain.
        value: >-
          "host:labelled_atom_count_bin" where labelled_atom_count_bin counts
          atoms with valid_mask==True: 1_64 (1<=N_valid<=64), 65_128
          (65<=N_valid<=128), 129_300 (129<=N_valid<=300), 301_600
          (301<=N_valid<=600), gt_600 (>600).
      supported_strata:
        description: >-
          Explicit supported prior-assisted EFG stratum IDs.
        value:
          - "diamond:301_600"
          - "4H-SiC:301_600"
          - "hBN:129_300"
          - "MgO:129_300"
      ood_support_test:
        description: >-
          Deterministic out-of-support rule for prior-assisted EFG
          candidates, including prior convention/availability checks.
        value: >-
          Inputs: geometry_only OOD inputs plus PBE EFG priors V_PBE (V/m^2)
          and DFT metadata (LASPH, ENCUT_eV, unit_conversion_verified). Pass
          iff ALL geometry_only OOD checks hold AND: (1) finite V_PBE present
          for every valid_mask==True atom, converted via 1 V/A^2 = 1e20 V/m^2
          (or 1 a.u. = 9.7173624292e21 V/m^2); (2) |tr(V_PBE)| <= 1e16 V/m^2
          and ||V_PBE - V_PBE^T||_F <= 1e16 V/m^2; (3) LASPH==True and
          ENCUT_eV >= 400.0; (4) max ||V_PBE||_F <= 1.0e23 V/m^2 and s'_max
          <= 9.0e20 V/m^2. Fail -> human_review / ood.

spin_strain_M:
  unit: MHz / strain
  reduction: frobenius
  modes:
    geometry_only:
      alpha:
        description: >-
          Allowed false-coverage probability for the Cartesian-rank-4
          spin-strain Frobenius norm under geometry-only inference.
        value: 0.10
      spread_floor:
        description: >-
          Positive epsilon floor in MHz/strain for Cartesian (3,3,3,3)
          tensor component spread, not Voigt/engineering coefficients.
        value: 100.0
      minimum_samples:
        description: >-
          Minimum grouped geometry-only spin-strain calibration records in
          every domain/atom-count stratum.
        value: 25
      tolerance:
        description: >-
          Physical Cartesian spin-strain Frobenius-error tolerance in
          MHz/strain.
        value: 1500.0
      stratum_definition:
        description: >-
          Reproducible geometry-only spin-strain stratum rule, including
          the relevant host/domain and strain population.
        value: >-
          "host:atom_count_bin:strain_regime" where host in {diamond, 4H-SiC,
          hBN, MgO, other}, atom_count_bin in {le_128, 129_300, 301_600,
          gt_600}, and strain_regime is linear_elastic_le_0p01 if
          ||eps||_F <= 0.01 else nonlinear_gt_0p01.
      supported_strata:
        description: >-
          Explicit supported geometry-only spin-strain stratum IDs.




                                                       9

           value:
             - "diamond:301_600:linear_elastic_le_0p01"
             - "4H-SiC:301_600:linear_elastic_le_0p01"
             - "hBN:129_300:linear_elastic_le_0p01"
         ood_support_test:
           description: >-
             Deterministic domain-support test for spin-strain calibration;
             specify how strain/domain differences outside calibration are
             detected.
           value: >-
             Inputs: periodic supercell, query symmetric pure-strain tensor eps,
             spin S, tensor shape (3,3,3,3), ensemble spread s'. Pass iff ALL
             hold: (1) periodic supercell (excludes ORCA finite cluster cutouts)
             with min_interatomic_dist >= 1.0 A; (2) mapped stratum_id in
             supported_strata and max(|eps_kl|) <= 0.01 (||eps||_F <= 0.01, pure
             strain eps_xy = gamma_xy/2); (3) S >= 1.0 and max(Z) <= 18; (4)
             output tensor shape == (3,3,3,3) Cartesian pure-strain convention;
             (5) s' <= 4500.0 MHz/strain (3 * tolerance). Fail -> human_review.
       prior_assisted:
         alpha:
           description: >-
             Allowed false-coverage probability for Cartesian spin-strain
             Frobenius norm under prior-assisted inference.
           value: 0.10
         spread_floor:
           description: >-
             Positive epsilon floor in MHz/strain for prior-assisted
             Cartesian spin-strain component spread.
           value: 50.0
         minimum_samples:
           description: >-
             Minimum grouped prior-assisted spin-strain calibration records in
             every stratum, at least the conformal hard floor.
           value: 25
         tolerance:
           description: >-
             Physical prior-assisted Cartesian spin-strain Frobenius-error
             tolerance in MHz/strain.
           value: 500.0
         stratum_definition:
           description: >-
             Reproducible prior-assisted spin-strain stratum rule, including
             host/domain, atom count, and strain population.
           value: >-
             "host:atom_count_bin:strain_regime" where host in {diamond, 4H-SiC,
             hBN, MgO, other}, atom_count_bin in {le_128, 129_300, 301_600,
             gt_600}, and strain_regime is linear_elastic_le_0p01 if
             ||eps||_F <= 0.01 else nonlinear_gt_0p01.
         supported_strata:
           description: >-
             Explicit supported prior-assisted spin-strain stratum IDs.
           value:
             - "diamond:301_600:linear_elastic_le_0p01"
             - "4H-SiC:301_600:linear_elastic_le_0p01"
             - "hBN:129_300:linear_elastic_le_0p01"
         ood_support_test:
           description: >-
             Deterministic out-of-support rule for prior-assisted spin-strain
             candidates.
           value: >-
             Inputs: geometry_only OOD inputs plus PBE spin-strain tensor prior
             M_PBE (MHz/strain) and Voigt-sweep metadata (n_strain_points,
             linear_fit_R2). Pass iff ALL geometry_only OOD checks hold AND:
             (1) M_PBE shape==(3,3,3,3) finite with symmetry residuals
             ||M_PBE - transpose(M_PBE,(1,0,2,3))||_F <= 1e-4,
             ||M_PBE - transpose(M_PBE,(0,1,3,2))||_F <= 1e-4, and
             ||trace_12(M_PBE)||_F <= 1e-4 MHz/strain; (2) derived from >=12
             converged Voigt-strained supercells across +-0.5%/+-1.0% with
             linear_fit_R2 >= 0.98; (3) ||M_PBE||_F <= 50000.0 MHz/strain and
             s' <= 1500.0 MHz/strain. Fail -> human_review / ood.




5     Trade-Offs, Failure Modes, and Calibration Caveats

Phase-1 calibration balances statistical guarantees against ab initio compute budgets through four explicit
design trade-offs:

    1. Per-Target Guarantees vs. Bonferroni Joint Coverage: Enforcing α = 0.05 on static prior_assisted
       modes secures 95% per-target coverage at 50 defect families per stratum, but leaves the worst-case
       Bonferroni union bound across all four targets at 75.00% (or 80.00% across uniform α = 0.05 targets).
       Reaching a 95% joint bound (α = 0.0125) would raise nfloor to 79 and require 150–200 defect families per


                                                         10

      stratum, multiplying Phase-1 HSE06 compute costs severalfold.
  2. Spin-Strain Sample Economy vs. Beta Tail Width: Keeping spin_strain_M.prior_assisted at
     α = 0.10 (minimum_samples = 25) rather than α = 0.05 (minimum_samples = 50) avoids 300–600
     additional strained HSE06 calculations per host in Phase 1, while accepting a lower Beta 5th-percentile
     coverage floor (0.8239 vs. 0.9086) until Phase 2 expands sample counts to 40+.
  3. Isotope-Normalized Calibration vs. High-gn Nuclei: Calibrating on nuclear-independent ÃI = AI /gn,I
     keeps ML outputs isotope-agnostic, but a 2.0 MHz tolerance in Ã scales to 11.17 MHz for 1 H (|gn | =
     5.5857) and 10.52 MHz for 19 F (|gn | = 5.2577) compared to 0.68 MHz for 25 Mg, warranting species-aware
     refinement in Phase 2 for protonated or fluorinated defects.
  4. Frobenius Frame Sensitivity: Frobenius norms penalize eigenvalue errors and principal-axis mis-
     orientations together, meaning an accurate scalar magnitude (D, E, Cq ) paired with a tilted principal
     frame can trigger fallback even when zero-field transition frequencies agree.


                  Table 3: Physical and Statistical Failure Modes Mitigated by the Policy Guards
   Failure Mode                 Triggering Mechanism                  Physical / Statistical Consequence     Policy Guard
                                                                                           0
   LDMATRIX SOC & spin-         Heavy dopants (Z > 18) or un-         Misses 480 MHz (SiV ) to 145 GHz       max(Z) <= 18 gate and spin-state
   contamination blindness      patched dmatrix.F on SiC/dia-         (PbV0 ) DSO ; +30% DSS bias            check in ood_support_test
                                mond triplets
   Missing A1c or collapsed     Valence-only                 Atot ,   35–96 MHz 13 C shift; silent denomi-   A_1c_included==True,
   spin in LHYPERFINE           LNONCOLLINEAR=.TRUE.,           or    nator reset without VASP error         LNONCOLLINEAR==False, S_calc
                                S → 0 relaxation                                                             >= 0.45
   Unlabelled-atom extrapola-   Applying        max_valid_atom        Invalidates extreme-value quantile     Restrict coverage   strictly to
   tion                         bounds to unmasked far-field          calibration for Neff atoms             valid_mask==True sites
                                lattice nuclei
   Voigt vs. Cartesian shear    Inserting 36-element engineer-        2 × –4× shear weighting error and      Shape (3, 3, 3, 3) and symmetry
   mismatch                     ing Voigt M into (3, 3, 3, 3) ten-    factor-of-2 γxy distortion             trace checks in ood_support_test
                                sor norm
   Post-hoc stratum peeking     Partitioning after inspecting test    Breaks exchangeability and inflates    Lock strata pre-test; group records
   or ungrouped duplicates      residuals or counting rattled         apparent calibration sample count      by defect family
                                copies as independent




5.1   Operational Deployment Caveats

Three operational caveats govern deployment of this pre-approval specification:

  1. End-to-End Parser Metadata Audit: Once internal spinham_ml parser and active-learning code-
     bases are accessed, metadata fields inspected by ood_support_test (A_1c_included, LASPH, ISYM,
     linear_fit_R2, and IAEA NGYROMAG scaling) must be audited against actual OUTCAR and orca.out
     parser outputs.
  2. Strict Defect-Family Grouping: All minimum_samples thresholds must be enforced on distinct grouped
     defect families rather than individual ShakeNBreak snapshots.

  3. Approval Gate Enforcement: review_status must remain awaiting_tier_h until Tier H approves
     the Phase-1 strata and tolerances and Tier R validates golden DFT fixtures.




                                                                         11

