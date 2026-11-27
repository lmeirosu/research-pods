"""Validate optional scientific adapters and two task-built harnesses; no network."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def call(command, log, timeout=120):
    with log.open("w") as f:
        result = subprocess.run(
            command,
            cwd=ROOT,
            stdout=f,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
    if result.returncode:
        raise ValueError(f"Check failed ({result.returncode}); inspect {log}")


def verify(output):
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    result = {
        "status": "failed",
        "checks": {},
        "scope": "Scientific adapters, controlled calibration, fixed public-data analysis and prescribed harness adaptations; not scientific certification",
    }
    try:
        dependencies = {}
        for line in (ROOT / "environments/science/requirements.txt").read_text().splitlines():
            if not line or line.startswith("#"):
                continue
            name, expected = line.split("==")
            actual = version(name)
            if actual != expected:
                raise ValueError(
                    f"{name}: expected validated {expected}, found {actual}; revalidate a new environment explicitly"
                )
            dependencies[name] = actual
        result["dependencies"] = dependencies
        call(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests/science", "-v"],
            output / "tests.log",
        )
        result["checks"]["unit_and_adverse"] = "passed"
        call(
            [sys.executable, "verification/science_tasks.py", "--output", str(output / "tasks")],
            output / "tasks.log",
        )
        result["checks"]["two_dynamic_tasks"] = "passed"
        taskdir = output / "tasks"
        combined = output / "combined"
        combined.mkdir()
        for name in ("diabetes", "paired"):
            source = taskdir / name / "runs/adapted/outputs/analysis"
            shutil.copytree(source / name, combined / name)
            if name == "diabetes":
                shutil.copyfile(
                    source / "measurement-contract.json", combined / "measurement-contract.json"
                )
        call(
            [
                sys.executable,
                "examples/science/verify_saved.py",
                "--run",
                str(combined),
                "--output",
                str(output / "scalar-verification"),
            ],
            output / "scalar.log",
        )
        result["checks"]["separate_scalar_verification"] = "passed"
        result["task_results"] = json.loads((taskdir / "summary.json").read_text())
        result["status"] = "passed"
    except (ValueError, OSError, PackageNotFoundError, subprocess.TimeoutExpired) as exc:
        result["error"] = str(exc)
    result["seconds"] = round(time.monotonic() - started, 3)
    (output / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(
        json.dumps(
            {
                "status": result["status"],
                "report": str(output / "report.json"),
                "checks": result["checks"],
                "error": result.get("error"),
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.output:
        raise SystemExit(verify(args.output.resolve()))
    with tempfile.TemporaryDirectory(prefix="research-pods-science-") as temporary:
        raise SystemExit(verify(Path(temporary).resolve() / "verification"))
