"""Four explicit steps for this MAE example, using existing harness/Store APIs."""

import json

from run import HERE, known_answer_check, sha, write

from research_pods.harness import load, revise, run
from research_pods.pod.closure import closure_view, seal_work
from research_pods.pod.registry import Store


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def artifact(store, run_id, identifier, path, role):
    store.record(
        {
            "kind": "artifact",
            "id": identifier,
            "data": {"run_id": run_id, "path": path, "label": role},
        }
    )
    return {"artifact_id": identifier, "expected_sha256": sha(store.root / path), "role": role}


def copy_note(store, source, name, run_id, identifier):
    raw = source.read_bytes()
    path = store.root / "review" / name
    path.parent.mkdir(exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
    return artifact(store, run_id, identifier, str(path.relative_to(store.root)), "interpretation")


def initial_intact(attempt):
    evidence = json.loads((attempt / "initial-evidence.json").read_text())
    for item in evidence["artifact_pins"].values():
        require(sha(attempt / "pod" / item["path"]) == item["sha256"], "Initial evidence changed")
    return evidence


def repair(attempt):
    initial = initial_intact(attempt)
    pod, project = attempt / "pod", attempt / "project"
    source = project / "candidate.py"
    text = source.read_text()
    old = "return abs(math.fsum(errors) / len(errors))"
    require(text.count(old) == 1, "Expected untouched seeded candidate")
    text = text.replace(old, "return math.fsum(abs(error) for error in errors) / len(errors)")
    text = text.replace("Initial candidate interpretation", "Corrected MAE interpretation")
    text = text.replace(
        "unreviewed authored candidate", "corrected constructed MAE; source provenance pending"
    )
    source.write_text(text)
    (project / "check.py").write_bytes((HERE / "quantity_check.py").read_bytes())
    spec = load(pod, "mae", 1)["spec"]
    spec["science"]["evaluation"] = (
        "Authored MAE correction protected by original and cancellation known answers; prescribed source amendment and peer readback remain pending."
    )
    spec["checks"][0]["scope"] = (
        "Original MAE 3.5, cancellation MAE 3, threshold and retained input checks"
    )
    revise(
        pod,
        "mae",
        1,
        spec,
        project,
        reason="Authored correction: absolute residuals before averaging",
        change=["operational", "scientific"],
    )
    receipt = run(pod, "mae", 2, "corrected")
    result = json.loads((pod / "runs/corrected/outputs/result.json").read_text())
    require(
        receipt["status"] == "pass"
        and result["value"] == 3.5
        and result["meets_stipulated_threshold"] is False,
        "Authored repair did not produce its defined consequence",
    )
    require(
        result["input_sha256"] == initial["artifact_pins"]["source-s1"]["sha256"],
        "Correction silently changed its input",
    )
    corrected_code = (pod / "runs/corrected/work/candidate.py").read_bytes()
    divide_by_n = b"math.fsum(abs(error) for error in errors) / len(errors)"
    require(corrected_code.count(divide_by_n) == 1, "Expected one corrected finite-list mean")
    challenge = corrected_code.replace(
        divide_by_n, b"math.fsum(abs(error) for error in errors) / (len(errors) - 1)"
    )
    status, observed = known_answer_check(
        pod, "challenge-n-minus-1", challenge, pod / "runs/corrected/work/data.json"
    )
    require(
        status == "fail" and observed == 7.0,
        "The separate check did not reject the n-1 denominator",
    )
    store = Store(pod)
    refs = [
        {"artifact_id": key, "expected_sha256": item["sha256"], "role": item["role"]}
        for key, item in initial["artifact_pins"].items()
    ]
    for identifier, path, role in [
        ("code-corrected", "runs/corrected/work/candidate.py", "source"),
        ("check-corrected", "runs/corrected/checks/structure/observations.json", "result"),
        ("result-corrected", "runs/corrected/outputs/result.json", "result"),
        ("interpretation-corrected", "runs/corrected/outputs/interpretation.md", "interpretation"),
        ("challenge-code", "challenge-n-minus-1/candidate.py", "source"),
        ("challenge-check", "challenge-n-minus-1/check.json", "result"),
        ("challenge-observations", "challenge-n-minus-1/observations.json", "result"),
    ]:
        refs.append(artifact(store, "corrected", identifier, path, role))
    refs.append(
        copy_note(
            store,
            HERE / "EXPLANATION.md",
            "authored-explanation.md",
            "corrected",
            "authored-explanation",
        )
    )
    review = pod / "review/corrected-review.md"
    review.write_text(
        "# Corrected quantity and pending contribution\n\n"
        "This is an authored demonstration; no peer exchange is represented. "
        "The correction runs in mae v2: result-corrected is 3.5 on source-s1, above threshold 2. "
        "The original wrong quantity 0.5 and its failed known-answer check remain preserved. "
        "check-corrected protects original/cancellation values 3.5/3.\n\n"
        "The authored n-1 challenge was executed separately: challenge-check reports 7 and fails, "
        "because finite-list MAE divides by the number of pairs. The code keeps division by n. "
        "The explanation supplies a reason, not an invented response from a collaborator. "
        "The prescribed source amendment has not been staged; no peer readback has been supplied.\n"
    )
    refs.append(
        artifact(
            store, "corrected", "review-corrected", "review/corrected-review.md", "interpretation"
        )
    )
    outcome = {
        "status": "corrected",
        "mode": "authored",
        "harness_revision": 2,
        "run_id": "corrected",
        "value": 3.5,
        "threshold_met": False,
        "harmful_denominator": {"value": observed, "known_answer_check": status},
        "artifacts": refs,
        "final_peer_readback": "pending",
        "source_writer": "pending",
    }
    initial_intact(attempt)
    write(attempt / "corrected-evidence.json", outcome)
    return outcome


def capture(attempt):
    corrected = json.loads((attempt / "corrected-evidence.json").read_text())
    store = Store(attempt / "pod")
    require(
        not (store.root / "review/source-note.md").exists(),
        "Late contribution was staged before the incomplete capture",
    )
    contributions = [
        {
            "owner": "Authored demonstration",
            "state": "received",
            "artifact_ids": ["authored-explanation", "review-corrected"],
            "note": "Fixture explanation and executed correction; not an independent peer response.",
        },
        {
            "owner": "Peer slot in authored fixture",
            "state": "pending",
            "artifact_ids": [],
            "note": "No actual peer assigned or response supplied; this is a teaching dependency.",
        },
        {
            "owner": "Prescribed source amendment",
            "state": "pending",
            "artifact_ids": ["pending-source-note"],
            "note": "New synthetic source has deliberately not been staged yet.",
        },
    ]
    payload = {
        "run_id": "corrected",
        "title": "Corrected MAE with two declared contributions pending",
        "author": "Authored demonstration",
        "review_artifact_id": "review-corrected",
        "artifacts": corrected["artifacts"],
        "contributions": contributions,
        "amends": None,
        "limitations": [
            "Incomplete declared work, not scientific acceptance or writer inactivity.",
            "Task-specific input hashes and known answers check the example's coherence; closure software checks copies.",
            "Authored controls, not current peer interaction or independent discovery.",
        ],
    }
    write(attempt / "incomplete-request.json", payload)
    view = seal_work(store, "incomplete-01", payload)
    require(
        view["state"] == "sealed" and view["completion"] == "incomplete",
        "Pending contributors disappeared at closure",
    )
    write(attempt / "incomplete-snapshot.json", view)
    return {
        "id": view["id"],
        "state": view["state"],
        "completion": view["completion"],
        "manifest_sha256": view["manifest_sha256"],
    }


def amend_data(attempt):
    pod, project = attempt / "pod", attempt / "project"
    store = Store(pod)
    original = closure_view(store, "incomplete-01")
    require(
        original["state"] == "sealed" and original["completion"] == "incomplete",
        "An actual incomplete snapshot must precede late data",
    )
    saved = json.loads((attempt / "incomplete-snapshot.json").read_text())
    require(original["manifest_sha256"] == saved["manifest_sha256"], "Incomplete snapshot changed")
    data = json.loads((project / "data.json").read_text())
    require(
        data["source_version"] == "s1" and data["targets"] == [4, 3],
        "Unexpected pre-amendment source",
    )
    data.update(source_version="s2", targets=[4, 7])
    (project / "data.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
    note = pod / "review/source-note.md"
    with note.open("x") as stream:
        stream.write(
            "# Prescribed late synthetic contribution\n\nThe demonstration staged this new source version only after incomplete-01 was actually sealed. This is openly prescribed synthetic data, not externally discovered evidence. S2 changes the second target from 3 to 7; S1 remains the original version. With unchanged predictions [1,7], expected MAE is (3+0)/2=1.5.\n"
        )
    spec = load(pod, "mae", 2)["spec"]
    revise(
        pod,
        "mae",
        2,
        spec,
        project,
        reason="Prescribed late source version after incomplete capture",
        change=["scientific"],
    )
    receipt = run(pod, "mae", 3, "amended")
    result = json.loads((pod / "runs/amended/outputs/result.json").read_text())
    require(
        receipt["status"] == "pass"
        and result["value"] == 1.5
        and result["meets_stipulated_threshold"] is True,
        "Amended source/result mismatch",
    )
    require(
        result["input_sha256"] == sha(pod / "runs/amended/work/data.json"),
        "Amended result does not identify its input",
    )
    corrected = json.loads((attempt / "corrected-evidence.json").read_text())
    refs = list(corrected["artifacts"])
    for identifier, path, role in [
        ("source-s2", "runs/amended/work/data.json", "source"),
        ("result-amended", "runs/amended/outputs/result.json", "result"),
        ("interpretation-amended", "runs/amended/outputs/interpretation.md", "interpretation"),
        ("source-amendment-note", "review/source-note.md", "interpretation"),
    ]:
        refs.append(artifact(store, "amended", identifier, path, role))
    store.record(
        {
            "kind": "artifact",
            "id": "pending-source-note",
            "data": {"run_id": "initial", "path": "review/source-note.md", "state": "present"},
        }
    )
    old = closure_view(store, "incomplete-01")
    require(
        old["state"] == "sealed"
        and old["completion"] == "incomplete"
        and old["manifest_sha256"] == saved["manifest_sha256"],
        "Late writer altered the frozen pending state",
    )
    initial_intact(attempt)
    outcome = {
        "status": "late-source-executed",
        "harness_revision": 3,
        "run_id": "amended",
        "value": 1.5,
        "threshold_met": True,
        "artifacts": refs,
        "original_closure": "incomplete-01",
        "original_closure_unchanged": True,
        "final_peer_readback": "pending",
        "amendment_snapshot": "not yet captured",
    }
    write(attempt / "amended-evidence.json", outcome)
    return outcome


def finalize(attempt):
    store = Store(attempt / "pod")
    outcome = json.loads((attempt / "amended-evidence.json").read_text())
    refs = list(outcome["artifacts"])
    review = store.root / "review/amended-review.md"
    review.write_text(
        "# Prescribed new source; peer response still pending\n\n"
        "The S1 correction remains 3.5, above threshold. The prescribed S2 changes targets to [4,7], "
        "and its distinct run produces 1.5, meeting the teaching threshold. Input hashes identify "
        "the versions; no old result is rewritten. The n-1 challenge remains rejected.\n\n"
        "This authored explanation does not supply a peer response. The amendment is sealed but "
        "incomplete; the original snapshot and its pending declarations are preserved.\n"
    )
    refs.append(
        artifact(store, "amended", "review-amended", "review/amended-review.md", "interpretation")
    )
    payload = {
        "run_id": "amended",
        "title": "Prescribed source amendment; peer response pending",
        "author": "Authored demonstration",
        "review_artifact_id": "review-amended",
        "artifacts": refs,
        "contributions": [
            {
                "owner": "Authored demonstration",
                "state": "received",
                "artifact_ids": ["authored-explanation", "review-amended", "source-amendment-note"],
                "note": "Executed arithmetic and prescribed synthetic amendment; no actual peer contribution claimed.",
            },
            {
                "owner": "Peer slot in authored fixture",
                "state": "pending",
                "artifact_ids": [],
                "note": "No actual peer assigned or response supplied; this teaching dependency remains open.",
            },
        ],
        "amends": "incomplete-01",
        "limitations": [
            "Authored controls, not independent discovery or peer advantage.",
            "Software verifies bytes; task-specific input hashes and known-answer checks support this example's coherence.",
        ],
    }
    write(attempt / "amendment-request.json", payload)
    view = seal_work(store, "amendment-01", payload)
    old = closure_view(store, "incomplete-01")
    original_pin = json.loads((attempt / "incomplete-snapshot.json").read_text())["manifest_sha256"]
    require(
        view["state"] == "sealed" and view["completion"] == "incomplete",
        "Absent peer response was promoted to received",
    )
    require(
        old["state"] == "sealed"
        and old["completion"] == "incomplete"
        and old["manifest_sha256"] == original_pin,
        "Original incomplete snapshot changed",
    )
    initial_intact(attempt)
    write(attempt / "amendment-snapshot.json", view)
    corrected = json.loads((attempt / "corrected-evidence.json").read_text())
    summary = {
        "status": "demonstration-executed",
        "mode": "authored demonstration",
        "initial": 0.5,
        "corrected": 3.5,
        "amended_source": 1.5,
        "harmful_denominator_replacement": "rejected",
        "harmful_denominator_value": corrected["harmful_denominator"]["value"],
        "incomplete_snapshot": original_pin,
        "amendment_snapshot": view["manifest_sha256"],
        "original_evidence_preserved": True,
        "peer_response": "pending",
        "completion": "incomplete",
        "scope": "Executed arithmetic and snapshot contracts; no peer interaction or scientific acceptance asserted.",
    }
    write(attempt / "summary.json", summary)
    return summary
