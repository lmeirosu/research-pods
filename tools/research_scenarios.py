"""Actual local computations over exposed authored inputs, without peer claims."""

import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/research-workflow"
AUTHOR = "Authored demonstration"
INPUTS = (
    "measurement.md",
    "workflow-input.json",
    "analyze.py",
    "check.py",
    "audit_replay.py",
    "reading-source.md",
)


def record(pod, cli, action, payload):
    path = pod / "contribution.json"
    path.write_text(json.dumps(payload))
    revision = json.loads(cli("pod_research.py", "show", pod, "--compact"))["revision"]
    return json.loads(cli("pod_research.py", action, pod, "--file", path, "--at", str(revision)))[
        "record"
    ]


def start(pod, cli):
    cli("pod_status.py", "init", pod, "--name", "authored-research-workflow", "--no-dashboard")
    for name in INPUTS:
        (pod / name).write_bytes((FIXTURE / name).read_bytes())
    proposal = json.loads((FIXTURE / "direction.json").read_text())
    proposal["question_key"] = "context-requirement"
    record(pod, cli, "direction", proposal)
    cli(
        "pod_dashboard.py",
        "run",
        pod,
        "--id",
        "workflow-computation",
        "--goal",
        proposal["question"],
        "--",
        sys.executable,
        pod / "analyze.py",
        "workflow",
        pod / "workflow-input.json",
        pod / "result.json",
    )
    result = json.loads((pod / "result.json").read_text())
    assert result["criterion_met"] is False
    artifact = pod / "artifact-input.json"
    artifact.write_text(
        json.dumps(
            {
                "kind": "artifact",
                "id": "workflow-result",
                "data": {
                    "run_id": "workflow-computation",
                    "path": "result.json",
                    "label": "Authored context errors",
                },
            }
        )
    )
    cli("pod_dashboard.py", "record", pod, "--file", artifact)
    record(
        pod,
        cli,
        "choose",
        {
            "direction_id": "d1",
            "option_id": "narrow",
            "author": AUTHOR,
            "reason": "Target-context benefit 0.5 misses the unchanged criterion 2.",
            "dissent": "These four authored units do not identify the error mechanism or a practical requirement.",
        },
    )
    return proposal, result


def file_source(pod, cli, path, role, direction="d1", run_id=None):
    pin = {
        "kind": "file",
        "path": path,
        "expected_sha256": hashlib.sha256((pod / path).read_bytes()).hexdigest(),
    }
    if run_id:
        pin["run_id"] = run_id
    return record(
        pod,
        cli,
        "source",
        {"direction_id": direction, "role": role, "author": AUTHOR, "source": pin},
    )


def artifact_source(pod, cli, artifact_id, run_id, role):
    return record(
        pod,
        cli,
        "source",
        {
            "direction_id": "d1",
            "role": role,
            "author": AUTHOR,
            "source": {"kind": "artifact", "artifact_id": artifact_id, "run_id": run_id},
        },
    )


def lineage(pod, cli, proposal):
    measurement = file_source(
        pod, cli, "measurement.md", "measurement", run_id="workflow-computation"
    )
    observation = artifact_source(
        pod, cli, "workflow-result", "workflow-computation", "observation"
    )
    inputs = file_source(
        pod, cli, "workflow-input.json", "observation", run_id="workflow-computation"
    )
    receipt = artifact_source(
        pod, cli, "workflow-computation-receipt", "workflow-computation", "protocol"
    )
    finding = record(
        pod,
        cli,
        "finding",
        {
            "direction_id": "d1",
            "author": AUTHOR,
            "status": "interpreted",
            "claim": "Target-context MAE benefit 0.5 misses the fixed criterion 2.",
            "rival": "The finite table does not identify why the target errors differ or establish practical suitability.",
            "limits": "Authored arithmetic on four exposed units; no population, causal or peer-review claim.",
            "measurement_ids": [measurement["id"]],
            "observation_ids": [observation["id"], inputs["id"]],
            "missing_inputs": [],
        },
    )
    next_question = deepcopy(proposal)
    next_question.update(
        parent_direction_id="d1",
        relation="refinement",
        question="What candidate change would address the target-context error under the same requirement?",
        trigger="The target requirement failed; preserve it while identifying a narrower next question.",
    )
    direction = record(pod, cli, "direction", next_question)
    state = json.loads(cli("pod_research.py", "show", pod))
    assert state["choice"] is None
    assert state["findings"][0]["direction_id"] == "d1"
    record(
        pod,
        cli,
        "choose",
        {
            "direction_id": direction["id"],
            "option_id": "narrow",
            "author": AUTHOR,
            "reason": "The result motivates a narrower question without answering it.",
            "dissent": "No cause or new execution authority follows from this authored comparison.",
        },
    )
    return {
        "measurement": measurement["id"],
        "observation": observation["id"],
        "input": inputs["id"],
        "receipt": receipt["id"],
        "finding": finding["id"],
        "direction": direction["id"],
    }


