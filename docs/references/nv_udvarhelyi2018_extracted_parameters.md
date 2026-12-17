# Extracted Spin-Hamiltonian Parameters for the $\text{NV}^-$ Center in Diamond

This document is structured for automated ingestion and cross-code benchmarking by downstream agents (e.g., comparing VASP, Quantum ESPRESSO/GIPAW, ORCA, MolSpin, PyCCE, and EasySpin simulation outputs).

---

## 1. Machine-Readable Benchmark Schema (`YAML`)

All canonical frequencies are normalized to **$\text{MHz}$** alongside standard downstream simulator conversions ($\text{kHz}$, $\text{cm}^{-1}$, and MolSpin angular frequency $\text{rad/ns}$ using $1\text{ MHz} = 2\pi \times 10^{-3}\text{ rad/ns}$ and $1\text{ cm}^{-1} = 29979.2458\text{ MHz}$).

```yaml
benchmark_reference:
  defect: "NV-"
  host: "diamond"
  point_group: "C3v"
  electron_spin_S: 1
  nuclear_isotope: "14N"
  nuclear_spin_I: 1
  coordinate_frame:
    description: "NV reference frame"
    e_z: "[1, 1, 1] / sqrt(3)"
    e_y: "[1, -1, 0] / sqrt(2)"
    e_x: "e_y x e_z"
  dft_methodology:
    code: "VASP"
    functional: "PBE"
    projector: "PAW"
    encut_eV: 600
    supercell_atoms: 512
    kpoints: "Gamma"
    includes_soc: false
    zfs_method: "spin-spin (PAW)"
    strain_convention: "negative for compression"

zero_field_splitting:
  D_axial:
    value_MHz: 2870.0
    value_GHz: 2.87
    value_cm_inv: 0.095732895
    value_kHz: 2870000.0
    value_rad_per_ns: 18.03274183
    origin: "literature_experiment_reference"
  E_rhombic:
    value_MHz: 0.0
    note: "Zero in unstrained C3v symmetry"
  spin_orbit_renormalization_estimate:
    delta_D_over_D: 0.01
    lambda_over_h_GHz: 50.0
    delta_E_meV: 400.0

spin_strain_and_stress_couplings:
  nv_frame_strain_MHz_per_strain:
    h43: { value: 2300.0, uncertainty: 200.0 }
    h41: { value: -6420.0, uncertainty: 90.0 }
    h25: { value: -2600.0, uncertainty: 80.0 }
    h26: { value: -2830.0, uncertainty: 70.0 }
    h15: { value: 5700.0, uncertainty: 200.0 }
    h16: { value: 19660.0, uncertainty: 90.0, raw_fit_slope_dDxy_deyz: 9832.0, slope_uncertainty: 9.0 }
  nv_frame_stress_MHz_per_GPa:
    g43: { value: 2.4, uncertainty: 0.2 }
    g41: { value: -5.17, uncertainty: 0.07 }
    g25: { value: -2.17, uncertainty: 0.07 }
    g26: { value: -2.58, uncertainty: 0.06 }
    g15: { value: 3.6, uncertainty: 0.1 }
    g16: { value: 18.98, uncertainty: 0.09 }
  hybrid_representation_stress_MHz_per_GPa:
    a1: { dft_value: -2.66, dft_unc: 0.07, expt_value: -4.4, expt_unc: 0.2, formula: "(2*g41 + g43) / 3" }
    a2: { dft_value: 2.51, dft_unc: 0.06, expt_value: 3.7, expt_unc: 0.2, formula: "(-g41 + g43) / 3" }
    b:  { dft_value: 1.94, dft_unc: 0.02, expt_value: 2.3, expt_unc: 0.3, formula: "(-g15 + sqrt(2)*g16) / 12" }
    c:  { dft_value: -2.83, dft_unc: 0.03, expt_value: -3.5, expt_unc: 0.3, formula: "(-2*g15 - sqrt(2)*g16) / 12" }
    d:  { dft_value: -0.12, dft_unc: 0.01, expt_value: null, expt_unc: null, formula: "(-g25 + sqrt(2)*g26) / 12" }
    e:  { dft_value: 0.66, dft_unc: 0.01, expt_value: null, expt_unc: null, formula: "(-2*g25 - sqrt(2)*g26) / 12" }
  bulk_diamond_elastic_constants_used:
    cubic_GPa: { C11: 1076.0, C12: 125.0, C44: 576.0 }
    nv_frame_inv_1e_5_per_GPa:
      C11_inv: 86.0
      C33_inv: 83.0
      C44_inv: 198.0
      C66_inv: 186.0
      C12_inv: -7.0
      C13_inv: -4.0
      C15_inv: 9.0
      C46_inv: -17.0
  external_benchmark_4H_SiC_PL1:
    h41_dft_GHz_per_strain: 5.0
    h41_expt_GHz_per_strain_range: [2.0, 4.0]

hyperfine_couplings_14N:
  hamiltonian_form: "H_hf / h = A_parallel * S_z * I_z + A_perp * (S_x * I_x + S_y * I_y)"
  origin: "literature_reference_in_paper"
  A_parallel:
    value_MHz: -2.14
    value_kHz: -2140.0
    value_rad_per_ns: -0.0134460166
  A_perp:
    value_MHz: -2.70
    value_kHz: -2700.0
    value_rad_per_ns: -0.0169646003

electric_field_gradient_and_quadrupole_14N:
  raw_efg_tensor_V_ij: null
  raw_efg_note: "Not explicitly tabulated; modeled via scalar nuclear quadrupole coupling Q"
  Q_quadrupole_scalar:
    hamiltonian_form: "H_n / h = -gamma_n * B_z * I_z + Q * I_z^2"
    origin: "literature_reference_in_paper"
    value_MHz: -4.95
    value_kHz: -4950.0
    value_rad_per_ns_scalar: -0.0311017673
  electronic_spin_electric_couplings:
    origin: "literature_reference_in_paper"
    d_perp_Hz_cm_per_V: 17.0
    d_parallel_Hz_cm_per_V: 0.35
    d_perp_prime: null
```

