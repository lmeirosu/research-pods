"""Adverse checks for opted-in Claude Code hook receipts and provider routing.

Hook payloads here are authored fixtures shaped like the documented Claude Code hook
input; they do not establish that a live Claude Code release emits these events.
Collector behavior is exercised through real subprocesses of the CLI entry point.
"""

import fcntl
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.cli import dashboard as cli
from research_pods.observer import claude
from research_pods.observer.hosts import RuntimeObserver
from research_pods.pod import recovery
from research_pods.pod.registry import Store

SESSION = "0f8f6a43-6a5e-4c0e-9d1b-2b7f3f2f9a10"
OTHER_SESSION = "7d1f3c2a-1b4e-4f5a-8c6d-9e0a1b2c3d4e"
PROMPTS = [str(uuid.UUID(int=(0xFEEDFACE << 96) + i, version=4)) for i in range(8)]
SECRET = "SENTINEL-c0ffee-never-store"
HOST_VARIABLES = ("CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")


def clean_environment(**extra):
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("RESEARCH_PODS_") and key not in HOST_VARIABLES
    }
    environment["PYTHONPATH"] = str(ROOT / "src")
    environment.update(extra)
    return environment


def payload(event, prompt_id=None, *, session=SESSION, **extra):
    value = {
        "session_id": session,
        "hook_event_name": event,
        "transcript_path": f"/private/{SECRET}/transcript.jsonl",
        "cwd": f"/work/{SECRET}",
        "permission_mode": "default",
    }
    if prompt_id is not None:
        value["prompt_id"] = prompt_id
    value.update(extra)
    return value


class HookFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.pod = self.base / "pod"
        recovery.initialize(self.pod, "hooks")
        self.store = Store(self.pod)
        self.register("methods", provider="claude", thread_id=SESSION)
        self.receipt = self.pod / ".pod/observer/claude/methods.json"

    def register(self, agent_id, **data):
        self.store.record({"kind": "agent", "id": agent_id, "data": {"host_id": "local", **data}})

    def environment(self, **extra):
        return clean_environment(
            **{"RESEARCH_PODS_POD": str(self.pod), "RESEARCH_PODS_AGENT": "methods", **extra}
        )

    def run_hook(self, value=None, *, raw=None, environment=None, argv=("claude",)):
        data = raw if raw is not None else json.dumps(value).encode()
        started = time.monotonic()
        result = subprocess.run(
            [sys.executable, "-m", "research_pods", "dashboard", "hook", *argv],
            input=data,
            env=self.environment() if environment is None else environment,
            capture_output=True,
            cwd=self.base,
            timeout=30,
        )
        result.elapsed = time.monotonic() - started
        self.assertEqual(result.stdout, b"", "hook stdout would enter Claude's context")
        self.assertIn(result.returncode, (0, 1), "exit 2 would block Claude Code work")
        return result

    def direct(self, value=None, *, raw=None, environ=None):
        """In-process collector call with a real file descriptor for bounded stdin."""
        stdin = self.base / f"stdin-{uuid.uuid4().hex}"
        stdin.write_bytes(raw if raw is not None else json.dumps(value).encode())
        fd = os.open(stdin, os.O_RDONLY)
        try:
            environment = {
                claude.POD_ENV: str(self.pod),
                claude.AGENT_ENV: "methods",
                **(environ or {}),
            }
            return claude.collect(environment, fd)
        finally:
            os.close(fd)
            stdin.unlink()

    def state(self):
        return json.loads(self.receipt.read_text())

    def snapshot(self, agents=None):
        agents = self.store.agents() if agents is None else agents
        router = RuntimeObserver(self.pod, codex=FakeCodex())
        return self.store.snapshot(router.observe(agents))

    def runtime(self, agent_id="methods"):
        return next(a for a in self.snapshot()["agents"] if a["id"] == agent_id)["runtime"]


