# Tier H Rulings: NV- Launch Findings (input to protocol revision 13)

- **Record ID:** NV-LAUNCH-RULINGS-v0.1 (2026-12-17)
- **Status:** `accepted` (owner, 2026-12-17; all as recommended).
- **Source:** the Tier R final review of the NV- offline package (revisions
  10-12, sixth tranche; [HANDOFFS.md](../HANDOFFS.md)). Its items that needed
  a Tier H ruling were F1, F2, F5, F6, F7, F13, Q12-A and Q12-B.
- **Effect:** these rulings, together with
  [tier_h_nv_s5_pyzfs_decisions.md](tier_h_nv_s5_pyzfs_decisions.md) (Z1-Z4)
  and the protocol parts of
  [tier_h_nv_m6_conventions.md](tier_h_nv_m6_conventions.md) (C1 retain,
  C2 names, C6 S7 report), are to be written into
  `docs/qe04_nv_pilot_tier_h_protocol.md` and `configs/qe_nv_pilot_protocol.yaml`
  as **revision 13** by Tier H, then checked by Tier R. **No `REVIEW.json` may
  be written** until revision 13 is accepted and Tier M has implemented F1
  and F2.

## F1. Bind run content to the run name: derive and compare

Launch recomputes the **complete expected settings** of every run from its
stage, tag and run kind, using the protocol rules. It refuses any rendered
value that differs. This replaces the "value appears somewhere in the
protocol" test (`qe_nv_launch.py:113-137, :301-305`).

- The key named by the tag's rung equals that rung's value.
- Every unvaried key equals the stage's baseline or locked value (extending
  the R12-1 derived-value machinery to all runs, not only symbolic tags).
- The run kind determines `calculation`, `input_kind`, GIPAW `job`,
  `symmetry_check`, seed and `supercell_n`.
- Tests: the reviewer's three probes (`ecutwfc45` at 55, "relax" as `scf`,
  S0 with a wrong k) must each refuse.

## F2. Bind the geometry source: per-stage table

The protocol gains a closed table mapping
`(stage, run kind) -> (lock record, geometry role[, supercell_n])`. Launch
requires the run's geometry to be **exactly that entry** and no other
same-size entry. Rows to be written in revision 13 include:

| Stage / run kind | Geometry source |
|---|---|
| S2D (all) | `G_closure` entry of `LOCK-S2S3` (n = 2) |
| S4.n*k* scf / gipaw / state | the same chain's final `S4.n<k>.relax` / `.restart<j>` entry |
| S5.n2n3 | the `LOCK-S4-n2n3` relaxed entry of that size |
| S5.n4 | the `LOCK-S4` n = 4 relaxed entry |
| S7 strained points | constructed from the `LOCK-S4` n = 4 entry by the reviewed `1 + eps` transform (S7 render gate) |
| S0 rep runs | their own rep relaxation's entry only |

Rows for stages not listed (S0 main, S1, S2, S3) are written from the
protocol's existing stage definitions. **Check 8's geometry exemption**
(`:1053`) is narrowed to S0 rep runs using their own rep relaxation
(R10-1 item 3). Revision 13 must list every stage and run kind; any missing
row refuses (fail closed).

## F5. GIPAW to SCF: bind and order

- A GIPAW run's `prefix` and `outdir` must equal those of its declared SCF
  partner.
- Launch refuses a GIPAW run unless that SCF has a ledger end record with
  exit code 0 and has been retained (conventions C1).
- The GIPAW run manifest records the SCF's retained `pw.xml` sha256.
- The same rule applies to the new D-SCF runs and their PyZFS step (Z1-Z4).

## F6. MPI launcher: pin and record

The MPI launcher (`mpirun`/`srun`/...) gets a path and sha256 in the owner
config, under the same executable-pin rules as `pw.x`. It is recorded in each
run manifest and in the ledger start record. Launch refuses if the file on
disk differs. Single-rank runs that use no launcher record `none`.

## F7. Lock validity across amendments: amendment chain

- Tier H keeps an append-only `configs/qe_nv_protocol_amendments.jsonl`.
  Each line is
  `{old_hash, new_hash, kind, revision, date, decided_by}`, with `kind` one
  of `append_rungs` or `other`.
- A lock record's `protocol_yaml_sha256` is valid if it equals the current
  hash, **or** there is a chain of amendments from it to the current hash in
  which every step is `append_rungs`. Any `other` step invalidates the lock.
- An `append_rungs` step must change only ladder rung lists, by appending.
  Tier R checks that claim when the amendment is recorded, and Tier M adds a
  mechanical diff check.
- Revision 13 itself is `kind: other`. No lock exists yet, so nothing is
  invalidated.
- This resolves the contradiction with `lock_records_keep_protocol_hash:
  true`.

## F13. Text fixes: approved

Revision 13 applies:
- the `round(...)` wording in R10-2 item 1 and the YAML `k_rule` comment;
- the missing `n2_` prefix in the R12-1 `ecutwfcup` S7a row.

No rule changes.

## Q12-A. k for `D` runs at n = 3, 4: resolved by Z3

`D` runs are Γ-only (1x1x1 Γ-centred) at every supercell size (Z3), so
`k_for_n` does not apply to `D`. If the PyZFS source verification finds
k-point support, Z3 lapses and Q12-A reopens with it. The review's F3 interim
(S5/S7 fail closed, drop the `k_2`-pinning tests) stays in force until
revision 13 is implemented.

## Q12-B. S7 strain-run settings: split by step

Each strained point uses:
- for its **relaxation**, the relaxation and electronic settings carried by
  the S2S3/S3 locks;
- for its **`D` evaluation** (D-SCF plus PyZFS), the S2D `D` locks with
  Γ-only (Z3).

Each step uses the settings it was converged for. Launch derives both
through F1, so records that disagree refuse (R12-1 item 1).

## Tier M work after revision 13 (not before)

- Implement F1, F2, F5, F6 and F7 in `qe_nv_launch.py`, `qe_nv_locks.py`
  and the pins loader, plus the amendment-file validator.
- Update the S5/S7 matrix expansion for Z3/Q12-B.
- Retain F3's interim until then.
- Also the review's remaining code fixes that needed no ruling: F4 (require
  the committed protocol and pins), F8 (write-once matrix), F9-F12, F14.
- Then a Tier R recheck by a model other than the implementer.
