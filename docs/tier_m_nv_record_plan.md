# Tier M Plan: NV- Record Path (schema v3, `zfs_D_ss`, physics helpers, GIPAW parser, split guard, builder)

- **Plan ID:** TM-NV-RECORD-PLAN-v1 (2026-12-17)
- **Author:** Claude Opus 5.5 (planning). **Implementer:** Tier M, Claude Sonnet.
  **Reviewer afterwards:** Tier R, a model different from the implementer.
- **Implements:** [tier_h_nv_record_decisions.md](tier_h_nv_record_decisions.md)
  (D1-D7, accepted; D5 and D7 amended) and
  [nv_output_contract.md](nv_output_contract.md) v0.2.1 (Tier R accepted).
  **Those two documents win over this plan.** Where they are ambiguous, stop
  and record the question (see Rules). Do not guess.
- **Scope:** offline code and tests only. Six milestones (M1-M6), done in
  order. Each milestone ends green.

## Rules (binding)

1. Do not edit the decision memo, the contract, the NV protocol doc or
   `configs/qe_nv_pilot_protocol.yaml`. Never fill a `DATA_SLOT`. Never add
   top-level YAML keys.
2. No DFT, no network, no `authorize`/`init-ledger`, no writing `REVIEW.json`
   or lock records. Tests write only under tmp paths.
3. Do not commit or push.
4. Calibration and active learning stay dormant (alignment review F8). Change
   them only to keep existing tests passing. Do not add `zfs_D_ss` support
   there.
5. `D_SS` must never be presented as total `D` (`physics.py:389-392`). In
   particular, `export/` must not route `zfs_D_ss` into any total-ZFS export.
6. After each milestone run all four and fix failures before moving on:
   `python -m pytest -q`, `ruff check .`, `python -m compileall -q spinham_ml scripts`,
   `git diff --check`.
   Baseline: 577 passed.
7. If anything in the memo or contract is ambiguous or contradicts the code,
   choose the most conservative behaviour (refuse rather than default),
   record it under "Deviations / questions" in your report, and continue.
8. If you run low on context or time, stop at the end of a **completed**
   milestone. Report exactly where you stopped; do not leave a milestone
   half-done.
9. When finished (or stopped), append one entry to `HANDOFFS.md` in the
   existing format (task, tier and model, files changed, checks, deviations,
   recommended next task).

## M1. Schema version 3 (D1, D1b, D3)

File: `spinham_ml/schema.py` (and `spinham_ml/__init__.py` exports).

- `SCHEMA_VERSION = 3`.
- New `SpinHamRecord` fields, all defaulted and placed after the existing
  defaulted fields:
  - `zfs_D_ss: (3,3) float | None`
  - `zfs_D_ss_low: (3,3) float | None`
  - `mask_zfs_ss: bool = False`
  - `mass_numbers: (N,) int64 | None`
- `ARRAY_UNITS` gains `"zfs_D_ss": "MHz"` and `"zfs_D_ss_low": "MHz"`.
  `mass_numbers` is unitless: it is not in `ARRAY_UNITS` and not in
  `_FLOAT_FIELDS`.
- Validation:
  - `zfs_D_ss` and `zfs_D_ss_low`: shape `(3,3)`, finite, symmetric and
    traceless (same helper as `zfs_D_matrix`).
  - `mask_zfs_ss` agrees with the presence of `zfs_D_ss` (add the pair to
    `_validate_masks`).
  - `mass_numbers`: integer dtype, shape `(N,)`. Each entry is `0` or satisfies
    `atomic_numbers[i] <= value <= 300`. The schema does **not** load the
    isotope table. Checking against the table is the ingester's or builder's
    job (contract E16/E17). Record this split in the HANDOFFS entry.
- `to_numpy_dict`, `from_numpy_dict` and `equivalent()` cover the new fields.
  Check that HDF5 round-trip in `data/storage.py` handles them, including
  `None` and int arrays.
