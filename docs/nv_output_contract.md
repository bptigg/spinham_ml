# NV- Pilot Output Contract

- **Record ID:** NV-OUTPUT-CONTRACT-v0.2.3 (2026-12-17; v0.2.3 adds the
  EFG `eta`/`Cq` tolerance rules in section 3.2)
- **v0.2.2 note:** run location, retained file names, reference-geometry
  sources, `D_SS` input (`DssResult`, M6a/M6b split) and the S7 result file
  are defined in [tier_h_nv_m6_conventions.md](tier_h_nv_m6_conventions.md)
  (NV-M6-CONVENTIONS-v0.1, accepted). It refines sections 1.2-1.4, 3.3 and 4
  and wins where they are silent. No rule in this contract changed.
- **Status:** `tier_r_accepted`. v0.1 was reviewed by Tier R (Claude Sonnet
  5.5): "accept with required changes", R-NV-1..R-NV-18. v0.2 addressed all
  of them, including two owner amendments (D5: EFG values from the log; D7:
  single current record, no supersession). The Tier R recheck of v0.2 gave
  **Accept** (2026-12-17) with minor findings R-NV-19..R-NV-22, which v0.2.1
  fixes. These are wording and tolerance fixes only; no decision changed.
  See [HANDOFFS.md](../HANDOFFS.md).
- **Decisions:** follows [tier_h_nv_record_decisions.md](tier_h_nv_record_decisions.md)
  (D1-D7, accepted). Tags **[Dn]** mark the decision a rule depends on;
  **[R-NV-n]** marks the review finding a rule answers.
- **Purpose:** define exactly how retained, locked NV- pilot outputs become one
  validated `SpinHamRecord` (schema version 3). This closes alignment-review
  finding F1.
- **Implementer:** Tier M. Proposed modules: `spinham_ml/dft_backends/gipaw_parse.py`
  (GIPAW parser) and `spinham_ml/dft_backends/qe_nv_records.py` (builder). They
  move to `spinham_ml/pilots/nv/` if F10 is accepted.
- **Scope:** offline only. The builder reads retained files and lock records.
  It never launches, renders, authorizes or writes to the ledger.

## 1. Inputs and run selection

Every input is hash-verified before it is read. A failure maps to a refusal
code in section 6.

### 1.1 Lock records

`LOCK-S4` and `LOCK-S5` are mandatory **[R-NV-13]**. `LOCK-S7b` is optional
and is only read for the strain stage (section 4). Each record must exist,
pass its own hash and lock-graph checks (`qe_nv_locks.py`), have verdict
`locked`, and carry the `protocol_yaml_sha256` of the loaded protocol, under
whatever rule Tier H sets for the open F7 appended-rungs question.

### 1.2 The reference geometry **[R-NV-2]**

- Lock records hold only geometry entries
  `[role, supercell_n, geometry_id, run_name]`
  (`configs/qe_nv_pilot_protocol.yaml:419`), not coordinates.
- The **reference geometry** is the n = 4 relaxed geometry entry in
  `LOCK-S4` whose `run_name` belongs to the final non-rep relax sub-matrix:
  `S4.n4.relax`, or `S4.n4.restart<k>` with the highest `k` (sub-matrix names,
  YAML:400-401). Rep runs are recognised by their run name (kind `rep`), not
  by the entry's `role` field, whose vocabulary this contract does not rely
  on **[R-NV-22]**. Exactly one entry must qualify, otherwise E05.
- Its coordinates come from the **retained geometry-object file**: the JSON
  object of protocol `geometry_object` (YAML:51-57; fields `schema_version,
  role, supercell_n, parent_geometry_id, lattice_vectors_angstrom, atoms`;
  atoms `index, element, mass_number, position_crystal`). The file must be
  listed in the `LOCK-S4` evidence, and the sha256 of its canonical JSON
  bytes must equal `geometry_id`.
- The geometry object is already in **angstrom and crystal coordinates**.
  Cartesian positions are `position_crystal @ lattice_vectors_angstrom`.
  There is no bohr conversion here. Bohr appears only in the SCF XML
  cross-check (section 1.4).

