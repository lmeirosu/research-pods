"""Evidence helpers for two fixed local example analyses."""

import hashlib
import json
import math
import platform
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def contract():
    return json.loads((HERE / "contracts.json").read_text())


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_pins():
    paths = [
        HERE / "contracts.json",
        *sorted(HERE.glob("*.py")),
        *sorted((ROOT / "src/research_pods/science").glob("*.py")),
    ]
    return {str(p.relative_to(ROOT)): fingerprint(p) for p in paths}


def provenance():
    from research_pods.science.common import provenance as versions

    return {"python": platform.python_version(), "libraries": versions(), "sources": source_pins()}


def mean_squared_error(truth, predicted):
    return sum((float(y) - float(p)) ** 2 for y, p in zip(truth, predicted, strict=True)) / len(
        truth
    )


def assert_close(actual, expected, tolerance=1e-10):
    if (
        not math.isfinite(actual)
        or not math.isfinite(expected)
        or abs(actual - expected) > tolerance
    ):
        raise AssertionError(f"{actual} != {expected} within {tolerance}")


def expect_rejection(call):
    try:
        call()
    except ValueError as exc:
        return {"rejected": True, "reason": str(exc)}
    raise AssertionError("An invalid scientific input was accepted")