- **Migration:** add `migrate_record_mapping_v2_to_v3(mapping) -> dict`, a pure
  function. It sets the four new fields to `None`/`False`/`None`/`None`, sets
  `schema_version` to 3, and refuses any input not at version 2. Opening a
  version 2 store must fail with a message naming this function. Add a store
  helper only if storage needs one to apply it explicitly. Never migrate
  silently.
- The `zfs_D_matrix_low` docstring or comment says it means **total** `D`
  (D1b).
- Version-gated consumers (`inference/predictor.py:101-105,:243`,
  `inference/calibration.py:143,:173,:741`) keep checking
  `SCHEMA_VERSION`. Update fixtures and tests that hard-code 2.
- **Tests** (`tests/test_schema.py`, `tests/test_storage.py`):
  - valid and invalid `zfs_D_ss` (not traceless, wrong shape);
  - mask mismatch;
  - bad `mass_numbers` (float dtype, negative, `A < Z`, wrong shape);
  - v2-to-v3 migration round trip, and migration refusing v3 input;
  - a v2 mapping refused by `from_numpy_dict` with the migration hint;
  - HDF5 round trip with all new fields set.

## M2. `zfs_D_ss` learning task (D1)

Touchpoints. Every file that references `"zfs_D_matrix"` needs a matching
`zfs_D_ss` entry, except calibration, active learning and export:

- `models/tensor_heads.py`: new head `self.zfs_ss = o3.Linear(hidden_irreps,
  conversion.symmetric_irreps)` on **pooled** features. Prior key `"zfs_ss"`.
  Output `"zfs_D_ss"` through `symmetric_to_matrix`.
- `models/fusion.py`, `models/predictor_model.py`: carry the `zfs_ss` prior
  from `zfs_D_ss_low`, exactly mirroring how `zfs` and `zfs_D_matrix_low`
  are handled.
- `data/dataset.py`: dense `zfs_D_ss` tensor, mask, `zfs_D_ss_low`, and the
  `available_zfs_ss_low` flag, mirroring ZFS.
- `training/losses.py`: task entry `("zfs_D_ss", mask "mask_zfs_ss",
  prior "zfs_D_ss_low", prior_available "available_zfs_ss_low")`, with a
  default weight equal to ZFS's.
- `training/metrics.py`: same metrics as ZFS.
- `training/trainer.py:459-474`: include the new prior field in the lists.
- `inference/predictor.py`: add `"zfs_D_ss"` to `_PREDICTION_TASKS`. Add
  D/E scalar moments for it only if this is a direct reuse of the ZFS
  helper. Otherwise skip, and note it.
- `data/synthetic_corpus.py`: give some synthetic records a `zfs_D_ss`
  label, so the task is exercised. Keep the corpus deterministic.
- `export/spin_dynamics.py`, `export/molspin_adapter.py`: no change, except
  an explicit test that `zfs_D_ss` is never exported as total `D`.
- **Tests:** `test_tensor_heads.py` (shape, symmetric traceless output),
  `test_equivariance.py` (rotate input, `zfs_D_ss` rotates as `R D R^T`),
  `test_losses.py` (masked when absent, residual-mode prior),
  `test_training_smoke.py` (still trains), `test_inference.py` (new task in
  outputs).

## M3. Physics helpers (D2, D5)

File: `spinham_ml/physics.py`; `dft_backends/nv_spin_strain.py` reuses them.

- `EFG_AU_TO_V_PER_M2 = ORCA_EFG_AU_TO_V_PER_M2`, an alias, not a new literal.
- `nv_frame_matrix() -> (3,3) ndarray`. Columns are `e_x, e_y, e_z` of NV-10
  (`e_z=(1,1,1)/sqrt3`, `e_y=(1,-1,0)/sqrt2`, `e_x=e_y x e_z`), and
  `v_cubic = R v_nv`. `nv_spin_strain.frame_matrix()` keeps its signature
  and tuple return type, but is built from this. Do not duplicate the
  vectors.