### 1.3 Label runs **[R-NV-1]**

- **Hyperfine and EFG** come from the **primary (non-rep)** S4.n4 GIPAW
  hyperfine and EFG runs cited in `LOCK-S4`, whose run objects (YAML:460)
  have `geometry_id` equal to the reference geometry. Exactly one run per
  job must qualify.
- **Rep runs are never read.** Rep runs relax their own geometry and use a
  different MPI rank count (`rep_runs` and `resources_roles`, YAML:561-570).
  Their agreement is the protocol's `reproducibility` rule (YAML:505-507),
  which the `locked` verdict certifies. (`repeatability_pairs`, YAML:485, is
  the separate S5 rule.)
- **`D_SS`** comes from the S5.n4 sub-matrix cited in `LOCK-S5`. Its run
  object's `geometry_id` must equal the reference geometry's.
- **Strain (stage B only):** the S7b n = 4 zero-strain reference point's
  `geometry_id` must equal the reference geometry's.

### 1.4 Other inputs

| Input | Use |
|---|---|
| `pw.x` SCF XML of the primary S4.n4 SCF run | cross-check: atom order and count, cell and positions to 1e-6 angstrom (bohr to angstrom with the `physics` constant), `tot_charge`, total magnetization |
| GIPAW hyperfine log of the primary run | section 3.1 |
| GIPAW EFG log **and** `.magres` of the primary run | section 3.2 |
| PyZFS output of S5.n4, plus the ED-02 PyZFS evidence | `D_SS` values, units and **input frame** |
| S7 report from `nv_spin_strain` (`overall_verdict`, per-coupling `size_uncertainty`) | stage B only |
| `configs/qe_species_pins.yaml`, isotope table (`physics.load_isotopes`) | `g_n(14N)`, `Q(14N)` in mb |

## 2. Field mapping (schema version 3, every field exactly once) **[R-NV-8]**

All tensors are in the **Cartesian frame of `positions` and `cell`** (cubic
supercell axes) **[D7]**.

