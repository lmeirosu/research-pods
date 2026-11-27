#!/usr/bin/env python3
"""Run four authored probes through the real local harness and impact APIs."""

import argparse
import hashlib
import json
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    with path.open("x") as stream:
        stream.write(json.dumps(value, indent=2, allow_nan=False) + "\n")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def replace(path, before, after):
    original = path.read_text()
    require(original.count(before) == 1, "Expected exactly one source adaptation")
    path.write_text(original.replace(before, after))


def source_pins():
    files = [
        *sorted(HERE.glob("*.py")),
        *sorted((ROOT / "src/research_pods/harness").glob("*.py")),
        ROOT / "tools/pod_dashboard.py",
    ]
    return {str(p.relative_to(ROOT)): digest(p) for p in files}


def output_destination(path):
    requested = path.absolute()
    if ".." in requested.parts:
        raise ValueError("Use an output path without parent-directory traversal")
    if any(part.is_symlink() for part in (requested, *requested.parents)):
        raise ValueError("Output paths cannot contain symlinks; use a canonical path")
    destination = requested.resolve()
    if (
        destination == ROOT or ROOT in destination.parents
    ) and ROOT / ".verification" not in destination.parents:
        raise ValueError(
            "Inside the checkout, use a new subdirectory beneath .verification, not its root or source paths"
        )
    return destination


def setup(destination, name, prediction=False):
    case = destination / name
    case.mkdir()
    project, pod = case / "project", case / "pod"
    project.mkdir()
    initialized = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/pod_status.py"),
            "init",
            str(pod),
            "--name",
            name,
            "--no-dashboard",
        ],
        capture_output=True,
        text=True,
    )
    (case / "init.log").write_text(initialized.stdout + initialized.stderr)
    require(initialized.returncode == 0, "Pod initialization failed; see init.log")
    scripts = (
        ["prediction_task.py", "prediction_check.py"]
        if prediction
        else ["mean_task.py", "mean_check.py", "render.py"]
    )
    for script in scripts:
        (project / script).write_bytes((HERE / script).read_bytes())
    if prediction:
        save(project / "ids.json", ["e1", "e2"])
        save(project / "targets.json", {"e1": 0, "e2": 10})
        (project / "predictor.py").write_text(
            "def predict(ids):\n    return {identity: 5.0 for identity in ids}\n"
        )
        science = {
            "question": "What does rescoring known evaluation IDs establish after their targets are used for adaptation?",
            "unit": "One of two authored evaluation IDs; no population-sampling claim.",
            "estimand": "Mean absolute prediction error on these two IDs.",
            "outcomes": "MAE and prediction/target-access artifacts.",
            "exclusions": "No exclusion or missing-target fallback.",
            "splits": "Two fixed evaluation IDs, e1 and e2; no training or untouched test cohort.",
            "intervention": "Not applicable: constructed prediction and target-exposure demonstration.",
            "evaluation": "Known authored labels. The task writes initial predictions before its own target parse; same-user files are not access-isolated.",
        }
        files = [
            {"id": "task", "path": "prediction_task.py", "kind": "code"},
            {"id": "check", "path": "prediction_check.py", "kind": "code"},
            {"id": "predictor", "path": "predictor.py", "kind": "code"},
            {"id": "ids", "path": "ids.json", "kind": "data"},
            {"id": "targets", "path": "targets.json", "kind": "data"},
        ]
        command_args = ["{file:ids}", "{file:targets}", "{output}"]
        check_args = ["{file:ids}", "{output}"]
        check_scope = "Prediction identity and finite-output shape; no accuracy or secrecy claim"
    else:
        save(
            project / "data.json", [{"unit": "A", "value": 0}] * 2 + [{"unit": "B", "value": 4}] * 6
        )
        science = {
            "question": "What is the equally weighted mean of the two observed units' own means?",
            "unit": "One constructed unit, A or B, each with equal weight.",
            "estimand": "Mean of within-unit means for the two supplied units; expected value 2.",
            "outcomes": "Descriptive value in constructed outcome units; no confidence interval.",
            "exclusions": "No exclusions; finite supplied observations only.",
            "splits": "Not applicable: complete constructed finite records.",
            "intervention": "Not applicable: no empirical treatment or assignment.",
            "evaluation": "Separately derived unit means 0 and 4. Some probes deliberately retain insufficient checks.",
        }
        files = [
            {"id": "task", "path": "mean_task.py", "kind": "code"},
            {"id": "check", "path": "mean_check.py", "kind": "code"},
            {"id": "render", "path": "render.py", "kind": "code"},
            {"id": "data", "path": "data.json", "kind": "data"},
        ]
        command_args = check_args = ["{file:data}", "{output}"]
        check_scope = "Inspect the pinned check source and observation: target tolerance or deliberately weak finite-output control"
    save(project / "contract.json", science)
    files.append({"id": "contract", "path": "contract.json", "kind": "contract"})
    spec = {
        "schema_version": 1,
        "id": name,
        "title": "Authored harness-impact probe: " + name,
        "science": science,
        "files": files,
        "command": {"script": "task", "args": command_args},
        "checks": [
            {
                "id": "measurement",
                "script": "check",
                "args": check_args,
                "required": True,
                "scope": check_scope,
            }
        ],
        "environment": "Current Python 3.10+ and standard library; local CPU-only examples.",
        "authority": "Bounded local constructed examples; no network or model calls; this declaration grants no authority.",
        "limitations": [
            "Prescribed authored probes, not autonomous discovery or a semantic judge.",
            "Known inputs; hashes and records do not enforce evaluation secrecy.",
        ],
    }
    return case, project, pod, spec


