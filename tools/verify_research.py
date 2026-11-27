"""Exercise research coordination with actual local computations on authored inputs."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import research_scenarios

from research_pods.research import ledger as research
from research_pods.web import server as server

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_FILES = (
    "pod.json",
    "RESEARCH.json",
    *research_scenarios.INPUTS,
    "result.json",
    "audit-brief.json",
    "runs/workflow-computation/runner.log",
    "runs/workflow-computation/runner-receipt.json",
    "runs/audit-replay/runner.log",
    "runs/audit-replay/runner-receipt.json",
)


def exercise(pod, output, browser=False):
    def cli(tool, *args):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / tool), *map(str, args)],
            capture_output=True,
            text=True,
            check=True,
            timeout=40,
        )
        return result.stdout

    proposal, result = research_scenarios.start(pod, cli)
    lineage = research_scenarios.lineage(pod, cli, proposal)
    audit = research_scenarios.audit(pod, cli, lineage)
    memory = research_scenarios.memory(pod, cli, lineage, audit)
    reading = research_scenarios.reading(pod, cli, proposal, lineage)
    info = server.launch(pod)
    try:
        response = server.request(info, "/api/research")
        assert response["choice"]["id"] == reading["choice_id"]
        if browser:
            try:
                check = subprocess.run(
                    [
                        "node",
                        str(ROOT / "verification/research-browser.mjs"),
                        info["url"],
                        str(output.parent / "research-browser"),
                    ],
                    timeout=45,
                )
            except subprocess.TimeoutExpired:
                raise RuntimeError(
                    "Research browser check timed out; launch credential omitted."
                ) from None
            if check.returncode:
                raise RuntimeError("Research browser check failed; see preceding diagnostics.")
        saved = research.load(pod)
        report = {
            "status": "passed",
            "scope": "Authored software workflow with actual local receipts; no model calls, peer judgment or scientific efficacy estimate.",
            "research": saved,
            "lineage_exercise": lineage,
            "audit_exercise": audit,
            "memory_exercise": memory,
            "reading_exercise": reading,
            "replay": result,
            "runner_receipt": json.loads(
                (pod / "runs/workflow-computation/runner-receipt.json").read_text()
            ),
            "observation_source_sha256": hashlib.sha256(
                (research_scenarios.FIXTURE / "workflow-input.json").read_bytes()
            ).hexdigest(),
            "method_sources": {
                str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in tuple(
                    research_scenarios.FIXTURE / name for name in research_scenarios.INPUTS
                )
            },
        }
        return report
    finally:
        primary_failure = sys.exc_info()[0] is not None
        try:
            stopped = server.stop(pod)["stopped"]
        except Exception:
            stopped = False
        if not stopped and not primary_failure:
            raise RuntimeError("Viewer shutdown unconfirmed; retained workspace needs inspection.")


def verify(output, browser=False):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError("Use a new verification output path")
    evidence = output.parent / (output.stem + "-evidence")
    evidence.mkdir(exist_ok=False)
    with output.open("x") as stream:
        stream.write('{"status":"running"}\n')
    folder = Path(tempfile.mkdtemp(prefix="pod-research-check-")).resolve()
    pod = folder / "pod"
    report = {
        "status": "failed",
        "scope": "Software workflow over authored inputs; no model experiment or supplied peer review.",
    }
    try:
        report = exercise(pod, output, browser)
    except Exception as exc:
        report.update(error_type=type(exc).__name__, recovery_workspace=str(folder))
        raise
    finally:
        primary_failure = sys.exc_info()[0] is not None
        copy_error = None
        try:
            for relative in EVIDENCE_FILES:
                source = pod / relative
                if source.is_file():
                    target = evidence / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
        except OSError as exc:
            copy_error = type(exc).__name__
            report.update(
                status="failed", evidence_copy_error=copy_error, recovery_workspace=str(folder)
            )
        report["preserved_evidence"] = evidence.name
        output.write_text(json.dumps(report, indent=2) + "\n")
        if report["status"] == "passed":
            shutil.rmtree(folder)
        if copy_error and not primary_failure:
            raise RuntimeError("Evidence copy failed; inspect the retained recovery workspace.")
    print("Research workflow passed:", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", action="store_true")
    arguments = parser.parse_args()
    verify(arguments.output, arguments.browser)
