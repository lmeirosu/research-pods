"""Exhaustive conformance checks for a finite run-state abstraction."""

import argparse
import json
import sys
import tempfile
from itertools import product
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research_pods.pod.registry import Store

STATES = (
    "planned",
    "running",
    "active",
    "in_progress",
    "working",
    "complete",
    "completed",
    "failed",
    "cancelled",
    "stopped",
    "other",
)
CLOSED = {"complete", "completed", "failed", "cancelled", "stopped"}


def explore():
    checked = 0
    with tempfile.TemporaryDirectory(prefix="pod-storage-contract-") as temporary:
        root = Path(temporary)
        (root / "pod.json").write_text(
            '{"schema_version":1,"pod_id":"contract-fixture","agents":[]}'
        )
        store = Store(root)
        for first, second in product(STATES, repeat=2):
            name = f"case-{checked}"
            store.record({"kind": "run", "id": name, "data": {"state": first}})
            before, revision = store.entities()
            allowed = first not in CLOSED or second == first
            rejected = False
            try:
                store.record(
                    [
                        {
                            "kind": "event",
                            "id": name,
                            "data": {"summary": "Must roll back on rejection"},
                        },
                        {"kind": "run", "id": name, "data": {"state": second}},
                    ]
                )
            except ValueError:
                rejected = True
            after, new_revision = store.entities()
            checked += 1
            if rejected == allowed:
                return {
                    "status": "failed",
                    "checked": checked,
                    "counterexample": [first, second],
                    "violation": "terminal preservation",
                }
            if rejected and (before != after or revision != new_revision):
                return {
                    "status": "failed",
                    "checked": checked,
                    "counterexample": [first, second],
                    "violation": "rejected transaction changed records",
                }
    return {"status": "passed", "checked": checked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = explore()
    if result["status"] == "passed":
        with patch("research_pods.pod.registry.TERMINAL", set()):
            control = explore()
        result["mutation_control"] = control
        if control["status"] != "failed":
            result["status"] = "failed"
            result["error"] = "Terminal-preservation mutation was not detected"
    result["scope"] = {
        "method": "Exhaustive finite transition conformance and transaction rollback",
        "states": STATES,
        "transitions_per_trace": 1,
        "limits": "Run-state strings outside the listed representatives, concurrency, filesystem safety and scientific acceptance are not proven.",
    }
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
