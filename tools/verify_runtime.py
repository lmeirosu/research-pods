"""Exercise an isolated pod through the shipped CLI, HTTP API and optional browser."""

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research_pods.web import server as server

ROOT = Path(__file__).resolve().parents[1]


def remove_temporary(directory):
    def onerror(function, path, error):
        if not isinstance(error[1], FileNotFoundError):
            raise error[1]

    shutil.rmtree(directory, onerror=onerror)


class PreservationError(RuntimeError):
    """A check failed and its diagnostics could not be copied; the original attempt is kept."""

    def __init__(self, primary, copy_error, recovery):
        self.primary, self.recovery = primary, recovery
        self.copy_error = type(copy_error).__name__
        super().__init__(
            f"{type(primary).__name__}: {primary}; diagnostic copy failed ({self.copy_error}); "
            f"original failed attempt retained privately at {recovery}"
        )


def keep_private(output, pod, failures):
    """Keep failed-attempt stderr and the child dashboard log in an owner-only directory."""
    if output is None:
        return None
    folder = output.parent / (output.stem + "-private")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    saved = [(f"{index:02d}-{name}.stderr", text) for index, (name, text) in enumerate(failures)]
    log = pod / ".pod" / "dashboard.log"
    if log.is_file() and not log.is_symlink():
        saved.append(("dashboard.log", log.read_text(errors="replace")))
    for name, text in saved:
        fd = os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
    return folder


