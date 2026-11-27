"""Separate exact arithmetic check; never imports the candidate implementation."""

import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(kind, source, result):
    raw = source.read_bytes()
    data = json.loads(raw)
    actual = json.loads(result.read_bytes())
    require(actual["input_sha256"] == hashlib.sha256(raw).hexdigest(), "Input pin mismatch")
    require(actual["peer_response"] == "pending", "No peer response was supplied")
    if kind == "handoff":
        require(
            isinstance(data, list)
            and bool(data)
            and all(type(value) in (int, float) for value in data),
            "Invalid errors",
        )
        expected = sum(abs(Fraction(str(value))) for value in data) / len(data)
        require(
            actual["n"] == len(data) and Fraction(str(actual["estimate"])) == expected,
            "Wrong MAE quantity",
        )
        return
    require(isinstance(data, list) and bool(data), "Missing rows")
    units = []
    for row in data:
        require(
            set(row) == {"unit", "context", "truth", "baseline", "candidate"}, "Invalid row fields"
        )
        require(isinstance(row["unit"], str) and bool(row["unit"]), "Invalid unit")
        require(row["context"] in ("reference", "target"), "Unknown context")
        require(
            all(type(row[key]) in (int, float) for key in ("truth", "baseline", "candidate")),
            "Invalid numeric field",
        )
        units.append(row["unit"])
    require(len(set(units)) == len(units), "Duplicated source unit")
    require(set(actual["contexts"]) == {"reference", "target"}, "Missing or invented context")
    benefits = []
    for name in ("reference", "target"):
        group = [row for row in data if row["context"] == name]
        require(len(group) >= 2, "Missing context units")
        baseline = sum(
            abs(Fraction(str(row["baseline"])) - Fraction(str(row["truth"]))) for row in group
        ) / len(group)
        candidate = sum(
            abs(Fraction(str(row["candidate"])) - Fraction(str(row["truth"]))) for row in group
        ) / len(group)
        expected = {
            "n": len(group),
            "baseline_mae": baseline,
            "candidate_mae": candidate,
            "benefit": baseline - candidate,
        }
        for key, value in expected.items():
            require(
                Fraction(str(actual["contexts"][name][key])) == value,
                "Incorrect context quantity: " + name + "." + key,
            )
        benefits.append(baseline - candidate)
    require(
        actual["criterion_met"] is all(value >= 2 for value in benefits),
        "Wrong two-context decision",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("workflow", "handoff"))
    parser.add_argument("input", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = {
        "status": "pass",
        "summary": "Separate exact arithmetic agrees for the supplied authored inputs",
        "limitations": [
            "Authored software check; no new peer, source acquisition or scientific acceptance"
        ],
    }
    try:
        check(args.kind, args.input, args.result)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        report.update(status="fail", summary=str(exc))
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
