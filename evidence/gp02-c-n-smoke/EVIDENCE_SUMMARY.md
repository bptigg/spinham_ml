# GP-02 retained smoke evidence

Result: **PASS for non-production executable interchange only**.

The smoke uses an eight-atom conventional diamond cell with one nitrogen
substitution, seven carbon atoms, spin-majority/minority SCF wavefunctions, an
explicit 1x1x1 Gamma k-point grid, and C-13/N-14 response constants. Its QE-04
settings are one-run smoke values, not converged, owner-approved production
settings.

Checks:

- The QE 7.6 site `pw.x` completed normally and converged in 18 SCF iterations.
- The saved XML retained eight atoms, two species, and species order C then N.
- The separately built `gipaw.x` at commit
  `02e76b670b7c298c2f9be6bae87a9094d13225c9` read the save directory.
- Hyperfine completed normally with finite total dipolar and Fermi-contact
  blocks for all eight atoms.
- EFG completed normally with finite total tensor blocks for all eight atoms.
- The logs contain no NaN or Inf tokens and no `CRASH` file exists.
- Runtime dynamic-library preflight found no missing shared libraries after
  loading the pinned QE module.

The first GIPAW attempt was deliberately retained in
`gipaw-hyperfine-gamma-only-rejected.log`. It used the `K_POINTS gamma` input
form, which makes QE select `gamma_only`; this GIPAW build rejects
`gamma_only` before processing tensors. The corrected explicit automatic
1x1x1 grid at Gamma sampled the same point while removing the input-mode
restriction. This correction is a run-input issue, not a save-format failure.

This pass does not approve the numeric tensors, cutoff/k-point convergence, the
defect model, reconstruction quality, production use, GP-07, or the full UPF
set.