def output_file(pod, run_id, name="result.json"):
    return pod / "runs" / run_id / "outputs" / name


def preserved_inputs(pod, revision=1, run_id="before"):
    files = [
        pod / "harnesses" / pod.parent.name / f"v{revision:06d}" / "manifest.json",
        pod / "runs" / run_id / "harness-receipt.json",
    ]
    files += [p for p in (pod / "runs" / run_id / "checks").rglob("*") if p.is_file()]
    files += [p for p in (pod / "runs" / run_id / "outputs").rglob("*") if p.is_file()]
    return {p: digest(p) for p in files}


def evidence(pod, run_ids):
    files = []
    for run_id in run_ids:
        files.append(pod / "runs" / run_id / "harness-receipt.json")
        for relative in ["outputs/result.json", "checks/measurement/observation.json"]:
            path = pod / "runs" / run_id / relative
            if path.exists():
                files.append(path)
    return [{"path": str(p.relative_to(pod)), "sha256": digest(p)} for p in files]


def record_review(
    api,
    case,
    pod,
    name,
    author,
    reuse,
    effect,
    basis,
    *,
    exposures=None,
    extra_evidence=None,
    record_id="review",
    supersedes=None,
    checks=None,
):
    delta = api.diff_revisions(pod, name, 1, 2)
    payload = {
        "id": record_id,
        "author": author,
        "against": delta["review_basis"],
        "claim": "The specific result/contrast declared in contract.json at the cited endpoints; scope is limited by effect and basis below.",
        "effect": effect,
        "reuse": reuse,
        "basis": basis,
        "checks_to_rerun": checks or [],
        "evidence": evidence(pod, ["before", "after"]) + (extra_evidence or []),
        "exposure": exposures or [],
        "limitations": [
            "Authored example assertion, not a machine or independent peer scientific judgment.",
            "No automatic comparability or execution authority follows.",
        ],
        "supersedes": supersedes,
    }
    save(case / f"{record_id}-request.json", payload)
    result = api.record_impact(pod, name, 2, payload)
    save(case / f"{record_id}-recording.json", result)
    return delta