def audit_request(pod, cli, lineage_ids):
    request = record(
        pod,
        cli,
        "audit",
        {
            "finding_id": lineage_ids["finding"],
            "source_ids": [
                lineage_ids[key] for key in ("measurement", "input", "observation", "receipt")
            ],
            "author": AUTHOR,
            "check": "Do exact context MAEs and benefits support the fixed target-failure finding?",
            "bound": "Four pinned inputs, at most 1 MiB; one separate exact arithmetic check.",
            "exclusions": "Error mechanism, practical adequacy, population inference and peer judgment.",
        },
    )
    brief = json.loads(cli("pod_research.py", "audit-brief", pod, "--request", request["id"]))
    for source in brief["sources"]:
        health = source["health"]
        assert health["state"] == "matching"
        assert health["receipt"] and health["receipt"]["state"] == "complete"
        assert health["timing"] == "after_run"
    (pod / "audit-brief.json").write_text(json.dumps(brief, indent=2))
    return request


def audit(pod, cli, lineage_ids):
    request = audit_request(pod, cli, lineage_ids)
    cli(
        "pod_dashboard.py",
        "run",
        pod,
        "--id",
        "audit-replay",
        "--goal",
        request["check"],
        "--",
        sys.executable,
        pod / "audit_replay.py",
        pod,
    )
    output = json.loads((pod / "runs/audit-replay/runner.log").read_text())
    assert output["failure_finding_supported_arithmetically"] is True
    source = artifact_source(pod, cli, "audit-replay-log", "audit-replay", "interpretation")
    for name in ("audit_replay.py", "check.py"):
        file_source(pod, cli, name, "protocol", run_id="audit-replay")
    result = record(
        pod,
        cli,
        "audit-result",
        {
            "request_id": request["id"],
            "author": AUTHOR,
            "answer": "Exact arithmetic supports the target-context failure in these authored rows.",
            "conclusion": "supported_within_scope",
            "coverage": "complete",
            "coverage_note": "Four pinned inputs read; arithmetic checked separately; canonical receipt checked through lineage.",
            "inspected_sources": [
                {
                    "source_id": row["source_id"],
                    "mode": "content",
                    "observed_sha256": row["observed_sha256"],
                }
                for row in output["input_receipts"]
            ],
            "method": "Automated authored arithmetic and existing lineage receipt validation; no received peer review.",
            "bound_status": "within",
            "limitations": "Error mechanism and practical adequacy remain unknown. Shared authored inputs are not independent scientific evidence.",
            "report_source_id": source["id"],
        },
    )
    return {"request_id": request["id"], "result_id": result["id"], "output": output}


def memory(pod, cli, lineage_ids, audit_ids):
    operational = record(
        pod,
        cli,
        "memory",
        {
            "kind": "operational",
            "direction_id": "d1",
            "statement": "The local computation completed and the separate arithmetic check passed.",
            "context": "This Python runtime and the pinned workflow-computation episode; receipt supplies actual time.",
            "basis_refs": [{"kind": "source", "id": lineage_ids["receipt"]}],
            "missing_basis": [],
            "uncertainty": "This is historical execution, not current capability or scientific acceptance.",
            "revise_when": "Recheck after runtime, code or input changes; inspect actual receipts first.",
            "author": AUTHOR,
            "relations": [],
        },
    )
    scientific = record(
        pod,
        cli,
        "memory",
        {
            "kind": "scientific",
            "direction_id": "d1",
            "statement": "The target-context requirement remains unmet in the authored comparison.",
            "context": "Four exposed units, equally weighted within each named context; criterion 2.",
            "basis_refs": [
                {"kind": "finding", "id": lineage_ids["finding"]},
                {"kind": "audit_result", "id": audit_ids["result_id"]},
            ],
            "missing_basis": [],
            "uncertainty": "The cause of different errors remains unresolved.",
            "revise_when": "A new explicitly versioned candidate or requirement changes the comparison.",
            "author": AUTHOR,
            "relations": [],
        },
    )
    together = json.loads(cli("pod_research.py", "memory-query", pod, "--question", "d1"))
    separate = {
        kind: json.loads(
            cli("pod_research.py", "memory-query", pod, "--question", "d1", "--kind", kind)
        )
        for kind in ("scientific", "operational")
    }
    assert together["returned_count"] == 2 and all(
        value["returned_count"] == 1 for value in separate.values()
    )
    return {
        "operational_id": operational["id"],
        "scientific_id": scientific["id"],
        "queries": separate,
    }


