"""Fresh preflight evidence and execution through the existing tracked runner."""

import os
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

from .core import (
    SCIENCE_FIELDS,
    _saved,
    environment,
    fields,
    now,
    strings,
    text,
    validate,
    version_path,
)
from .impact import impact_view
from .storage import MAX_JSON, Tree, digest, encode, identifier, parse_json, pod_tree


def _runner(path=None):
    if path is None:
        from ..pod import runner

        path = Path(runner.__file__).absolute()
        with Tree(path.parent) as tree:
            raw = tree.read(path.name)
        return runner, {"path": str(path), "sha256": digest(raw)}
    path = Path(path).absolute()
    with Tree(path.parent) as tree:
        raw = tree.read(path.name)
    module = ModuleType("_research_pods_tracked_runner")
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module, {"path": str(path), "sha256": digest(raw)}


def _snapshot_integrity(tree, base, manifest):
    errors = []
    for item in manifest["files"]:
        try:
            if digest(tree.read(base + "/work/" + item["path"])) != item["sha256"]:
                errors.append("changed snapshot: " + item["id"])
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    return errors


def _invoke(tree, store, runner, manifest, base, run_id, command, output, label):
    files = {f["id"]: str(tree.root / base / "work" / f["path"]) for f in manifest["files"]}
    output_path = str(tree.root / output)
    args = [
        output_path if a == "{output}" else files[a[6:-1]] if a.startswith("{file:") else a
        for a in command["args"]
    ]
    plan = {
        "work": str(tree.root / base / "work"),
        "script": files[command["script"]],
        "args": args,
        "files": [{"path": files[f["id"]], "sha256": f["sha256"]} for f in manifest["files"]],
    }
    plan_path = base + "/plans/" + run_id + ".json"
    raw = encode(plan)
    tree.write(plan_path, raw)
    adapter = str(tree.root / base / "adapter.py")
    options = SimpleNamespace(
        id=run_id,
        title=label,
        goal=manifest["spec"]["science"]["question"] or label,
        owner="harness",
    )
    code = runner.run_process(
        store,
        options,
        [sys.executable, "-I", "-B", adapter, str(tree.root / plan_path), digest(raw)],
    )
    return code, {"plan": plan_path, "sha256": digest(raw)}


def _assessment(tree, path, returncode):
    if returncode != 0:
        return {
            "status": "fail",
            "summary": f"Check process failed with exit code {returncode}",
            "limitations": [],
        }
    try:
        raw = tree.read(path, MAX_JSON)
        value = parse_json(raw)
        fields(value, ("status", "summary", "limitations"), "check result")
        if value["status"] not in ("pass", "fail", "not-assessed"):
            raise ValueError("invalid check status")
        text(value["summary"], "check summary")
        strings(value["limitations"], "check limitations")
        return {**value, "result_sha256": digest(raw)}
    except FileNotFoundError:
        return {
            "status": "not-assessed",
            "summary": "Process completed without check.json",
            "limitations": ["Missing check evidence"],
        }
    except (OSError, ValueError, TypeError) as exc:
        return {
            "status": "fail",
            "summary": "Invalid check evidence: " + str(exc),
            "limitations": [],
        }


def _evidence(tree, bases):
    records, errors = [], []
    for base in bases:
        start = tree.root / base
        if not start.exists():
            continue
        for folder, directories, names in os.walk(start, followlinks=False):
            for name in list(directories):
                if (Path(folder) / name).is_symlink():
                    directories.remove(name)
                    errors.append("symlink output: " + str(Path(folder) / name))
            for name in sorted(names):
                relative = str((Path(folder) / name).relative_to(tree.root))
                try:
                    raw = tree.read(relative)
                    records.append({"path": relative, "sha256": digest(raw), "bytes": len(raw)})
                except (OSError, ValueError) as exc:
                    errors.append(str(exc))
    return records, errors


def _changed_evidence(tree, records):
    errors = []
    for item in records:
        try:
            if digest(tree.read(item["path"])) != item["sha256"]:
                errors.append("Previously assessed evidence changed: " + item["path"])
        except (OSError, ValueError) as exc:
            errors.append("Previously assessed evidence unavailable: " + str(exc))
    return errors