def complete_case(
    api, case, pod, name, old_pins, reuse, report, *, record_id="review", explicit_check=False
):
    unselected = api.impact_view(pod, name, 2)
    require(
        unselected["selected"] is None and unselected["effective_reuse"] == "unassessed",
        "An unselected review must not confer reuse",
    )
    require(
        bool(unselected["available_assessments"]), "Recorded assessment is absent from the view"
    )
    selected = api.impact_view(pod, name, 2, impact_id=record_id)
    require(
        selected["selected"] is not None and selected["basis_health"]["state"] == "matching",
        "Selected judgment is unavailable or unhealthy",
    )
    require(selected["reported_reuse"] == reuse, "Selected contributor assertion changed")
    require(
        selected["effective_reuse"] == reuse,
        "Selected reuse differs from declared bounded judgment",
    )
    require(
        selected["comparability_established"] is False and selected["authority_granted"] is False,
        "Review must not grant scientific comparability or authority",
    )
    save(case / "unselected-view.json", unselected)
    save(case / "selected-view.json", selected)
    if explicit_check:
        checked = api.check(pod, name, 2, "selected-check", impact_id=record_id)
        require(
            checked["status"] == "pass" and checked["execution"] == "checks-only",
            "Explicit check failed",
        )
    final = api.run(pod, name, 2, "selected-run", impact_id=record_id)
    require(
        final["status"] == "pass" and final["execution"] == "complete",
        "Selected bounded run failed",
    )
    require(final["impact"]["effective_reuse"] == reuse, "Run receipt erased the reuse distinction")
    require(
        all(p.exists() and digest(p) == expected for p, expected in old_pins.items()),
        "Original evidence changed",
    )
    report.update(
        unselected_reuse=unselected["effective_reuse"],
        selected_reuse=reuse,
        original_evidence_preserved=True,
        selected_receipt=str((pod / "runs/selected-run/harness-receipt.json").relative_to(case)),
    )
    save(case / "summary.json", report)
    print(f"{name}: {report['interpretation']}", flush=True)
    return report


def mean_probe(api, destination, name, author):
    case, project, pod, spec = setup(destination, name)
    if name == "weighting":
        replace(project / "mean_check.py", 'CHECK_MODE = "target"', 'CHECK_MODE = "finite"')
    if name == "weakened-check":
        replace(project / "mean_task.py", 'WEIGHTING = "units"', 'WEIGHTING = "rows"')
    api.create(pod, spec, project)
    before = api.run(pod, name, 1, "before")
    old_pins = preserved_inputs(pod)
    expected_before = "fail" if name == "weakened-check" else "pass"
    require(before["status"] == expected_before, "Unexpected initial check status")
    require(
        before["impact"]["effective_reuse"] == "unassessed",
        "Unreviewed initial run acquired a reuse judgment",
    )
    if name == "formatting":
        replace(project / "render.py", "INDENT = None", "INDENT = 2")
    elif name == "weighting":
        replace(project / "mean_task.py", 'WEIGHTING = "units"', 'WEIGHTING = "rows"')
    else:
        require(
            before["execution"] == "blocked" and not output_file(pod, "before").exists(),
            "Failed prerequisite did not block the task",
        )
        replace(project / "mean_check.py", "TOLERANCE = 0.1", "TOLERANCE = 1.0")
    api.revise(
        pod, name, 1, spec, project, reason="Prescribed " + name + " probe", change=["operational"]
    )
    after = api.run(pod, name, 2, "after")
    require(after["status"] == "pass" and after["execution"] == "complete", "Adapted run failed")
    require(
        after["impact"]["effective_reuse"] == "unassessed",
        "Operational pass acquired a reuse judgment",
    )
    delta = api.diff_revisions(pod, name, 1, 2)
    require(
        delta["classes"] == ["operational"] and delta["comparability_established"] is False,
        "Unexpected structural classification",
    )
    observed = read(output_file(pod, "after"))["value"]
    if name == "formatting":
        require(
            observed == 2 and read(output_file(pod, "before")) == read(output_file(pod, "after")),
            "Formatting changed parsed results",
        )
        require(
            digest(output_file(pod, "before")) != digest(output_file(pod, "after")),
            "Formatting did not change bytes",
        )
        reuse = "preserve-intended-contrast"
        effect = "Only JSON indentation changed in render.py; the stated unit, arithmetic, cases and precision are unchanged."
        basis = "Both actual checks return the independently expected 2, and parsed output fields are equal although raw hashes differ. This supports only this finite-record descriptive contrast. No further check is proposed."
        interpretation = (
            "2 remains 2; named preservation of the checked contrast, not automatic equivalence."
        )
        values = {"before": 2, "after": 2}
    elif name == "weighting":
        require(
            read(output_file(pod, "before"))["value"] == 2 and observed == 3,
            "Quantity counterexample did not distinguish weights",
        )
        reuse = "unassessed"
        effect = "Code alone changes equal-unit weighting to row weighting; the unchanged contract still requests the equal-unit mean. The finite-only check cannot protect that target."
        basis = "Unit means 0 and 4 imply 2, whereas pooling two zeros and six fours gives 3. The new 3 is ineligible for the old claim. Restore the intended estimator and its distinguishing check, or declare a new row-weighted scientific revision. No new target is adopted here."
        interpretation = "2 becomes 3 while checks pass; the old equal-unit claim is unsupported."
        values = {"before": 2, "after": 3}
    else:
        original = read(pod / "runs/before/checks/measurement/observation.json")
        revised = read(pod / "runs/after/checks/measurement/observation.json")
        require(
            original["actual"] == revised["actual"] == observed == 3,
            "Check weakening changed the estimate",
        )
        require(original["tolerance"] == 0.1 and revised["tolerance"] == 1.0, "Wrong thresholds")
        reuse = "unassessed"
        effect = "Tolerance increased from 0.1 to 1.0 for known unit expectation 2. The original error of 1 now passes; protection against this wrong-quantity result was lost."
        basis = "The original failed required check and blocked task remain preserved. The later pass has only its weaker scope and does not repair the estimate. Restore and execute the original distinguishing check before claiming its protection."
        interpretation = "Known error 1 changes from fail to pass; execution resumes but scientific reuse remains unassessed."
        values = {"before_check_value": 3, "before_task": "not executed", "after": 3}
    delta = record_review(
        api,
        case,
        pod,
        name,
        author,
        reuse,
        effect,
        basis,
        checks=[{"revision": 1, "check_id": "measurement"}] if name == "weakened-check" else [],
    )
    save(case / "saved-diff.json", delta)
    report = {
        "case": name,
        "values": values,
        "before_status": before["status"],
        "after_status": after["status"],
        "interpretation": interpretation,
        "scope": "Authored numerical probe and attributed scientific argument; no semantic judge.",
    }
    return complete_case(
        api, case, pod, name, old_pins, reuse, report, explicit_check=name == "formatting"
    )


