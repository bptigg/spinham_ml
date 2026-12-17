# Module inventory (Haiku/Explore agent, read-only, 2026-12-17)

Built from pyproject.toml, .github/workflows/ci.yml and an AST pass over spinham_ml/, scripts/ and tests/. Purposes come from module docstrings. Not re-verified by the drafter unless noted in the manual.

## Packaging and entry points
- `[project.scripts]`: only `spinham-ml = spinham_ml.cli:main`. The four scripts in `scripts/` are run directly.
- Python >=3.10. Dependencies: h5py, numpy, PyYAML. Extras: `dev` (build, pytest, ruff), `ml` (e3nn, torch, torch-geometric), `dft` (ase, pymatgen). Package data: `resources/*.yaml`. Pytest markers: unit, model, integration, synthetic_plumbing, live.

## CI (.github/workflows/ci.yml, the only workflow)
Triggers push and pull_request. Jobs: `unit` (py 3.10 and 3.14, `pytest -m unit`), `model` (3.10/3.14, `.[dev,ml]`, `pytest -m model`), `integration` (3.14; `integration` then `synthetic_plumbing`), `package` (3.12; build, clean-venv install of wheel and sdist, load isotopes.yaml, `ruff check .`, `compileall spinham_ml`, upload dist/*).

## CLI
- `spinham-ml` (cli.py `main(argv)`): `predict` (`--record-json`, `--record-store`, `--isotope-config`, `--device`), `dry-run` (`--record-json`, `--record-id`, `--synthetic-index`, `--synthetic-seed`, `--output-dir` required, `--device`, `--calibration-policy`, `--calibration-stratum`, `--calibration-corpus-id`, `--calibration-corpus-fingerprint`), `calibration-policy`, `job-store-inspect` (`--job-id`, `--limit`), `job-store-recover` (`--limit`), `doctor` (`--strict`, `--qe-bin`, `--gipaw-bin`, `--orca-bin`, `--vasp-bin`, `--pseudo-dir`, `--qpod-db`, `--probe-modules`, `--json-report`, `--emit-profile-draft`).
- `scripts/bootstrap_dependencies.py`: dependency audit and install helper.
- `scripts/qe_nv_pilot.py`: subcommands `build-geometry`, `render`, `dry-run`, `check`, `init-ledger`, `summarize`, `authorize`, `launch` (`--execute`).
- `scripts/qe_species_smoke.py`: `verify-pins`, `propose-pin`, `smoke`.
- `scripts/upf_intake.py`: `stage`, `verify`.

## spinham_ml/ top level
- `__init__.py`: re-exports physics and schema API; `__version__ = "0.1.0"`.
- `cli.py`: CLI above.
- `compatibility.py`: `version_error`, `require_exact_version`, `PREDICTION_ARTIFACT_VERSION = 1`.
- `physics.py`: constants and unit conversions. Isotopes (`load_isotopes`, `lookup_isotope`, `element_symbol`, `scale_hyperfine_for_isotope`, `efg_to_isotope_scalars`), tensors (`symmetrize_traceless`, `transform_cartesian_zfs`, `combine_zfs_tensors`, `zfs_to_scalars`, `efg_to_scalars`, `quadrupole_scalar_mhz`, `scale_hyperfine_by_g`), MolSpin conversions (`zfs_to_molspin_tensor`, `hyperfine_to_molspin_tensor`, `efg_to_molspin_tensor`, `mhz_to_rad_per_ns`), backend unit converters (`vasp_*`, `orca_*`), Voigt and rank-4 (`tensor_to_voigt`, `strain_to_engineering_voigt`, `voigt_to_tensor`, `engineering_voigt_to_strain`, `rank4_to_voigt`, `voigt_to_rank4`, `contract_spin_strain`). Classes `PhysicsValidationError`, `IsotopeProperties`, `EFGScalars`, `ZFSContributions`.
- `schema.py`: `SCHEMA_VERSION = 2`; `Source`, `Fidelity`, `SchemaValidationError`, `make_record_id`, dataclass `SpinHamRecord` (`to_numpy_dict`, `from_numpy_dict`, `equivalent`, `to_hdf5`, `from_hdf5`).

## data/
- `dataset.py` (`CACHE_VERSION = 1`): `DatasetError`, `record_to_tensors`, `SpinHamDataset`, `collate_records`.
- `graph_builder.py`: `GraphConstructionError`, `GraphConfig`, `AtomicGraph`, `build_graph`.
- `open_db_ingestors.py`: `ingest_qpod`, `ingest_adaq`, `ingest_jarvis_efg`, `ingest_materials_project`, `normalize_open_db_record(s)`, `ADAQJsonDirectoryAdapter`, `RawOpenDBRecord`.
- `phase2_hooks.py`: protocols `DeNovoComplexGenerator`, `AIMDRattler`; `RecipeComplexGenerator`.
- `storage.py` (`STORAGE_VERSION = 1`): `RecordStore` (`append`, `extend`, `record_ids`, `get`, `get_group_id`, `query`, `create_split_manifest`), `SplitManifest` (`record_ids`, `save`, `load`, `to_dict`, `from_dict`).
- `strain_generator.py`: `StrainedStructure`, `generate_voigt_strains`.
- `supercell_doper.py`: `DefectRecipe`, `DefectComplexRecipe`, `enumerate_defect_structures`, `nearby_dopant_recipe`.
- `synthetic_corpus.py`: `SyntheticCorpus`, `generate_synthetic_corpus(seed)`, `write_synthetic_manifest`, `DEFAULT_SYNTHETIC_SEED = 20261202`.

## dft_backends/
- `base.py`: errors `DFTBackendError`, `DFTConfigError`, `DFTParseError`; `BackendCapability`, `ParserFixtureManifest`, `StructureData`, `BaseDFTBackend` (`capability`, `prepare_calculation`, `parse_outputs`), `ZFSRegimeDecision`, `classify_zfs_request`, `make_output_record`, `write_json_atomic`, `validate_*`.
- `qe.py`: offline QE request planning, no execution: `QEBackend` (`prepare_calculation`, `parse_outputs`, `cleanup_generated_layout`), `QEPseudopotential`, `QEStaticSettings`.
- `orca.py`: `ORCABackend`, `CarvedCluster`, `carve_cluster`.
- `vasp.py`: `VASPBackend`.
- `registry.py`: `DFTBackendRegistry`. `resolver.py`: fail-closed `resolve_executable`, `load_backend_profiles`, `approved_backend_profile`. `run_records.py`: `inspect_gipaw_log`, `build_gipaw_run_status`.
- NV pilot package: `qe_protocol.py` (loader, canonical JSON, hashing, geometry builder, `Protocol`, `ProtocolError`, `ProtocolRefusal`), `qe_nv_matrix.py` (matrix expansion, `StagePlan` schema, `k_for_n`, renderer identity), `qe_nv_render.py` (S0, defect, state-check, projwfc and GIPAW input renderers), `qe_nv_launch.py` (run dirs, manifests, launch checks, fail-closed launcher, `Environment`), `qe_nv_ledger.py` (hash-chained ledger, `LockedLedger`, authorization), `qe_nv_locks.py` (lock store, prerequisite graph, UPF pin checks), `nv_spin_strain.py` (spin-strain tooling: frame, strain tensors, `h_to_g`, `g_to_h`, slope fits, verdicts).

## export/
- `molspin_adapter.py`: `build_molspin_input`, `write_molspin_input`, `MolSpinExportError`.
- `spin_dynamics.py`: `SpinDynamicsTarget`, `build_pycce_values`, `build_qutip_values`, `spin_dynamics_capability_report`, `write_spin_dynamics_values`.

## inference/
- `active_learning.py`: `ActiveLearningOrchestrator`, `JobState`, `RetryPolicy`, `OfflineJob`, protocols for simulated executors.
- `calibration.py` (`CALIBRATION_ARTIFACT_VERSION = 2`): `NormConformalCalibration`, `CalibrationDecision`, `combine_calibration_decisions`. `calibration_policy.py`: `CalibrationPolicy`, `load_calibration_policy`, `unanswered_calibration_questions`. `synthetic_calibration.py`: synthetic fixtures.
- `dry_run.py`: `run_dry_run`, `dry_run_model_fingerprint`.
- `predictor.py`: `InferencePredictor` (alias `SpinHamInference`; `from_checkpoints`, `predict`), `load_inference_predictor`, `save_prediction_artifact`, `validate_prediction_artifact`.

## models/ and training/
- models: `backbone.py` (`EquivariantBackbone`, `EquivariantInteraction`), `embeddings.py` (`AtomEmbedding`, `atomic_descriptors`), `fusion.py` (`MultiFidelityFusion`), `tensor_heads.py` (`TensorHeads`, `TensorConversion`), `predictor_model.py` (`SpinHamPredictor`, `PredictorModelConfig`).
- training: `losses.py` (`MultiTaskLoss`, `TargetScales`, `TARGET_SPECS`), `metrics.py` (`compute_physical_metrics`, `compute_ensemble_metrics`), `trainer.py` (`SpinHamTrainer`, `TrainingConfig`, `CurriculumStage`, `train_checkpoint_ensemble`, `seed_everything`, `CHECKPOINT_VERSION = 1`).

## resources/
`dft_backends.yaml`, `isotopes.yaml`.

## Test map (tests/)
test_active_learning, test_bootstrap_dependencies, test_calibration, test_compatibility, test_dataset, test_dft_backend_contracts, test_dft_backends, test_dry_run, test_equivariance, test_graph_builder, test_inference, test_losses, test_molspin_adapter, test_open_ingestors, test_phase2_hooks, test_physics, test_qe_nv_launch (62), test_qe_nv_matrix (53), test_qe_nv_pilot (34), test_qe_species_smoke, test_schema, test_spin_dynamics, test_storage, test_synthetic_calibration, test_synthetic_corpus, test_tensor_heads, test_training_smoke, test_upf_intake. Names map to the module they cover. No direct test import found for qe.py, resolver.py, registry.py, run_records.py, vasp.py, fusion.py, strain_generator.py, supercell_doper.py (indirect coverage not checked).

## Notes
`build/lib/`, `dist/`, `spinham_ml.egg-info/` are generated and stale (build/lib lacks the qe_nv_* modules).
