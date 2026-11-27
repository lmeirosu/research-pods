"""Build the pinned Zig repository linter, prove its negative controls, then lint this tree.

Exit 0 only when the Zig unit tests, every adverse fixture and the real
repository facts pass. Exit 2 when the pinned toolchain is unavailable, so a
missing tool is reported as blocked rather than passed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from repository_facts import facts, inventory

ROOT = Path(__file__).resolve().parents[1]
ZIG_VERSION = "0.17.1"
LINTER = "verification/repository.zig"
FIXTURES = "verification/test_repository_lint.py"


def source_digest(root):
    """Digest of every product path and its bytes, to prove the checks wrote nothing there."""
    digest = hashlib.sha256()
    for name in inventory(root):
        path = root / name
        if path.is_symlink():
            content = os.readlink(path).encode()
        elif path.is_file():
            content = path.read_bytes()
        else:
            content = b"<missing>"
        digest.update(name.encode() + b"\0" + hashlib.sha256(content).digest())
    return digest.hexdigest()


def step(name, argv, log_dir, env=None):
    log = log_dir / f"{name}.log"
    with log.open("wb") as stream:
        code = subprocess.run(
            argv, stdout=stream, stderr=subprocess.STDOUT, env=env, timeout=300
        ).returncode
    return {"status": "passed" if code == 0 else "failed", "exit_code": code, "log": log.name}


def run(root, zig, output):
    root = root.resolve()
    report = {
        "schema_version": 1,
        "status": "failed",
        "zig": {"path": zig, "version": None},
        "linter_sha256": hashlib.sha256((root / LINTER).read_bytes()).hexdigest(),
        "steps": {},
        "scope": "Named repository contracts from Git inventory and Python token/AST facts. "
        "Not a Python semantic check, style check, security audit or scientific judgement.",
    }
    version = subprocess.run(
        [zig, "version"], capture_output=True, text=True, timeout=30
    ).stdout.strip()
    report["zig"]["version"] = version
    if version != ZIG_VERSION:
        report["status"] = "blocked"
        report["reason"] = f"Expected Zig {ZIG_VERSION}, found {version or 'no version'}"
        return report
    before = source_digest(root)
    cache = ["--cache-dir", str(output / "zig-cache")]
    binary = output / "repository-lint"
    steps = report["steps"]
    steps["zig-fmt"] = step("zig-fmt", [zig, "fmt", "--check", str(root / LINTER)], output)
    steps["zig-unit"] = step("zig-unit", [zig, "test", str(root / LINTER), *cache], output)
    steps["build"] = step(
        "build",
        [zig, "build-exe", str(root / LINTER), "-O", "ReleaseSafe", f"-femit-bin={binary}", *cache],
        output,
    )
    if steps["build"]["status"] == "passed":
        steps["negative-controls"] = step(
            "negative-controls",
            [sys.executable, str(root / FIXTURES), "-v"],
            output,
            env={**os.environ, "REPOSITORY_LINTER": str(binary), "PYTHONDONTWRITEBYTECODE": "1"},
        )
        inventory = output / "facts.json"
        inventory.write_text(json.dumps(facts(root), indent=2) + "\n", encoding="utf-8")
        report["facts_sha256"] = hashlib.sha256(inventory.read_bytes()).hexdigest()
        steps["repository"] = step("repository", [str(binary), str(inventory)], output)
    after = source_digest(root)
    report["source"] = {
        "before_sha256": before,
        "after_sha256": after,
        "unchanged": before == after,
    }
    required = ("zig-fmt", "zig-unit", "build", "negative-controls", "repository")
    passed = all(steps.get(name, {}).get("status") == "passed" for name in required)
    report["status"] = "passed" if passed and before == after else "failed"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--zig", default=os.environ.get("ZIG", "zig"))
    parser.add_argument("--output", type=Path, help="New directory for logs, facts and report.json")
    args = parser.parse_args(argv)
    zig = shutil.which(args.zig)
    if zig is None:
        print(f"blocked: Zig {ZIG_VERSION} unavailable; set ZIG or --zig", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="pod-repository-check-") as temporary:
        output = args.output.resolve() if args.output else Path(temporary)
        output.mkdir(parents=True, exist_ok=args.output is None)
        report = run(args.root, zig, output)
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        for name, result in report["steps"].items():
            print(f"{name}: {result['status']}")
            if result["status"] != "passed":
                print((output / result["log"]).read_text(encoding="utf-8", errors="replace"))
        print(
            f"repository contracts: {report['status']}"
            + (f" ({report['reason']})" if "reason" in report else "")
        )
    return {"passed": 0, "blocked": 2}.get(report["status"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