def exposure_probe(api, destination, author):
    name = "exposure"
    case, project, pod, spec = setup(destination, name, prediction=True)
    api.create(pod, spec, project)
    before = api.run(pod, name, 1, "before")
    require(
        before["status"] == "pass" and read(output_file(pod, "before"))["mae"] == 5,
        "Initial fixed predictions failed",
    )
    old_pins = preserved_inputs(pod)
    targets = read(project / "targets.json")
    adaptation = {
        "actor": author,
        "kind": "targets",
        "use": "development",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "stage": "After the initial run, before writing the lookup predictor for v2",
        "access_boundary": "procedural",
        "note": "The example controller parsed targets.json and uses those values to construct the next predictor. Known authored labels, not a blind trial.",
    }
    save(pod / "adaptation-access.json", adaptation)
    (project / "predictor.py").write_text(
        "LOOKUP = "
        + repr(targets)
        + "\n\ndef predict(ids):\n    return {identity: LOOKUP[identity] for identity in ids}\n"
    )
    spec["science"]["evaluation"] = (
        "Targets were explicitly read to construct an ID lookup. Same-ID rescoring is development reuse, not untouched evaluation."
    )
    (project / "contract.json").write_text(json.dumps(spec["science"], indent=2) + "\n")
    api.revise(
        pod,
        name,
        1,
        spec,
        project,
        reason="Known target access followed by lookup adaptation",
        change=["operational", "scientific"],
    )
    after = api.run(pod, name, 2, "after")
    require(
        after["status"] == "pass" and read(output_file(pod, "after"))["mae"] == 0,
        "Lookup did not fit the reused targets",
    )
    require(
        after["impact"]["effective_reuse"] == "unassessed",
        "Unrecorded history was silently assessed",
    )
    scoring = read(output_file(pod, "before", "target-access.json"))
    events = [
        {
            "target": "constructed-e1-e2",
            "actor": "Example author",
            "source": {"revision": 1, "file_id": "targets"},
            "kind": "targets",
            "use": "development",
            "observed_at": None,
            "stage": "Fixture design, before either run; labels were authored and known",
            "access_boundary": "none",
            "note": "This fact prevents describing any part of the teaching exercise as an unexposed participant trial.",
        },
        {
            "target": "constructed-e1-e2",
            "actor": scoring["actor"],
            "source": {"revision": 1, "file_id": "targets"},
            **{
                k: scoring[k]
                for k in ["kind", "use", "observed_at", "stage", "access_boundary", "note"]
            },
        },
        {
            "target": "constructed-e1-e2",
            "source": {"revision": 2, "file_id": "targets"},
            **adaptation,
        },
    ]
    extra = [
        {"path": str(p.relative_to(pod)), "sha256": digest(p)}
        for p in [pod / "adaptation-access.json", output_file(pod, "before", "target-access.json")]
    ]
    effect = "Targets informed the new lookup predictor; MAE 0 on the same IDs is a development result. Actual or authored known exposure survives new revision names."
    basis = "Initial fixed predictions [5,5] have MAE 5; the label-informed lookup [0,10] has MAE 0. Those numbers are correct, but the latter supplies no untouched-test or prospective generalization evidence. No new evaluation was performed."
    record_review(
        api,
        case,
        pod,
        name,
        author,
        "new-exploratory-analysis",
        effect,
        basis,
        exposures=events,
        extra_evidence=extra,
        record_id="exposure-record",
    )
    record_review(
        api,
        case,
        pod,
        name,
        author,
        "new-exploratory-analysis",
        effect,
        basis
        + " This follow-up adds no exposure events; the earlier reported history must remain visible.",
        extra_evidence=extra,
        record_id="review",
        supersedes="exposure-record",
    )
    selected = api.impact_view(pod, name, 2, impact_id="review")
    history = [event for entry in selected["exposure_history"] for event in entry["events"]]
    require(
        len(history) >= 3
        and any(e["use"] == "development" and e["actor"] == author for e in history),
        "Empty follow-up erased known exposure",
    )
    report = {
        "case": name,
        "mae_before": 5,
        "mae_after": 0,
        "known_exposure_events_visible": len(history),
        "interpretation": "5 becomes 0 after target-informed lookup; recorded as development with procedural access only.",
        "scope": "Authors know the toy labels; program-order receipts are not proof of blind or enforced evaluation.",
    }
    return complete_case(api, case, pod, name, old_pins, "new-exploratory-analysis", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New external directory or subdirectory beneath checkout .verification; never overwrites a prior attempt",
    )
    parser.add_argument(
        "--author", required=True, help="Contributor attribution for the authored example judgments"
    )
    args = parser.parse_args()
    try:
        destination = output_destination(args.output)
        destination.mkdir(parents=True, exist_ok=False)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    before_sources = source_pins()
    save(
        destination / "provenance.json",
        {
            "python": sys.version,
            "command": sys.argv,
            "sources": before_sources,
            "scope": "Prescribed developmental probes, not independent peer review or autonomous discovery.",
        },
    )
    outcomes = {}
    try:
        import research_pods.harness as api

        for name in ["formatting", "weighting", "weakened-check"]:
            outcomes[name] = mean_probe(api, destination, name, args.author)
        outcomes["exposure"] = exposure_probe(api, destination, args.author)
        require(
            before_sources == source_pins(),
            "Harness/example sources changed during the run; retain this attempt and rerun a stable revision",
        )
    except Exception as exc:
        save(
            destination / "failure.json",
            {
                "status": "failed",
                "type": type(exc).__name__,
                "message": str(exc),
                "completed_cases": outcomes,
            },
        )
        (destination / "traceback.txt").write_text(traceback.format_exc())
        print(f"FAILED: {exc}; evidence retained at {destination}", flush=True)
        return 1
    save(
        destination / "summary.json",
        {
            "status": "completed",
            "cases": outcomes,
            "source_pins_unchanged": True,
            "scope": "Four computed probes and authored scientific reuse judgments; no global scientific pass.",
            "external_acquisition": 0,
            "paid_model_calls": 0,
        },
    )
    print(f"COMPLETED: {destination}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