def _execute(root, harness_id, revision, run_id, execute, runner_path=None, impact_id=None):
    identifier(run_id)
    runner, runner_pin = _runner(runner_path)
    readiness = validate(root, harness_id, revision, impact_id=impact_id)
    with pod_tree(root) as tree:
        base = "runs/" + run_id
        with tree.lock():
            store = runner.Store(tree.root)
            records, _ = store.entities()
            child_ids = []
            if readiness["integrity"] == "pass":
                current, _ = _saved(tree, harness_id, revision)
                child_ids = [
                    run_id + "-check-" + str(n)
                    for n, c in enumerate(current["spec"]["checks"], 1)
                    if c["script"] is not None
                ]
            reserved = [run_id] + child_ids
            if any(r["id"] in reserved for r in records["run"]):
                raise ValueError("run or generated check ID already registered; use a new run ID")
            for name in reserved:
                try:
                    with tree.parent("runs/" + name) as (fd, leaf):
                        os.stat(leaf, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ValueError("run or generated check path already exists; use a new run ID")
            tree.mkdir(base, exclusive=True)
            for name in child_ids:
                tree.mkdir("runs/" + name, exclusive=True)
            store.record(
                [
                    {
                        "kind": "run",
                        "id": name,
                        "data": {
                            "state": "planned",
                            "title": "Harness " + name,
                            "owner": "harness",
                        },
                    }
                    for name in reserved
                ],
                create_only=True,
            )
        result = {
            "schema_version": 1,
            "run_id": run_id,
            "mode": "run" if execute else "check",
            "created_at": now(),
            "status": readiness["status"],
            "execution": "blocked",
            "harness": {
                "id": harness_id,
                "revision": revision,
                "manifest_sha256": readiness.get("manifest_sha256"),
            },
            "validation": readiness,
            "checks": [],
            "evidence": [],
            "runner": runner_pin,
            "limitations": readiness["limitations"],
            "authority_granted": False,
        }
        tracked_ids, evidence_bases, check_pins = [], [base], []
        try:
            if readiness["integrity"] == "pass":
                manifest, sha = _saved(tree, harness_id, revision)
                if sha != readiness["manifest_sha256"]:
                    raise ValueError("manifest changed after validation")
                result["harness"].update(
                    science_sha256=manifest["science_sha256"],
                    files=manifest["files"],
                    environment=manifest["environment"],
                )
                tree.write(base + "/manifest.json", encode(manifest))
                for item in manifest["files"]:
                    raw = tree.read(version_path(harness_id, revision) + "/files/" + item["path"])
                    if digest(raw) != item["sha256"]:
                        raise ValueError("source snapshot changed while preparing run")
                    tree.write(base + "/work/" + item["path"], raw)
                worker = Path(__file__).with_name("worker.py")
                with Tree(worker.parent) as source:
                    worker_bytes = source.read(worker.name)
                tree.write(base + "/adapter.py", worker_bytes)
                result["adapter_sha256"] = digest(worker_bytes)
                for number, definition in enumerate(manifest["spec"]["checks"], 1):
                    assessed = {
                        "status": "not-assessed",
                        "summary": "No check script supplied",
                        "limitations": [],
                    }
                    if definition["script"] is not None:
                        check_id = run_id + "-check-" + str(number)
                        tracked_ids.append(check_id)
                        evidence_bases.append("runs/" + check_id)
                        output = base + "/checks/" + definition["id"]
                        tree.mkdir(output, exclusive=True)
                        if _snapshot_integrity(tree, base, manifest):
                            raise ValueError("snapshot changed before check")
                        if digest(tree.read(base + "/adapter.py")) != result["adapter_sha256"]:
                            raise ValueError("adapter changed")
                        code, plan = _invoke(
                            tree,
                            store,
                            runner,
                            manifest,
                            base,
                            check_id,
                            definition,
                            output,
                            definition["scope"],
                        )
                        assessed = _assessment(tree, output + "/check.json", code)
                        assessed.update(run_id=check_id, plan=plan)
                        pins, pin_errors = _evidence(tree, [output, "runs/" + check_id])
                        if assessed.get("result_sha256"):
                            expected = next(
                                (p for p in pins if p["path"] == output + "/check.json"), None
                            )
                            if expected is None or expected["sha256"] != assessed["result_sha256"]:
                                pin_errors.append(
                                    "Check result changed immediately after assessment"
                                )
                        if pin_errors:
                            assessed["status"] = "fail"
                            assessed["limitations"].extend(pin_errors)
                        assessed["evidence"] = pins
                        check_pins.extend(pins)
                    result["checks"].append(
                        {
                            **assessed,
                            "id": definition["id"],
                            "required": definition["required"],
                            "scope": definition["scope"],
                        }
                    )
                errors = _snapshot_integrity(tree, base, manifest) + _changed_evidence(
                    tree, check_pins
                )
                fresh = validate(root, harness_id, revision, impact_id=impact_id)
                if fresh["integrity"] != "pass" or fresh.get("manifest_sha256") != sha:
                    errors.append("Source, manifest or environment changed during checks")
                required = [c for c in result["checks"] if c["required"]]
                known_science = all(
                    manifest["spec"]["science"][key] is not None for key in SCIENCE_FIELDS
                )
                status = (
                    "fail"
                    if errors or any(c["status"] == "fail" for c in required)
                    else "not-assessed"
                    if not required
                    or not known_science
                    or any(c["status"] != "pass" for c in required)
                    else "pass"
                )
                result["status"] = status
                result["limitations"].extend(errors)
                if not required:
                    result["limitations"].append("No required checks were assessed")
                if not known_science:
                    result["limitations"].append(
                        "One or more scientific contract fields are unassessed"
                    )
                if execute and status == "pass":
                    output = base + "/outputs"
                    tree.mkdir(output, exclusive=True)
                    if digest(tree.read(base + "/adapter.py")) != result["adapter_sha256"]:
                        raise ValueError("adapter changed")
                    tracked_ids.append(run_id)
                    code, plan = _invoke(
                        tree,
                        store,
                        runner,
                        manifest,
                        base,
                        run_id,
                        manifest["spec"]["command"],
                        output,
                        manifest["spec"]["title"],
                    )
                    result.update(
                        execution="complete"
                        if code == 0
                        else "cancelled"
                        if code == 130
                        else "failed",
                        returncode=code,
                        task_plan=plan,
                        status="pass" if code == 0 else "fail",
                    )
                elif not execute:
                    result["execution"] = "checks-only"
                errors = _snapshot_integrity(tree, base, manifest) + _changed_evidence(
                    tree, check_pins
                )
                if digest(tree.read(base + "/adapter.py")) != result["adapter_sha256"]:
                    errors.append("adapter changed during execution")
                if environment() != manifest["environment"]:
                    errors.append("environment changed during execution")
                if errors:
                    result["status"] = "fail"
                    result["limitations"].extend(errors)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            result["status"] = "fail"
            result["limitations"].append("Harness execution error: " + str(exc))
        evidence, errors = _evidence(tree, evidence_bases)
        result["evidence"] = evidence
        if errors:
            result["status"] = "fail"
            result["limitations"].extend(errors)
        result["finished_at"] = now()
        result["tracked_run_ids"] = tracked_ids
        result["impact"] = impact_view(root, harness_id, revision, impact_id)
        tree.write(base + "/harness-receipt.json", encode(result))
        records, _ = store.entities()
        prior = next(r for r in records["run"] if r["id"] == run_id)
        if prior["state"] == "planned":
            store.record(
                {
                    "kind": "run",
                    "id": run_id,
                    "data": {
                        "state": "complete"
                        if result["status"] == "pass"
                        else "failed"
                        if result["status"] == "fail"
                        else "stopped",
                        "finished_at": result["finished_at"],
                        "summary": "Harness " + result["status"] + "; " + result["execution"],
                    },
                }
            )
        store.record(
            {
                "kind": "artifact",
                "id": run_id + "-harness",
                "data": {
                    "run_id": run_id,
                    "path": base + "/harness-receipt.json",
                    "label": "Harness revision and check evidence",
                },
            }
        )
        return result


def check(root, harness_id, revision, run_id, *, runner_path=None, impact_id=None):
    return _execute(root, harness_id, revision, run_id, False, runner_path, impact_id)


def run(root, harness_id, revision, run_id, *, runner_path=None, impact_id=None):
    return _execute(root, harness_id, revision, run_id, True, runner_path, impact_id)
