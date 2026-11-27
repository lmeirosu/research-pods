"""Expose targets after writing predictions; a local ordering demonstration only."""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from predictor import predict

if __name__ == "__main__":
    ids_path, targets_path, output = map(Path, sys.argv[1:])
    ids = json.loads(ids_path.read_text())
    predictions = predict(ids)
    prediction_file = output / "predictions.json"
    prediction_file.write_text(json.dumps(predictions, sort_keys=True) + "\n")
    raw = targets_path.read_bytes()
    targets = json.loads(raw)
    (output / "target-access.json").write_text(
        json.dumps(
            {
                "actor": "prediction_task.py scoring step",
                "kind": "targets",
                "use": "evaluation",
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "stage": "Targets parsed after predictions.json was written in this process",
                "target_sha256": hashlib.sha256(raw).hexdigest(),
                "prediction_sha256": hashlib.sha256(prediction_file.read_bytes()).hexdigest(),
                "access_boundary": "procedural",
                "note": "Self-reported program order, not OS enforcement. Fixture authors know the labels and the framework copies declared files before execution.",
            },
            indent=2,
        )
        + "\n"
    )
    mae = sum(abs(predictions[i] - targets[i]) for i in ids) / len(ids)
    (output / "result.json").write_text(
        json.dumps(
            {
                "mae": mae,
                "n_cases": len(ids),
                "scope": "Authored known-label example; this is not a blind evaluation.",
            },
            indent=2,
        )
        + "\n"
    )
