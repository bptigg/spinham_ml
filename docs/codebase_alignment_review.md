# Codebase alignment review (read-only, 2026-12-17)

Author: Opus review agent (Tier R style). No code was changed and no tests or DFT were run.
Sources: docs/course_of_action.md, docs/next_steps.md, README.md, .claude/HANDOFF.md, tail of HANDOFFS.md, import graph of spinham_ml/.

## 1. End goals as stated in the docs

- Product: predict hybrid-DFT-quality defect spin-Hamiltonian tensors (ZFS `D`, per-atom hyperfine `A`, EFG `V`, spin-strain `M`) from structure plus optional low-fidelity DFT priors (README.md:3-5).
- Path to Phase 1 (course_of_action.md:27-34): scientific decisions, then real parser evidence and a reviewed pilot, then an approved real paired corpus with immutable splits, then a real-data Stage 1A/1B/1C ensemble, then independent calibration on frozen labels, then a reviewed release.
- Explicit mode change (course_of_action.md:20-23): stop expanding the generic software scaffold; focus on the minimum evidence for a real-data Phase-1 claim.
- Current queue (next_steps.md:68-98): first pilot is diamond NV- (14N, S=1) with hyperfine, EFG, `D_SS` and spin-strain requests on QE/GIPAW/PyZFS with PBE. Tier M is building the offline NV package. QE parsing, the corpus, real training and calibration are all gated.

## 2. Subsystem classification

