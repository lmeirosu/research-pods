"""An editable task-specific computation; outputs stay in the supplied directory."""

import json
import math
import sys
from pathlib import Path


def mean(values):
    if (
        not isinstance(values, list)
        or not values
        or any(type(x) not in (int, float) or not math.isfinite(x) for x in values)
    ):
        raise ValueError("mean needs a nonempty list of finite numbers")
    result = math.fsum(values) / len(values)
    if not math.isfinite(result):
        raise ValueError("mean is not finite")
    return result


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    result = {
        "mean": mean(data),
        "count": len(data),
        "units": "fixture units",
        "limitations": ["No sampling inference: synthetic deterministic values"],
    }
    Path(sys.argv[2], "result.json").write_text(json.dumps(result, allow_nan=False) + "\n")