- `spin_strain_from_nv_couplings(h: Mapping[str,float]) -> (3,3,3,3)`.
  This is the cubic-frame `M`, built exactly per memo D2 steps 1-4:
  - unit tensor-shear strains in the NV frame;
  - `d_elements_from_h`;
  - traceless reconstruction `Dzz=2Q/3`, `Dxx=-Q/3-Δ/2`, `Dyy=-Q/3+Δ/2`;
  - the shear coefficient split equally over `(k,l)` and `(l,k)`;
  - rotation of all four indices;
  - validation with `_validated_spin_strain`.

  To avoid a circular import, put the NV-specific
  `d_elements_from_h` dependency where it fits. Either keep the function in
  `nv_spin_strain.py` with the frame from `physics`, or inline the linear
  map in `physics`. Choose one, and note it.
- `nv_couplings_from_spin_strain(M) -> dict[str,float]`: the inverse by
  projection (rotate to the NV frame, read the coefficients).
- **Tests** (`tests/test_physics.py`):
  - `contract_spin_strain(M, R eps_nv R^T) == R ΔD_nv(h, eps_nv) R^T` for
    `PAPER_H` and 20 seeded random strains, relative error at most 1e-10;
  - `M(h)` invariant under C3 about `e_z` and the mirror `y -> -y` (in the NV
    frame);
  - the map `h -> M` has rank 6 (the general space has 30 dimensions);
  - `rank4_to_voigt`/`voigt_to_rank4` round trip;
  - `h` recovered from `M`;
  - `R` orthonormal with `det(R) = +1`;
  - the alias equals the ORCA constant.

## M4. GIPAW parser (contract sections 3.1 and 3.2)

New file: `spinham_ml/dft_backends/gipaw_parse.py`. It has no NV knowledge: it
returns arrays plus a provenance dict and raises
`GipawParseError(code, path, detail)`, with codes matching the contract's E
codes.

- `parse_hyperfine_log(path) -> HyperfineResult`:
  - atom labels in order;
  - `T_dip` `(N,3,3)` from `total dipolar (symmetrized)`;
  - the Fermi-contact table `(N,4)`: bare, GIPAW, core-relax, total;
  - `hfi_output_unit` from the input echo;
  - the echo `hfi_nuclear_g_factor(i)` by **species index**, keeping the
    7-decimal text;
  - the `NUCLEAR G-TENSORS FROM INPUT` table per atom.
- `check_hyperfine(result, species_order, species_name, g_n_table)`. All
  tolerances are from the contract:
  - unit must be `MHz` (E11);
  - blocks present and well formed (E12);
  - the Fermi-contact sum within `2e-6` (E13);
  - `T_dip` symmetric and traceless within `2e-6` (E14);
  - `g_n` echo vs table within `1e-6` relative, and G-TENSORS vs echo within
    `5e-7` absolute (E15).

  `species_order` comes from `ATOMIC_SPECIES` of the SCF input. Add
  `parse_atomic_species(pw_input_path) -> list[str]`.
- `parse_efg_log(path)`: the `total EFG (symmetrized)` block (6 decimals,
  a.u.), plus per-atom printed `Q` (a number in **mb**; ignore the label),
  `Cq` (MHz) and `eta`.
- `parse_magres_efg(path)`: requires `units efg au` (E11) and returns
  `(N,3,3)`.
- `check_efg(...)`:
  - log vs magres within `1e-4` a.u. (E18);
  - traceless and symmetric projection bounds of `2e-6` (trace) and `1e-6`
    (antisymmetric) a.u. (E19);
  - printed `Q` equals the table `Q_mb`, and `Cq`/`eta` are reproduced with
    `quadrupole_scalar_mhz`/`efg_to_scalars` at print precision (E20).

  This is a self-consistency check only. Do not implement any sign flip.
- **Tests** (`tests/test_gipaw_parse.py`) read the committed files in
  `evidence/gp02-c-n-smoke/` (first confirm they are git-tracked with
  `git ls-files`):
  - N Fermi contact `28.553104, 612.412310, -0.070029, 640.895385`;
  - N `g_n` echo `0.4037610` at species index 2 (`C` first in
    `c-n-smoke-scf.in`);
  - C5 `Vzz ≈ 0.3014` a.u. along (111);
  - log vs magres agree for all atoms;
  - every check passes on the fixture.

  Then one corrupted copy (in tmp) per refusal code. Also a **synthetic
  non-zero N EFG** with a known `Cq`/`eta`, because the GP-02 N EFG is zero.

