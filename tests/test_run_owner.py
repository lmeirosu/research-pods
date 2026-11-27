"""Reported run ownership through the real `dashboard run` command and tracked runner.

An owner is reported attribution, not observed execution identity. When none is
given, none is invented and none is inferred from host session variables; a
planned run keeps the owner it was planned with; an explicit owner is an agent ID.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from research_pods.pod.registry import Store

ROOT = Path(__file__).resolve().parents[1]
SESSION = "6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b"
CHILD = "import sys; from pathlib import Path; Path(sys.argv[1] + '.ran').write_text('ran')"


class RunOwnership(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="run-owner-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.pod = self.base / "pod"
        self.env = {
            **{k: v for k, v in os.environ.items() if k not in ("CODEX_THREAD_ID",)},
            "PYTHONPATH": str(ROOT / "src"),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self.cli("pod", "init", self.pod, "--name", "owner-check", "--no-dashboard")

    def cli(self, *args, env=None, expected=0):
        result = subprocess.run(
            [sys.executable, "-m", "research_pods", *map(str, args)],
            cwd=self.base,
            env=env or self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def run_child(self, run_id, *options, env=None, expected=0):
        return self.cli(
            *("dashboard", "run", self.pod, "--id", run_id, *options),
            *("--", sys.executable, "-c", CHILD, run_id),
            env=env,
            expected=expected,
        )

    def runs(self):
        records, _ = Store(self.pod).entities()
        return {run["id"]: run for run in records["run"]}

    def test_omitted_owner_is_not_invented_or_inferred_from_the_host(self):
        self.assertIn("convener", (self.pod / "pod.json").read_text(), "template roster changed")
        self.cli(
            *("dashboard", "register-agent", self.pod, "--id", "claude-a"),
            *("--provider", "claude", "--thread-id", SESSION),
        )
        host = {**self.env, "CLAUDE_CODE_SESSION_ID": SESSION, "CODEX_THREAD_ID": "thread-x"}
        self.run_child("stage-1", "--goal", "Measure the fixture", env=host)
        run = self.runs()["stage-1"]
        self.assertEqual(run["state"], "complete")
        self.assertTrue((self.pod / "stage-1.ran").exists())
        self.assertNotIn("owner", run, "an omitted owner was recorded")
        snapshot = json.loads(self.cli("dashboard", "snapshot", self.pod).stdout)
        (shown,) = [item for item in snapshot["runs"] if item["id"] == "stage-1"]
        self.assertNotIn("owner", shown)
        self.assertNotIn("convener", json.dumps(snapshot["runs"]))
        self.assertNotIn("claude-a", json.dumps(snapshot["runs"]))

    def test_explicit_owner_is_recorded_and_must_be_an_agent_id(self):
        self.run_child("stage-1", "--owner", "claude-a")
        self.assertEqual(self.runs()["stage-1"]["owner"], "claude-a")
        for label, owner in {
            "empty": "",
            "spaces": "Claude A",
            "path": "../convener",
            "too long": "a" * 129,
        }.items():
            with self.subTest(label):
                result = self.run_child(f"bad-{len(owner)}", "--owner", owner, expected=2)
                self.assertIn("IDs need", result.stderr)
                self.assertNotIn(f"bad-{len(owner)}", self.runs())
                self.assertFalse((self.pod / "runs" / f"bad-{len(owner)}").exists())
                self.assertFalse((self.pod / f"bad-{len(owner)}.ran").exists(), "child ran")

    def test_planned_owner_is_kept_when_omitted_and_replaced_only_when_given(self):
        planned = self.base / "planned.json"
        planned.write_text(
            json.dumps(
                [
                    {"kind": "run", "id": "kept", "data": {"owner": "methods", "title": "Kept"}},
                    {"kind": "run", "id": "moved", "data": {"owner": "methods"}},
                ]
            )
        )
        self.cli("dashboard", "record", self.pod, "--file", planned)
        self.run_child("kept")
        self.run_child("moved", "--owner", "claude-a")
        runs = self.runs()
        self.assertEqual((runs["kept"]["owner"], runs["kept"]["state"]), ("methods", "complete"))
        self.assertEqual(runs["moved"]["owner"], "claude-a")


if __name__ == "__main__":
    unittest.main()
