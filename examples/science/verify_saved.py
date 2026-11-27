#!/usr/bin/env python3
"""Recalculate saved task estimates with scalar Python arithmetic, without BLAS."""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

from common import assert_close, fingerprint, write_json


def solve(matrix, vector):
    rows = [list(row) + [value] for row, value in zip(matrix, vector, strict=True)]
    n = len(vector)
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        if abs(rows[col][col]) < 1e-14:
            raise ValueError("Singular reference system")
        scale = rows[col][col]
        rows[col] = [x / scale for x in rows[col]]
        for row in range(n):
            if row != col:
                factor = rows[row][col]
                rows[row] = [a - factor * b for a, b in zip(rows[row], rows[col], strict=True)]
    return [row[-1] for row in rows]


def ridge_reference(train, evaluation, features, alpha):
    means = [statistics.mean(float(r[f]) for r in train) for f in features]
    scales = [statistics.pstdev(float(r[f]) for r in train) for f in features]
    x = [
        [(float(row[f]) - m) / s for f, m, s in zip(features, means, scales, strict=True)]
        for row in train
    ]
    y = [float(row["target"]) for row in train]
    mean_y = statistics.mean(y)
    n = len(features)
    gram = [
        [math.fsum(row[j] * row[k] for row in x) + (alpha if j == k else 0) for k in range(n)]
        for j in range(n)
    ]
    rhs = [
        math.fsum(row[j] * (target - mean_y) for row, target in zip(x, y, strict=True))
        for j in range(n)
    ]
    beta = solve(gram, rhs)
    return [
        mean_y
        + math.fsum(
            b * (float(row[f]) - m) / s
            for b, f, m, s in zip(beta, features, means, scales, strict=True)
        )
        for row in evaluation
    ]


def read_csv(path, pins):
    pins[str(path)] = fingerprint(path)
    with path.open() as stream:
        return list(csv.DictReader(stream))


def read_json(path, pins):
    pins[str(path)] = fingerprint(path)
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = args.run.resolve()
    pins = {str(Path(__file__).resolve()): fingerprint(__file__)}
    cfg = read_json(source / "measurement-contract.json", pins)
    data = read_csv(source / "diabetes/raw.csv", pins)
    by_id = {int(row["patient_id"]): row for row in data}
    split = read_json(source / "diabetes/split.json", pins)
    folds = read_json(source / "diabetes/folds.json", pins)
    saved = read_csv(source / "diabetes/evaluation-predictions.csv", pins)
    saved_oof = read_csv(source / "diabetes/development-predictions.csv", pins)
    oof_by_id = {int(row["patient_id"]): row for row in saved_oof}
    comparisons = []
    train = [by_id[i] for i in split["development_ids"]]
    evaluation = [by_id[int(row["patient_id"])] for row in saved]
    for label, features in [
        ("bmi", cfg["diabetes"]["initial_features"]),
        ("all10", cfg["diabetes"]["expanded_features"]),
    ]:
        reference = ridge_reference(train, evaluation, features, cfg["diabetes"]["ridge_alpha"])
        differences = [abs(p - float(row[label])) for p, row in zip(reference, saved, strict=True)]
        assert_close(max(differences), 0.0, 1e-8)
        fold_differences = []
        for fold in folds:
            ref = ridge_reference(
                [by_id[i] for i in fold["train_ids"]],
                [by_id[i] for i in fold["validation_ids"]],
                features,
                cfg["diabetes"]["ridge_alpha"],
            )
            fold_differences += [
                abs(p - float(oof_by_id[i][label]))
                for p, i in zip(ref, fold["validation_ids"], strict=True)
            ]
        assert_close(max(fold_differences), 0.0, 1e-8)
        comparisons.append(
            {
                "model": label,
                "evaluation_max_absolute_difference": max(differences),
                "development_max_absolute_difference": max(fold_differences),
                "absolute_tolerance": 1e-8,
            }
        )
    pairs = read_csv(source / "paired/evaluation-raw.csv", pins)
    groups = {}
    for row in pairs:
        groups.setdefault(row["unit_id"], []).append(float(row["after"]) - float(row["before"]))
    deltas = [statistics.mean(values) for values in groups.values()]
    main_result = read_json(source / "paired/results.json", pins)["evaluation_unit_means"]
    mean = statistics.mean(deltas)
    se = statistics.stdev(deltas) / math.sqrt(len(deltas))
    assert_close(mean, main_result["mean_difference"], 1e-12)
    assert_close(se, main_result["standard_error"], 1e-12)
    result = {
        "status": "passed",
        "method": "Scalar standard-library centering/scaling, normal equations with pivoted elimination, and unit-wise arithmetic; no NumPy, BLAS or sklearn fit",
        "predictions": comparisons,
        "paired": {"mean": mean, "standard_error": se, "tolerance": 1e-12},
        "source_pins": pins,
        "limits": [
            "Separate arithmetic implementation authored in the same session; not independent peer review",
            "Agreement establishes these saved calculations, not the cause or harmlessness of all future numerical warnings",
            "Does not validate scientific sampling or external generalization",
        ],
    }
    write_json(output / "verification.json", result)
    print(json.dumps({k: result[k] for k in ["status", "predictions", "paired"]}, indent=2))


if __name__ == "__main__":
    main()