---

## 2. Human & Agent Quick-Comparison Tables

### A. Core Spin-Hamiltonian Parameters (Multi-Unit Reference)

| Parameter ID | Symbol | Canonical ($\text{MHz}$) | PyCCE ($\text{kHz}$) | ORCA ($\text{cm}^{-1}$) | MolSpin ($\text{rad/ns}$) | Source / Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `zfs_D` | $D$ | $2870.0$ | $2.87 \times 10^6$ | $0.09573$ | $18.0327$ | Ground-state axial ZFS (Sec. II, Eq. 1) |
| `zfs_E` | $E$ | $0.0$ | $0.0$ | $0.0$ | $0.0$ | Zero in unstrained $C_{3v}$ symmetry |
| `hf_14N_par` | $A_{\parallel}$ | $-2.14$ | $-2140.0$ | $-7.138 \times 10^{-5}$ | $-0.01345$ | $^{14}\text{N}$ axial hyperfine (Sec. V A, Eq. 9) |
| `hf_14N_perp` | $A_{\perp}$ | $-2.70$ | $-2700.0$ | $-9.006 \times 10^{-5}$ | $-0.01696$ | $^{14}\text{N}$ transverse hyperfine (Sec. V A, Eq. 9) |
| `nqp_14N_Q` | $Q$ | $-4.95$ | $-4950.0$ | $-1.651 \times 10^{-4}$ | $-0.03110$ | $^{14}\text{N}$ quadrupole scalar $Q I_z^2$ (Sec. V A, Eq. 8) |

*Note on Raw EFG Tensor ($V_{ij}$):* The raw electric field gradient tensor components $V_{ij}$ are not explicitly tabulated in this paper; only the resulting $^{14}\text{N}$ quadrupole coupling constant $Q = -4.95\text{ MHz}$ is reported.

### B. Spin-Strain & Spin-Stress ZFS Derivatives ($\partial D_{ij} / \partial \varepsilon_{kl}$)

