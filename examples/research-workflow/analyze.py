"""Calculate exposed teaching quantities; outputs must be new."""

import argparse
import hashlib
import json
import math
from pathlib import Path


def numbers(values):
    if not isinstance(values, list) or not values:
        raise ValueError("Expected a nonempty numeric list")
    if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
        raise ValueError("Expected finite numeric values, not missing values or booleans")
    return values


def workflow(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected supplied rows")
    groups = {name: [] for name in ("reference", "target")}
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "unit",
            "context",
            "truth",
            "baseline",
            "candidate",
        }:
            raise ValueError("Missing or unknown row fields")
        unit = row["unit"]
        if not isinstance(unit, str) or not unit or unit in seen:
            raise ValueError("Missing or duplicate unit")
        if row["context"] not in groups:
            raise ValueError("Unknown context")
        numbers([row[key] for key in ("truth", "baseline", "candidate")])
        seen.add(unit)
        groups[row["context"]].append(row)
    results = {}
    for name, group in groups.items():
        if len(group) < 2:
            raise ValueError("Both contexts require at least two supplied units")
        means = {
            key: math.fsum(abs(row[key] - row["truth"]) for row in group) / len(group)
            for key in ("baseline", "candidate")
        }
        if not all(math.isfinite(value) for value in means.values()):
            raise ValueError("Nonfinite error summary")
        results[name] = {
            "n": len(group),
            "baseline_mae": means["baseline"],
            "candidate_mae": means["candidate"],
            "benefit": means["baseline"] - means["candidate"],
        }
    return {
        "contexts": results,
        "criterion_met": all(row["benefit"] >= 2 for row in results.values()),
        "criterion": "benefit >= 2 in each named context",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("workflow", "handoff"))
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--quantity", choices=("mean-absolute", "absolute-mean"), default="mean-absolute"
    )
    args = parser.parse_args()
    raw = args.input.read_bytes()
    value = json.loads(raw)
    if args.kind == "workflow":
        result = workflow(value)
    else:
        errors = numbers(value)
        estimate = (
            math.fsum(abs(x) for x in errors) / len(errors)
            if args.quantity == "mean-absolute"
            else abs(math.fsum(errors) / len(errors))
        )
        result = {"quantity": args.quantity, "estimate": estimate, "n": len(errors)}
    result.update(
        input_sha256=hashlib.sha256(raw).hexdigest(),
        evidence_kind="authored demonstration",
        peer_response="pending",
        scientific_acceptance="not_established",
    )
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