## M5. Dataset metadata and split guard (D6; contract section 8)

- `data/dataset.py` (about :153-158): add
  `"corpus_type": provenance.get("corpus_type", "unspecified")` to the
  per-record metadata.
- `data/storage.py` `create_split_manifest` (:238): new keyword
  `allow_reference_validation: bool = False`. If any record with
  `provenance["corpus_type"] == "reference_validation_pilot"` would land in
  a training split, raise unless the flag is true. Check the existing split
  names to decide what counts as "training", and note your choice.
- **Tests:** guard refuses, the flag allows, and other corpus types are
  unaffected.

## M6. NV record builder (contract sections 1-7, 9)

New file: `spinham_ml/dft_backends/qe_nv_records.py`.

- Public API:
  - `build_nv_record(protocol_path, lock_dir, evidence_root, *, stage) -> SpinHamRecord`;
  - `write_nv_record_file(record, path)`, which follows the contract section
    4 replacement rules (tmp file then rename; B may replace A; never B to A;
    never a different `geometry_id`).
- Error type: `NVRecordError(code, input, detail)`, with codes E01-E27 exactly
  as in contract section 6.
- Reuse `qe_nv_locks` for lock loading, hashing and graph checks, and the
  protocol's canonical geometry serialization for `geometry_id`. Do not
  reimplement them.
- `printed_precision_floor_mhz` and `pyzfs_output_frame` come from the ED-02
  PyZFS evidence. In the real repo they are unset, so a real build must
  refuse with E21. Tests inject them through fixture evidence only.
- **Tests** (`tests/test_qe_nv_records.py`) use a small fixture lock graph
  under tmp. It can use a tiny cell and fake hashes, but the hash checks must
  still run for real.
  - stage A record built and round-tripped through storage and `dataset`;
  - stage B replaces A;
  - B-to-A and changed-geometry replacements refuse;
  - one test per E code;
  - a `defect_center` minimum-image case with the vacancy at the origin;
  - the origin-drift refusal;
  - the `D_SS` axis check for `cell` and `nv` frames, including
    double-rotation failure.

  If building a realistic fixture lock graph needs a protocol decision that
  is not written down, stop M6 and report it. Do not invent lock content.

## Report (your final message)

- Milestones completed and where you stopped.
- Files created and modified.
- Final `pytest` count and the other three checks.
- Deviations and open questions (numbered).
- The recommended Tier R focus.

---

# Follow-up: TM-NV-RECORD-PLAN-v1.1 (2026-12-17)

Status of v1: M1-M5 done (Sonnet 5.5), Tier R reviewed (Opus 5.5): "accept with
required changes" (HANDOFFS.md, R-TM-1..10). M6 was not started. New
authorities: [tier_h_nv_m6_conventions.md](tier_h_nv_m6_conventions.md)
(C1-C6) and contract v0.2.3. The rules of v1 still apply. Do the milestones
in order, and keep each one green.

## F. Review fixes (owner decisions of 2026-12-17)

1. **R-TM-1 (both fixes):** add `zfs_D_ss` to the default loss and
   target-scale task lists (`training/losses.py:96-100,184-188`). The
   predictor marks every task that is not in the checkpoint's
   `payload["loss"]["tasks"]` as unavailable (not output; listed under
   `unavailable_tasks`). Test both.
2. **R-TM-2:** add a Hamiltonian-level test of `spin_strain_from_nv_couplings`.
   Build the paper's `H_eps` from spin-1 matrices and compare it with
   `S·(R^T (M:eps_c) R)·S` over random strains. The test must not reuse the
   Q/Δ reconstruction from `physics.py`.
3. **R-TM-3:** `schema.py:546` accepts `np.integer` (not bool), so a v2 HDF5
   refusal names `migrate_record_mapping_v2_to_v3`. No store-migration tool.
   Fix the storage refusal text so it names the v2-to-v3 function only for
   version 2.
