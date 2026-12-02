# Tier H Review of the Phase-1 Conformal Calibration Policy

**Review status:** `awaiting_tier_h`  
**Source study:** [Spinhamml Conformal Calibration Policy Study.pdf](../Spinhamml%20Conformal%20Calibration%20Policy%20Study.pdf)  
**Markdown source:** [Spinhamml Conformal Calibration Policy Study.md](../Spinhamml%20Conformal%20Calibration%20Policy%20Study.md)  
**Questionnaire:** [calibration_policy_questionnaire.yaml](../configs/calibration_policy_questionnaire.yaml)

## Executive verdict

The supplied policy is a coherent Phase-1 proposal, but it is not ready for approval.
The numerical thresholds should remain hypotheses until they are validated against a frozen,
independent, defect-family-grouped held-out corpus. This review makes no change to
`review_status`, supported strata, tolerances, spread floors, sample floors, or OOD predicates.

## Findings requiring resolution

### 1. Defect-family grouping is missing from policy identity

**Severity:** Critical

The policy defines strata by host and atom count, but calibration validity also depends on
defect topology, charge, spin state, ligand environment, charge-compensation motif, and parent
structure.

The implementation counts records in a stratum without proving that those records represent
distinct defect families. Multiple rattled or strained copies of the same parent structure could
inflate sample counts and produce optimistic coverage.

**Required change:**

- Add an immutable defect-family or structure-group identifier to calibration records.
- Include that identifier in calibration/test leakage controls.
- Reject duplicate families within a calibration stratum or across fitting,
  threshold-selection, and test partitions.
- Record family-group counts separately from raw record counts.

### 2. ZFS label scope is not complete

**Severity:** Critical

The ZFS support gate excludes heavy elements, but it does not define which ZFS contribution
is approved for every supported defect or backend. The VASP LDMATRIX path is spin-spin-only
and must not be silently accepted as a complete ZFS tensor where spin-orbit corrections are
required.

**Required change:**

- Define an allowed label source for each supported stratum: `DSS`, `DSO`, or `DSS+DSO`.
- Record method, backend, charge, spin multiplicity, spin contamination, and
  collinear/non-collinear metadata.
- Reject incomplete or source-mismatched ZFS labels.
- Tie the `Z <= 18` gate to the approved label source rather than applying it globally.

### 3. Host and atom-count strata are probably too coarse

**Severity:** Critical

Host-plus-atom-count strata do not establish exchangeability for chemically distinct defect
families. A 301–600 atom bin can contain different supercell sizes, defect concentrations,
charge compensation, spin states, and host/defect coupling regimes.

**Required change:**

- Consider strata containing host, atom-count bin, defect family/type, charge,
  spin state, and an approved chemical-site or ligand class.
- Avoid strata for which the frozen corpus cannot provide the required minimum
  number of independent families.
- Prefer fewer scientifically defensible strata over many underpopulated strata.

### 4. OOD support tests are not machine-readable

**Severity:** High

The proposed `ood_support_test` values are free-text YAML strings. They include thresholds
and metadata requirements but do not provide a deterministic parser, typed schema, or
versioned rule identifier.

**Required change:**

- Replace or supplement free text with structured required inputs, thresholds,
  pass/fail rules, and missing-data behavior.
- Define a versioned OOD rule name or identifier and persist it with each
  calibration artifact and decision.
- Make unknown or unavailable required metadata produce `human_review`, never
  automatic acceptance.

### 5. Hyperfine tolerance is isotope-normalized

**Severity:** High

The 2 MHz prior-assisted and 5 MHz geometry-only tolerances are isotope-independent only in
the output convention `A_tilde_I = A_I / g_n,I`. These thresholds scale substantially when
converted to physical nuclear hyperfine tensors.

**Required change:**

- Preserve `A_tilde_I` as the learned and calibrated target.
- Report equivalent physical nuclear hyperfine tolerances for every supported isotope.
- Specify whether Phase 1 accepts H/F-labelled cases under the same policy or routes them to
  species-aware strata or human review.
- Validate `A_tot + A_1c + A_dip`, `NGYROMAG`, signed `g_n`, and atom masks through fixtures.

### 6. Spin-strain sample economy is not yet justified empirically

**Severity:** High

The 25-family minimum for both spin-strain modes is based on sample economy and beta-tail
tolerance, not empirical validation. `R² >= 0.98` alone does not establish that all strain
components or rank-4 tensor symmetries are fitted robustly.

**Required change:**

- Run stratified held-out coverage for all proposed supported strata.
- Quantify beta-tail coverage and error sensitivity to sweep point selection,
  strain sign, family grouping, and fit residuals.
- Require convergence and linearity checks for every strained parent family,
  plus strict rank-4 shape and symmetry validation.
- Keep 25 families provisional unless empirical coverage is acceptable.

### 7. Maximum-labelled-atom calibration needs empirical validation

**Severity:** Medium

Binning hyperfine and EFG sites by `N_valid` is reasonable, but it does not guarantee that
all extreme-value growth modes are represented.

**Required change:**

- Estimate maximum-error distributions for each bin on frozen held-out groups.
- Route or restratify when label-count distributions differ materially between
  calibration and inference.