| Field | Value |
|---|---|
| `record_id` | `make_record_id(structure_id=..., source="qe", fidelity="low", charge=-1, spin_multiplicity=3, calculation_id=...)` |
| `structure_id` | `"diamond-NV-1.n4." + geometry_id` (the protocol's id, no new hash) **[R-NV-17]** |
| `source`, `fidelity` | `Source.QE`, `Fidelity.LOW` **[D6]** |
| `is_periodic` | `True` |
| `atomic_numbers` | from the geometry object, in `index` order (N first, per protocol `atom_order`); 511 atoms; must equal the SCF XML order |
| `positions`, `cell` | from the geometry object (section 1.2) |
| `charge` | `-1`; the rendered `tot_charge` must be `-1` |
| `spin_multiplicity` | `3`; the rendered `tot_magnetization` must be `2`, and the SCF total magnetization must be `2.00 +- 0.01` |
| `defect_center` | section 5 **[D7, R-NV-3]** |
| `magmoms_low` | `None` |
| `zfs_D_matrix`, `mask_zfs` | `None`, `False` (no total `D`) **[D1]** |
| `zfs_D_ss`, `mask_zfs_ss` | section 3.3; `True` |
| `hyperfine_elec`, `mask_hyperfine` | `(511,3,3)`: N row = `(a_iso I + T_dip) / g_n(14N)`, all other rows zero; `True` **[D4]** |
| `mask_hyperfine_atoms` | `(511,)` bool, `True` at the N index only |
| `hyperfine_eigenvalues`, `mask_hyperfine_eigenvalues`, `mask_hyperfine_eigenvalues_atoms` | `None`, `False`, `None` |
| `efg_V_matrix`, `mask_efg` | `(511,3,3)`: N row from section 3.2, all other rows zero; `True` |
| `mask_efg_atoms` | `(511,)` bool, `True` at the N index only |
| `spin_strain_M`, `mask_strain` | stage A: `None`, `False`. Stage B: `spin_strain_from_nv_couplings(h)`, `True` **[D2]** |
| `zfs_D_matrix_low`, `zfs_D_ss_low`, `hyperfine_elec_low`, `efg_V_matrix_low` | all `None` **[D6]** |
| `mass_numbers` | `(511,)` int64: `14` for N, `0` for every C **[D3, R-NV-12]** |
| `provenance` | section 7 |
| `units` | `schema.ARRAY_UNITS` of version 3, which must include `zfs_D_ss` and `zfs_D_ss_low` in `MHz` |

**Mass numbers [R-NV-12].** The geometry object gives `mass_number` 13 for C.
That is the technical-only host binding
(`host_isotope_binding: {element: C, mass_number: 13, role: technical_only}`,
YAML:34). The builder asserts the object's C entries equal that binding and
its N entry equals `label_isotope` (14). It **does not copy** 13 into the
record.

## 3. Parsing rules (`gipaw_parse.py` returns arrays plus provenance; no NV knowledge)

### 3.1 Hyperfine

- Require `hfi_output_unit = 'MHz'` in the input echo.
- Find `NUCLEAR HYPERFINE COUPLINGS IN MHz`. Read `total dipolar
  (symmetrized)` (three rows per atom) as `T_dip`, and the `Fermi contact in
  MHz` table with columns `bare, GIPAW, core-relax, total`. `a_iso` is the
  `total` column **[D4]**.
- **Checks:** for each atom, `|bare + GIPAW + core-relax - total| <= 2e-6`
  MHz (four values printed at 1e-6, half-ulp each). `T_dip` symmetric and
  traceless within `2e-6` MHz (worst-case rounding is 1.5e-6, and GP-02
  reaches 1.0e-6, so the bound leaves slack for float comparison)
  **[R-NV-19]**. `hyperfine_elec` itself is **not**
  traceless and is not checked for it **[R-NV-9]**.
- **`g_n` [R-NV-16, R-NV-20]:** read `hfi_nuclear_g_factor(<species index>)`
  from the input echo (7 decimals). The index is the **species** index, not
  the atom index: the 1-based position in `ATOMIC_SPECIES` of the primary SCF
  input (C first and N second in GP-02, so N is `(2) = 0.4037610`). The
  builder passes the species name (`"N"`) to the parser, which stays free of
  NV knowledge. E15 applies if that name is absent or not unique. It must equal the isotope-table `g_n(14N)` to
  `<= 1e-6` relative. Also check the `NUCLEAR G-TENSORS FROM INPUT` table
  (6 decimals) agrees with it to `<= 5e-7` absolute.

### 3.2 EFG **[D5 as amended, R-NV-7, R-NV-11, R-NV-15]**

- **Values** come from the log's `total EFG (symmetrized)` block (6
  decimals, a.u.).
- The `.magres` file is a **cross-check only**: its `units efg au` line is
  required, and each component must agree with the log to `<= 1e-4` a.u.
  (magres print precision, 4 decimals).
- Convert with the existing `physics.ORCA_EFG_AU_TO_V_PER_M2`
  (9.7173624292e21 V/m^2). It is a code-independent unit factor, so
  `physics.py` gains the alias `EFG_AU_TO_V_PER_M2` pointing to it, not a
  second literal.
- **Traceless projection:** the printed tensor is not traceless to schema
  tolerance (rounding alone is up to about 1.5e16 V/m^2). Apply
  `physics.symmetrize_traceless` and refuse if the removed part exceeds
  `2e-6` a.u. in trace or `1e-6` a.u. in any antisymmetric component
  (worst-case rounding 1.5e-6; GP-02 maximum 1.0e-6) **[R-NV-19]**.
- **Printed `Q` [R-NV-11]:** the log labels it `1e-30 m^2`, but the number is
  in **millibarn** (20.44 for 14N). Parse the number as mb, ignore the label,
  and require it to equal `Q_mb(14N)` from the isotope table.