4. **R-TM-4, R-TM-5, deviation 2:** apply the contract v0.2.3 tolerances in
   `gipaw_parse.py`: `1e-12` slack on the half-ulp bounds, the analytic `eta`
   bound, `|Cq|` near `eta = 1`, and a skip count instead of 0 error.
5. **R-TM-6:** `physics.nv_frame_matrix` builds `e_x` from the literal
   `[-1,-1,2]/sqrt6` and asserts that it equals `e_y x e_z`. Check that
   `nv_spin_strain.E_X/E_Y/E_Z` are bit-identical to `git show HEAD`.
6. **R-TM-7:** assert the Fermi-contact header tokens
   `bare GIPAW core-relax total`; otherwise E12.
7. **R-TM-8:** `SpinHamRecord.equivalent()` handles `None` against an array
   (returns False) with no exception. Test it on `mass_numbers` and
   `zfs_D_ss`.
8. **R-TM-9:** add the missing negative tests:
   - E11 unit line absent;
   - E12 (T_dip block missing, G-TENSORS missing, Fermi row count or order
     wrong, magres row with 8 values, a non-numeric value, no rows, Q/Cq/eta
     line missing);
   - E15 echo index absent;
   - E19 antisymmetric-only case;
   - E20 label missing from the Q table.
9. **R-TM-10:** the trainer refuses any training batch containing
   `corpus_type == "reference_validation_pilot"` unless
   `allow_reference_validation=True` (same flag name as the manifest guard).
   The guard error message says "non-held-out split".
10. **Nits:**
    - rename the `zfs_D_ss` metric keys to `D_SS`/`E_SS`;
    - bump `SYNTHETIC_CORPUS_VERSION`;
    - make the `physics` to `dft_backends` lazy import narrow (import the
      module, not the package), or note why not.

## G. Prerequisites for M6a (conventions C1, C2, C6)

1. **Retain tool (C1/C2)** in `qe_nv_launch.py` or a new
   `qe_nv_retain.py`, with a `scripts/qe_nv_pilot.py retain <run>`
   subcommand. Steps:
   - verify the existing `SHA256SUMS`;
   - copy the C2 outputs for the run kind from the run directory or the
     scratch `outdir`, with exactly one candidate each;
   - reseal `SHA256SUMS`;
   - refuse to re-seal.

   Tests use tmp run directories with fake outputs.
2. **SCF-XML reader:** a minimal ElementTree parser of retained `pw.xml`
   (QE 7.6 schema). It returns atom symbols in order, positions and cell
   (bohr), `tot_charge` and total magnetization. Use the GP-02
   `out/gp02_c_n_smoke.xml` as the fixture. It is needed for E08-E10.
3. **`check_efg`** also returns the projected, traceless N tensor in V/m^2
   (`physics.EFG_AU_TO_V_PER_M2`).
4. **S7 report (C6):**
   - `write_s7_report(...)` builds `LOCK-S7b.rule_report.json` in canonical
     JSON from `nv_spin_strain` results, using the C6 schema;
   - `load_s7_report(path, expected_sha256)` validates the schema and hash;
   - tests include schema refusals.

   Writing the file never writes a lock.

## M6a. Record builder (contract v0.2.3 + conventions C3-C5)

As in v1 M6, with these changes:

- `D_SS` enters through a `DssResult` dataclass (C5). A real build with no
  PyZFS parser refuses E21.
- Runs are located with C4.
- The reference geometry follows C3, with
  `provenance.reference_geometry_source`.
- Stage B reads the C6 report.

Tests use a fixture lock graph and run root under tmp, built from G1-G4 and
fake hashes that are still checked for real. If any lock content beyond the
documented lock schema is needed, stop and report it.

## M6b. PyZFS (blocked)

Wait for the owner's PyZFS research document in `docs/` and the ED-02 PyZFS
evidence (conventions C5). Do not start.

## Report

As in v1. Also append a HANDOFFS entry. Recommended reviewer: a model other
than the implementer.
