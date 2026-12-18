# Tier H Decisions: NV- Record Builder (M6) Conventions

- **Record ID:** NV-M6-CONVENTIONS-v0.1 (2026-12-17)
- **Status:** `accepted` (owner, 2026-12-17, all as recommended; C5 with an
  owner note). Changes to the NV protocol's run-directory and lock-report
  rules are to be folded into protocol revision 13, together with the open
  launch rulings. Until then this document is the authority for those points.
- **Why:** the Tier M agent stopped before M6 (the record builder in
  [nv_output_contract.md](nv_output_contract.md)) because four inputs had no
  defined convention (HANDOFFS.md, 2026-12-17 Tier M entry). This document
  defines them.
- **Already defined, not changed here:**
  - Run directories are `R/runs/<stage>/<run name>/` with `run_spec.json`,
    `geometry.json` (the input geometry object, hashed to `geometry_id`),
    `*.in`, `manifest.json` and `SHA256SUMS`
    (`spinham_ml/dft_backends/qe_nv_launch.py:8-13`, `:720-752`).
  - Step stdout goes to `<input>.out` (`:1186-1194`).
  - Hyperfine and EFG are separate GIPAW runs.
  - Lock evidence entries are `{run_name, manifest_sha256, sums_sha256}`
    (protocol doc "Canonical serialization and lock-record schemas").
  - Relaxed-geometry extraction belongs to the item 7 summarizer.

## C1. Sealing outputs: retain and reseal

A new post-run **retain** step, run per finished run, owner-invoked, and
offline:

1. Verify the run directory's existing `SHA256SUMS`, so the inputs are
   unchanged since render. Refuse otherwise.
2. Copy the run kind's required outputs (C2) from the run directory and the
   run's scratch `outdir` into the run directory under their fixed names.
   Refuse if any required output is missing or ambiguous (more than one
   candidate).
3. Rewrite `SHA256SUMS` over every file, inputs and outputs together. The
   input hashes do not change, so the pre-run lineage stays checkable.
4. Never overwrite an already-retained output. Re-running retain on a sealed
   directory refuses.

The lock record's existing `sums_sha256` cites the **post-retain**
`SHA256SUMS`. The lock schema does not change. Tier H writes locks only for
runs that ended with exit code 0 and are retained.

## C2. Fixed retained file names

| Run kind | Retained files (beyond the pre-run set) | Source |
|---|---|---|
| `pw.x` (s0, defect scf/relax) | `pw.in.out`, `pw.xml` | stdout; `<outdir>/<prefix>.xml` |
| state (`pw.x` + `projwfc.x`) | `pw.in.out`, `pw.xml`, `projwfc.in.out` | as above |
| GIPAW hyperfine | `gipaw.in.out` | stdout |
| GIPAW EFG | `gipaw.in.out`, `efg.magres` | stdout; `<prefix>.efg.magres`, looked up in the run directory then in `outdir`. GP-02 retained it beside the logs. Exactly one candidate required |
| relax / restart (after item 7) | `relaxed_geometry.json` | written by the item 7 summarizer: a new immutable geometry object with `parent_geometry_id` = the input `geometry_id` |
| PyZFS (S5) | defined in M6b (C5) | |

No wildcards and no renaming beyond this table.

## C3. Reference geometry: both sources, must agree

- **Authoritative:** the relax run's `relaxed_geometry.json`. Its hash must
  equal the `geometry_id` of the `LOCK-S4` n = 4 entry (contract section
  1.2).
- **Must agree:** the `geometry.json` of every label run (primary S4.n4
  GIPAW hyperfine and EFG runs, the S5.n4 run, the S7b zero-strain run) has
  the same `geometry_id`. Otherwise E07.
- **Before item 7 exists:** the builder may take the reference geometry from
  the primary S4.n4 GIPAW runs' `geometry.json`, which carries the same id,
  and records `provenance.reference_geometry_source = "label_run_input"`.
  Otherwise it records `"relax_output"`. The `geometry_id` check is identical
  either way.

## C4. Locating runs: reuse the launcher layout

The builder takes the run root `R` and resolves each lock evidence
`run_name` to `R/runs/<stage>/<run name>/` with the launcher's own stage
parsing (`qe_protocol.parse_run_name`). It does not reimplement that parsing.
It verifies `manifest.json` against `manifest_sha256` and `SHA256SUMS`
against `sums_sha256` from the lock's evidence entry, then every listed file
against `SHA256SUMS` (E02/E06).

## C5. PyZFS: split M6 into M6a (now) and M6b (later)

- **M6a (now):** the builder consumes `D_SS` through a small interface,
  `DssResult`, with these fields:
  - `d_ss` `(3,3)` in MHz;
  - `frame` (`"cell"` | `"nv"`);
  - `units`;
  - `printed_precision_floor_mhz`;
  - `run_name`;
  - provenance strings.

  Tests inject `DssResult` fixtures. A real build refuses with E21 until a
  PyZFS parser and ED-02 PyZFS evidence exist.
- **M6b (later):** the PyZFS run kind, input renderer, retained output names
  and parser. These are written once the **owner's PyZFS research document**
  (in progress; to be placed in `docs/`) and a retained PyZFS run on QE 7.6
  output exist.
- **Fixed now:** the ED-02 PyZFS evidence must state the following. Tier H
  then fills the YAML `printed_precision_floor_mhz` DATA_SLOT from it.
  - interpreter path and version;
  - PyZFS version;
  - the QE save-format interface used;
  - output **frame** (`pyzfs_output_frame`);
  - output **units**;
  - matrix convention;
  - **print precision**;
  - one retained example output.

## C6. S7 result: the LOCK-S7b lock-rule report

- The S7 result is the **lock-rule report of `LOCK-S7b`**. It is stored as
  `<lock_dir>/LOCK-S7b.rule_report.json` in canonical JSON. Its sha256 must
  equal the lock's `lock_rule_report_sha256`; otherwise E02.
- **Schema** (closed; decimal values as strings):

  ```
  {schema_version: 1, record: "QE-04-NV-S7-REPORT", lock_name: "LOCK-S7b",
   protocol_yaml_sha256, overall_verdict: pass|pass_size_not_assessed|fail|inconclusive,
   couplings: {h41|h43|h25|h26|h15|h16: {
       value_mhz_per_strain, fit_uncertainty_relative, outcome,
       size_uncertainty: assessed|not_assessed, paper_value_mhz_per_strain}},
   series_run_names: {xx|yy|zz|xz|yz|xy: [run_name, ...]}}
  ```

- It is produced by the item 7 summarizer from `nv_spin_strain`
  (`series_report`, `coupling_verdict`, `overall_verdict`). It never writes a
  lock.
- The builder reads `overall_verdict` and the per-coupling
  `size_uncertainty` (contract section 4), and `h` from
  `value_mhz_per_strain`.
- This file convention applies to `LOCK-S7b` only. Other locks' rule reports
  are not defined here.

## Consequences for the plan (to apply after the in-flight Tier R review)

- New Tier M items, before M6a:
  - **retain** tool and tests (C1, C2);
  - S7 report writer and validator (C6).
- M6 becomes **M6a** (builder with `DssResult`, C3/C4 lookup and
  geometry rules) and **M6b** (PyZFS, blocked on the owner's research and
  ED-02 evidence).
- Contract v0.2.2 points sections 1.2-1.4 and 4 at this document. There are
  no rule changes beyond the run-location, file-name and report-format
  details above.