- **`Cq`/`eta`:** recompute them from the parsed tensor with
  `physics.quadrupole_scalar_mhz` and `efg_to_scalars`, and require agreement
  with the printed values at print precision. This is a **parser
  self-consistency check only**.
  **Tolerances (v0.2.3, owner-accepted 2026-12-17 after Tier R R-TM-5 and
  deviation 2):**
  - `|eta_parsed - eta_printed| <= 5e-6 + (2 + eta)*1.5e-6/|Vzz|`, the
    analytic worst case for 6-decimal components;
  - skip the `eta` check when `|Vzz| < 1e-4` a.u., and report it as skipped,
    not as zero error;
  - compare `|Cq|` instead of `Cq` when `|Vzz| - |Vyy| < 3e-6` a.u. (sign
    undetermined near `eta = 1`);
  - `Cq` tolerance `5e-5` MHz plus the `Cq` equivalent of `1e-6` a.u. in `Vzz`;
  - every half-ulp bound in sections 3.1-3.2 carries `1e-12` absolute slack
    for exact rounding ties (R-TM-4). It does not establish the sign convention
  **[R-NV-5]**.
- **Sign convention [D5 amended, R-NV-5]:** the tensor is stored as GIPAW
  prints it. Provenance records
  `efg_sign_convention = "gipaw_as_printed_unverified"` until the S6/GP-07
  comparison of the NV- 14N `Cq` against an external reference settles it.
  Tier H then sets the value to `verified` or orders a sign flip in a contract
  amendment.

### 3.3 `D_SS` **[R-NV-4]**

- Units and print precision come from the ED-02 PyZFS evidence
  (`printed_precision_floor_mhz` is still a DATA_SLOT, YAML:467). The builder
  refuses while it is unset.
- **Input frame:** the ED-02 PyZFS evidence must state the frame of the
  retained output as `pyzfs_output_frame: cell` or `nv`. Refuse if it is
  absent or any other value. For `nv`, `D_SS = R D_nv R^T` with
  `R = frame_matrix()` (`v_cubic = R v_nv`). For `cell`, no rotation is
  applied.
- **Axis check:** after any rotation, the eigenvector of the
  largest-magnitude eigenvalue of `D_SS` must satisfy `|cos| >= 0.99` with
  the relaxed N-to-V unit vector, which runs from the N atom to the vacancy
  position (the four-neighbour centroid of section 5, minimum image). A double rotation or a missing
  rotation fails this check.
- Symmetric and traceless projection as for EFG, with the bound set by
  `printed_precision_floor_mhz`.

## 4. Record stages: one current record, no supersession **[D7 amended, R-NV-6]**

- The builder produces **one current record** for the pilot, written to a
  single-record file (for example `nv_pilot_record.h5`). The file is written
  to a temporary path and renamed into place. It is never appended to a
  corpus store, and there is **no `supersedes` field**.
- **Stage A** (LOCK-S4 and LOCK-S5): `mask_strain=False`,
  `provenance.record_stage = "A"`.
- **Stage B** additionally needs LOCK-S7b with an S7 `overall_verdict` of
  **`pass` or `pass_size_not_assessed`**. `fail` and `inconclusive` refuse
  stage B, and the stage A file is left unchanged.
  `provenance.record_stage = "B"`, and the stage B file replaces the stage A
  file.
- The builder refuses to replace B with A, and refuses to replace a file
  whose `geometry_id` differs from the current reference geometry.
- Stage B records `strain_overall_verdict` and one
  `strain_size_uncertainty_<coupling>` per coupling (`assessed` or
  `not_assessed`; `h41`, `h25` and `h15` are always `not_assessed`).
- Anything that ingests the pilot record into a corpus reads this one file,
  so a corpus can never hold two stages.

## 5. `defect_center` **[D7, R-NV-3]**

Centroid of the N atom and the three C atoms bordering the vacancy, using
**minimum-image** vectors relative to the N atom.

