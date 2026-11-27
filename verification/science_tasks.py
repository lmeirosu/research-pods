"""Exercise task construction and explicit adaptations on two scientific questions."""

import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from research_pods.harness import create, revise, run


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def exercise(output):
    output.mkdir(parents=True, exist_ok=False)
    project = output / "project"
    project.mkdir()
    paths = [
        ROOT / "src/research_pods/__init__.py",
        *sorted((ROOT / "src/research_pods/science").glob("*.py")),
        *sorted((ROOT / "examples/science").glob("*.py")),
        ROOT / "examples/science/contracts.json",
        ROOT / "environments/science/requirements.txt",
        ROOT / "verification/science_adapter.py",
    ]
    files = []
    for i, source in enumerate(paths):
        rel = source.relative_to(ROOT)
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        kind = (
            "code"
            if source.suffix == ".py"
            else "environment"
            if source.name == "requirements.txt"
            else "contract"
        )
        files.append(
            {
                "id": "adapter" if source.name == "science_adapter.py" else f"f{i}",
                "path": str(rel),
                "kind": kind,
            }
        )
    summaries = {}
    for task in ("diabetes", "paired"):
        pod = output / task
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/pod_status.py"),
                "init",
                str(pod),
                "--name",
                task,
                "--no-dashboard",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        science = {
            "question": "Do additional baseline measurements improve held-out progression prediction?"
            if task == "diabetes"
            else "What is the mean condition difference across independent units with unequal repeats?",
            "unit": "One patient"
            if task == "diabetes"
            else "One independently generated unit, not one technical repeat",
            "estimand": "Paired prediction-loss reduction, conditional on the fixed models and split"
            if task == "diabetes"
            else "Population unit-weighted mean after-minus-before difference",
            "outcomes": "Predeclared errors and uncertainty in examples/science/contracts.json",
            "exclusions": "No automatic deletion; missing/invalid outcomes fail",
            "splits": "Fixed development/evaluation IDs or generator seeds in the pinned contract",
            "intervention": "Not applicable: retrospective prediction"
            if task == "diabetes"
            else "Paired controlled synthetic conditions; population truth specified by generator",
            "evaluation": "Exploratory planned evaluation, accessible to the same user; not a blinded or external holdout",
        }
        spec = {
            "schema_version": 1,
            "id": task,
            "title": f"{task}: task-built scientific analysis",
            "science": science,
            "files": files,
            "command": {"script": "adapter", "args": ["task", task, "{output}"]},
            "checks": [
                {
                    "id": "measurement",
                    "script": None if task == "diabetes" else "adapter",
                    "args": ["raw-pairs" if task == "paired" else "checks", task, "{output}"],
                    "required": True,
                    "scope": "Known-answer and design-specific measurement verification",
                }
            ],
            "environment": "Pinned optional scientific environment; no network or model calls",
            "authority": "Authorized bounded local example analyses. This description grants no authority.",
            "limitations": [
                "Two prescribed adaptation scenarios, not evidence of autonomous discovery or better research productivity",
                "Library data and environment are identified by metadata and saved output hashes, not protected OS isolation",
            ],
        }
        v1 = create(pod, spec, project)
        initial = run(pod, task, 1, "initial")
        expected = "not-assessed" if task == "diabetes" else "fail"
        if initial["status"] != expected or initial["execution"] != "blocked":
            raise AssertionError("Initial invalid/unassessed harness executed")
        old_digest = hashlib.sha256(
            (pod / "runs/initial/harness-receipt.json").read_bytes()
        ).hexdigest()
        changed = copy.deepcopy(spec)
        changed["checks"][0].update(script="adapter", args=["checks", task, "{output}"])
        changes = ["operational"]
        if task == "paired":
            changed["science"]["estimand"] += "; aggregate repeats within unit before inference"
            changes.append("scientific")
            try:
                revise(
                    pod,
                    task,
                    1,
                    changed,
                    project,
                    reason="Incorrectly label changed aggregation as only operational",
                    change=["operational"],
                )
            except ValueError as exc:
                write(pod / "rejected-revision.json", {"rejected": True, "reason": str(exc)})
            else:
                raise AssertionError("Scientific adaptation was silently relabelled")
        v2 = revise(
            pod,
            task,
            1,
            changed,
            project,
            reason="Add missing measurement checks"
            if task == "diabetes"
            else "Use verified independent-unit aggregation instead of raw repeats",
            change=changes,
        )
        result = run(pod, task, 2, "adapted")
        if result["status"] != "pass" or result["execution"] != "complete":
            raise AssertionError(f"{task}: {result['limitations']}")
        if (
            old_digest
            != hashlib.sha256((pod / "runs/initial/harness-receipt.json").read_bytes()).hexdigest()
        ):
            raise AssertionError("Prior evidence changed")
        analysis = pod / "runs/adapted/outputs/analysis"
        task_summary = json.loads((analysis / "summary.json").read_text())
        summaries[task] = {
            "initial": initial["status"],
            "adapted": result["status"],
            "revisions": [v1, v2],
            "original_evidence_preserved": True,
            "task_results": task_summary["tasks"][task]["result"],
            "harness_receipt": str((pod / "runs/adapted/harness-receipt.json").relative_to(output)),
        }
    report = {
        "status": "passed",
        "tasks": summaries,
        "scope": "Two locally executed task analyses and prescribed harness adaptations; no productivity or scientific-certification claim",
    }
    write(output / "summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = exercise(args.output.resolve())
    print(json.dumps(result, indent=2))