def verify(browser=False, output=None):
    temporary = Path(tempfile.mkdtemp(prefix="research-pods-runtime-"))
    pod = temporary / "pod"
    events = []
    failures = []
    info = None
    stopped = False
    preserved = True

    def cli(tool, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / tool), *map(str, args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=25,
        )
        if result.returncode != expected:
            failures.append((f"{Path(tool).stem}-{args[0]}", result.stderr))
            raise AssertionError(
                f"{tool} {args[0]} returned {result.returncode}; expected {expected}; "
                "its stderr is kept privately beside the report"
            )
        return result.stdout

    def request(route, expected=200, auth=True, method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=5)
        request_headers = dict(headers or {})
        if auth:
            request_headers["Authorization"] = "Bearer " + info["token"]
        try:
            connection.request(method, route, headers=request_headers)
            response = connection.getresponse()
            body = response.read()
            assert response.status == expected, (route, response.status, expected)
            return body
        finally:
            connection.close()

    def snapshot():
        return json.loads(request("/api/snapshot"))

    try:
        cli("pod_status.py", "init", pod, "--name", "release-verification-fixture")
        info = server.private_info(pod / ".pod/dashboard.json")
        assert snapshot()["status"]["state"] == "setup"
        assert b"Research Pods" in request("/", auth=False)
        request("/api/snapshot", expected=401, auth=False)
        request("/api/snapshot", expected=403, headers={"Origin": "https://invalid.example"})
        events.append("setup starts the real authenticated loopback dashboard")
        cli(
            "pod_dashboard.py",
            "register-agent",
            pod,
            "--id",
            "fixture",
            "--name",
            "Verification fixture",
            "--host-id",
            "verification-fixture",
            "--thread-id",
            "not-a-codex-agent",
        )
        success = "from pathlib import Path; Path('success.json').write_text('{\"result\":42}')"
        failure = "from pathlib import Path; Path('failure.txt').write_text('preserved failure'); raise SystemExit(7)"
        cli(
            "pod_dashboard.py",
            "run",
            pod,
            "--id",
            "success",
            "--owner",
            "fixture",
            "--goal",
            "Check output delivery",
            "--",
            sys.executable,
            "-c",
            success,
        )
        cli(
            "pod_dashboard.py",
            "run",
            pod,
            "--id",
            "failure",
            "--owner",
            "fixture",
            "--goal",
            "Keep failed execution evidence",
            "--",
            sys.executable,
            "-c",
            failure,
            expected=7,
        )
        report = json.loads(
            cli(
                "pod_dashboard.py",
                "report",
                pod,
                "--agent",
                "fixture",
                "--run",
                "success",
                "--state",
                "done",
                "--summary",
                "Checked value 42",
                "--output",
                "success.json",
            )
        )
        cli(
            "pod_dashboard.py",
            "report",
            pod,
            "--agent",
            "fixture",
            "--run",
            "failure",
            "--state",
            "blocked",
            "--summary",
            "Expected exit 7",
            "--output",
            "failure.txt",
        )
        state = snapshot()
        runs = {run["id"]: run for run in state["runs"]}
        assert runs["success"]["state"] == "complete" and runs["failure"]["state"] == "failed"
        assert state["agents"][0]["runtime"]["state"] == "unknown"
        artifact_id = report["output_ids"][0]
        preview = json.loads(request("/api/artifacts/" + artifact_id))
        raw = request("/api/artifacts/" + artifact_id + "/download")
        assert json.loads(preview["text"]) == {"result": 42}
        assert hashlib.sha256(raw).hexdigest() == preview["sha256"]
        history = json.loads(request("/api/events?agent_id=fixture"))
        assert history["total"] > 0
        request("/api/agents/start", expected=404, method="POST")
        request("/api/artifacts/unregistered", expected=404)
        events.append("successful and failed commands retain separate runs, outputs and history")
        if browser:
            env = {
                **os.environ,
                "VERIFICATION_POD": str(pod),
                "VERIFICATION_OUTPUT": str(output.parent if output else temporary),
            }
            result = subprocess.run(
                ["node", str(ROOT / "verification/runtime-browser.mjs")],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=35,
            )
            if result.returncode:
                raise AssertionError(
                    "Real-server browser check failed: "
                    + result.stderr[-1500:].replace(info["token"], "[redacted]")
                )
            events.append(
                "browser selected each run, inspected outputs and opened agent history on the real API"
            )
        (pod / "success.json").write_text('{"result":0}')
        changed = json.loads(request("/api/artifacts/" + artifact_id))
        assert changed["state"] == "changed"
        previous_token = info["token"]
        assert server.stop(pod)["stopped"]
        info = server.launch(pod)
        assert info["token"] != previous_token
        assert json.loads(request("/api/events?agent_id=fixture"))["total"] == history["total"]
        assert json.loads(request("/api/artifacts/" + artifact_id))["state"] == "changed"
        log = (pod / ".pod/dashboard.log").read_text()
        assert previous_token not in log and info["token"] not in log
        events.append(
            "changed evidence and history survive restart; credentials rotate and stay out of logs"
        )
        return {
            "status": "passed",
            "checks": events,
            "scope": "Real local processes and API; explicit fixture identity, no Codex agents or model calls.",
        }
    except BaseException as primary:
        try:
            keep_private(output, pod, failures)
        except Exception as copy_error:
            preserved = False
            with contextlib.suppress(OSError):
                os.chmod(temporary, 0o700)
            raise PreservationError(primary, copy_error, temporary) from primary
        raise
    finally:
        if (pod / ".pod/dashboard.json").exists():
            stopped = server.stop(pod).get("stopped", False)
        else:
            stopped = True
        if preserved and stopped:
            remove_temporary(temporary)
        elif preserved:
            raise RuntimeError(
                f"Verification viewer did not stop; recovery files retained at {temporary}"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    def interrupted(signum, frame):
        raise RuntimeError("Runtime verification interrupted")

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        result = verify(args.browser, args.output)
    except Exception as exc:
        result = {"status": "failed", "error": str(exc), "traceback": traceback.format_exc()}
        if isinstance(exc, PreservationError):
            result.update(
                primary_error=f"{type(exc.primary).__name__}: {exc.primary}",
                diagnostic_copy_error=exc.copy_error,
                recovery_workspace=str(exc.recovery),
            )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
