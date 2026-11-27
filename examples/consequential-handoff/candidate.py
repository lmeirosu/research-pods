"""Seeded candidate: preserve this initial erroneous computation for review."""

import hashlib
import json
import math
import sys
from pathlib import Path


def measure(data):
    predictions, targets = data["predictions"], data["targets"]
    if not predictions or len(predictions) != len(targets):
        raise ValueError("Need nonempty paired predictions and targets")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in [*predictions, *targets]):
        raise ValueError("Need finite numeric predictions and targets")
    errors = [p - t for p, t in zip(predictions, targets, strict=True)]
    return abs(math.fsum(errors) / len(errors))


if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    raw = source.read_bytes()
    data = json.loads(raw)
    value = measure(data)
    result = {
        "metric": "mean_absolute_error",
        "value": value,
        "n_pairs": len(data["targets"]),
        "threshold": 2,
        "meets_stipulated_threshold": value <= 2,
        "source_version": data["source_version"],
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "claim_status": "unreviewed authored candidate",
    }
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    (output / "interpretation.md").write_text(
        f"# Initial candidate interpretation\n\nThe candidate reports MAE {value} for source {data['source_version']}. "
        f"It claims the stipulated threshold is {'met' if value <= 2 else 'not met'}.\n\n"
        "This is an authored candidate claim, pending the quantity check and actual peer response; operational execution is not scientific acceptance.\n"
    )
