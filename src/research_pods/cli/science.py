#!/usr/bin/env python3
"""Optional local scientific adapters. Inputs are retained; outputs must be new."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

from research_pods.science import audit_table, paired_effect, predictive_baseline


def load_table(path, identifiers):
    import pandas as pd

    p = Path(path).resolve(strict=True)
    if not p.is_file() or p.stat().st_size > 50_000_000:
        raise ValueError("Use a local CSV of at most 50 MB; larger tasks need an explicit adapter")
    with p.open(newline="", encoding="utf-8") as stream:
        header = next(csv.reader(stream), [])
    if len(set(header)) != len(header) or not header:
        raise ValueError("CSV header must be present and unique")
    raw = p.read_bytes()
    frame = pd.read_csv(p, dtype={name: "string" for name in identifiers if name}, nrows=200001)
    if len(frame) > 200000:
        raise ValueError("CSV exceeds 200000 rows; no truncated scientific result was produced")
    if hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(raw).digest():
        raise ValueError("Input changed during reading")
    return frame, {"path": str(p), "sha256": hashlib.sha256(raw).hexdigest(), "rows": len(frame)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=["audit", "paired", "predict"])
    parser.add_argument("data", help="Local CSV; prediction uses this as training data")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--group")
    parser.add_argument("--split")
    parser.add_argument("--before")
    parser.add_argument("--after")
    parser.add_argument("--confidence", type=float, default=0.95)
    parser.add_argument("--evaluation")
    parser.add_argument("--features", nargs="+")
    parser.add_argument("--target")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("Output exists; keep prior evidence and choose a new path")
    try:
        frame, source = load_table(args.data, [args.unit, args.group, args.split])
        inputs = [source]
        if args.tool == "audit":
            result = audit_table(frame, unit=args.unit, split=args.split, group=args.group)
        elif args.tool == "paired":
            if not args.before or not args.after:
                raise ValueError("Paired analysis requires --before and --after")
            result = paired_effect(
                frame,
                unit=args.unit,
                before=args.before,
                after=args.after,
                confidence=args.confidence,
            )
        else:
            if not args.evaluation or not args.features or not args.target:
                raise ValueError("Prediction requires --evaluation, --features and --target")
            test, second = load_table(args.evaluation, [args.unit, args.group])
            inputs.append(second)
            result = predictive_baseline(
                frame,
                test,
                features=args.features,
                target=args.target,
                unit=args.unit,
                group=args.group,
            )
        result["inputs"] = inputs
        result["scientific_acceptance"] = "not_automatically_established"
        args.output.parent.mkdir(parents=True, exist_ok=True)

        with args.output.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
        print(args.output)
        return 1 if result["status"] == "failed" else 0
    except (ValueError, OSError, ImportError) as exc:
        print(f"Scientific tool could not complete: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
