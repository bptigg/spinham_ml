"""Command-line inference and export entry points."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from spinham_ml.data.storage import RecordStore
from spinham_ml.export.molspin_adapter import write_molspin_input
from spinham_ml.schema import SpinHamRecord


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "predict":
        return _predict(args)
    if args.command == "calibration-policy":
        return _calibration_policy(args)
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
    policy = commands.add_parser(
        "calibration-policy",
        help="List unanswered calibration policy questions",
    )
    policy.add_argument(
        "--config",
        required=True,
        help="editable calibration policy questionnaire YAML path",
    )
    return parser


def _predict(args: argparse.Namespace) -> int:
    from spinham_ml.inference.predictor import (
        InferencePredictor,
        save_prediction_artifact,
    )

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
