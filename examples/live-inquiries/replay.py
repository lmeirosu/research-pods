#!/usr/bin/env python3
"""Execute two fixed tasks with authored explanations and an absent peer response."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from common import sha, write_json
from run import HERE, ROOT, canonical


def replay(destination):
    tasks = {}
    for task in ("controlled", "public"):
        review = HERE / (
            "CONTROLLED-EXPLANATION.md" if task == "controlled" else "PUBLIC-EXPLANATION.md"
        )
        target = destination / task
        commands = [
            [
                "prepare",
                "--task",
                task,
                "--mode",
                "authored",
                "--output",
                str(target),
                "--measurement",
                str(HERE / "MEASUREMENT.md"),
                "--note",
                str(review),
            ],
            ["run", "--output", str(target)],
            [
                "finalize",
                "--output",
                str(target),
                "--review",
                str(review),
                "--author",
                "Authored demonstration",
                "--review-author",
                "Authored explanation",
            ],
        ]
        for arguments in commands:
            completed = subprocess.run(
                [sys.executable, str(HERE / "run.py"), *arguments],
                capture_output=True,
                text=True,
                timeout=35,
            )
            with (destination / f"{task}-{arguments[0]}.log").open("x") as stream:
                stream.write(completed.stdout + completed.stderr)
            if completed.returncode:
                raise RuntimeError(
                    f"{task} {arguments[0]} failed; inspect its preserved log/receipts"
                )
        snapshot = json.loads((target / "snapshot.json").read_text())
        if snapshot["state"] != "sealed" or snapshot["completion"] != "incomplete":
            raise ValueError("Missing peer response was promoted to received")
        prepared = json.loads((target / "prepared.json").read_text())
        evidence = json.loads((target / "evidence.json").read_text())
        tasks[task] = {
            "run_id": evidence["run_id"],
            "result_sha256": evidence["result_sha256"],
            "snapshot_sha256": snapshot["manifest_sha256"],
            "framework_commit": prepared["framework_commit"],
            "framework_tracked_files_modified": prepared["framework_tracked_files_modified"],
            "authored_explanation": {"file": review.name, "sha256": sha(review)},
            "completion": snapshot["completion"],
            "peer_response": "pending",
        }
    return {
        "status": "completed",
        "mode": "authored numerical demonstration",
        "tasks": tasks,
        "scope": "Fresh local computations/checks and authored explanations. No peer response supplied.",
        "limits": [
            "Not a live inquiry or independent session reconstruction.",
            "No acquisition, paid model calls, population or collaboration-effect claim.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        destination = canonical(args.output)
        if destination == ROOT or (
            ROOT in destination.parents and ROOT / ".verification" not in destination.parents
        ):
            raise ValueError("Use a new external directory or a new .verification descendant")
        destination.mkdir(parents=True, exist_ok=False)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    started = time.monotonic()
    try:
        result = replay(destination)
    except Exception as exc:
        write_json(
            destination / "failure.json",
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "elapsed_seconds": time.monotonic() - started,
            },
        )
        print(f"Replay failed; evidence retained at {destination}: {exc}", file=sys.stderr)
        return 1
    result["elapsed_seconds"] = time.monotonic() - started
    write_json(destination / "summary.json", result)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
