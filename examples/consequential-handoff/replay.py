#!/usr/bin/env python3
"""Execute an authored arithmetic and closure demonstration; no peer is simulated."""

import argparse
import sys
import traceback
from pathlib import Path

from run import HERE, INPUTS, ROOT, destination_path, prepare, sha, write
from stages import amend_data, capture, finalize, repair


def pins():
    paths = [HERE / name for name in INPUTS]
    paths += list((ROOT / "src/research_pods/harness").glob("*.py"))
    paths += [
        ROOT / "src/research_pods/pod/registry.py",
        ROOT / "src/research_pods/pod/closure.py",
        ROOT / "src/research_pods/pod/runner.py",
    ]
    return {str(p.relative_to(ROOT)): sha(p) for p in sorted(paths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = destination_path(args.output)
        output.mkdir(parents=True, exist_ok=False)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    before = pins()
    write(
        output / "replay-provenance.json",
        {
            "command": sys.argv,
            "sources": before,
            "scope": "Authored controls and explanations. No peer interaction, discovery or live waiting is claimed.",
        },
    )
    stage = "initial"
    try:
        prepare(output)
        stage = "repair"
        repair(output)
        stage = "incomplete-capture"
        capture(output)
        stage = "late-source"
        amend_data(output)
        stage = "amendment"
        result = finalize(output)
        if before != pins():
            raise ValueError("Example or relevant implementation source changed during replay")
        write(
            output / "replay-receipt.json",
            {
                "status": "passed",
                "source_pins_unchanged": True,
                "result": result,
                "scope": "Authored arithmetic and copied-snapshot checks; missing peer response remains pending.",
            },
        )
    except Exception as exc:
        write(
            output / "failure.json",
            {"status": "failed", "stage": stage, "message": str(exc), "type": type(exc).__name__},
        )
        (output / "traceback.txt").write_text(traceback.format_exc())
        print(f"FAILED at {stage}; retained {output}: {exc}")
        return 1
    print(f"Authored demonstration passed: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