- The vacancy is site `[0,0,0,0]` (crystal origin) and N is site `[0,0,0,4]`
  (YAML:46-50). The three bordering C are the three C atoms whose
  minimum-image distance from the origin site is shortest in the relaxed
  geometry.
- **Refuse (E23)** unless exactly three C atoms lie within 1.2x the pristine
  C-C bond length of the origin (1.85 angstrom; the next shell is at 2.52
  angstrom), and N is the fourth neighbour within that shell.
- **Origin drift [R-NV-21]:** QE does not pin the cell origin to the vacancy,
  so crystal `[0,0,0]` is only a proxy for the vacancy. Also refuse (E23) if
  the minimum-image centroid of those four neighbours lies more than 0.2
  angstrom from the origin. The N-to-V vector in section 3.3 uses that
  neighbour centroid, not the bare origin.
- Compute `r_c = r_N + mean(mic(r_a - r_N) for a in {N, C1, C2, C3})` and
  wrap `r_c` into the cell. A test places the defect at the origin and checks
  the result against a hand-computed centre.

## 6. Refusals (closed; one code per failure) **[R-NV-10]**

`NVRecordError(code, input, detail)`. Nothing is defaulted.

| Code | Failure |
|---|---|
| E01 | A required lock record is missing (`LOCK-S4`, `LOCK-S5`; `LOCK-S7b` in stage B) |
| E02 | Lock record hash or lock-graph check fails |
| E03 | Lock verdict is not `locked` |
| E04 | Protocol hash does not match the loaded YAML (per the F7 rule) |
| E05 | The reference geometry is not unique, or its file is missing or fails the `geometry_id` hash |
| E06 | The label run for a job is not unique, is missing, or fails its hash |
| E07 | A label run's `geometry_id` (GIPAW, S5.n4, S7b reference) differs from the reference geometry |
| E08 | Atom order or count differs between the geometry object, SCF XML, GIPAW logs and magres |
| E09 | SCF XML cell or positions differ by more than 1e-6 angstrom |
| E10 | Rendered `tot_charge` or `tot_magnetization`, or SCF total magnetization, wrong |
| E11 | A required unit line is missing or wrong (`hfi_output_unit`, `units efg au`) |
| E12 | A required GIPAW block is missing or malformed |
| E13 | Fermi contact columns do not sum within tolerance |
| E14 | `T_dip` is not symmetric or traceless within tolerance |
| E15 | `g_n` mismatch (input echo vs table, or G-TENSORS table vs echo) |
| E16 | Isotope table missing, or `load_isotopes` raises |
| E17 | The isotope binding in the geometry object differs from the protocol (C 13, N 14), or the geometry does not hold exactly one N atom and 510 C atoms |
| E18 | EFG log vs magres disagreement beyond 1e-4 a.u. |
| E19 | EFG traceless or symmetric projection exceeds its bound |
| E20 | Printed `Q` differs from the table `Q_mb`, or printed `Cq`/`eta` are not reproduced |
| E21 | PyZFS output frame is unknown, or `printed_precision_floor_mhz` is unset |
| E22 | `D_SS` projection exceeds its bound, or the `D_SS` axis check fails |
| E23 | Vacancy-neighbour identification fails (section 5) |
| E24 | S7 verdict does not allow stage B, or an illegal stage replacement (B to A, or a different geometry) |
| E25 | A required provenance key is missing, or a value is not a string |
| E26 | A tensor is non-finite |
| E27 | The `SpinHamRecord` constructor raises (re-raised with record context). This is a backstop: every check above runs first, so E27 means a schema rule this contract does not mirror, and that is a contract bug to report |

## 7. Provenance (all values are strings; floats use `repr(float)`) **[R-NV-18]**

