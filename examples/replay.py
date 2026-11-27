"""Execute the exposed authored arithmetic and separate checker without model calls."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "research-workflow"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("all", "workflow"), nargs="?", default="all")
    parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="authored-workflow-") as temporary:
        result, checked = Path(temporary) / "result.json", Path(temporary) / "check.json"
        subprocess.run(
            [
                sys.executable,
                str(FIXTURE / "analyze.py"),
                "workflow",
                str(FIXTURE / "workflow-input.json"),
                str(result),
            ],
            check=True,
            timeout=10,
        )
        subprocess.run(
            [
                sys.executable,
                str(FIXTURE / "check.py"),
                "workflow",
                str(FIXTURE / "workflow-input.json"),
                str(result),
                str(checked),
            ],
            check=True,
            timeout=10,
        )
        print(
            json.dumps(
                {
                    "scope": "Authored local arithmetic; no peer review or scientific acceptance.",
                    "workflow": json.loads(result.read_text()),
                    "check": json.loads(checked.read_text()),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