| NV Strain Param | DFT ($\text{MHz/strain}$) | NV Stress Param | DFT ($\text{MHz/GPa}$) | Hybrid Param | Hybrid Relation | DFT ($\text{MHz/GPa}$) | Expt. ($\text{MHz/GPa}$) |
| :--- | :---: | :--- | :---: | :--- | :--- | :---: | :---: |
| `h43` ($h_{43}$) | $2300 \pm 200$ | `g43` ($g_{43}$) | $2.4 \pm 0.2$ | `a1` ($a_1$) | $(2g_{41}+g_{43})/3$ | $-2.66 \pm 0.07$ | $-4.4 \pm 0.2$ |
| `h41` ($h_{41}$) | $-6420 \pm 90$ | `g41` ($g_{41}$) | $-5.17 \pm 0.07$ | `a2` ($a_2$) | $(-g_{41}+g_{43})/3$ | $2.51 \pm 0.06$ | $3.7 \pm 0.2$ |
| `h25` ($h_{25}$) | $-2600 \pm 80$ | `g25` ($g_{25}$) | $-2.17 \pm 0.07$ | `b` ($b$) | $(-g_{15}+\sqrt{2}g_{16})/12$ | $1.94 \pm 0.02$ | $2.3 \pm 0.3$ |
| `h26` ($h_{26}$) | $-2830 \pm 70$ | `g26` ($g_{26}$) | $-2.58 \pm 0.06$ | `c` ($c$) | $(-2g_{15}-\sqrt{2}g_{16})/12$ | $-2.83 \pm 0.03$ | $-3.5 \pm 0.3$ |
| `h15` ($h_{15}$) | $5700 \pm 200$ | `g15` ($g_{15}$) | $3.6 \pm 0.1$ | `d` ($d$) | $(-g_{25}+\sqrt{2}g_{26})/12$ | $-0.12 \pm 0.01$ | — |
| `h16` ($h_{16}$) | $19660 \pm 90$ | `g16` ($g_{16}$) | $18.98 \pm 0.09$ | `e` ($e$) | $(-2g_{25}-\sqrt{2}g_{26})/12$ | $0.66 \pm 0.01$ | — |

---

## 3. Hamiltonian & Frame Conventions for Automated Comparison

When comparing simulation outputs against the values above, verify that the following conventions match:

1. **Reference Frame:**
   * **NV Frame ($\{x, y, z\}$):** $e_z = (1,1,1)/\sqrt{3}$ (along the vacancy-to-nitrogen axis), $e_y = (1,-1,0)/\sqrt{2}$ (perpendicular to the reflection plane), and $e_x = e_y \times e_z$ (lying in the $xz$ reflection plane).
   * **Cubic Frame ($\{X, Y, Z\}$):** Vacancy at origin $(0,0,0)$ and nitrogen at $(a/4, a/4, a/4)$.
2. **Spin-Strain Hamiltonian ($H_{\varepsilon} / h$):**
   $$H_{\varepsilon0}/h = [h_{41}(\varepsilon_{xx}+\varepsilon_{yy})+h_{43}\varepsilon_{zz}]S_{z}^{2}$$
   $$H_{\varepsilon1}/h = \frac{1}{2}\left[h_{26}\varepsilon_{zx}-\frac{1}{2}h_{25}(\varepsilon_{xx}-\varepsilon_{yy})\right]\{S_{x},S_{z}\} + \frac{1}{2}(h_{26}\varepsilon_{yz}+h_{25}\varepsilon_{xy})\{S_{y},S_{z}\}$$
   $$H_{\varepsilon2}/h = \frac{1}{2}\left[h_{16}\varepsilon_{zx}-\frac{1}{2}h_{15}(\varepsilon_{xx}-\varepsilon_{yy})\right](S_{y}^{2}-S_{x}^{2}) + \frac{1}{2}(h_{16}\varepsilon_{yz}+h_{15}\varepsilon_{xy})\{S_{x},S_{y}\}$$
3. **Sign Convention:** Negative values for strain ($\varepsilon$) and stress ($\sigma$) denote **compression**. (Experimental values from Ref. [34] in Table II have their signs inverted relative to the original publication to match this convention.)
4. **DFT Methodological Caveats:** Calculated with VASP (PBE, PAW, $600\text{ eV}$ cutoff, 512-atom supercell, $\Gamma$-point) including electronic **spin-spin** interactions ($D_{\text{SS}}$) and excluding **spin-orbit** coupling ($D_{\text{SO}}$), which is estimated to contribute $\delta D / D \approx 10^{-2}$ for $\text{NV}^-$ in diamond.

---

## Source

Péter Udvarhelyi, V. O. Shkolnikov, Adam Gali, Guido Burkard, and András Pályi, *"Spin-strain interaction in nitrogen-vacancy centers in diamond,"* Physical Review B **98**, 075201 (2018). DOI: [10.1103/PhysRevB.98.075201](https://doi.org/10.1103/PhysRevB.98.075201)