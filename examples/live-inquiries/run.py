#!/usr/bin/env python3
"""Fixed-task prepare/run/finalize stages with explicit missing contributions."""

import argparse
import csv
import importlib.util
import json
import os
import resource
import subprocess
import sys
import time
import traceback
from pathlib import Path

from common import copy_new, sha, write_csv, write_json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
MAX_BYTES = 20 * 1024 * 1024


def canonical(path):
    path = Path(path).absolute()
    if ".." in path.parts or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Use a canonical task path without symlinks or parent traversal")
    return path


def load_state(destination):
    value = json.loads((destination / "prepared.json").read_text())
    value["pod"] = str(canonical(value["pod"]))
    return value


def framework_revision():
    """Return the checkout commit and whether tracked files differ from it, or None outside Git."""
    if not (ROOT / ".git").exists():
        return None, None
    commit = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    status = subprocess.check_output(
        ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"], text=True
    )
    return commit, bool(status.strip())


def prepare(args, destination):
    from research_pods.harness import create
    from research_pods.pod.registry import identifier

    if not (HERE / "checks.py").is_file():
        raise ValueError("Independent checks must be supplied before preparation")
    if len(args.note) > 3:
        raise ValueError("Use at most three focused pre-run notes to keep the snapshot bounded")
    harness_id = identifier(args.id or args.task + "-01")
    project = destination / "project"
    if project.exists() or (destination / "prepared.json").exists():
        raise ValueError(
            "This attempt already has a project/state; preserve it and use a new attempt"
        )
    pod = canonical(args.pod) if args.pod else destination / "pod"
    if not pod.exists():
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "research_pods.cli",
                "pod",
                "init",
                str(pod),
                "--name",
                "inquiry-" + args.task,
                "--no-dashboard",
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        )
        with (destination / "init.log").open("x") as stream:
            stream.write(result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError("Pod initialization failed; see init.log")
    if not (pod / "pod.json").is_file():
        raise ValueError("An existing task directory must contain an initialized pod")
    project.mkdir()
    names = [args.task + ".py", "common.py", "checks.py", "run.py"]
    for name in names:
        copy_new(HERE / name, project / name)
    copy_new(args.measurement, project / "MEASUREMENT.md")
    audit_sources = [
        "research_pods/__init__.py",
        "research_pods/science/__init__.py",
        "research_pods/science/common.py",
        "research_pods/science/tabular.py",
    ]
    for name in audit_sources:
        copy_new(ROOT / "src" / name, project / name)
    notes = []
    for index, note in enumerate(args.note, 1):
        relative = f"notes/input-{index}.md"
        notes.append(
            {
                "original_path": str(note.absolute()),
                "path": relative,
                "sha256": copy_new(note, project / relative),
            }
        )
    support = []
    if args.task == "controlled":
        from controlled import generate_cases

        write_csv(project / "input.csv", generate_cases())
    else:
        record = json.loads((HERE / "data/PROVENANCE.json").read_text())
        source = HERE / "data/penguins.csv"
        if sha(source) != record["files"]["penguins.csv"]["sha256"]:
            raise ValueError("Public table differs from the supplied source pin; no reacquisition")
        copy_new(source, project / "input.csv")
        for name in ("SOURCES.md", "data/PROVENANCE.json", "data/LICENSE-palmerpenguins.md"):
            copy_new(HERE / name, project / name)
            support.append(name)
    files = [
        {"id": "candidate", "path": args.task + ".py", "kind": "code"},
        {"id": "common", "path": "common.py", "kind": "code"},
        {"id": "checker", "path": "checks.py", "kind": "code"},
        {"id": "driver", "path": "run.py", "kind": "code"},
        {"id": "data", "path": "input.csv", "kind": "data"},
        {"id": "measurement", "path": "MEASUREMENT.md", "kind": "contract"},
    ]
    files += [
        {"id": f"audit-{i}", "path": name, "kind": "code"} for i, name in enumerate(audit_sources)
    ]
    files += [
        {"id": f"note-{i}", "path": note["path"], "kind": "contract"}
        for i, note in enumerate(notes)
    ]
    files += [
        {"id": f"source-{i}", "path": name, "kind": "contract"} for i, name in enumerate(support)
    ]
    spec = {
        "schema_version": 1,
        "id": harness_id,
        "title": "Conditional current-level smoothing inquiry",
        "science": {
            "question": "When does a trailing-three average improve current-level MSE in the two fixed histories?",
            "unit": "One exhaustive context/noise-triple support case; not an independent sampled trajectory.",
            "estimand": "Exact conditional weighted bias/MSE; trailing MSE minus latest MSE, negative when averaging helps.",
            "outcomes": "Individual inputs, predictions/errors and separate steady/step weighted moments.",
            "exclusions": "No exclusions; reject incorrect support, target, weights or malformed input.",
            "splits": "Not applicable: exhaustive specified support, no fitted model.",
            "intervention": "Not applicable: authored finite signal/noise contexts.",
            "evaluation": "Independent support, exact risk and target/window checks; no sampling interval or pooled-context result.",
        },
        "files": files,
        "command": {"script": "candidate", "args": ["{file:data}", "{output}"]},
        "checks": [
            {
                "id": "independent",
                "script": "checker",
                "args": [args.task, "{file:data}", "{output}"],
                "required": True,
                "scope": "Independently derived finite-support, target, weighting and exact-risk checks.",
            }
        ],
        "environment": "Existing pinned science environment; exact Fraction arithmetic and pandas table audit.",
        "authority": "Authorized local teaching inquiry only; zero paid API calls; no acquisition. One CPU, 300 CPU seconds, 20 MiB outputs.",
        "limitations": [
            "Authored task, not a collaboration benchmark or scientific discovery.",
            "Context frequencies and real-world transition costs are unspecified.",
        ],
    }
    if args.task == "public":
        spec.update(
            title="Recorded mass/flipper descriptions by species",
            science={
                "question": "Does one mass/flipper line conceal species patterns in the eligible source records?",
                "unit": "Original CSV data row, not an asserted unique or independent bird.",
                "estimand": "Equal-row-weight pooled, common within-species, and species-specific descriptive projections.",
                "outcomes": "Eligibility, centered sufficient sums, coefficients, ranges and row/group residuals in g and g/mm.",
                "exclusions": "Explicit missing/invalid species or mass/flipper values; no sex-based deletion, imputation or trimming.",
                "splits": "Not applicable: finite-table description, no predictive evaluation.",
                "intervention": "Not applicable: previously collected public observational data.",
                "evaluation": "Separate exact grouped fixture, eligibility, sufficient-sum and permutation checks. Undefined fits stay null.",
            },
            authority="Authorized local frozen-table teaching inquiry only; no download or paid model calls. One CPU, 300 CPU seconds, 20 MiB outputs.",
            limitations=[
                "Familiar public data and shared context; no blind discovery or collaboration benchmark.",
                "No population interval, causal claim or practical-adequacy threshold.",
            ],
        )
        spec["checks"][0]["scope"] = (
            "Independent eligibility and centered-sum reconstruction on the same finite records."
        )
    write_json(destination / "spec.json", spec)
    create(pod, spec, project)
    commit, modified = framework_revision()
    state = {
        "task": args.task,
        "mode": args.mode,
        "id": harness_id,
        "pod": str(pod),
        "revision": 1,
        "input_notes": notes,
        "driver_sha256": sha(__file__),
        "project_pins": {
            str(p.relative_to(project)): sha(p) for p in sorted(project.rglob("*")) if p.is_file()
        },
        "framework_commit": commit,
        "framework_tracked_files_modified": modified,
        "python": sys.executable,
        "peer_readback": "not yet supplied",
        "closure": "not attempted",
    }
    write_json(destination / "prepared.json", state)
    return {"status": "prepared", "pod": str(pod), "harness": harness_id, "mode": args.mode}


def register_artifact(store, run_id, name, path, role):
    artifact_id = run_id + "-" + name
    store.record(
        {
            "kind": "artifact",
            "id": artifact_id,
            "data": {"run_id": run_id, "path": path, "label": role},
        },
        create_only=True,
    )
    return {"artifact_id": artifact_id, "expected_sha256": sha(store.root / path), "role": role}


def execute(destination):
    from research_pods.harness import run
    from research_pods.pod.registry import Store

    state = load_state(destination)
    if (destination / "evidence.json").exists():
        raise ValueError("This attempt already has evidence; do not repeat its run")
    pod, run_id = Path(state["pod"]), state["id"]
    receipt = run(pod, run_id, state["revision"], run_id)
    if receipt["status"] != "pass" or receipt["execution"] != "complete":
        raise RuntimeError("Harness/check did not complete successfully; preserve failed evidence")
    base = f"runs/{run_id}"
    output = pod / base / "outputs"
    result = json.loads((output / "result.json").read_text())
    for item in receipt["harness"]["files"]:
        if sha(pod / base / "work" / item["path"]) != item["sha256"]:
            raise ValueError("Pinned run input changed before actual-result verification")
    if result["input_sha256"] != sha(pod / base / "work/input.csv") or result["code_sha256"] != sha(
        pod / base / "work" / (state["task"] + ".py")
    ):
        raise ValueError("Result input or candidate identity mismatch")
    checker_path = pod / base / "work/checks.py"
    spec = importlib.util.spec_from_file_location("inquiry_frozen_checker", checker_path)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    verifier = getattr(checker, "verify_" + state["task"], None)
    if verifier is None:
        raise ValueError(
            "Independent checker must expose the task verifier for actual-output readback"
        )
    with (pod / base / "work/input.csv").open(newline="") as stream:
        source_records = list(csv.DictReader(stream))
    observations = verifier(result, source_records)
    tables = (
        {"cases.csv": result["cases"]}
        if state["task"] == "controlled"
        else {"eligible.csv": result["eligible_rows"], "predictions.csv": result["predictions"]}
    )
    for filename, expected_rows in tables.items():
        with (output / filename).open(newline="") as stream:
            observed_rows = list(csv.DictReader(stream))
        expected = [
            {key: "" if value is None else str(value) for key, value in row.items()}
            for row in expected_rows
        ]
        if observed_rows != expected:
            raise ValueError("Saved row table differs from checked result: " + filename)
    write_json(
        output / "postcheck.json",
        {
            "status": "pass",
            "checker_sha256": sha(checker_path),
            "observations": observations,
            "scope": "Independent checker applied to actual saved task result.",
        },
    )
    store, refs = Store(pod), []
    for item in receipt["harness"]["files"]:
        refs.append(
            register_artifact(
                store, run_id, "input-" + item["id"], base + "/work/" + item["path"], "source"
            )
        )
    output_names = (
        ["cases.csv"]
        if state["task"] == "controlled"
        else ["eligible.csv", "excluded.json", "predictions.csv"]
    )
    for name in output_names + ["result.json", "audit.json", "provenance.json", "postcheck.json"]:
        refs.append(
            register_artifact(
                store, run_id, name.replace(".", "-"), base + "/outputs/" + name, "result"
            )
        )
    refs.append(
        register_artifact(
            store, run_id, "harness-receipt", base + "/harness-receipt.json", "result"
        )
    )
    for path in sorted((pod / base / "checks/independent").rglob("*.json")):
        if path.name == "check.json" or path.name == "observations.json":
            refs.append(
                register_artifact(
                    store,
                    run_id,
                    "precheck-" + path.name.replace(".", "-"),
                    str(path.relative_to(pod)),
                    "result",
                )
            )
    evidence = {
        "status": "computed-and-checked",
        "task": state["task"],
        "mode": state["mode"],
        "pod": str(pod),
        "run_id": run_id,
        "harness_revision": state["revision"],
        "artifacts": refs,
        "result_path": str(output / "result.json"),
        "result_sha256": sha(output / "result.json"),
        "peer_readback": "pending actual supplied note",
        "closure": "not attempted",
    }
    write_json(destination / "evidence.json", evidence)
    return evidence


def finalize(args, destination):
    from research_pods.pod.closure import seal_work
    from research_pods.pod.registry import Store

    state = load_state(destination)
    evidence = json.loads((destination / "evidence.json").read_text())
    if evidence["status"] != "computed-and-checked":
        raise ValueError("Successful measured evidence is required before finalization")
    if bool(args.readback) != bool(args.readback_author):
        raise ValueError("Supply both a real readback file and its author, or leave both absent")
    store, run_id = Store(state["pod"]), state["id"]
    refs = list(evidence["artifacts"])
    for source, suffix in [(args.review, "review"), (args.readback, "readback")]:
        if source is None:
            continue
        path = f"review/{run_id}-{suffix}.md"
        copy_new(source, store.root / path)
        refs.append(
            register_artifact(
                store,
                run_id,
                suffix,
                path,
                "interpretation" if suffix == "review" else "peer-response",
            )
        )
    if args.verification_note:
        path = f"review/{run_id}-numerical-readback.md"
        copy_new(args.verification_note, store.root / path)
        refs.append(register_artifact(store, run_id, "numerical-readback", path, "peer-response"))
    if args.plot_dir:
        plot_receipt = json.loads((args.plot_dir / "plot-receipt.json").read_text())
        if plot_receipt["input_result_sha256"] != evidence["result_sha256"]:
            raise ValueError("Figure does not refer to this saved result")
        selected = [
            ("morphology.png", "result"),
            ("plot-receipt.json", "result"),
            ("plot-source.py", "source"),
        ]
        if (
            sha(args.plot_dir / "morphology.png")
            != plot_receipt["files"]["morphology.png"]["sha256"]
            or sha(args.plot_dir / "plot-source.py") != plot_receipt["plot_source_sha256"]
        ):
            raise ValueError("Plot source or rendered bytes changed")
        for name, role in selected:
            path = f"figures/{run_id}/{name}"
            copy_new(args.plot_dir / name, store.root / path)
            refs.append(
                register_artifact(store, run_id, "plot-" + name.replace(".", "-"), path, role)
            )
    payload = {
        "run_id": run_id,
        "title": f"{state['task']}: measured evidence and declared contributions",
        "author": args.author,
        "review_artifact_id": run_id + "-review",
        "artifacts": refs,
        "contributions": [
            {
                "owner": args.author,
                "state": "received",
                "artifact_ids": [run_id + "-result-json"],
                "note": "Executed finite task; candidate/check evidence is linked.",
            },
            {
                "owner": args.review_author,
                "state": "received",
                "artifact_ids": [run_id + "-review"],
                "note": "Supplied authored review; content is not graded automatically.",
            },
            {
                "owner": args.readback_author or "Peer slot in authored fixture",
                "state": "received" if args.readback else "pending",
                "artifact_ids": [run_id + "-readback"] if args.readback else [],
                "note": "Supplied readback; authorship is declared, not verified by software."
                if args.readback
                else "No peer assigned or response supplied; this teaching dependency remains open.",
            },
        ],
        "amends": None,
        "limitations": [
            "Completion covers declared contributions only; no scientific approval or independent-error claim.",
            "Mode: " + state["mode"] + ". Authored explanations are not peer interaction.",
            "Restart evidence by another session is separate; no restart is invented by this snapshot.",
        ],
    }
    if args.verification_note:
        payload["contributions"].append(
            {
                "owner": args.verification_author,
                "state": "received",
                "artifact_ids": [run_id + "-numerical-readback"],
                "note": "Supplied bounded numerical readback; not a generic participant approval.",
            }
        )
    write_json(destination / "closure-request.json", payload)
    view = seal_work(store, run_id + "-final", payload)
    write_json(destination / "snapshot.json", view)
    return {
        "status": view["state"],
        "completion": view["completion"],
        "manifest_sha256": view["manifest_sha256"],
    }


def usage():
    values = [
        resource.getrusage(resource.RUSAGE_SELF),
        resource.getrusage(resource.RUSAGE_CHILDREN),
    ]
    return sum(value.ru_utime + value.ru_stime for value in values)


def recorded_cpu(destination):
    receipts = [*destination.glob("*-usage.json"), *destination.glob("plots/plot-receipt.json")]
    return sum(json.loads(path.read_text())["cpu_seconds"] for path in receipts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    for name in ("prepare", "run", "finalize"):
        item = sub.add_parser(name)
        item.add_argument("--output", type=Path, required=True)
        if name == "prepare":
            item.add_argument("--task", choices=["controlled", "public"], required=True)
            item.add_argument("--id")
            item.add_argument("--pod", type=Path)
            item.add_argument("--measurement", type=Path, required=True)
            item.add_argument("--note", type=Path, action="append", default=[])
            item.add_argument("--mode", choices=["authored", "supplied-notes"], default="authored")
        if name == "finalize":
            item.add_argument("--review", type=Path, required=True)
            item.add_argument("--readback", type=Path)
            item.add_argument("--author", required=True)
            item.add_argument("--review-author", required=True)
            item.add_argument("--readback-author")
            item.add_argument("--verification-note", type=Path)
            item.add_argument("--verification-author", default="Unspecified numerical reviewer")
            item.add_argument(
                "--plot-dir",
                type=Path,
                help="Optional saved public figure, receipt and exact plot-source.py",
            )
    args = parser.parse_args()
    destination = canonical(args.output)
    if destination == ROOT or (
        ROOT in destination.parents and ROOT / ".verification" not in destination.parents
    ):
        parser.error("Use an external task directory or a new descendant of checkout .verification")
    destination.mkdir(parents=True, exist_ok=True)
    receipt_path = destination / f"{args.stage}-usage.json"
    if receipt_path.exists():
        parser.error("This stage already has a usage receipt; preserve it and use a new attempt")
    for name in (
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    started, cpu = time.monotonic(), usage()
    result, code = None, 0
    try:
        prior_cpu = recorded_cpu(destination)
        if prior_cpu >= 300:
            raise ValueError("This task has exhausted its recorded CPU bound")
        result = (
            prepare(args, destination)
            if args.stage == "prepare"
            else execute(destination)
            if args.stage == "run"
            else finalize(args, destination)
        )
    except Exception as exc:
        code = 1
        write_json(
            destination / f"{args.stage}-failure.json",
            {"type": type(exc).__name__, "message": str(exc)},
        )
        with (destination / f"{args.stage}-traceback.txt").open("x") as stream:
            stream.write(traceback.format_exc())
        result = {"status": "failed", "message": str(exc)}
    observed_cpu = usage() - cpu
    size = sum(p.stat().st_size for p in destination.rglob("*") if p.is_file())
    prior_cpu = recorded_cpu(destination)
    within = prior_cpu + observed_cpu < 300 and size < MAX_BYTES
    write_json(
        receipt_path,
        {
            "stage": args.stage,
            "command": sys.argv,
            "python": sys.executable,
            "driver_sha256": sha(__file__),
            "elapsed_seconds": time.monotonic() - started,
            "cpu_seconds": observed_cpu,
            "cumulative_cpu_seconds": prior_cpu + observed_cpu,
            "bytes_before_usage_receipt": size,
            "within_observed_bounds": within,
            "paid_model_calls": 0,
            "session_tokens": None,
            "scope": "Observed driver/child process usage; interpreter startup excluded; not an OS-wide resource enforcement claim.",
        },
    )
    print(json.dumps(result, indent=2))
    return code if within else 1


if __name__ == "__main__":
    raise SystemExit(main())