def reading(pod, cli, proposal, lineage_ids):
    direction = deepcopy(proposal)
    direction.update(
        question_key="context-reporting",
        parent_direction_id=lineage_ids["direction"],
        relation="branch",
        question="Should the next report pool contexts or preserve each requirement?",
        trigger="Authored reading-to-decision scenario; no measured contributor belief update.",
    )
    scope = "Reporting choice for these authored rows; no new computation or execution authority."
    direction["options"] = [
        {
            "id": "pool",
            "kind": "continue",
            "proposal": "Report one pooled benefit.",
            "rival": "With no specified target mixture, a pooled average answers a different question.",
            "observation": "Compare the pooled and context-specific benefits on the same units.",
            "favorable": "A declared mixture makes one pooled requirement the question.",
            "adverse": "The pooled number hides the failed target-context requirement.",
            "ambiguous": "The reporting purpose does not determine any mixture.",
            "scope": scope,
        },
        {
            "id": "separate",
            "kind": "alternative",
            "proposal": "Report the two context requirements separately.",
            "rival": "Two units per context cannot describe variability, so separate figures may look more certain than they are.",
            "observation": "Each context keeps its denominator, both MAEs and its benefit.",
            "favorable": "The report shows which declared requirement fails.",
            "adverse": "A later declared mixture makes a pooled requirement the actual question.",
            "ambiguous": "The source text alone does not settle what readers need.",
            "scope": scope,
        },
    ]
    target = record(pod, cli, "direction", direction)
    prior = record(
        pod,
        cli,
        "choose",
        {
            "direction_id": target["id"],
            "option_id": "pool",
            "author": AUTHOR,
            "reason": "Exposed constructed starting position for this fixture.",
            "dissent": "No target mixture was specified.",
        },
    )
    source = file_source(pod, cli, "reading-source.md", "protocol", target["id"])
    chosen = record(
        pod,
        cli,
        "choose",
        {
            "direction_id": target["id"],
            "option_id": "separate",
            "author": AUTHOR,
            "reason": "The source distinguishes separate requirements from a pooled quantity.",
            "dissent": "The teaching text does not identify the cause of candidate errors.",
        },
    )
    item = record(
        pod,
        cli,
        "reading",
        {
            "direction_id": target["id"],
            "source_id": source["id"],
            "citation": "Authored source for a reading-to-decision example",
            "version": "1",
            "locator": "Context-specific requirements",
            "access": "selected_sections",
            "premise": "Can a pooled benefit satisfy two separate requirements?",
            "prior_position": "The authored initial choice pooled contexts without a specified mixture.",
            "source_claim": "Success in one context does not satisfy a separate requirement in the other.",
            "interpretation": "Preserve both denominators and requirements in the next report.",
            "limits": "Authored source and consequence, not a measured belief update or received peer response.",
            "outcome": "change",
            "prior_ref": {"kind": "choice", "id": prior["id"]},
            "consequence_ref": {"kind": "choice", "id": chosen["id"]},
            "reason": "The later explicit choice replaces the constructed pooled-reporting choice.",
            "author": AUTHOR,
        },
    )
    state = json.loads(cli("pod_research.py", "show", pod))
    assert state["choice"]["id"] == chosen["id"] and state["readings"][0]["id"] == item["id"]
    return {
        "reading_id": item["id"],
        "source_id": source["id"],
        "prior_choice_id": prior["id"],
        "choice_id": chosen["id"],
        "direction_id": target["id"],
    }