| Subsystem | Files | Class | Notes |
|---|---|---|---|
| Canonical record and units | schema.py, physics.py, compatibility.py | Model-forward (core) | Defines targets (schema.py:116-123) and units (:49-61). Gaps: F2, F3, F5. |
| Graph and dataset | data/graph_builder.py, dataset.py, storage.py | Model-forward | Record to PyG tensors, HDF5 store, split manifests. |
| Model | models/{embeddings,backbone,fusion,tensor_heads,predictor_model}.py | Model-forward (core) | Four heads (tensor_heads.py:156-159). Priors only for zfs, hyperfine, EFG. |
| Training | training/{losses,metrics,trainer}.py | Model-forward | Masked multi-task, curriculum, ensembles. Synthetic only so far. |
| Inference | inference/predictor.py, cli `predict` | Model-forward | Checkpoint bundle, isotope scaling, uncalibrated variance. |
| Export | export/molspin_adapter.py, spin_dynamics.py | Downstream plumbing | Value contracts only. |
| Calibration | inference/calibration*.py, synthetic_calibration.py | Plumbing ahead of need | Blocked on Tier H answers and real labels. |
| Active learning | inference/active_learning.py, dry_run.py, cli job-store-* | Plumbing ahead of need | SQLite lifecycle with simulated providers. |
| Open-DB ingestion | data/open_db_ingestors.py | Model-forward | Only path from external real data to `SpinHamRecord`; absent from the current queue. |
| Synthetic corpus | data/synthetic_corpus.py | Test plumbing | Proves control flow only. |
| Structure generation | data/supercell_doper.py, strain_generator.py, phase2_hooks.py | Plumbing, partly dormant | phase2_hooks is interfaces only. |
| Generic DFT backends | dft_backends/{base,qe,orca,vasp,resolver,registry,run_records}.py | Offline plumbing | QE `parse_outputs` always raises (qe.py:538-548). VASP deferred. ORCA EFG only. |
| NV pilot package | dft_backends/qe_protocol.py, qe_nv_{render,matrix,launch,locks,ledger}.py, nv_spin_strain.py, scripts/qe_nv_pilot.py | Offline plumbing; drifting | Self-contained; imports nothing from schema, data or models (F1). |
| UPF/species tooling | scripts/upf_intake.py, qe_species_smoke.py, bootstrap_dependencies.py | Ops plumbing | Outside the package. |
| Configs | configs/phase1_default.yaml, configs/hosts/*.yaml | Dead / placeholder | Nothing loads them; hosts/diamond.yaml says `structure_source: pending`. |

## 3. Findings, ranked

- **F1 (high) NV pilot is a closed island.** No qe_nv_* module or nv_spin_strain.py imports `SpinHamRecord`, `StructureData`, `RecordStore` or `QEBackend` (only `resolver.resolve_executable` and `DFTConfigError`, qe_nv_locks.py:20,30). No NV parser or record builder exists, so even an authorized pilot yields manifests, ledgers and slope reports the model cannot consume. The package is about 4x the size of models/ against course_of_action.md:20-23. Recommendation: define the NV output contract (retained blocks to `SpinHamRecord` fields, fidelity, provenance) before more launch hardening.
- **F2 (high) Schema cannot represent `D_SS`.** `zfs_D_matrix` is one total tensor (schema.py:116) with no contribution label; the QE route is DSS-only (qe.py:33, :469); physics.py:389-392 forbids presenting `D_SS` as total; `ZFSContributions` (physics.py:345) is unused by schema, data and training. Needs a Tier H decision: a `zfs_contribution` field and mask, or a separate `zfs_D_ss` target.
- **F3 (high) Spin-strain conventions do not connect.** nv_spin_strain.py uses NV-frame couplings `h41..h16` (:19, frame :24-27); schema and model use rank-4 `spin_strain_M` in MHz/strain (schema.py:61,:120; tensor_heads.py:159). No `h` to `M` adapter, though physics.py:652 and :677 exist. Frame and cell logic duplicates data/strain_generator.py and physics.py:620. One convention-tested bridge is needed.
- **F4 (medium) Parallel geometry and QE input stacks.** qe_protocol.py:578 `build_nv_geometry` duplicates supercell_doper.py:27 and `StructureData`; qe_nv_render.py:84-405 writes inputs separately from `QEBackend`. Consolidate or document qe_nv_* as a study harness that hands off to `StructureData` and `SpinHamRecord`.
- **F5 (medium) Isotope identity missing from the record.** The pilot needs 14N and inference scales hyperfine by isotope (predictor.py:37-38,:67-80), but `SpinHamRecord` has no mass-number field (course_of_action.md:90 lists it as open).
- **F6 (medium) Dead configs.** phase1_default.yaml and hosts/*.yaml are not loaded; the NV pilot builds its own cell from locked `a0` (qe_nv_pilot_protocol.yaml:279,:408). Wire in or mark as placeholders.
- **F7 (medium) Strain prior and pilot role.** Spin-strain has no low-fidelity prior (tensor_heads.py:171,:175-180). The NV strain series is single-system validation, not corpus; docs do not say the pilot is a reference dataset (GP-07, Udvarhelyi comparison). Write that role down.
- **F8 (low) Over-built downstream plumbing.** active_learning.py (1152 LOC), calibration (~1.4k) and job-store CLI exceed present need; freeze them (course_of_action.md:154-156) and mark dormant until gate E/F.
- **F9 (low) Open-DB ingestion un-sequenced.** QPOD, ADAQ, JARVIS-EFG ingestion could seed priors or pretraining while DFT gates stay closed, subject to Tier H data-rights decision.
- **F10 (low) NV package is not a backend.** It sits in `dft_backends` but implements no `BaseDFTBackend` and is not exported; a `spinham_ml/pilots/nv/` subpackage would make the boundary explicit.

## 4. Proposed manual structure

Front matter (title, version, commit, status banner). Part I user manual: 1 Introduction, 2 Installation, 3 Data model, 4 Physics conventions, 5 Building datasets, 6 Training, 7 Prediction and export, 8 Calibration (dormant), 9 Active learning (dormant), 10 DFT workflows (offline), 11 NV- pilot. Part II developer manual: 12 Architecture, 13 Module reference, 14 Governance (Tier H/M/R, handoffs), 15 Testing and CI, 16 Extending, 17 Known drift and roadmap. Appendices: CLI reference, config reference, units and constants, glossary, document precedence.

Build: source in `docs/manual/` (`main.tex` plus one file per chapter); a GitHub Action runs `pandoc` to produce `docs/MANUAL.md` (and optionally `latexmk` for the PDF).
