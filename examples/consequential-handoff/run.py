#!/usr/bin/env python3
"""Capture the seeded wrong-quantity result for an authored demonstration."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import traceback
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src")]
INPUTS = (
    "candidate.py",
    "check.py",
    "quantity_check.py",
    "data.json",
    "MEASUREMENT.md",
    "EXPLANATION.md",
    "run.py",
    "stages.py",
    "replay.py",
)


def write(path, value):
    with path.open("x") as stream:
        stream.write(json.dumps(value, indent=2, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def known_answer_check(pod, folder, candidate, data):
    """Run quantity_check.py as a separate process against exact candidate bytes."""
    work = pod / folder
    work.mkdir()
    (work / "candidate.py").write_bytes(candidate)
    (work / "quantity_check.py").write_bytes((HERE / "quantity_check.py").read_bytes())
    completed = subprocess.run(
        [sys.executable, "-B", str(work / "quantity_check.py"), str(data), str(work)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    (work / "process.log").write_text(
        f"returncode {completed.returncode}\n{completed.stdout}{completed.stderr}"
    )
    if completed.returncode:
        raise RuntimeError("Known-answer check process failed; see " + folder + "/process.log")
    observations = json.loads((work / "observations.json").read_text())
    return json.loads((work / "check.json").read_text())["status"], observations["known_answers"][
        0
    ]["actual"]


def destination_path(path):
    requested = path.absolute()
    if ".." in requested.parts or any(p.is_symlink() for p in (requested, *requested.parents)):
        raise ValueError("Use a canonical output path without symlinks or parent traversal")
    destination = requested.resolve()
    inside = destination == ROOT or ROOT in destination.parents
    if inside and ROOT / ".verification" not in destination.parents:
        raise ValueError("Use a new external output directory or a child of .verification")
    return destination


def prepare(destination):
    from research_pods.harness import create, run
    from research_pods.pod.registry import Store

    project, pod = destination / "project", destination / "pod"
    project.mkdir()
    initialized = subprocess.run(
        [
            sys.executable,
            "-m",
            "research_pods.cli",
            "pod",
            "init",
            str(pod),
            "--name",
            "consequential-handoff",
            "--no-dashboard",
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    (destination / "init.log").write_text(initialized.stdout + initialized.stderr)
    if initialized.returncode:
        raise RuntimeError("Pod initialization failed")
    for name in ["candidate.py", "check.py", "data.json", "MEASUREMENT.md"]:
        (project / name).write_bytes((HERE / name).read_bytes())
    spec = {
        "schema_version": 1,
        "id": "mae",
        "title": "Preserve a seeded quantity error for a consequential handoff",
        "science": {
            "question": "Does the candidate calculate the defined finite-record MAE and meet the stipulated threshold?",
            "unit": "One of two supplied prediction/target pairs.",
            "estimand": "Mean of absolute residuals; sum(abs(prediction-target))/2.",
            "outcomes": "MAE and whether it is at most the teaching threshold 2.",
            "exclusions": "No exclusions or imputation; reject invalid paired input.",
            "splits": "Not applicable: fixed authored finite records.",
            "intervention": "Not applicable: no empirical intervention; deliberate negative control.",
            "evaluation": "The seeded candidate is intentionally wrong; the structural preflight cannot establish its scientific validity.",
        },
        "files": [
            {"id": "task", "path": "candidate.py", "kind": "code"},
            {"id": "check", "path": "check.py", "kind": "code"},
            {"id": "data", "path": "data.json", "kind": "data"},
            {"id": "contract", "path": "MEASUREMENT.md", "kind": "contract"},
        ],
        "command": {"script": "task", "args": ["{file:data}", "{output}"]},
        "checks": [
            {
                "id": "structure",
                "script": "check",
                "args": ["{file:data}", "{output}"],
                "required": True,
                "scope": "Structural input/output check only; MAE correctness is deliberately not covered",
            }
        ],
        "environment": "Current Python 3.10+ and standard library.",
        "authority": "Bounded local synthetic teaching exercise only; no acquisition or spending authority granted.",
        "limitations": [
            "Known seeded error, not independently discovered failure or scientific acceptance."
        ],
    }
    write(destination / "initial-spec.json", spec)
    create(pod, spec, project)
    receipt = run(pod, "mae", 1, "initial")
    if receipt["status"] != "pass" or receipt["execution"] != "complete":
        raise RuntimeError("Initial negative-control process did not execute; preserve its receipt")
    result_path = pod / "runs/initial/outputs/result.json"
    result = json.loads(result_path.read_text())
    expected = Fraction(abs(1 - 4) + abs(7 - 3), 2)
    if result["value"] != 0.5 or expected != Fraction(7, 2):
        raise AssertionError("Seeded example differs from its prospective arithmetic contract")
    status, observed = known_answer_check(
        pod,
        "initial-quantity-check",
        (pod / "runs/initial/work/candidate.py").read_bytes(),
        pod / "runs/initial/work/data.json",
    )
    if status != "fail" or observed != 0.5:
        raise AssertionError("The separate known-answer check did not reject the seeded quantity")
    artifacts = {
        "source-s1": ("runs/initial/work/data.json", "source"),
        "code-initial": ("runs/initial/work/candidate.py", "source"),
        "measurement": ("runs/initial/work/MEASUREMENT.md", "source"),
        "result-initial": ("runs/initial/outputs/result.json", "result"),
        "interpretation-initial": ("runs/initial/outputs/interpretation.md", "interpretation"),
        "quantity-check-initial": ("initial-quantity-check/check.json", "result"),
        "quantity-observations-initial": ("initial-quantity-check/observations.json", "result"),
    }
    store = Store(pod)
    for identifier, (path, role) in artifacts.items():
        store.record(
            {
                "kind": "artifact",
                "id": identifier,
                "data": {"run_id": "initial", "path": path, "label": role},
            }
        )
    store.record(
        {
            "kind": "artifact",
            "id": "pending-source-note",
            "data": {
                "run_id": "initial",
                "path": "review/source-note.md",
                "state": "planned",
                "label": "Prescribed source amendment note; planned, not yet staged",
            },
        }
    )
    pins = {
        identifier: {"path": path, "sha256": sha(pod / path), "role": role}
        for identifier, (path, role) in artifacts.items()
    }
    write(
        destination / "initial-evidence.json",
        {
            "status": "initial-negative-control-captured",
            "pod": str(pod),
            "harness_revision": 1,
            "run_id": "initial",
            "artifact_pins": pins,
            "observed_candidate": 0.5,
            "independently_defined_mae": 3.5,
            "scientific_quantity_check": status,
            "peer_response": "pending",
            "late_source_amendment": "not staged",
            "closure": "not attempted",
        },
    )
    return {
        "candidate": result["value"],
        "expected": float(expected),
        "quantity_check": status,
        "pod": str(pod),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        destination = destination_path(args.output)
        destination.mkdir(parents=True, exist_ok=False)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    write(
        destination / "provenance.json",
        {
            "command": sys.argv,
            "python": sys.version,
            "source_pins": {name: sha(HERE / name) for name in INPUTS},
            "scope": "Capture initial evidence only. No peer exchange or closure is simulated.",
        },
    )
    try:
        result = prepare(destination)
    except Exception as exc:
        write(
            destination / "failure.json",
            {"status": "failed", "message": str(exc), "type": type(exc).__name__},
        )
        (destination / "traceback.txt").write_text(traceback.format_exc())
        print(f"FAILED: {destination}: {exc}")
        return 1
    print(json.dumps(result, indent=2))
    print(f"Initial evidence retained: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