| Key | Value |
|---|---|
| `calculation_id` | `"nv-pilot:" + lock_s4_sha256 + ":" + lock_s5_sha256` (stage A), `+ ":" + lock_s7b_sha256` (stage B) |
| `record_stage` | `"A"` or `"B"` |
| `group_id`, `host` | `"diamond-NV-1"`, `"diamond"` |
| `corpus_type` | `"reference_validation_pilot"` **[D6]** |
| `protocol_id`, `protocol_yaml_sha256` | `"QE-04-NV-PILOT-PROTOCOL-v0.2"`, the loaded hash |
| `lock_s4_sha256`, `lock_s5_sha256` | hashes |
| `lock_s7b_sha256` | hash (stage B only) |
| `geometry_id` | reference geometry id |
| `functional`, `codes` | `"PBE"`, `"pw.x 7.6; gipaw.x 7.6; pyzfs <version from ED-02>"` |
| `species_pins_sha256` | hash of `configs/qe_species_pins.yaml` |
| `supercell` | `"n4_conventional_512"` |
| `hyperfine_convention`, `hyperfine_core_relax` | `"nuclear_decoupled"`, `"included"` **[D4]** |
| `hyperfine_core_relax_mhz_N` | `repr(float)` of the N core-relax Fermi contact value |
| `hyperfine_g_n_source` | `"isotope_table:N14=" + repr(g_n) + ";gipaw_echo=" + repr(echo)` |
| `label_isotopes` | `"N:14"` |
| `efg_source` | `"gipaw_log_symmetrized;magres_crosscheck"` |
| `efg_sign_convention` | `"gipaw_as_printed_unverified"` (section 3.2) |
| `zfs_contribution`, `pyzfs_output_frame` | `"D_SS_only"`, `"cell"` or `"nv"` |
| `tensor_frame` | `"record_cartesian"` |
| `strain_overall_verdict`, `strain_size_uncertainty_<h>` | stage B only (section 4) |

## 8. Required changes outside the builder (Tier M) **[R-NV-14]**

1. Schema version 3 per D1/D3, with `ARRAY_UNITS` entries and a version 2 to 3
   migration.
2. `physics.py`: `EFG_AU_TO_V_PER_M2` alias, and
   `spin_strain_from_nv_couplings` (D2).
3. `data/dataset.py`: copy `provenance.corpus_type` into the per-record
   metadata (next to `host` and `hyperfine_convention`, about :153-158).
4. `data/storage.py` `create_split_manifest` (:238): refuse to place a
   `corpus_type == "reference_validation_pilot"` record in a training split
   unless an explicit `allow_reference_validation` flag is set.

## 9. Tests (offline, fixtures only)

- **GP-02 parser fixture** ([evidence/gp02-c-n-smoke/](../evidence/gp02-c-n-smoke/)):
  hyperfine blocks; the N Fermi contact sum (`28.553104 + 612.412310 - 0.070029
  = 640.895385`); `g_n` from the echo (N `0.4037610`, species index 2 in that
  input) and the G-TENSORS table; EFG log vs magres for the C atoms (non-zero,
  for example C5 `Vzz = 0.3014` a.u. along (111)); printed `Q` parsed as mb.
  The N EFG in this fixture is zero, so it **cannot** test `Cq` or sign
  handling.
- **Synthetic EFG:** a non-zero N tensor with a known `Cq`/`eta` exercises the
  self-consistency check and E19/E20.
- **Spin-strain bridge:** the D2 identity for `PAPER_H` and random strains;
  C3v invariance under both generators; rank 6; Voigt round trip; `h`
  recovered from `M`.
- **Frame:** for each `pyzfs_output_frame`, a synthetic `D` with its axis
  along N-V passes, and a double-rotated one fails E22.
- **`defect_center`:** vacancy at the origin, minimum-image wrap (section 5).
- **Builder:** a small fixture lock graph produces a stage A record that
  round-trips through `RecordStore`/HDF5 and `dataset` tensors. Then stage B
  replaces it, and B-to-A and changed-geometry replacements refuse (E24).
  One test per refusal code E01-E27.
- **Split guard:** section 8 item 4, with and without the flag.

## 10. Out of scope

Launching, rendering, authorization and the ledger; S6/GP-07 comparisons
(they consume this record and settle `efg_sign_convention`); host-carbon
labels (D4); total `D` or `D_SO`; hybrid-functional records.