- Validate that `valid_mask` selects only authoritative labelled sites.

### 8. Joint multi-target coverage is not operational

**Severity:** High

Per-target marginal coverage must not be presented as a joint guarantee. The policy records
the Bonferroni caveat, but no repository artifact defines joint decision behavior.

**Required change:**

- Preserve marginal per-target decisions.
- Persist the worst-case Bonferroni bound or correct joint alpha.
- Define whether simultaneous export fails human review if one target is unsupported
  or requires fallback.

### 9. Empirical physical tolerance validation is missing

**Severity:** High

The tolerances are motivated by literature benchmarks, but there is no evidence in the
repository that they produce the claimed empirical coverage on the intended real DFT
population.

**Required change:**

- Freeze real independent calibration and test corpora.
- Compute stratified coverage and quantile stability for every target/mode.
- Compare fallback behavior against physical tolerances and record false-trigger
  and missed-trigger rates.
- Keep the policy unapproved if any supported stratum is undersampled or undercovers.

## Target-specific conclusions

### ZFS

The 75 MHz geometry-only and 35 MHz prior-assisted tolerances are plausible screening values.
Do not approve them until ZFS label contribution, backend settings, spin state, and held-out
host/defect distribution are fixed.

The ZFS OOD predicate should verify tensor source/contribution, symmetry and tracelessness,
finite spin and spin-multiplicity metadata, spin-decontamination status or a proxy, and
heavy-element routing.

### Hyperfine

The 5 MHz geometry-only and 2 MHz prior-assisted values are reasonable project targets under
the isotope-independent convention, but species-aware physical values should be reported.

The parser/export path should prove `A_tot + A_1c + A_dip` summation, signed isotope `g_n`
scaling, `valid_mask` consistency, non-collapsed spin, and exclusion of unlabelled-atom
extrapolation.

### EFG

The 1e21 V/m² geometry-only and 3e20 V/m² prior-assisted tolerances are reasonable relative
to the cited JARVIS and VASP benchmarks.

Approval should require retained EFG fixtures demonstrating exact unit conversion, tensor
symmetry and tracelessness, `LASPH` and cutoff metadata, `valid_mask` atom mapping, and
cross-code consistency for supported nuclei.

### Spin strain

The rank-4 Cartesian convention is the correct convention to retain. Approval should require
Cartesian shape `(3,3,3,3)`, minor-pair symmetries, first-pair trace zero, no
engineering/Voigt shear mixing, a converged approved strain sweep, and independent
family-level held-out validation.

## Implementation-aligned observations

The implementation uses component variance plus `spread_floor`, enforces finite-sample quantile
ranks, returns `human_review` for unsupported strata, and persists model, mode, schema, alpha,
spread floor, sample counts, and quantiles.

Policy loading in [calibration_policy.py](../spinham_ml/inference/calibration_policy.py)
currently validates only basic types and positivity. Before approval it should also validate:

- Conformal hard minimum `ceil(1/alpha)-1`.
- Approved stability floor for `minimum_samples`.
- Stratum identifier syntax.
- Defect-family uniqueness and supported-stratum membership.
- Policy/model/schema/fingerprint compatibility.
- Structured OOD rule availability and version.
- Frozen-corpus calibration provenance.

## Recommended next steps

### Phase A: Policy data contract

1. Add structured fields for stratification and OOD support.
2. Add immutable defect-family and frozen-corpus identifiers.
3. Define explicit ZFS label source/contribution metadata.
4. Add parser/export provenance for hyperfine, EFG, and spin-strain fields.
5. Specify missing-metadata behavior for every OOD rule.

### Phase B: Corpus and golden fixtures

1. Freeze calibration, threshold-selection, and independent test populations.
2. Generate or retain real DFT fixtures for every supported host and target.
3. Verify supported parser metadata and tensor units.
4. Confirm independent family IDs for rattled, charge, and strained copies.

### Phase C: Empirical policy validation

1. Fit and evaluate one policy version on frozen calibration data.
2. Measure empirical coverage for every target/mode/stratum.
3. Measure beta-tail variation and quantile sensitivity.
4. Quantify false-trigger and missed-trigger rates.
5. Validate joint-target coverage and Bonferroni behavior.
6. Record strata that cannot meet the approved sample floor.

### Phase D: Approval

1. Answer the revised (version 2) structured questionnaire.
2. Keep `review_status: awaiting_tier_h` until approval data are reproducible.
3. Run independent Tier R adjudication.
4. Set `review_status: approved` only after adjudication.
5. Implement the approved policy and run focused integration tests.

## Immediate owner/Tier H decisions

1. Which stratum dimensions are required beyond host and atom count?
2. Which ZFS label contributions and backends are approved for each family?
3. Are isotope-normalized hyperfine thresholds sufficient for Phase 1?
4. Is 25 independent defect families sufficient for spin strain, or should the
   policy require 40 or wait for empirical evidence?
5. Should structured OOD rules replace or supplement free-text fields?
6. Which frozen held-out population defines scientific approval?

No numerical value or supported stratum in the supplied study should be considered approved
by this review.
