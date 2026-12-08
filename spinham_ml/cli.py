"""Command-line inference and export entry points."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "predict":
        return _predict(args)
    if args.command == "dry-run":
        return _dry_run(args)
    if args.command == "calibration-policy":
        return _calibration_policy(args)
    if args.command == "job-store-inspect":
        return _job_store_inspect(args)
    if args.command == "job-store-recover":
        return _job_store_recover(args)
    if args.command == "doctor":
        return _doctor(args)
    parser.error(f"unknown command {args.command!r}")
    return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="spinham-ml")
    commands = parser.add_subparsers(dest="command", required=True)
    predict = commands.add_parser(
        "predict", help="Run checkpoint or ensemble inference"
    )
    predict.add_argument(
        "--checkpoint",
        action="append",
        required=True,
        help="checkpoint path; repeat to build an ensemble",
    )
    predict.add_argument(
        "--config",
        required=True,
        help="training/model YAML configuration saved with the checkpoints",
    )
    source = predict.add_mutually_exclusive_group(required=True)
    source.add_argument("--record-json", help="one SpinHamRecord JSON file")
    source.add_argument("--record-store", help="HDF5 RecordStore path")
    predict.add_argument(
        "--record-id",
        help="record identifier required with --record-store",
    )
    predict.add_argument(
        "--isotope-mass-numbers",
        help="JSON array with one mass number (or 0) per input atom",
    )
    predict.add_argument("--isotope-config")
    predict.add_argument(
        "--geometry-only",
        action="store_true",
        help="force suppression of all low-fidelity prior inputs",
    )
    predict.add_argument("--device", default="auto")
    predict.add_argument(
        "--artifact",
        help="JSON or HDF5 prediction artifact path (suffix selects format)",
    )
    predict.add_argument(
        "--molspin",
        help="optional MolSpin-compatible full-value text export path",
    )
    dry_run = commands.add_parser(
        "dry-run",
        help="Run a side-effect-free offline prediction and decision report",
    )
    dry_run.add_argument(
        "--checkpoint",
        action="append",
        required=True,
        help="checkpoint path; repeat to build an ensemble",
    )
    dry_run.add_argument(
        "--config",
        required=True,
        help="training/model YAML configuration saved with the checkpoints",
    )
    dry_source = dry_run.add_mutually_exclusive_group(required=True)
    dry_source.add_argument("--record-json", help="one SpinHamRecord JSON file")
    dry_source.add_argument(
        "--record-store", help="HDF5 RecordStore path; requires --record-id"
    )
    dry_source.add_argument(
        "--synthetic",
        action="store_true",
        help="use the deterministic WP1 synthetic corpus",
    )
    dry_run.add_argument("--record-id")
    dry_run.add_argument("--synthetic-index", type=int, default=0)
    dry_run.add_argument("--synthetic-seed", type=int, default=20261202)
    dry_run.add_argument(
        "--isotope-mass-numbers",
        help="JSON array with one mass number (or 0) per input atom",
    )
    dry_run.add_argument("--isotope-config")
    dry_mode = dry_run.add_mutually_exclusive_group()
    dry_mode.add_argument(
        "--geometry-only",
        action="store_const",
        const=True,
        dest="geometry_only",
        help="force suppression of all low-fidelity prior inputs",
    )
    dry_mode.add_argument(
        "--prior-assisted",
        action="store_const",
        const=False,
        dest="geometry_only",
        help="require available low-fidelity prior inputs when supported",
    )
    dry_run.set_defaults(geometry_only=None)
    dry_run.add_argument("--device", default="cpu")
    dry_run.add_argument("--output-dir", required=True)
    dry_run.add_argument(
        "--molspin",
        action="store_true",
        help="emit MolSpin-compatible values for the prediction",
    )
    dry_run.add_argument(
        "--calibration-artifact",
        action="append",
        default=[],
        help="approved target calibration JSON; repeat for joint decisions",
    )
    dry_run.add_argument("--calibration-policy")
    dry_run.add_argument("--calibration-stratum")
    dry_run.add_argument("--calibration-corpus-id")
    dry_run.add_argument("--calibration-corpus-fingerprint")
    policy = commands.add_parser(
        "calibration-policy",
        help="List unanswered calibration policy questions",
    )
    policy.add_argument(
        "--config",
        required=True,
        help="editable calibration policy questionnaire YAML path",
    )
    inspect = commands.add_parser(
        "job-store-inspect",
        help="Inspect a bounded synthetic offline job-store summary",
    )
    _job_store_arguments(inspect)
    inspect.add_argument("--job-id")
    inspect.add_argument("--limit", type=int, default=100)
    recover = commands.add_parser(
        "job-store-recover",
        help="Boundedly reconcile local synthetic job-store side effects",
    )
    _job_store_arguments(recover)
    recover.add_argument("--limit", type=int, default=100)
    doctor = commands.add_parser(
        "doctor",
        help="Run the read-only external dependency audit",
    )
    doctor.add_argument("--strict", action="store_true")
    doctor.add_argument("--qe-bin")
    doctor.add_argument("--gipaw-bin")
    doctor.add_argument("--orca-bin")
    doctor.add_argument("--vasp-bin")
    doctor.add_argument("--pseudo-dir")
    doctor.add_argument("--qpod-db")
    doctor.add_argument("--probe-modules", action="store_true")
    doctor.add_argument("--json-report")
    doctor.add_argument("--emit-profile-draft")
    return parser


def _predict(args: argparse.Namespace) -> int:
    from spinham_ml.data.storage import RecordStore
    from spinham_ml.export.molspin_adapter import write_molspin_input
    from spinham_ml.inference.predictor import (
        InferencePredictor,
        save_prediction_artifact,
    )
    from spinham_ml.schema import SpinHamRecord

    if args.record_store and not args.record_id:
        raise ValueError("--record-id is required with --record-store")
    if args.record_json:
        record = SpinHamRecord.from_numpy_dict(
            _read_json_mapping(Path(args.record_json))
        )
    else:
        record = RecordStore(args.record_store).get(args.record_id)
    mass_numbers = (
        None
        if args.isotope_mass_numbers is None
        else _read_json_value(Path(args.isotope_mass_numbers))
    )
    predictor = InferencePredictor.from_checkpoints(
        args.checkpoint,
        config=args.config,
        isotope_config=args.isotope_config,
        device=args.device,
    )
    prediction = predictor.predict(
        record,
        isotope_mass_numbers=mass_numbers,
        geometry_only=True if args.geometry_only else None,
    )
    if args.artifact:
        save_prediction_artifact(prediction, args.artifact)
    if args.molspin:
        write_molspin_input(prediction, args.molspin)
    if not args.artifact and not args.molspin:
        print(json.dumps(_json_value(prediction), indent=2, sort_keys=True))
    return 0


def _dry_run(args: argparse.Namespace) -> int:
    from spinham_ml.inference.dry_run import run_dry_run

    source_hashes: dict[str, str] = {}
    if args.synthetic:
        from spinham_ml.data import generate_synthetic_corpus

        corpus = generate_synthetic_corpus(args.synthetic_seed)
        if not 0 <= args.synthetic_index < len(corpus.records):
            raise ValueError(
                f"--synthetic-index must be between 0 and "
                f"{len(corpus.records) - 1}"
            )
        record = corpus.records[args.synthetic_index]
        if args.record_id is not None and args.record_id != record.record_id:
            raise ValueError("--record-id does not match the selected synthetic record")
        source_hashes["synthetic_corpus"] = corpus.fingerprint
    elif args.record_json:
        from spinham_ml.schema import SpinHamRecord

        record = SpinHamRecord.from_numpy_dict(
            _read_json_mapping(Path(args.record_json))
        )
        if args.record_id is not None and args.record_id != record.record_id:
            raise ValueError("--record-id does not match the JSON record_id")
        source_hashes["record_json"] = record.record_id
    else:
        from spinham_ml.data.storage import RecordStore

        if not args.record_id:
            raise ValueError("--record-id is required with --record-store")
        record = RecordStore(args.record_store).get(args.record_id)
    mass_numbers = (
        None
        if args.isotope_mass_numbers is None
        else _read_json_value(Path(args.isotope_mass_numbers))
    )
    result = run_dry_run(
        args.checkpoint,
        config=args.config,
        record=record,
        output_dir=args.output_dir,
        isotope_mass_numbers=mass_numbers,
        isotope_config=args.isotope_config,
        geometry_only=args.geometry_only,
        device=args.device,
        export_molspin=args.molspin,
        calibration_artifacts=args.calibration_artifact,
        calibration_policy=args.calibration_policy,
        calibration_stratum=args.calibration_stratum,
        calibration_corpus_id=args.calibration_corpus_id,
        calibration_corpus_fingerprint=args.calibration_corpus_fingerprint,
        source_hashes=source_hashes,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def _calibration_policy(args: argparse.Namespace) -> int:
    from spinham_ml.inference.calibration_policy import (
        unanswered_calibration_questions,
    )

    unanswered = unanswered_calibration_questions(args.config)
    if unanswered:
        print(f"{len(unanswered)} unanswered calibration policy question(s):")
        for item in unanswered:
            print(f"- {item}")
        return 1
    print("Calibration policy questionnaire is approved and complete.")
    return 0


def _job_store_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--job-store", required=True)
    parser.add_argument(
        "--record-store",
        required=True,
        help="local RecordStore used by the synthetic job lifecycle",
    )


def _job_store_inspect(args: argparse.Namespace) -> int:
    from spinham_ml.data.storage import RecordStore
    from spinham_ml.inference.active_learning import (
        ActiveLearningOrchestrator,
    )

    orchestrator = ActiveLearningOrchestrator(
        args.job_store, RecordStore(args.record_store)
    )
    print(
        json.dumps(
            orchestrator.inspect(args.job_id, limit=args.limit),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def _job_store_recover(args: argparse.Namespace) -> int:
    from spinham_ml.data.storage import RecordStore
    from spinham_ml.inference.active_learning import (
        ActiveLearningOrchestrator,
    )

    orchestrator = ActiveLearningOrchestrator(
        args.job_store, RecordStore(args.record_store)
    )
    report = orchestrator.recover(limit=args.limit)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def _doctor(args: argparse.Namespace) -> int:
    from scripts.bootstrap_dependencies import main as bootstrap_main

    argv = ["--check"]
    boolean_flags = (
        ("strict", "--strict"),
        ("probe_modules", "--probe-modules"),
    )
    value_flags = (
        ("qe_bin", "--qe-bin"),
        ("gipaw_bin", "--gipaw-bin"),
        ("orca_bin", "--orca-bin"),
        ("vasp_bin", "--vasp-bin"),
        ("pseudo_dir", "--pseudo-dir"),
        ("qpod_db", "--qpod-db"),
        ("json_report", "--json-report"),
        ("emit_profile_draft", "--emit-profile-draft"),
    )
    for name, flag in boolean_flags:
        if getattr(args, name):
            argv.append(flag)
    for name, flag in value_flags:
        value = getattr(args, name)
        if value is not None:
            argv.extend((flag, value))
    return bootstrap_main(argv)


def _read_json_mapping(path: Path) -> dict[str, Any]:
    value = _read_json_value(path)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _read_json_value(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "tolist"):
        return value.tolist()
    return value


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
