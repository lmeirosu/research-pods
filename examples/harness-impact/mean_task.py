"""Two explicitly different descriptive estimators for the constructed probe."""

import json
import math
import sys
from pathlib import Path

WEIGHTING = "units"


def estimate(rows):
    if not rows or any(
        type(r["value"]) not in (int, float) or not math.isfinite(r["value"]) for r in rows
    ):
        raise ValueError("Expected nonempty finite constructed observations")
    if WEIGHTING == "rows":
        return math.fsum(r["value"] for r in rows) / len(rows)
    groups = {}
    for row in rows:
        groups.setdefault(row["unit"], []).append(row["value"])
    return math.fsum(math.fsum(v) / len(v) for v in groups.values()) / len(groups)


if __name__ == "__main__":
    from render import render

    rows = json.loads(Path(sys.argv[1]).read_text())
    result = {
        "value": estimate(rows),
        "units": "constructed outcome units",
        "n_rows": len(rows),
        "n_units": len({r["unit"] for r in rows}),
    }
    Path(sys.argv[2], "result.json").write_text(render(result))
