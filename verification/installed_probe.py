"""Exercise an installed runtime from outside its source checkout."""

import json
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

import research_pods
from research_pods import harness
from research_pods.pod.registry import Store
from research_pods.research.ledger import view


def cli(*args, expected=0):
    result = subprocess.run(
        [sys.executable, "-I", "-m", "research_pods", *map(str, args)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"Installed command {args[:2]} exited {result.returncode}: {result.stderr}"
        )
    return result.stdout


def main():
    root = Path.cwd().resolve()
    package = Path(research_pods.__file__).resolve()
    assert package.is_relative_to(Path(sys.prefix).resolve()), (
        f"Runtime imported from outside the environment: {package}"
    )
    script = Path(sys.executable).with_name("research-pods")
    entry = subprocess.run(
        [str(script), "pod", "--help"], capture_output=True, text=True, timeout=30
    )
    assert entry.returncode == 0 and "init" in entry.stdout, entry.stderr
    pod = root / "pod"
    cli("pod", "init", pod, "--name", "installed-contract", "--no-dashboard")
    for name in ("POD.md", "REVIEW.md", "pod.json"):
        assert (pod / name).is_file(), f"Packaged template missing after init: {name}"
    recorded = json.loads((pod / "pod.json").read_text())["framework_version"]
    version = subprocess.run([str(script), "--version"], capture_output=True, text=True, timeout=30)
    assert version.returncode == 0, version.stderr
    assert version.stdout == f"research-pods {recorded}\n", (version.stdout, recorded)
    cli(
        "dashboard",
        "run",
        pod,
        "--id",
        "success",
        "--goal",
        "Installed arithmetic control",
        "--",
        sys.executable,
        "-I",
        "-c",
        'from pathlib import Path;Path("result.txt").write_text("4\\n")',
    )
    cli(
        "dashboard",
        "run",
        pod,
        "--id",
        "failure",
        "--goal",
        "Nonzero exit stays failed",
        "--",
        sys.executable,
        "-I",
        "-c",
        "raise SystemExit(5)",
        expected=5,
    )
    store = Store(pod)
    records, _ = store.entities()
    states = {run["id"]: run["state"] for run in records["run"]}
    assert states == {"success": "complete", "failure": "failed"}, states
    store.record(
        {"kind": "artifact", "id": "result", "data": {"run_id": "success", "path": "result.txt"}}
    )
    assert view(pod)["current"] is None
    project = root / "task"
    project.mkdir()
    (project / "data.json").write_text("[2,4,6]")
    (project / "task.py").write_text(
        "import json,sys\nfrom pathlib import Path\n"
        "values=json.loads(Path(sys.argv[1]).read_text())\n"
        'Path(sys.argv[2],"mean.json").write_text(json.dumps({"mean":sum(values)/len(values)}))\n'
    )
    (project / "check.py").write_text(
        "import json,sys\nfrom pathlib import Path\n"
        "values=json.loads(Path(sys.argv[1]).read_text())\n"
        'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass" if values==[2,4,6] else "fail",'
        '"summary":"Exact arithmetic fixture input","limitations":["Installation control only"]}))\n'
    )
    spec = {
        "schema_version": 1,
        "id": "arithmetic",
        "title": "Installed snapshot execution",
        "science": dict.fromkeys(
            harness.SCIENCE_FIELDS, "Installation fixture; mean of three declared numbers"
        ),
        "files": [
            {"id": name, "path": name + extension, "kind": kind}
            for name, extension, kind in [
                ("task", ".py", "code"),
                ("check", ".py", "code"),
                ("data", ".json", "data"),
            ]
        ],
        "command": {"script": "task", "args": ["{file:data}", "{output}"]},
        "checks": [
            {
                "id": "input",
                "script": "check",
                "args": ["{file:data}", "{output}"],
                "required": True,
                "scope": "Exact fixture data",
            }
        ],
        "environment": "Python standard library",
        "authority": "Local installation control",
        "limitations": ["Not scientific acceptance"],
    }
    harness.create(pod, spec, project)
    result = harness.run(pod, "arithmetic", 1, "installed-harness")
    assert result["status"] == "pass", result
    outputs = list((pod / "runs/installed-harness").rglob("mean.json"))
    assert len(outputs) == 1 and json.loads(outputs[0].read_text()) == {"mean": 4.0}
    cli("dashboard", "start", pod)
    try:
        info = json.loads((pod / ".pod/dashboard.json").read_text())
        origin = f"http://127.0.0.1:{info['port']}"
        with urlopen(origin, timeout=10) as response:
            assert b"<!doctype html>" in response.read().lower()
        with urlopen(origin + "/assets/app.js", timeout=10) as response:
            assert len(response.read()) > 1000
        request = Request(
            origin + "/api/artifacts/result", headers={"Authorization": "Bearer " + info["token"]}
        )
        with urlopen(request, timeout=10) as response:
            assert json.load(response)["text"] == "4\n"
    finally:
        cli("dashboard", "stop", pod)
    assert not (pod / ".pod/dashboard.json").exists()
    print(
        json.dumps(
            {
                "installed_workflows": "passed",
                "runtime_version": recorded,
                "checks": [
                    "entry-point",
                    "version",
                    "templates",
                    "init",
                    "success",
                    "failure",
                    "registry",
                    "research",
                    "harness",
                    "viewer",
                    "preview",
                    "shutdown",
                ],
            }
        )
    )


if __name__ == "__main__":
    main()
