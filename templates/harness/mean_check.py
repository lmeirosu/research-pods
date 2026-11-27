"""Independent expected values for a narrow arithmetic interface check."""

import json
import sys
from pathlib import Path

from mean_task import mean

failures = []
for values, expected in [([2, 4, 6], 4), ([-2, -4, -6], -4), ([-3, 0, 3], 0), ([7], 7)]:
    if mean(values) != expected:
        failures.append("known-answer mismatch: " + repr(values))
for invalid in ([], [True], [float("nan")], ["4"]):
    try:
        mean(invalid)
        failures.append("invalid input was accepted")
    except ValueError:
        pass
try:
    mean(json.loads(Path(sys.argv[1]).read_text()))
except (ValueError, OverflowError):
    failures.append("current input is invalid")
Path(sys.argv[2], "check.json").write_text(
    json.dumps(
        {
            "status": "fail" if failures else "pass",
            "summary": "; ".join(failures)
            if failures
            else "Four known means, four invalid inputs and current data checked",
            "limitations": [
                "Finite arithmetic fixtures only; no sampling uncertainty or scientific validity assessed"
            ],
        }
    )
    + "\n"
)
