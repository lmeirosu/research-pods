"""Deliberately limited structural preflight for the seeded negative control."""

import json
import math
import sys
from pathlib import Path

from candidate import measure

if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    value = measure(data)
    Path(sys.argv[2], "check.json").write_text(
        json.dumps(
            {
                "status": "pass" if math.isfinite(value) else "fail",
                "summary": "Input validation and finite candidate output only",
                "limitations": [
                    "This weak preflight does not check the MAE definition. The initial implementation is a seeded negative control."
                ],
            },
            indent=2,
        )
        + "\n"
    )
