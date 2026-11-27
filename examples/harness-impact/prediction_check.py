"""Output-shape control without an accuracy or unseen-target claim."""

import json
import math
import sys
from pathlib import Path

from predictor import predict

if __name__ == "__main__":
    ids = json.loads(Path(sys.argv[1]).read_text())
    predictions = predict(ids)
    passed = set(predictions) == set(ids) and all(
        type(v) in (int, float) and math.isfinite(v) for v in predictions.values()
    )
    Path(sys.argv[2], "check.json").write_text(
        json.dumps(
            {
                "status": "pass" if passed else "fail",
                "summary": "Prediction keys and finite numbers checked",
                "limitations": [
                    "No accuracy, target non-exposure, generalization or scientific validity is established."
                ],
            },
            indent=2,
        )
        + "\n"
    )