class FakeCodex:
    """Stand-in for the Codex adapter recording which identities it was asked about."""

    def __init__(self, status="active"):
        self.status, self.seen = status, []

    def observe(self, agents):
        self.seen.append([agent["id"] for agent in agents])
        state = "available" if agents else "unavailable"
        return {
            "observations": [
                {
                    "agent_id": agent["id"],
                    "host_id": agent.get("host_id"),
                    "thread_id": agent.get("thread_id"),
                    "thread_status": self.status,
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                    "source": "codex.app-server.thread/read",
                    "evidence_basis": "runtime_snapshot",
                }
                for agent in agents
            ],
            "diagnostics": [],
            "communications": [],
            "communication_observer": {"state": state, "diagnostics": []},
        }

    def close(self):
        pass


class CollectorLifecycleTests(HookFixture):
    def test_native_lifecycle_maps_turns_and_session_end_through_real_subprocesses(self):
        expected = [
            (payload("SessionStart", source="startup", model="m"), "idle"),
            (payload("UserPromptSubmit", PROMPTS[0], prompt=SECRET), "active"),
            (payload("PostToolUse", PROMPTS[0], tool_name="Bash"), "active"),
            (payload("Stop", PROMPTS[0], stop_hook_active=False), "idle"),
            (payload("UserPromptSubmit", PROMPTS[1], prompt="next"), "active"),
            (payload("StopFailure", PROMPTS[1], error="rate_limit"), "systemError"),
            (payload("SessionEnd", reason="prompt_input_exit"), "ended"),
        ]
        times = []
        for value, state in expected:
            result = self.run_hook(value)
            times.append(result.elapsed)
            self.assertEqual((result.returncode, result.stderr), (0, b""), value["hook_event_name"])
            self.assertEqual(self.state()["state"], state)
            self.assertEqual(self.runtime()["state"], state)
        saved = self.state()
        self.assertEqual(saved["accepted"], len(expected))
        self.assertEqual((saved["detail"], saved["turn_id"]), ("prompt_input_exit", None))
        self.assertEqual(saved["ended_turns"], PROMPTS[:2])
        self.assertEqual(self.runtime()["source"], "claude.hooks")
        self.assertLess(max(times), 5, "a hook must stay well inside its timeout")
        self.assertEqual(self.receipt.stat().st_mode & 0o777, 0o600)

    def test_receipt_times_are_local_and_payload_times_are_ignored(self):
        future = "2099-01-01T00:00:00+00:00"
        before = datetime.now(timezone.utc)
        self.run_hook(payload("UserPromptSubmit", PROMPTS[0], timestamp=future, observed_at=future))
        saved = self.state()
        when = datetime.fromisoformat(saved["observed_at"])
        self.assertLessEqual(before, when)
        self.assertLessEqual(when, datetime.now(timezone.utc))
        self.assertNotIn("2099", self.receipt.read_text())

    def test_out_of_order_replayed_and_late_events_cannot_revive_or_end_the_wrong_turn(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        self.direct(payload("UserPromptSubmit", PROMPTS[1]))
        self.assertEqual(self.direct(payload("Stop", PROMPTS[0])), (0, "replayed_turn"))
        self.assertEqual(self.direct(payload("PostToolUse", PROMPTS[0])), (0, "replayed_turn"))
        self.assertEqual(self.state()["turn_id"], PROMPTS[1])
        self.assertEqual(self.direct(payload("Stop", PROMPTS[2])), (0, "superseded_turn"))
        self.assertEqual(self.state()["state"], "active")
        self.assertEqual(self.direct(payload("Stop", PROMPTS[1])), (0, "recorded"))
        self.assertEqual(self.direct(payload("PostToolUse", PROMPTS[1])), (0, "replayed_turn"))
        self.assertEqual(self.direct(payload("PostToolUseFailure")), (0, "no_active_turn"))
        self.assertEqual(self.direct(payload("UserPromptSubmit", PROMPTS[1])), (0, "replayed_turn"))
        self.assertEqual(self.direct(payload("Stop", PROMPTS[1])), (0, "replayed_turn"))
        self.assertEqual(self.state()["state"], "idle")
        self.assertEqual(self.state()["ignored"]["replayed_turn"]["count"], 5)

    def test_session_end_is_terminal_until_a_new_session_start(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        self.direct(payload("SessionEnd", reason=SECRET))
        self.assertEqual((self.state()["state"], self.state()["detail"]), ("ended", None))
        for event in ("UserPromptSubmit", "PostToolUse", "Stop", "SessionEnd"):
            self.assertEqual(self.direct(payload(event, PROMPTS[3])), (0, "session_ended"))
        self.assertEqual(self.state()["state"], "ended")
        self.assertEqual(self.direct(payload("SessionStart", source="resume")), (0, "recorded"))
        self.assertEqual(self.state()["state"], "idle")
        self.assertEqual(
            self.direct(payload("UserPromptSubmit", PROMPTS[0])),
            (0, "replayed_turn"),
            "a turn open at session end cannot be revived by replaying its prompt",
        )
        self.direct(payload("UserPromptSubmit", PROMPTS[4]))
        self.direct(payload("SessionStart", source="resume"))
        self.assertEqual(self.direct(payload("PostToolUse", PROMPTS[4])), (0, "replayed_turn"))
        self.assertEqual(self.state()["state"], "idle")

    def test_compaction_subagents_and_unobserved_events_leave_the_main_turn_alone(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        observed = self.state()["observed_at"]
        cases = [
            (payload("SessionStart", source="compact"), "unobserved_source"),
            (payload("SessionStart", source=SECRET), "unobserved_source"),
            (
                payload("Stop", PROMPTS[0], agent_id="sub-1", agent_type="Explore"),
                "subagent_context",
            ),
            (
                payload("Notification", message=SECRET, notification_type="idle_prompt"),
                "unobserved_event",
            ),
            (payload("PreToolUse", PROMPTS[0], tool_input={"command": SECRET}), "unobserved_event"),
        ]
        for value, code in cases:
            self.assertEqual(self.direct(value), (0, code))
        saved = self.state()
        self.assertEqual((saved["state"], saved["turn_id"]), ("active", PROMPTS[0]))
        self.assertEqual(saved["observed_at"], observed)

    def test_freshness_expiry_turns_unterminated_and_future_receipts_unknown(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        self.assertEqual(self.runtime()["state"], "active")
        saved = self.state()
        saved["observed_at"] = (datetime.now(timezone.utc) - timedelta(seconds=301)).isoformat()
        self.receipt.write_text(json.dumps(saved))
        self.assertEqual(
            (self.runtime()["state"], self.runtime()["freshness"]), ("unknown", "stale")
        )
        saved["observed_at"] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        self.receipt.write_text(json.dumps(saved))
        self.assertEqual(
            (self.runtime()["state"], self.runtime()["freshness"]), ("unknown", "future")
        )
        self.assertEqual(self.direct(payload("UserPromptSubmit", PROMPTS[1])), (0, "recorded"))
        self.assertEqual(self.state()["ignored"]["prior_state_reset"]["count"], 1)
        self.assertEqual(self.runtime()["state"], "active")


class CollectorRejectionTests(HookFixture):
    def assert_rejected(self, code, value=None, *, raw=None, environment=None, argv=("claude",)):
        before = self.receipt.read_bytes() if self.receipt.exists() else None
        result = self.run_hook(value, raw=raw, environment=environment, argv=argv)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.decode().strip(), f"Research Pods hook rejected: {code}")
        self.assertNotIn(SECRET.encode(), result.stderr)
        return before

    def test_not_opted_in_is_silent_and_touches_nothing(self):
        result = self.run_hook(
            payload("UserPromptSubmit", PROMPTS[0], prompt=SECRET), environment=clean_environment()
        )
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertFalse((self.pod / ".pod/observer").exists())
        process = subprocess.Popen(
            [sys.executable, "-m", "research_pods", "dashboard", "hook", "claude"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=clean_environment(),
            cwd=self.base,
        )
        for stream in (process.stdin, process.stdout, process.stderr):
            self.addCleanup(stream.close)
        self.assertEqual(process.wait(timeout=30), 0, "an unread open stdin must not hang it")

    def test_identity_failures_reject_without_recording_lifecycle(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        before = self.receipt.read_bytes()
        self.assert_rejected(
            "session_not_registered", payload("Stop", PROMPTS[0], session=OTHER_SESSION)
        )
        self.assert_rejected(
            "session_environment_mismatch",
            payload("Stop", PROMPTS[0]),
            environment=self.environment(CLAUDE_CODE_SESSION_ID=OTHER_SESSION),
        )
        self.assertEqual(self.state()["state"], "active")
        self.assertEqual(self.state()["rejected"]["session_not_registered"]["count"], 1)
        self.assertNotEqual(self.receipt.read_bytes(), before, "rejections are counted")
        self.register("codexer", thread_id=SESSION)
        self.register("remote", provider="claude", thread_id=SESSION, host_id="remote")
        self.register("bad", provider="claude", thread_id=SESSION.upper())
        for agent, code in (
            ("nobody", "agent_not_registered"),
            ("codexer", "provider_mismatch"),
            ("remote", "unsupported_host"),
            ("bad", "invalid_registration"),
        ):
            self.assert_rejected(
                code,
                payload("Stop", PROMPTS[0]),
                environment=self.environment(RESEARCH_PODS_AGENT=agent),
            )
            self.assertFalse((self.receipt.parent / f"{agent}.json").exists())
        self.assertEqual(self.state()["state"], "active")

    def test_positive_control_matching_environment_session_is_recorded(self):
        result = self.run_hook(
            payload("UserPromptSubmit", PROMPTS[0]),
            environment=self.environment(CLAUDE_CODE_SESSION_ID=SESSION),
        )
        self.assertEqual((result.returncode, self.state()["state"]), (0, "active"))

    def test_malformed_oversized_and_invalid_payloads_are_rejected(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        state = self.state()["state"]
        huge = json.dumps(
            payload("PostToolUse", PROMPTS[0], tool_response="x" * claude.MAX_PAYLOAD)
        )
        cases = [
            ("malformed_payload", b'{"session_id": '),
            ("malformed_payload", b"\xff\xfe" + SECRET.encode()),
            ("malformed_payload", b"[]"),
            ("malformed_payload", b'{"session_id": "a", "session_id": "b"}'),
            ("malformed_payload", b'{"hook_event_name": "Stop", "x": NaN}'),
            ("malformed_payload", b"[" * 100000),
            ("oversized_payload", huge.encode()),
            ("invalid_event", json.dumps(payload(SECRET + " ; rm -rf /")).encode()),
            ("invalid_event", json.dumps(payload(["Stop"])).encode()),
            ("invalid_session", json.dumps(payload("Stop", session=SESSION.upper())).encode()),
            ("invalid_session", json.dumps(payload("Stop", session="../" + SECRET)).encode()),
            ("invalid_session", json.dumps({"hook_event_name": "Stop"}).encode()),
            ("invalid_prompt", json.dumps(payload("Stop", SECRET)).encode()),
            ("invalid_prompt", json.dumps(payload("Stop", PROMPTS[0].upper())).encode()),
            ("invalid_prompt", json.dumps(payload("Stop", PROMPTS[0].replace("-", ""))).encode()),
        ]
        for code, raw in cases:
            self.assertEqual(self.direct(raw=raw), (1, code), raw[:60])
        self.assert_rejected("malformed_payload", raw=b"not json " + SECRET.encode())
        self.assertEqual(self.state()["state"], state)
        self.assertNotIn(SECRET, self.receipt.read_text())

    def test_hook_entry_never_returns_blocking_status(self):
        self.assert_rejected("unsupported_provider", payload("Stop"), argv=("codex",))
        self.assert_rejected("unsupported_provider", payload("Stop"), argv=())
        self.assert_rejected("unsupported_provider", payload("Stop"), argv=("claude", "--x"))
        for environment, code in (
            (self.environment(RESEARCH_PODS_POD="relative/pod"), "invalid_opt_in"),
            (self.environment(RESEARCH_PODS_AGENT="../methods"), "invalid_opt_in"),
            (self.environment(RESEARCH_PODS_AGENT=""), "invalid_opt_in"),
            (self.environment(RESEARCH_PODS_POD=str(self.base / "absent")), "pod_unavailable"),
        ):
            self.assert_rejected(code, payload("Stop"), environment=environment)
        empty = self.run_hook(raw=b"")
        self.assertEqual(empty.returncode, 1)

    def test_collector_does_not_execute_or_interpret_payload_strings(self):
        marker = self.base / "executed"
        command = f"touch {marker}; $(touch {marker}) `touch {marker}`"
        for event in ("UserPromptSubmit", "PostToolUse", "Stop"):
            self.run_hook(
                payload(
                    event,
                    PROMPTS[0],
                    prompt=command,
                    tool_input={"command": command},
                    last_assistant_message=command,
                )
            )
        self.run_hook(raw=command.encode())
        self.assertFalse(marker.exists())


class PrivacyTests(HookFixture):
    SENSITIVE = {
        "prompt": SECRET,
        "tool_name": SECRET,
        "tool_input": {"command": SECRET, "file_path": SECRET},
        "tool_response": {"stdout": SECRET},
        "tool_use_id": SECRET,
        "last_assistant_message": SECRET,
        "message": SECRET,
        "title": SECRET,
        "session_title": SECRET,
        "error_details": SECRET,
        "scratchpad_dir": SECRET,
        "background_tasks": [{"description": SECRET, "command": SECRET}],
        "session_crons": [{"prompt": SECRET}],
        "effort": {"level": SECRET},
        SECRET: SECRET,
    }

    def scan(self):
        hits = [
            str(path.relative_to(self.pod))
            for path in self.pod.rglob("*")
            if path.is_file() and SECRET.encode() in path.read_bytes()
        ]
        observed = json.dumps(self.snapshot()) + json.dumps(
            RuntimeObserver(self.pod, codex=FakeCodex()).observe(self.store.agents())
        )
        return hits, SECRET in observed

    def test_negative_control_scanner_detects_a_planted_value(self):
        (self.pod / ".pod/planted.txt").write_text(SECRET)
        self.assertEqual(self.scan()[0], [".pod/planted.txt"])

    def test_sensitive_hook_fields_never_reach_artifacts_diagnostics_or_snapshot(self):
        events = [
            ("SessionStart", None, {"source": "startup", "model": SECRET}),
            ("UserPromptSubmit", PROMPTS[0], {}),
            ("PostToolUse", PROMPTS[0], {}),
            ("PostToolUseFailure", PROMPTS[0], {"error": SECRET, "is_interrupt": True}),
            ("Stop", PROMPTS[0], {"stop_hook_active": True}),
            ("UserPromptSubmit", PROMPTS[1], {}),
            ("StopFailure", PROMPTS[1], {"error": "rate_limit"}),
            ("SessionEnd", None, {"reason": SECRET}),
        ]
        outputs = b""
        for event, prompt, extra in events:
            result = self.run_hook(payload(event, prompt, **{**self.SENSITIVE, **extra}))
            outputs += result.stdout + result.stderr
        for raw in (b"{" + SECRET.encode(), json.dumps(payload(SECRET)).encode()):
            result = self.run_hook(raw=raw)
            outputs += result.stdout + result.stderr
        result = self.run_hook(payload("Stop", session=OTHER_SESSION, **self.SENSITIVE))
        outputs += result.stdout + result.stderr
        self.assertEqual(self.state()["accepted"], len(events))
        self.assertNotIn(SECRET.encode(), outputs)
        self.assertEqual(self.scan(), ([], False))
        self.assertEqual(set(self.state()), claude.STATE_FIELDS)


class ContainmentAndConcurrencyTests(HookFixture):
    def test_symlinked_state_directory_is_refused_and_outside_target_untouched(self):
        outside = self.base / "outside"
        outside.mkdir()
        (self.pod / ".pod/observer").mkdir(parents=True)
        (self.pod / ".pod/observer/claude").symlink_to(outside, target_is_directory=True)
        self.assertEqual(
            self.direct(payload("UserPromptSubmit", PROMPTS[0])), (1, "storage_unavailable")
        )
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(self.runtime()["state"], "unknown")
        notes = RuntimeObserver(self.pod, codex=FakeCodex()).observe(self.store.agents())
        self.assertEqual(notes["diagnostics"][0]["code"], "hook_evidence_invalid")

    def test_symlinked_receipt_and_lock_never_write_through(self):
        outside = self.base / "victim.json"
        outside.write_text("victim")
        self.direct(payload("SessionStart", source="startup"))
        self.receipt.unlink()
        self.receipt.symlink_to(outside)
        notes = RuntimeObserver(self.pod, codex=FakeCodex()).observe(self.store.agents())
        self.assertEqual(notes["observations"][0]["thread_status"], "unknown")
        self.assertEqual(self.direct(payload("UserPromptSubmit", PROMPTS[0])), (0, "recorded"))
        self.assertFalse(self.receipt.is_symlink())
        self.assertEqual(outside.read_text(), "victim")
        self.assertEqual(self.state()["ignored"]["prior_state_reset"]["count"], 1)
        lock = self.receipt.with_suffix(".lock")
        lock.unlink()
        lock.symlink_to(outside)
        self.assertEqual(self.direct(payload("Stop", PROMPTS[0])), (1, "storage_unavailable"))
        self.assertEqual(outside.read_text(), "victim")

    def test_symlinked_pod_runtime_directory_makes_the_collector_unavailable(self):
        (self.pod / ".pod").rename(self.base / "moved")
        (self.pod / ".pod").symlink_to(self.base / "moved", target_is_directory=True)
        self.assertEqual(self.direct(payload("Stop")), (1, "pod_unavailable"))
        self.assertFalse((self.base / "moved/observer").exists())

    def test_tampered_receipts_are_unknown_not_trusted(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        valid = self.state()
        tampering = [
            {**valid, "state": "running"},
            {**valid, "session_id": OTHER_SESSION},
            {**valid, "agent_id": "other"},
            {**valid, "prompt": SECRET},
            {**valid, "observed_at": "yesterday"},
            {**valid, "state": ["active"]},
            {**valid, "schema_version": True},
        ]
        for value in tampering:
            self.receipt.write_text(json.dumps(value))
            self.assertEqual(self.runtime()["state"], "unknown", value)
        self.receipt.write_text(json.dumps(valid) + " " * claude.MAX_STATE)
        self.assertEqual(self.runtime()["state"], "unknown")
        self.receipt.write_text(json.dumps(valid))
        self.assertEqual(self.runtime()["state"], "active", "positive control")

    def test_concurrent_real_collectors_serialize_without_lost_or_torn_writes(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        count = 24
        with ThreadPoolExecutor(max_workers=count) as pool:
            results = list(
                pool.map(
                    lambda _: self.run_hook(payload("PostToolUse", PROMPTS[0])).returncode,
                    range(count),
                )
            )
        self.assertEqual(results, [0] * count)
        saved = self.state()
        self.assertEqual((saved["accepted"], saved["state"]), (count + 1, "active"))
        self.assertEqual([p.name for p in self.receipt.parent.glob(".write-*")], [])
        mixed = [payload("Stop", PROMPTS[0])] + [payload("PostToolUse", PROMPTS[0])] * 11
        with ThreadPoolExecutor(max_workers=len(mixed)) as pool:
            list(pool.map(self.run_hook, mixed))
        saved = self.state()
        ignored = sum(item["count"] for item in saved["ignored"].values())
        self.assertEqual(saved["state"], "idle", "a late heartbeat must not revive the turn")
        self.assertEqual(saved["accepted"] - (count + 1) + ignored, len(mixed))

    def test_held_lock_times_out_and_a_killed_holder_releases_it(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        before = self.receipt.read_bytes()
        lock = os.open(self.receipt.with_suffix(".lock"), os.O_WRONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = self.run_hook(payload("Stop", PROMPTS[0]))
            self.assertEqual(
                result.stderr.decode().strip(), "Research Pods hook rejected: lock_timeout"
            )
            self.assertEqual(self.receipt.read_bytes(), before)
        finally:
            os.close(lock)
        holder = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import fcntl,os,sys,time;fd=os.open(sys.argv[1],os.O_WRONLY);"
                "fcntl.flock(fd,fcntl.LOCK_EX);print('held',flush=True);time.sleep(60)",
                str(self.receipt.with_suffix(".lock")),
            ],
            stdout=subprocess.PIPE,
        )
        self.assertEqual(holder.stdout.readline().strip(), b"held")
        holder.send_signal(signal.SIGKILL)
        holder.wait(timeout=10)
        holder.stdout.close()
        self.assertEqual(self.run_hook(payload("Stop", PROMPTS[0])).returncode, 0)
        self.assertEqual(self.state()["state"], "idle")


class RoutingAndRegistrationTests(HookFixture):
    def test_equal_thread_ids_on_codex_and_claude_never_cross(self):
        self.register("codexer", thread_id=SESSION)
        naive = {(a["host_id"], a["thread_id"]) for a in self.store.agents() if a.get("thread_id")}
        self.assertEqual(len(naive), 1, "control: host/thread alone collides")
        self.direct(payload("SessionStart", source="startup"))
        fake = FakeCodex("active")
        router = RuntimeObserver(self.pod, codex=fake)
        result = self.store.snapshot(router.observe(self.store.agents()))
        states = {a["id"]: (a["provider"], a["runtime"]["state"]) for a in result["agents"]}
        self.assertEqual(states["codexer"], ("codex", "active"))
        self.assertEqual(states["methods"], ("claude", "idle"))
        self.assertEqual(fake.seen, [["codexer"]])
        legacy = {
            "observations": [
                {
                    "host_id": "local",
                    "thread_id": SESSION,
                    "thread_status": "active",
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                }
            ]
        }
        states = {a["id"]: a["runtime"]["state"] for a in self.store.snapshot(legacy)["agents"]}
        self.assertEqual(states, {"codexer": "active", "methods": "unknown"})

    def test_unknown_and_remote_providers_stay_unknown(self):
        self.register("other", provider="remote-x", thread_id=SESSION)
        self.register("away", provider="claude", thread_id=OTHER_SESSION, host_id="remote")
        value = RuntimeObserver(self.pod, codex=FakeCodex()).observe(self.store.agents())
        codes = {d.get("agent_id"): d["code"] for d in value["diagnostics"]}
        self.assertEqual(codes["other"], "unsupported_provider")
        self.assertEqual(codes["away"], "unsupported_host")
        self.assertEqual(codes["methods"], "hook_evidence_missing")
        states = {a["id"]: a["runtime"]["state"] for a in self.store.snapshot(value)["agents"]}
        self.assertEqual(set(states.values()), {"unknown"})
        self.assertEqual(value["communication_observer"]["state"], "unavailable")
        with self.assertRaisesRegex(ValueError, "provider must be"):
            self.register("bad", provider="Claude Code")
        with self.assertRaisesRegex(ValueError, "provider must be"):
            self.register("bad", provider=7)

    def test_reregistration_to_a_new_session_drops_the_old_receipt(self):
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        self.register("methods", provider="claude", thread_id=OTHER_SESSION)
        self.assertEqual(self.runtime()["state"], "unknown")
        self.assertEqual(self.direct(payload("Stop", PROMPTS[0])), (1, "session_not_registered"))
        self.assertEqual(
            self.direct(payload("SessionStart", OTHER_SESSION, source="startup")),
            (1, "session_not_registered"),
            "the receipt payload, not only the registration, must match",
        )
        self.assertEqual(
            self.direct(payload("SessionStart", session=OTHER_SESSION, source="startup")),
            (0, "recorded"),
        )
        self.assertEqual(self.state()["session_id"], OTHER_SESSION)
        self.assertEqual(self.runtime()["state"], "idle")

    def cli(self, *argv, environment=None):
        out, err = StringIO(), StringIO()
        with (
            patch.dict(os.environ, environment or {}, clear=False),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            for name in HOST_VARIABLES:
                if name not in (environment or {}):
                    os.environ.pop(name, None)
            status = cli.main(list(argv))
        return status, out.getvalue(), err.getvalue()

    def test_registration_uses_only_an_unambiguous_native_identity(self):
        pod = str(self.pod)
        claude_only = {"CLAUDE_CODE_SESSION_ID": SESSION}
        status, out, _ = self.cli(
            "register-agent", pod, "--id", "c1", "--provider", "claude", environment=claude_only
        )
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out)["thread_id"], SESSION)
        agents = {a["id"]: a for a in self.store.agents()}
        self.assertEqual((agents["c1"]["provider"], agents["c1"]["thread_id"]), ("claude", SESSION))
        status, out, _ = self.cli(
            "register-agent", pod, "--id", "x1", environment={"CODEX_THREAD_ID": "codex-thread"}
        )
        self.assertEqual((status, json.loads(out)["provider"]), (0, "codex"))
        both = {"CODEX_THREAD_ID": "inherited", "CLAUDE_CODE_SESSION_ID": SESSION}
        for provider in ("codex", "claude"):
            status, _, err = self.cli(
                "register-agent", pod, "--id", "y1", "--provider", provider, environment=both
            )
            self.assertEqual(status, 2)
            self.assertIn("both set", err)
        status, _, err = self.cli(
            "register-agent", pod, "--id", "y1", environment={"CLAUDE_CODE_SESSION_ID": SESSION}
        )
        self.assertEqual(status, 2, "a Claude session must not register as a Codex thread")
        for bad in (SESSION.upper(), "{" + SESSION + "}", "role-name"):
            status, _, err = self.cli(
                "register-agent", pod, "--id", "y1", "--provider", "claude", "--thread-id", bad
            )
            self.assertEqual(status, 2)
        self.assertNotIn("y1", {a["id"] for a in self.store.agents()})
        explicit = ("--provider", "claude", "--thread-id", SESSION)
        status, out, _ = self.cli("register-agent", pod, "--id", "y1", *explicit, environment=both)
        self.assertEqual(status, 0, "an explicit identity resolves the ambiguity")

    def test_offline_snapshot_reads_saved_claude_receipts_only(self):
        self.register("codexer", thread_id="codex-thread")
        self.direct(payload("UserPromptSubmit", PROMPTS[0]))
        status, out, _ = self.cli("snapshot", str(self.pod))
        result = json.loads(out)
        states = {a["id"]: a["runtime"]["state"] for a in result["agents"]}
        self.assertEqual((status, states["methods"], states["codexer"]), (0, "active", "unknown"))
        self.assertIn("other providers stay unknown", " ".join(result["issues"]))

    def test_pod_show_keys_saved_observations_by_provider(self):
        self.register("codexer", thread_id=SESSION)
        now = datetime.now(timezone.utc)
        (self.pod / ".pod/observations.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "observations": [
                        {
                            "provider": "claude",
                            "host_id": "local",
                            "thread_id": SESSION,
                            "thread_status": "ended",
                            "observed_at": now.isoformat(),
                        },
                        {
                            "host_id": "local",
                            "thread_id": SESSION,
                            "thread_status": "active",
                            "observed_at": now.isoformat(),
                        },
                    ],
                }
            )
        )
        result = recovery.inspect(self.pod / "pod.json", now)
        agents = {a["id"]: a for a in result["agents"]}
        self.assertEqual(agents["methods"]["runtime_state"], "ended")
        self.assertEqual(agents["codexer"]["runtime_state"], "active")
        self.assertIsNone(agents["methods"]["thread_url"])
        self.assertTrue(agents["codexer"]["thread_url"].startswith("thread://"))


if __name__ == "__main__":
    unittest.main()
