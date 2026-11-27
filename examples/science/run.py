#!/usr/bin/env python3
"""Run fixed exploratory task analyses into a fresh evidence directory."""

import argparse
import time
import traceback
from pathlib import Path

import checks
import diabetes
import paired
from common import contract, provenance, source_pins, write_json
from threadpoolctl import threadpool_limits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=["diabetes", "paired", "both"], default="both")
    parser.add_argument(
        "--checks-only",
        action="store_true",
        help="Run measurement checks without either research task",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New directory; existing outputs are never overwritten",
    )
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    before = provenance()
    write_json(output / "provenance.json", before)
    write_json(output / "measurement-contract.json", contract())
    outcomes = {}
    try:
        with threadpool_limits(limits=1):
            write_json(output / "known-checks.json", checks.run())
            selected = (
                []
                if args.checks_only
                else ["diabetes", "paired"]
                if args.task == "both"
                else [args.task]
            )
            for task in selected:
                task_started = time.monotonic()
                outcomes[task] = {
                    "result": {"diabetes": diabetes, "paired": paired}[task].run(output / task)
                }
                outcomes[task]["elapsed_seconds"] = time.monotonic() - task_started
                outcomes[task]["output_bytes"] = sum(
                    p.stat().st_size for p in (output / task).rglob("*") if p.is_file()
                )
                if (
                    outcomes[task]["elapsed_seconds"]
                    > contract()["bounds"]["minutes_per_task"] * 60
                ):
                    raise RuntimeError(f"{task} exceeded declared time bound")
                if (
                    outcomes[task]["output_bytes"]
                    > contract()["bounds"]["output_mib_per_task"] * 1024**2
                ):
                    raise RuntimeError(f"{task} exceeded declared output bound")
                if outcomes[task]["result"].get("status") == "validation_failed":
                    raise RuntimeError(f"{task} calibration failed; outputs preserved")
        after = source_pins()
        write_json(output / "source-pins-after.json", after)
        if after != before["sources"]:
            raise RuntimeError(
                "Analysis/core source changed during this run; results need a new pinned run"
            )
    except Exception as exc:
        write_json(
            output / "failure.json",
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "elapsed_seconds": time.monotonic() - started,
                "completed_tasks": outcomes,
            },
        )
        (output / "traceback.txt").write_text(traceback.format_exc())
        print(f"FAILED: evidence retained at {output}: {exc}")
        return 1
    write_json(
        output / "summary.json",
        {
            "status": "completed",
            "tasks": outcomes,
            "elapsed_seconds": time.monotonic() - started,
            "external_data_requests": 0,
            "paid_model_calls": 0,
            "bounds_scope": "Fixed work counts and post-run elapsed/size checks; not an execution sandbox or hard timeout",
            "scope": contract()["scope"],
        },
    )
    print(f"COMPLETED: {output}")
    for task, outcome in outcomes.items():
        print(f"{task}: {outcome['result']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
