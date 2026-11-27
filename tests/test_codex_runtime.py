"""Counterexamples for runtime truth, identity attribution and bounded observation."""

import importlib.util
import json
import sqlite3
import sys
import tempfile
import textwrap
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "src/research_pods/observer/codex.py"
spec = importlib.util.spec_from_file_location("tested_codex_runtime", MODULE)
runtime = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = runtime
spec.loader.exec_module(runtime)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        (self.home / "sessions").mkdir()
        self.now = datetime.now(timezone.utc)
        self.created = self.now - timedelta(seconds=30)
        self.database = sqlite3.connect(self.home / "state_5.sqlite")
        self.database.execute("create table threads (id text primary key, rollout_path text)")
        self.observers = []

    def tearDown(self):
        for observer in self.observers:
            observer.close()
        self.database.close()
        self.temp.cleanup()

    def observer(self, **kwargs):
        obj = runtime.CodexRuntimeObserver(
            codex_home=self.home,
            timeout_seconds=0.3,
            codex_binary=str(self.home / "absent-codex"),
            **kwargs,
        )
        self.observers.append(obj)
        return obj

    def log(self, thread="child", child=True, metadata_id=None, **metadata):
        path = self.home / "sessions" / (thread + ".jsonl")
        path.write_text(
            json.dumps(
                {
                    "type": "session_meta",
                    "payload": {
                        "id": metadata_id or thread,
                        "timestamp": self.created.isoformat(),
                        "parent_thread_id": "parent" if child else None,
                        "base_instructions": "PRIVATE INSTRUCTIONS MUST NOT ESCAPE",
                        **metadata,
                    },
                }
            )
            + "\n"
        )
        self.database.execute("insert or replace into threads values (?,?)", (thread, str(path)))
        self.database.commit()
        return path

    def event(self, path, event, seconds=1, turn="own-turn", started=None, **extra):
        when = self.created + timedelta(seconds=seconds)
        payload = {
            "type": event,
            "turn_id": turn,
            "started_at": started if started is not None else self.created.timestamp() + 1,
            **extra,
        }
        record = {"type": "event_msg", "timestamp": when.isoformat(), "payload": payload}
        with path.open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        return when.isoformat()

    def get(self, observer, thread="child", **extra):
        return observer.observe(
            [{"id": "worker", "host_id": "local", "thread_id": thread, **extra}]
        )

    def fake_proxy(self, behavior):
        trace = self.home / "proxy-requests.jsonl"
        script = self.home / "proxy.py"
        script.write_text(
            textwrap.dedent("""
            import json,sys,time
            for raw in sys.stdin:
                r=json.loads(raw)
                with open(TRACE,'a') as f:f.write(json.dumps(r)+'\\n')
                if r['method']=='initialize':
                    print(json.dumps({'id':r['id'],'result':{}}),flush=True)
                elif r['method']=='thread/read':
                    BEHAVIOR
        """)
            .replace("TRACE", repr(str(trace)))
            .replace("BEHAVIOR", behavior)
        )
        observer = self.observer(allow_local_fallback=False)
        observer.proxy.command = [sys.executable, str(script)]
        return observer, trace

    def test_proxy_is_read_only_and_does_not_return_transcript_or_preview(self):
        observer, trace = self.fake_proxy(
            "print(json.dumps({'id':r['id'],'result':{'thread':{'id':r['params']['threadId'],'status':{'type':'active','activeFlags':['waitingOnApproval']},'preview':'PRIVATE','turns':[{'text':'PRIVATE'}]}}}),flush=True)"
        )
        result = self.get(observer)
        entry = result["observations"][0]
        self.assertEqual(entry["thread_status"], "active")
        self.assertEqual(entry["active_flags"], ["waitingOnApproval"])
        self.assertEqual(entry["source"], "codex.app-server.thread/read")
        self.assertNotIn("PRIVATE", json.dumps(result))
        requests = [json.loads(x) for x in trace.read_text().splitlines()]
        self.assertEqual(
            [x["method"] for x in requests], ["initialize", "initialized", "thread/read"]
        )
        self.assertFalse(requests[-1]["params"]["includeTurns"])
        with self.assertRaises(ValueError):
            observer.proxy._request("thread/resume", {}, time.monotonic() + 1)

    def test_proxy_identity_mismatch_fails_closed(self):
        observer, _ = self.fake_proxy(
            "print(json.dumps({'id':r['id'],'result':{'thread':{'id':'another','status':{'type':'idle'}}}}),flush=True)"
        )
        result = self.get(observer)
        self.assertEqual(result["observations"][0]["thread_status"], "unknown")
        self.assertEqual(result["diagnostics"][0]["code"], "identity_mismatch")

    def test_proxy_not_loaded_preserved_without_claiming_idle(self):
        observer, _ = self.fake_proxy(
            "print(json.dumps({'id':r['id'],'result':{'thread':{'id':r['params']['threadId'],'status':{'type':'notLoaded'}}}}),flush=True)"
        )
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "notLoaded")

    def test_malformed_or_closed_proxy_does_not_hang(self):
        for behavior in ("print('not-json',flush=True)", "sys.exit(1)", "time.sleep(10)"):
            with self.subTest(behavior=behavior):
                observer, _ = self.fake_proxy(behavior)
                start = time.monotonic()
                result = self.get(observer)
                self.assertLess(time.monotonic() - start, 1.5)
                self.assertEqual(result["observations"][0]["thread_status"], "unknown")

    def test_missing_and_remote_identity_never_attempt_proxy(self):
        observer = self.observer()
        with patch.object(
            observer.proxy, "connect", side_effect=AssertionError("must not connect")
        ):
            result = observer.observe(
                [{"id": "missing"}, {"id": "remote", "host_id": "remote", "thread_id": "child"}]
            )
        self.assertEqual(
            {x["code"] for x in result["diagnostics"]}, {"missing_identity", "unsupported_host"}
        )
        self.assertTrue(all(x["observed_at"] is None for x in result["observations"]))

    def test_local_events_keep_source_timestamps_and_drop_private_content(self):
        path = self.log()
        started = self.event(path, "task_started")
        observer = self.observer()
        first = self.get(observer)["observations"][0]
        self.assertEqual(first["thread_status"], "active")
        self.assertEqual(first["observed_at"], started)
        self.assertEqual(first["evidence_basis"], "inferred_local_lifecycle")
        updated = self.event(path, "item_completed", seconds=3, item={"text": "PRIVATE"})
        self.assertEqual(self.get(observer)["observations"][0]["observed_at"], updated)
        stopped = self.event(path, "task_complete", seconds=4, last_agent_message="PRIVATE")
        final = self.get(observer)
        self.assertEqual(final["observations"][0]["thread_status"], "idle")
        self.assertEqual(final["observations"][0]["observed_at"], stopped)
        self.assertNotIn("PRIVATE", json.dumps(final))
        self.event(path, "token_count", seconds=5)
        self.assertEqual(self.get(observer)["observations"][0]["observed_at"], stopped)

    def test_inherited_events_with_rewritten_envelope_cannot_establish_state(self):
        path = self.log()
        self.event(
            path,
            "task_started",
            seconds=1,
            turn="parent-turn",
            started=self.created.timestamp() - 100,
        )
        self.event(
            path,
            "task_complete",
            seconds=2,
            turn="parent-turn",
            started=self.created.timestamp() - 100,
        )
        observer = self.observer()
        result = self.get(observer)
        self.assertEqual(result["observations"][0]["thread_status"], "unknown")
        self.event(path, "task_started", seconds=3, turn="own-turn")
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "active")

    def test_partial_terminal_record_is_consumed_only_after_newline(self):
        path = self.log()
        self.event(path, "task_started")
        observer = self.observer()
        self.get(observer)
        terminal = json.dumps(
            {
                "type": "event_msg",
                "timestamp": (self.created + timedelta(seconds=3)).isoformat(),
                "payload": {
                    "type": "task_complete",
                    "turn_id": "own-turn",
                    "started_at": self.created.timestamp() + 1,
                },
            }
        )
        with path.open("a") as stream:
            stream.write(terminal[:40])
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "active")
        with path.open("a") as stream:
            stream.write(terminal[40:] + "\n")
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "idle")

    def test_rotation_truncation_and_wrong_identity_invalidate_previous_state(self):
        path = self.log()
        self.event(path, "task_started")
        observer = self.observer()
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "active")
        path.unlink()
        self.log(metadata_id="another-thread")
        result = self.get(observer)
        self.assertEqual(result["observations"][0]["thread_status"], "unknown")
        self.assertIn("local_identity_mismatch", [x["code"] for x in result["diagnostics"]])
        self.log()
        self.event(path, "turn_aborted", seconds=4)
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "idle")

    def test_stale_evidence_is_not_refreshed_by_polling_or_file_mtime(self):
        path = self.log(child=False)
        old = self.now - timedelta(days=2)
        record = {
            "type": "event_msg",
            "timestamp": old.isoformat(),
            "payload": {"type": "task_started", "turn_id": "old"},
        }
        with path.open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        observer = self.observer()
        self.assertEqual(self.get(observer)["observations"][0]["observed_at"], old.isoformat())
        path.touch()
        self.assertEqual(self.get(observer)["observations"][0]["observed_at"], old.isoformat())

    def test_rejected_rewrite_cannot_reuse_cached_state_on_same_inode(self):
        path = self.log()
        self.event(path, "task_started")
        observer = self.observer()
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "active")
        inode, size = path.stat().st_ino, path.stat().st_size
        self.log(metadata_id="another-thread")
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "unknown")
        self.log()
        self.event(path, "turn_aborted", seconds=4)
        self.assertEqual(path.stat().st_ino, inode)
        self.assertGreaterEqual(path.stat().st_size, size)
        self.assertEqual(self.get(observer)["observations"][0]["thread_status"], "idle")

    def test_index_path_cannot_escape_codex_sessions(self):
        outside = self.home / "other.jsonl"
        outside.write_text("PRIVATE")
        self.database.execute("insert into threads values (?,?)", ("child", str(outside)))
        self.database.commit()
        result = self.get(self.observer())
        self.assertEqual(result["observations"][0]["thread_status"], "unknown")
        self.assertIn("local_path_rejected", [x["code"] for x in result["diagnostics"]])

    def test_large_log_tail_requires_attributable_lifecycle_not_mtime(self):
        path = self.log()
        self.event(path, "task_started")
        with path.open("a") as stream:
            for _ in range(100):
                stream.write(
                    json.dumps({"type": "response_item", "payload": {"text": "PRIVATE" * 200}})
                    + "\n"
                )
        observer = self.observer()
        with patch.object(runtime, "INITIAL_TAIL", 1024):
            result = self.get(observer)
        self.assertEqual(result["observations"][0]["thread_status"], "unknown")

    def communication_pair(self):
        parent = self.log("parent", child=False)
        child = self.log(agent_path="/root/child", subagent_history_start_ordinal=10)
        agents = [
            {"id": "convener", "host_id": "local", "thread_id": "parent"},
            {"id": "worker", "host_id": "local", "thread_id": "child"},
        ]
        return parent, child, agents

    def message(
        self,
        path,
        *,
        author="/root",
        recipient="/root/child",
        ordinal=11,
        seconds=2,
        created_seconds=None,
        event_id=None,
        newline=True,
    ):
        when = self.created + timedelta(seconds=seconds)
        made = self.created + timedelta(
            seconds=seconds if created_seconds is None else created_seconds
        )
        native = uuid.UUID(
            int=(int(made.timestamp() * 1000) << 80) | (7 << 76) | (2 << 62) | ordinal
        )
        record = {
            "type": "response_item",
            "timestamp": when.isoformat(),
            "ordinal": ordinal,
            "payload": {
                "type": "agent_message",
                "id": event_id or "amsg_" + str(native),
                "author": author,
                "recipient": recipient,
                "content": [{"text": "PRIVATE MESSAGE MUST NOT ESCAPE"}],
                "internal_chat_message_metadata_passthrough": {"secret": "PRIVATE"},
            },
        }
        raw = json.dumps(record)
        with path.open("a") as stream:
            stream.write(raw + ("\n" if newline else ""))
        return record

    def test_native_recipient_message_is_exact_stable_private_and_not_run_inferred(self):
        _, path, agents = self.communication_pair()
        message = self.message(path)
        observer = self.observer()
        first = observer.observe(agents)
        self.assertEqual(first["communication_observer"]["state"], "available")
        expected = {
            "id": message["payload"]["id"],
            "at": message["timestamp"],
            "from_agent_id": "convener",
            "to_agent_id": "worker",
            "kind": "message",
            "source": "codex.local_collaboration",
            "evidence_basis": "observed_local_message",
        }
        self.assertEqual(first["communications"], [expected])
        self.assertEqual(observer.observe(agents)["communications"], [expected])
        self.assertEqual(self.observer().observe(agents)["communications"], [expected])
        self.assertNotIn("PRIVATE", json.dumps(first))
        self.assertNotIn("run_id", first["communications"][0])

    def test_tool_invocation_or_failed_tool_result_is_not_a_message_receipt(self):
        _, path, agents = self.communication_pair()
        with path.open("a") as stream:
            for payload in (
                {
                    "type": "function_call",
                    "name": "send_message",
                    "arguments": '{"target":"/root","message":"PRIVATE"}',
                },
                {"type": "function_call_output", "output": "failed PRIVATE"},
            ):
                stream.write(
                    json.dumps(
                        {
                            "type": "response_item",
                            "timestamp": self.now.isoformat(),
                            "payload": payload,
                        }
                    )
                    + "\n"
                )
        result = self.observer().observe(agents)
        self.assertEqual(result["communications"], [])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_fresh_paginated_child_without_inherited_history_observes_receipts(self):
        self.log("parent", child=False)
        child = self.log(agent_path="/root/child", history_mode="paginated")
        agents = [
            {"id": "convener", "host_id": "local", "thread_id": "parent"},
            {"id": "worker", "host_id": "local", "thread_id": "child"},
        ]
        self.message(child, seconds=2, created_seconds=-10)
        receipt = self.message(child, seconds=3)
        result = self.observer().observe(agents)
        self.assertEqual(result["communication_observer"]["state"], "available")
        self.assertEqual([e["id"] for e in result["communications"]], [receipt["payload"]["id"]])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_missing_inherited_or_malformed_boundaries_still_fail_closed(self):
        self.log("parent", child=False)
        agents = [
            {"id": "convener", "host_id": "local", "thread_id": "parent"},
            {"id": "worker", "host_id": "local", "thread_id": "child"},
        ]
        for extra in (
            {},
            {"history_mode": "unknown"},
            {"history_mode": "paginated", "history_base": None},
            {"history_mode": "paginated", "subagent_history_start_ordinal": False},
        ):
            child = self.log(agent_path="/root/child", **extra)
            self.message(child)
            self.assertEqual(self.observer().observe(agents)["communications"], [])

    def test_rewritten_inherited_timestamp_and_pre_fork_ordinal_are_rejected(self):
        _, path, agents = self.communication_pair()
        self.message(path, seconds=2, created_seconds=-10)
        self.message(path, seconds=3, ordinal=9)
        result = self.observer().observe(agents)
        self.assertEqual(result["communications"], [])

    def test_receipt_predating_registered_sender_is_not_reassigned_to_new_child(self):
        parent, _, agents = self.communication_pair()
        self.log(
            agent_path="/root/child",
            subagent_history_start_ordinal=10,
            timestamp=(self.created + timedelta(seconds=10)).isoformat(),
        )
        self.message(parent, author="/root/child", recipient="/root", seconds=2)
        result = self.observer().observe(agents)
        self.assertEqual(result["communications"], [])
        self.assertIn(
            "message_predates_registered_identity",
            [d["code"] for d in result["communication_observer"]["diagnostics"]],
        )

    def test_copied_receipt_in_other_logs_is_not_another_delivery(self):
        parent, child, agents = self.communication_pair()
        other = self.log("other", agent_path="/root/other", subagent_history_start_ordinal=10)
        agents.append({"id": "other", "host_id": "local", "thread_id": "other"})
        original = self.message(child)
        for path in (parent, other):
            with path.open("a") as stream:
                stream.write(json.dumps(original) + "\n")
        result = self.observer().observe(agents)
        self.assertEqual(len(result["communications"]), 1)
        self.assertEqual(result["communications"][0]["to_agent_id"], "worker")

    def test_unknown_same_agent_and_wrong_recipient_do_not_create_edges(self):
        parent, child, agents = self.communication_pair()
        self.message(child, author="/root/unregistered")
        self.message(child, author="/root/child", seconds=3)
        self.message(parent, seconds=4)
        result = self.observer().observe(agents)
        self.assertEqual(result["communications"], [])

    def test_conflicting_duplicate_native_ids_are_omitted_entirely(self):
        _, child, agents = self.communication_pair()
        self.log("other", agent_path="/root/other", subagent_history_start_ordinal=10)
        agents.append({"id": "other", "host_id": "local", "thread_id": "other"})
        original = self.message(child)
        self.message(child, author="/root/other", event_id=original["payload"]["id"])
        result = self.observer().observe(agents)
        self.assertEqual(result["communications"], [])
        self.assertIn(
            "conflicting_message_identity",
            [d["code"] for d in result["communication_observer"]["diagnostics"]],
        )

    def test_future_malformed_and_stale_message_metadata_cannot_animate(self):
        _, child, agents = self.communication_pair()
        self.message(child, seconds=60)
        self.message(child, seconds=2, created_seconds=60)
        self.message(child, event_id="not-a-native-message")
        with patch.object(runtime, "COMMUNICATION_AGE_SECONDS", 1):
            self.message(child, seconds=2)
            result = self.observer().observe(agents)
        self.assertEqual(result["communications"], [])

    def test_partial_receipt_requires_newline_and_rotation_invalidates_cache(self):
        _, child, agents = self.communication_pair()
        self.message(child, newline=False)
        observer = self.observer()
        self.assertEqual(observer.observe(agents)["communications"], [])
        with child.open("a") as stream:
            stream.write("\n")
        self.assertEqual(len(observer.observe(agents)["communications"]), 1)
        child.unlink()
        self.log(metadata_id="wrong", agent_path="/root/child", subagent_history_start_ordinal=10)
        result = observer.observe(agents)
        self.assertEqual(result["communications"], [])
        self.assertEqual(result["communication_observer"]["state"], "partial")

    def test_message_list_is_bounded_and_removed_agents_lose_edges(self):
        _, child, agents = self.communication_pair()
        with patch.object(runtime, "MAX_COMMUNICATIONS", 3):
            for index in range(8):
                self.message(child, seconds=2 + index / 100, ordinal=20 + index)
            observer = self.observer()
            result = observer.observe(agents)
            self.assertEqual(len(result["communications"]), 3)
            self.assertEqual(observer.observe(agents[:1])["communications"], [])

    def test_ambiguous_registered_paths_fail_closed(self):
        _, child, agents = self.communication_pair()
        self.log("replacement", agent_path="/root/child", subagent_history_start_ordinal=10)
        agents.append({"id": "replacement", "host_id": "local", "thread_id": "replacement"})
        self.message(child)
        self.assertEqual(self.observer().observe(agents)["communications"], [])

    def test_local_batch_budget_produces_unknowns_for_unread_agents(self):
        observer = self.observer()
        observer.timeout = 0.01

        def slow_local(thread, now):
            time.sleep(0.02)
            return {
                "thread_status": "active",
                "observed_at": now.isoformat(),
                "source": "simulated.local",
            }

        agents = [{"id": str(i), "host_id": "local", "thread_id": str(i)} for i in range(4)]
        with patch.object(observer.local, "observe", side_effect=slow_local) as local:
            result = observer.observe(agents)
        self.assertEqual(local.call_count, 1)
        self.assertEqual(
            [o["thread_status"] for o in result["observations"]],
            ["active", "unknown", "unknown", "unknown"],
        )
        exhausted = [
            d["agent_id"]
            for d in result["diagnostics"]
            if d["code"] == "observation_budget_exhausted"
        ]
        self.assertEqual(exhausted, ["1", "2", "3"])


if __name__ == "__main__":
    unittest.main()
