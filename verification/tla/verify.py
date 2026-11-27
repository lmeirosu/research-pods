"""Run two finite TLC models and preserve scoped counterexample controls."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JAR_SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"
CASES = (
    ("run-safety", "RunAdmission", None, None),
    ("run-invalid-admission", "RunAdmission", "BadAdmission", "NoInvalidStart"),
    ("run-wrong-receipt", "RunAdmission", "BadReceipt", "ReceiptsMatch"),
    ("run-reopened-terminal", "RunAdmission", "BadTerminal", "NoTerminalReopen"),
    ("run-publication-witness", "RunAdmission", None, "NoPublishedReceipt"),
    ("snapshot-safety", "SnapshotPublication", None, None),
    ("snapshot-repinned-source", "SnapshotPublication", "BadPin", "PublishedOriginalPins"),
    (
        "snapshot-candidate-is-publication",
        "SnapshotPublication",
        "BadPublish",
        "ViewNeedsPublication",
    ),
    ("snapshot-late-arrival-completes", "SnapshotPublication", "BadPending", "PendingStaysPending"),
    ("snapshot-completion-witness", "SnapshotPublication", None, "NoCompleteSnapshot"),
)
LIMITS = [
    "Finite specification instances only; not a proof of Python, filesystem, HTTP, scientific validity or all instance sizes.",
    "Run model: two actors and two run identities; snapshot model: two actors, one snapshot identity and two files.",
    "No liveness property or fairness claim is checked. Terminal self-loops represent deliberate quiescence.",
    "Abstract byte identities assume collision-free digests; recorded view observations are not an atomic multi-file filesystem snapshot.",
    "Negative controls mutate the models. Implementation regressions are separate evidence, not run or certified by this command.",
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def configuration(raw, mutation, invariant):
    if mutation:
        old = f"  {mutation} = FALSE"
        if raw.count(old) != 1:
            raise ValueError("Mutation target changed; review the control")
        raw = raw.replace(old, f"  {mutation} = TRUE")
    if invariant:
        head, rest = raw.split("INVARIANTS\n", 1)
        _, tail = rest.split("CHECK_DEADLOCK", 1)
        raw = head + f"INVARIANTS\n  TypeOK\n  {invariant}\nCHECK_DEADLOCK" + tail
    return raw


def classify(code, output, expected_invariant=None):
    counts = re.findall(
        r"([\d,]+) states generated, ([\d,]+) distinct states found, ([\d,]+) states left on queue",
        output,
    )
    stats = (
        dict(
            zip(
                ("generated", "distinct", "queued"),
                (int(v.replace(",", "")) for v in counts[-1]),
                strict=True,
            )
        )
        if counts
        else None
    )
    states = len(re.findall(r"^State \d+:", output, re.MULTILINE))
    violated = re.findall(r"Invariant (\w+) is violated", output)
    if expected_invariant:
        passed = (
            code == 12
            and violated == [expected_invariant]
            and states >= 2
            and "The behavior up to this point is:" in output
            and stats is not None
            and "Finished in " in output
        )
    else:
        passed = (
            code == 0
            and "Model checking completed. No error has been found." in output
            and not violated
            and not re.search(r"^Error:", output, re.MULTILINE)
            and stats is not None
            and stats["distinct"] > 1
            and stats["queued"] == 0
            and "Finished in " in output
        )
    return {
        "status": "passed" if passed else "failed",
        "expected_invariant": expected_invariant,
        "violated_invariants": violated,
        "trace_states": states,
        "states": stats,
        "exit_code": code,
    }


def verify(output, jar, java, timeout=60):
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "status": "failed",
        "method": "TLC exhaustive finite-state model checking",
        "implementation_verified": False,
        "liveness_checked": False,
        "cases": {},
        "limitations": LIMITS,
        "driver_sha256": sha(Path(__file__).read_bytes()),
    }
    try:
        jar = jar.resolve(strict=True)
        actual = sha(jar.read_bytes())
        report["tool"] = {
            "jar_sha256": actual,
            "expected_jar_sha256": JAR_SHA256,
            "release": "tlaplus v1.7.4",
            "publisher_checksum_verified": False,
        }
        if actual != JAR_SHA256:
            raise ValueError("TLC artifact does not match the reviewed acquisition digest")
        java_path = shutil.which(str(java))
        if java_path is None:
            raise ValueError("Java executable is unavailable")
        version = subprocess.run(
            [java_path, "-version"], capture_output=True, text=True, timeout=10
        )
        (output / "java-version.log").write_text(version.stdout + version.stderr)
        if version.returncode:
            raise ValueError("Java version query failed")
        report["tool"]["java_version"] = (version.stdout + version.stderr).strip()
        for name, model, mutation, invariant in CASES:
            case = output / name
            case.mkdir()
            source = (ROOT / (model + ".tla")).read_bytes()
            base = (ROOT / (model + ".cfg")).read_text()
            cfg = configuration(base, mutation, invariant).encode()
            (case / (model + ".tla")).write_bytes(source)
            (case / (model + ".cfg")).write_bytes(cfg)
            command = [
                java_path,
                "-Xmx512m",
                "-XX:+UseParallelGC",
                "-cp",
                str(jar),
                "tlc2.TLC",
                "-workers",
                "1",
                "-seed",
                "0",
                "-fp",
                "0",
                "-coverage",
                "1",
                "-metadir",
                str(case / "states"),
                "-config",
                model + ".cfg",
                model,
            ]
            started = time.monotonic()
            try:
                process = subprocess.run(
                    command, cwd=case, capture_output=True, text=True, timeout=timeout
                )
                log = process.stdout + process.stderr
                result = classify(process.returncode, log, invariant)
            except subprocess.TimeoutExpired as exc:

                def decoded(value):
                    return (
                        value.decode(errors="replace") if isinstance(value, bytes) else value or ""
                    )

                log = decoded(exc.stdout) + decoded(exc.stderr)
                result = {"status": "incomplete", "error": "TLC timeout; exploration not completed"}
            (case / "tlc.log").write_text(log)
            result.update(
                model=model,
                model_sha256=sha(source),
                configuration_sha256=sha(cfg),
                base_configuration_sha256=sha(base.encode()),
                mutation=mutation,
                kind="model-mutation"
                if mutation
                else "reachability-witness"
                if invariant
                else "safety",
                seconds=round(time.monotonic() - started, 3),
                log=f"{name}/tlc.log",
                log_sha256=sha(log.encode()),
                command=command,
            )
            report["cases"][name] = result
            print(f"{name}: {result['status']}", flush=True)
        report["status"] = (
            "passed" if all(v["status"] == "passed" for v in report["cases"].values()) else "failed"
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jar", type=Path, default=os.environ.get("TLA2TOOLS_JAR"))
    parser.add_argument("--java", default=os.environ.get("TLC_JAVA", "java"))
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()
    if args.jar is None or args.timeout < 1:
        parser.error("Supply --jar or TLA2TOOLS_JAR and a positive timeout")
    try:
        report = verify(args.output.resolve(), args.jar, args.java, args.timeout)
    except OSError as exc:
        print(f"Cannot reserve new output: {exc}", file=sys.stderr)
        return 2
    print(f"{report['status']}: {args.output.resolve() / 'report.json'}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
