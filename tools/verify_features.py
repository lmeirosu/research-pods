"""Run feature checks and save evidence for this exact source tree."""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from source_manifest import ROOT, fingerprint

CHECKS = {
    "inquiry-workflow": (
        [os.environ.get("POD_SCIENCE_PYTHON", sys.executable), "examples/live-inquiries/replay.py"],
        120,
    ),
    "science": (
        [os.environ.get("POD_SCIENCE_PYTHON", sys.executable), "tools/verify_science.py"],
        180,
    ),
    "handoff-workflow": ([sys.executable, "examples/consequential-handoff/replay.py"], 90),
    "impact-workflow": (
        [sys.executable, "examples/harness-impact/run.py", "--author", "verification fixture"],
        90,
    ),
    "python": ([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"], 120),
    "frontend": (
        ["node", "--test", "dashboard/tests/model.test.mjs", "dashboard/tests/polling.test.mjs"],
        30,
    ),
    "formal": (["node", "verification/formal.mjs"], 120),
    "storage-contracts": ([sys.executable, "verification/storage_contracts.py"], 60),
    "runtime": ([sys.executable, "tools/verify_runtime.py"], 60),
    "research-runtime": ([sys.executable, "tools/verify_research.py"], 60),
    "links": ([sys.executable, "tools/check_links.py"], 30),
    "examples": ([sys.executable, "examples/replay.py", "all"], 30),
    "bundle": (["node", "dashboard/build.mjs", "--check"], 60),
    "research-browser": ([sys.executable, "tools/verify_research.py", "--browser"], 90),
    "browser": (["node", "dashboard/tests/browser-check.mjs"], 180),
    "integration-browser": ([sys.executable, "tools/verify_runtime.py", "--browser"], 90),
    "manifest": ([sys.executable, "tools/source_manifest.py"], 30),
    "directory-plugins": ([sys.executable, "tools/claude_directory.py"], 60),
    "ruff": (["ruff", "check", "."], 60),
    "ruff-format": (["ruff", "format", "--check", "."], 60),
    "repository": ([sys.executable, "tools/verify_repository.py"], 300),
    "workflow-security": (["zizmor", "--offline", ".github"], 60),
    "tla-verifier": (
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "verification/tla",
            "-p",
            "test_verifier.py",
        ],
        60,
    ),
    "tla": ([sys.executable, "verification/tla/verify.py"], 600),
    "distribution": ([sys.executable, "tools/verify_distribution.py", "--sdist"], 900),
    "package-index": ([sys.executable, "tools/verify_package_index.py"], 180),
}
QUICK = {
    "python",
    "frontend",
    "formal",
    "storage-contracts",
    "runtime",
    "links",
    "examples",
    "research-runtime",
}
DEPENDENCIES = {
    "research-browser": ["bundle"],
    "browser": ["bundle"],
    "integration-browser": ["bundle"],
    "package-index": ["distribution"],
}
OUTPUT_FILE = {
    "formal",
    "storage-contracts",
    "runtime",
    "integration-browser",
    "research-runtime",
    "research-browser",
    "package-index",
}
OUTPUT_DIRECTORY = {
    "science",
    "impact-workflow",
    "handoff-workflow",
    "inquiry-workflow",
    "repository",
    "tla",
    "distribution",
}
REQUIRED_ENVIRONMENT = {"tla": ("TLA2TOOLS_JAR", "TLC_JAVA")}


def feature_map(root=ROOT):
    value = json.loads((root / "verification/features.json").read_text())
    if value.get("schema_version") != 1 or not value.get("features"):
        raise ValueError("Expected a nonempty version 1 feature map")
    ids = set()
    for feature in value["features"]:
        if (
            feature["id"] in ids
            or not feature["evidence"]
            or not feature["reach"]
            or not feature["limit"]
        ):
            raise ValueError(f"Incomplete or duplicate feature: {feature['id']}")
        ids.add(feature["id"])
        for item in feature["evidence"]:
            if item["check"] not in CHECKS:
                raise ValueError(f"Unknown check: {item['check']}")
        for item in [*feature["evidence"], *({"path": p} for p in feature["sources"])]:
            path = root / item["path"]
            if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
                raise ValueError(f"Missing or unsafe feature reference: {item['path']}")
            if item.get("symbol"):
                symbols = {
                    node.name
                    for node in ast.walk(ast.parse(path.read_text()))
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                }
                if item["symbol"] not in symbols:
                    raise ValueError(f"Missing evidence symbol: {item['path']}:{item['symbol']}")
    return value["features"]


def render_map(features):
    lines = [
        "# Feature map",
        "",
        "Generated from [features.json](../verification/features.json). Update that file when a feature changes.",
        "",
        "The evidence column names executable checks, not a claim that they passed in your checkout.",
        "Run [verification](development.md) to get current results, source hashes and uncovered checks.",
        "",
        "| Feature | How users and agents reach it | What checks it | Scope and limits |",
        "| --- | --- | --- | --- |",
    ]
    for feature in features:
        evidence = "; ".join(
            f"[{item.get('symbol', item['path'].split('/')[-1])}](../{item['path']}) (`{item['check']}`)"
            for item in feature["evidence"]
        )
        sources = ", ".join(f"[{Path(p).name}](../{p})" for p in feature["sources"])
        lines.append(
            f"| **{feature['name']}** · `{feature['id']}` | {feature['reach']}<br>{sources} | {evidence} | {feature['limit']} |"
        )
    return "\n".join(lines) + "\n"


def selection(features, profile, selected, checks=()):
    unknown = set(selected) - {f["id"] for f in features}
    if unknown:
        raise ValueError("Unknown features: " + ", ".join(sorted(unknown)))
    unknown = set(checks) - set(CHECKS)
    if unknown:
        raise ValueError("Unknown checks: " + ", ".join(sorted(unknown)))
    required = {
        e["check"] for f in features if not selected or f["id"] in selected for e in f["evidence"]
    }
    if checks:
        required = set(checks) | (required if selected else set())
    elif not selected:
        required = set(CHECKS) if profile == "release" else QUICK.copy()
    for check in list(required):
        required.update(DEPENDENCIES.get(check, []))
    return required


def run_check(command, timeout, log, env, cwd=ROOT):
    if not shutil.which(command[0]):
        return {"status": "blocked", "reason": f"Required executable unavailable: {command[0]}"}
    started = time.monotonic()
    with log.open("wb") as stream:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            return {
                "status": "failed",
                "reason": "Timed out",
                "seconds": round(time.monotonic() - started, 3),
            }
    return {
        "status": "passed" if code == 0 else "blocked" if code == 2 else "failed",
        "exit_code": code,
        "seconds": round(time.monotonic() - started, 3),
        "log": log.name,
    }


def coverage(features, results):
    covered = []
    for feature in features:
        required = sorted({item["check"] for item in feature["evidence"]})
        missing = [key for key in required if results.get(key, {}).get("status") != "passed"]
        covered.append(
            {
                "id": feature["id"],
                "status": "checked" if not missing else "incomplete",
                "required_checks": required,
                "unproven_checks": missing,
                "limit": feature["limit"],
            }
        )
    return covered


def prepare_output(path):
    if path.exists() and any(path.iterdir()):
        raise ValueError(
            "Use a new or empty output directory; existing verification evidence is preserved"
        )
    path.mkdir(parents=True, exist_ok=True)
    try:
        with (path / ".owner").open("x") as owner:
            owner.write(str(os.getpid()) + "\n")
    except FileExistsError as exc:
        raise ValueError("Verification output is already reserved; use a new directory") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["quick", "release"], default="quick")
    parser.add_argument("--feature", action="append", default=[])
    parser.add_argument(
        "--check", action="append", default=[], help="Run a named check and its prerequisites"
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--write-map", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    features = feature_map()
    rendered = render_map(features)
    if args.write_map:
        (ROOT / "docs/feature-map.md").write_text(rendered)
        return 0
    if args.list:
        for feature in features:
            print(f"{feature['id']}: {feature['reach']}")
        return 0
    if (ROOT / "docs/feature-map.md").read_text() != rendered:
        raise ValueError("Feature map is stale; run with --write-map")
    required = selection(features, args.profile, args.feature, args.check)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = (args.output or ROOT / ".verification" / stamp).resolve()
    prepare_output(output)
    before = fingerprint()
    results = {}
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "DASHBOARD_QA_DIR": str(output / "browser"),
    }
    for key, (command, timeout) in CHECKS.items():
        if key not in required:
            results[key] = {"status": "not_run"}
            continue
        missing = [name for name in REQUIRED_ENVIRONMENT.get(key, ()) if not env.get(name)]
        if any(results.get(dep, {}).get("status") != "passed" for dep in DEPENDENCIES.get(key, [])):
            results[key] = {"status": "blocked", "reason": "Required prerequisite did not pass"}
        elif missing:
            results[key] = {
                "status": "blocked",
                "reason": "Required tool location unset: " + ", ".join(missing),
            }
        else:
            command = command.copy()
            if key in OUTPUT_FILE:
                command += ["--output", str(output / f"{key}.json")]
            if key in OUTPUT_DIRECTORY:
                command += ["--output", str(output / key)]
            results[key] = run_check(command, timeout, output / f"{key}.log", env)
        print(f"{key}: {results[key]['status']}", flush=True)
    source_error = None
    try:
        after = fingerprint()
    except (OSError, ValueError) as exc:
        after = None
        source_error = str(exc)
    passed = all(results[key]["status"] == "passed" for key in required) and before == after
    revision, dirty = None, None
    if (ROOT / ".git").exists():
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT))
    report = {
        "schema_version": 1,
        "status": "passed" if passed else "incomplete",
        "profile": args.profile,
        "selected_features": args.feature,
        "selected_checks": args.check,
        "release_ready": passed
        and not args.feature
        and not args.check
        and args.profile == "release",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "commit": revision,
            "git_dirty": dirty,
            "sha256": before,
            "unchanged_during_checks": before == after,
            "after_sha256": after,
            "error": source_error,
        },
        "checks": results,
        "features": coverage(features, results),
        "scope": "Software checks on the recorded source tree. Bounded formal contracts; no proof of all code, live Codex availability or scientific validity.",
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['status']}: {output / 'report.json'}; release ready: {report['release_ready']}")
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None
