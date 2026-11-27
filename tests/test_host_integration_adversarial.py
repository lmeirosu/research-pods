"""Independent host-boundary checks using disposable pods, never real transcripts."""

import fcntl
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "src"
if str(SOURCE) not in sys.path:
    sys.path.insert(0, str(SOURCE))

from research_pods.observer.claude import ClaudeHookObserver, collect
from research_pods.observer.hosts import RuntimeObserver
from research_pods.pod import registry
from research_pods.pod.registry import Store

SESSION = "12345678-1234-4234-8234-123456789abc"
OTHER = "23456789-2345-4345-8345-23456789abcd"
PROMPT = "34567890-3456-4456-8456-34567890abcd"
NEXT_PROMPT = "45678901-4567-4567-8567-45678901abcd"
CANARY = "DO_NOT_PERSIST_FAKE_PRIVATE_CONTENT"


class HostIntegrationAdversarialTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="host-boundary-validator-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "pod"
        self.root.mkdir()
        (self.root / "pod.json").write_text(
            '{"schema_version":1,"pod_id":"host-boundary-fixture","agents":[]}'
        )
        self.store = Store(self.root)
        self.agent = {
            "id": "claude-peer",
            "provider": "claude",
            "host_id": "local",
            "thread_id": SESSION,
        }
        self.store.record({"kind": "agent", "id": self.agent["id"], "data": self.agent_data()})
        self.receipt = self.root / ".pod/observer/claude/claude-peer.json"
        self.env = {
            "PATH": os.defpath,
            "PYTHONPATH": str(SOURCE),
            "PYTHONDONTWRITEBYTECODE": "1",
            "RESEARCH_PODS_POD": str(self.root),
            "RESEARCH_PODS_AGENT": self.agent["id"],
            "CLAUDE_CODE_SESSION_ID": SESSION,
        }

    def agent_data(self):
        return {k: v for k, v in self.agent.items() if k != "id"}

    def payload(self, event="UserPromptSubmit", **fields):
        return {"session_id": SESSION, "hook_event_name": event, "prompt_id": PROMPT, **fields}

    def emit(self, event="UserPromptSubmit", *, env=None, **fields):
        with tempfile.TemporaryFile() as stream:
            stream.write(json.dumps(self.payload(event, **fields)).encode())
            stream.seek(0)
            return collect(self.env if env is None else env, stream.fileno())

    def state(self):
        return json.loads(self.receipt.read_text())

    def observed(self):
        return ClaudeHookObserver(self.root).observe([self.agent])

    def runtime(self):
        snapshot = self.store.snapshot(self.observed())
        return next(a["runtime"] for a in snapshot["agents"] if a["id"] == self.agent["id"])

    def cli(self, arguments, *, data=b"", env=None):
        return subprocess.run(
            [sys.executable, "-B", "-m", "research_pods", "dashboard", *arguments],
            input=data,
            capture_output=True,
            cwd=self.base,
            env=self.env if env is None else env,
            timeout=3,
            check=False,
        )

    def open_pipe_hook(self, env):
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "research_pods", "dashboard", "hook", "claude"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self.base,
            env=env,
        )
        try:
            process.wait(timeout=2)
            return process.returncode, process.stdout.read(), process.stderr.read()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            for stream in (process.stdin, process.stdout, process.stderr):
                stream.close()

    def test_implicit_identity_ambiguity_rejects_both_providers_but_explicit_id_works(self):
        env = {**self.env, "CODEX_THREAD_ID": OTHER}
        for provider in ("claude", "codex"):
            args = [
                "register-agent",
                str(self.root),
                "--id",
                f"implicit-{provider}",
                "--provider",
                provider,
            ]
            result = self.cli(args, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"both set", result.stderr)
            self.assertFalse((self.root / f"checkpoints/implicit-{provider}.json").exists())
        result = self.cli(
            [
                "register-agent",
                str(self.root),
                "--id",
                "explicit",
                "--provider",
                "claude",
                "--thread-id",
                SESSION,
            ],
            env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["thread_id"], SESSION)

    def test_other_host_variable_is_never_used_as_an_implicit_identity(self):
        for provider, missing in (
            ("codex", "CODEX_THREAD_ID"),
            ("claude", "CLAUDE_CODE_SESSION_ID"),
        ):
            env = {**self.env, "CODEX_THREAD_ID": OTHER}
            env.pop(missing)
            result = self.cli(
                ["register-agent", str(self.root), "--id", "absent", "--provider", provider],
                env=env,
            )
            self.assertNotEqual(result.returncode, 0)
        env = {k: v for k, v in self.env.items() if k != "CLAUDE_CODE_SESSION_ID"}
        result = self.cli(
            ["register-agent", str(self.root), "--id", "legacy", "--thread-id", OTHER], env=env
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["provider"], "codex")

    def test_no_opt_in_finishes_without_reading_open_stdin_or_creating_receipts(self):
        env = {k: v for k, v in self.env.items() if k != "RESEARCH_PODS_POD"}
        self.assertEqual(self.open_pipe_hook(env), (0, b"", b""))
        self.assertFalse(self.receipt.parent.exists())

    def test_missing_registration_does_not_create_agent_or_consume_open_stdin(self):
        before = self.store.entities()
        status, out, err = self.open_pipe_hook({**self.env, "RESEARCH_PODS_AGENT": "absent"})
        self.assertEqual(status, 1)
        self.assertEqual(out, b"")
        self.assertIn(b"agent_not_registered", err)
        self.assertEqual(self.store.entities(), before)
        self.assertFalse(self.receipt.parent.exists())

    def test_unfinished_oversized_duplicate_key_and_malformed_input_are_bounded_and_quiet(self):
        status, out, err = self.open_pipe_hook(self.env)
        self.assertEqual((status, out), (1, b""))
        self.assertIn(b"input_timeout", err)
        for raw in (
            b"{" + CANARY.encode(),
            b"x" * (1024 * 1024 + 1),
            b'{"session_id":"x","session_id":"y"}',
            b"[" * 1500 + b"0" + b"]" * 1500,
        ):
            result = self.cli(["hook", "claude"], data=raw)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(CANARY.encode(), result.stderr)
            self.assertEqual(len(result.stderr.splitlines()), 1)
        self.assertEqual(self.runtime()["state"], "unknown")

    def test_sensitive_fields_are_neither_retained_nor_read(self):
        forbidden = self.base / "not-a-transcript.fifo"
        os.mkfifo(forbidden)
        payload = self.payload(
            prompt=CANARY,
            transcript_path=str(forbidden),
            last_assistant_message=CANARY,
            tool_input={"command": CANARY},
            tool_response=CANARY,
            permission_mode=CANARY,
            cwd=CANARY,
            timestamp="2999-01-01T00:00:00+00:00",
        )
        result = self.cli(["hook", "claude"], data=json.dumps(payload).encode())
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))
        raw = self.receipt.read_bytes()
        self.assertNotIn(CANARY.encode(), raw)
        self.assertNotIn(str(forbidden).encode(), raw)
        self.assertNotIn("2999", self.state()["observed_at"])
        self.assertEqual(stat.S_IMODE(self.receipt.stat().st_mode), 0o600)
        self.assertEqual(self.runtime()["state"], "active")

    def test_wrong_session_environment_and_subagent_cannot_change_parent_activity(self):
        self.assertEqual(self.emit(), (0, "recorded"))
        before = self.state()
        wrong = self.emit("Stop", session_id=OTHER)
        self.assertEqual(wrong[0], 1)
        subagent = self.emit("Stop", agent_id="child-" + CANARY)
        self.assertEqual(subagent[0], 0)
        after = self.state()
        for field in ("state", "observed_at", "lifecycle_at", "accepted"):
            self.assertEqual(after[field], before[field])
        self.assertNotIn(CANARY, json.dumps(after))
        self.assertEqual(self.runtime()["state"], "active")

    def test_stop_session_end_and_resume_have_distinct_runtime_effects(self):
        self.emit("SessionStart", source="startup", prompt_id=None)
        self.assertNotEqual(self.runtime()["state"], "active")
        self.emit()
        self.emit("Stop")
        self.assertEqual(self.runtime()["state"], "idle")
        self.emit("SessionEnd", reason="other")
        self.assertEqual(self.runtime()["last_observed_state"], "ended")
        self.assertNotEqual(self.runtime()["state"], "idle")
        ended_at = self.state()["observed_at"]
        self.emit(prompt_id=NEXT_PROMPT)
        self.assertEqual(self.state()["observed_at"], ended_at)
        self.emit("SessionStart", source="resume", prompt_id=None)
        self.emit(prompt_id=NEXT_PROMPT)
        self.assertEqual(self.runtime()["state"], "active")
        self.emit("StopFailure", prompt_id=NEXT_PROMPT, error=CANARY)
        self.assertEqual(self.runtime()["state"], "systemError")
        self.assertEqual(self.store.entities()[0]["run"], [])

    def test_superseded_and_ended_prompt_ids_cannot_revive_or_stop_a_new_turn(self):
        self.emit()
        self.emit(prompt_id=NEXT_PROMPT)
        before = self.state()
        for event in ("Stop", "PostToolUse", "UserPromptSubmit"):
            self.emit(event, prompt_id=PROMPT)
            self.assertEqual(self.state()["observed_at"], before["observed_at"])
            self.assertEqual(self.runtime()["state"], "active")
        self.emit("Stop", prompt_id=NEXT_PROMPT)
        stopped = self.state()["observed_at"]
        self.emit("PostToolUse", prompt_id=NEXT_PROMPT)
        self.assertEqual(self.state()["observed_at"], stopped)
        self.assertEqual(self.runtime()["state"], "idle")

    def test_reads_and_file_touch_preserve_time_and_exact_freshness_boundary(self):
        self.emit()
        raw = self.receipt.read_bytes()
        stamp = datetime.fromisoformat(self.state()["observed_at"])
        for _ in range(2):
            os.utime(self.receipt, None)
            self.assertEqual(self.observed()["observations"][0]["observed_at"], stamp.isoformat())
        self.assertEqual(self.receipt.read_bytes(), raw)
        for offset, expected in ((300, "active"), (300.001, "unknown"), (-0.001, "unknown")):

            class Clock(datetime):
                @classmethod
                def now(cls, tz=None, offset=offset):
                    return stamp + timedelta(seconds=offset)

            with patch.object(registry, "datetime", Clock):
                self.assertEqual(self.runtime()["state"], expected)

    def test_future_saved_receipt_cannot_poison_next_genuine_invocation(self):
        self.emit()
        state = self.state()
        state["observed_at"] = state["lifecycle_at"] = "2999-01-01T00:00:00+00:00"
        self.receipt.write_text(json.dumps(state))
        self.assertEqual(self.runtime()["state"], "unknown")
        self.assertEqual(self.runtime()["freshness"], "future")
        self.assertEqual(self.emit(prompt_id=NEXT_PROMPT), (0, "recorded"))
        self.assertEqual(self.runtime()["state"], "active")
        self.assertIn("prior_state_reset", self.state()["ignored"])

    def test_equal_session_strings_stay_separate_through_router_and_snapshot(self):
        self.emit()
        self.store.record(
            {
                "kind": "agent",
                "id": "codex-peer",
                "data": {"host_id": "local", "thread_id": SESSION},
            }
        )
        self.store.record(
            {
                "kind": "agent",
                "id": "other-peer",
                "data": {"provider": "other", "host_id": "local", "thread_id": SESSION},
            }
        )
        requested = []

        class CodexStub:
            def observe(self, agents):
                requested.extend(a["id"] for a in agents)
                return {
                    "observations": [
                        {
                            **a,
                            "thread_status": "idle",
                            "source": "test.codex",
                            "observed_at": datetime.now(timezone.utc).isoformat(),
                        }
                        for a in agents
                    ],
                    "diagnostics": [],
                    "communications": [],
                    "communication_observer": {"state": "available", "diagnostics": []},
                }

        result = RuntimeObserver(self.root, codex=CodexStub()).observe(self.store.agents())
        agents = {a["id"]: a for a in self.store.snapshot(result)["agents"]}
        self.assertEqual(requested, ["codex-peer"])
        self.assertEqual(agents["codex-peer"]["runtime"]["state"], "idle")
        self.assertEqual(agents["claude-peer"]["runtime"]["state"], "active")
        self.assertEqual(agents["other-peer"]["runtime"]["state"], "unknown")
        self.assertEqual(result["communications"], [])

    def test_rebinding_registered_session_does_not_reuse_old_receipt(self):
        self.emit()
        original = self.receipt.read_bytes()
        self.agent["thread_id"] = OTHER
        self.store.record({"kind": "agent", "id": self.agent["id"], "data": {"thread_id": OTHER}})
        self.assertEqual(self.runtime()["state"], "unknown")
        self.assertEqual(self.receipt.read_bytes(), original)
        outcome = self.emit(session_id=OTHER, env={**self.env, "CLAUDE_CODE_SESSION_ID": OTHER})
        self.assertEqual(outcome, (0, "recorded"))
        self.assertEqual(self.state()["session_id"], OTHER)

    def test_symlinked_storage_cannot_write_outside_selected_pod(self):
        outside = self.base / "outside"
        outside.mkdir()
        sentinel = outside / "sentinel"
        sentinel.write_text(CANARY)
        (self.root / ".pod/observer").symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.emit()[0], 1)
        self.assertEqual(list(outside.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_text(), CANARY)
        self.assertEqual(self.runtime()["state"], "unknown")

    def test_contended_lock_rejects_without_overwrite_or_blocking_exit_code(self):
        self.emit()
        original = self.receipt.read_bytes()
        with self.receipt.with_suffix(".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.cli(["hook", "claude"], data=json.dumps(self.payload("Stop")).encode())
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"lock_timeout", result.stderr)
        self.assertEqual(self.receipt.read_bytes(), original)

    def test_simultaneous_receipts_do_not_lose_accepted_updates(self):
        self.assertEqual(self.emit(), (0, "recorded"))
        processes = []
        try:
            for index in range(4):
                process = subprocess.Popen(
                    [sys.executable, "-B", "-m", "research_pods", "dashboard", "hook", "claude"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=self.base,
                    env=self.env,
                )
                processes.append(process)
                process.stdin.write(
                    json.dumps(self.payload("PostToolUse", tool_use_id=f"fixture-{index}")).encode()
                )
                process.stdin.close()
            for process in processes:
                process.wait(timeout=3)
                self.assertEqual(process.returncode, 0, process.stderr.read())
                self.assertEqual(process.stdout.read(), b"")
            self.assertEqual(self.state()["accepted"], 5)
            self.assertEqual(self.runtime()["state"], "active")
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=2)
                for stream in (process.stdin, process.stdout, process.stderr):
                    stream.close()


if __name__ == "__main__":
    unittest.main()
