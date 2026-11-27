#!/usr/bin/env python3
"""Replay one explicit adapter stage for separately versioned harness manifests."""

import argparse
import json
import warnings
from pathlib import Path

import pandas as pd
from common import fingerprint, mean_squared_error, provenance, source_pins, write_json
from paired import aggregate
from threadpoolctl import threadpool_limits

from research_pods.science import paired_effect, predictive_baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=["diabetes", "paired"], required=True)
    parser.add_argument("--stage", choices=["initial", "expanded", "aggregated"], required=True)
    parser.add_argument(
        "--run",
        type=Path,
        required=True,
        help="Existing fixed task evidence; its development data only",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    allowed = {"diabetes": {"initial", "expanded"}, "paired": {"initial", "aggregated"}}
    if args.stage not in allowed[args.task]:
        parser.error("Stage is incompatible with task")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    root = args.run.resolve()
    cfg = json.loads((root / "measurement-contract.json").read_text())[args.task]
    before = provenance()
    write_json(output / "provenance.json", before)
    result = {
        "task": args.task,
        "stage": args.stage,
        "scope": "Development-data replay of a predeclared adapter; not a new scientific evaluation or autonomous discovery",
        "measurement_status": "not_assessed",
    }
    inputs = [root / "measurement-contract.json"]
    exit_code = 0
    with warnings.catch_warnings(record=True) as observed, threadpool_limits(limits=1):
        warnings.simplefilter("always")
        if args.task == "diabetes":
            inputs += [root / "diabetes/raw.csv", root / "diabetes/folds.json"]
            frame = pd.read_csv(inputs[-2]).set_index("patient_id", drop=False)
            folds = json.loads(inputs[-1].read_text())
            features = (
                cfg["initial_features"] if args.stage == "initial" else cfg["expanded_features"]
            )
            predictions = []
            for fold_id, fold in enumerate(folds):
                train, valid = frame.loc[fold["train_ids"]], frame.loc[fold["validation_ids"]]
                model = predictive_baseline(
                    train,
                    valid,
                    features=features,
                    target="target",
                    unit="patient_id",
                    alpha=cfg["ridge_alpha"],
                )
                predictions += [
                    {"patient_id": int(i), "fold": fold_id, "target": float(y), "prediction": p}
                    for i, y, p in zip(
                        valid.patient_id, valid.target, model["predictions"], strict=True
                    )
                ]
            pd.DataFrame(predictions).to_csv(output / "development-predictions.csv", index=False)
            result.update(
                measurement_status="passed",
                features=features,
                development_mse=mean_squared_error(
                    [p["target"] for p in predictions], [p["prediction"] for p in predictions]
                ),
                reason="Training-fold preprocessing and fixed feature view; no outer evaluation used",
            )
        else:
            inputs += [root / "paired/development-raw.csv"]
            raw = pd.read_csv(inputs[-1])
            frame = raw if args.stage == "initial" else aggregate(raw)
            try:
                estimate = paired_effect(
                    frame,
                    unit="unit_id",
                    before="before",
                    after="after",
                    confidence=cfg["confidence"],
                )
            except ValueError as exc:
                result.update(
                    measurement_status="failed",
                    reason=str(exc),
                    rows=len(frame),
                    independent_units=int(raw.unit_id.nunique()),
                )
                exit_code = 1
            else:
                result.update(
                    measurement_status="passed",
                    estimate=estimate,
                    rows=len(frame),
                    independent_units=int(raw.unit_id.nunique()),
                    reason="One equally weighted row per independent unit after aggregation",
                )
        result["warnings"] = [
            {
                "category": w.category.__name__,
                "message": str(w.message),
                "filename": w.filename,
                "line": w.lineno,
            }
            for w in observed
        ]
    result["input_pins"] = {str(p): fingerprint(p) for p in inputs}
    result["source_unchanged"] = before["sources"] == source_pins()
    if not result["source_unchanged"]:
        result.update(measurement_status="failed", reason="Source changed during stage")
        exit_code = 1
    write_json(output / "result.json", result)
    print(
        f"{args.task}/{args.stage}: {result['measurement_status']}; receipt {output / 'result.json'}"
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
