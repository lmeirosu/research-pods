"""Known-answer MAE controls, derived from the definition before the correction."""

import json
import math
import sys
from pathlib import Path

from candidate import measure

if __name__ == "__main__":
    tests = [
        ({"predictions": [1, 7], "targets": [4, 3]}, 3.5),
        ({"predictions": [0, 6], "targets": [3, 3]}, 3.0),
    ]
    observations = [
        {"data": data, "expected": expected, "actual": measure(data)} for data, expected in tests
    ]
    passed = all(item["actual"] == item["expected"] for item in observations)
    passed = passed and observations[0]["actual"] > 2
    for invalid in [
        {"predictions": [], "targets": []},
        {"predictions": [1], "targets": [1, 2]},
        {"predictions": [float("inf")], "targets": [0]},
    ]:
        try:
            measure(invalid)
        except ValueError:
            continue
        passed = False
    current = measure(json.loads(Path(sys.argv[1]).read_text()))
    passed = passed and math.isfinite(current)
    output = Path(sys.argv[2])
    (output / "observations.json").write_text(
        json.dumps({"known_answers": observations, "current_value": current}, indent=2) + "\n"
    )
    (output / "check.json").write_text(
        json.dumps(
            {
                "status": "pass" if passed else "fail",
                "summary": "Original MAE 3.5, cancellation MAE 3, original threshold-not-met, invalid inputs and current finiteness",
                "limitations": [
                    "Finite constructed arithmetic; input hashes link the source; these checks do not establish peer review."
                ],
            },
            indent=2,
        )
        + "\n"
    )
