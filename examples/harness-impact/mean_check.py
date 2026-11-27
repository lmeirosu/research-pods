"""Check an explicit arithmetic expectation, or only finiteness as a weak control."""

import json
import math
import sys
from pathlib import Path

from mean_task import estimate

CHECK_MODE = "target"
TOLERANCE = 0.1


if __name__ == "__main__":
    output = Path(sys.argv[2])
    actual = estimate(json.loads(Path(sys.argv[1]).read_text()))
    expected = 2.0  # Independently: the two unit means are 0 and 4.
    error = abs(actual - expected)
    passed = math.isfinite(actual) if CHECK_MODE == "finite" else error <= TOLERANCE
    (output / "observation.json").write_text(
        json.dumps(
            {
                "actual": actual,
                "expected_equal_unit": expected,
                "absolute_error": error,
                "mode": CHECK_MODE,
                "tolerance": TOLERANCE if CHECK_MODE == "target" else None,
            },
            indent=2,
        )
        + "\n"
    )
    (output / "check.json").write_text(
        json.dumps(
            {
                "status": "pass" if passed else "fail",
                "summary": f"{CHECK_MODE}: value={actual}, independently expected unit mean={expected}, error={error}",
                "limitations": [
                    "The finite-only control cannot validate weighting; the weakened tolerance admits a known quantity mismatch.",
                    "Constructed arithmetic only; no population, causal or semantic acceptance.",
                ],
            },
            indent=2,
        )
        + "\n"
    )
