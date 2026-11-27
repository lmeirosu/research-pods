"""Independent boundaries for saved evidence and simulated runtime observations.

These tests do not establish live Codex connectivity. They challenge the store's
handling of uncertainty, parallel writes and files changing under an inspector.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod import registry as module


def timestamp(offset=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()


class DashboardStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "pod"
        self.root.mkdir()
        (self.root / "pod.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "pod_id": "test-pod",
                    "max_age_seconds": 300,
                    "agents": [],
                }
            )
        )
        self.store = module.Store(self.root)

    def record(self, kind, entity_id, **data):
        self.store.record({"kind": kind, "id": entity_id, "data": data})

    def output(
        self,
        content=b"original output",
        name="result.txt",
        artifact_id="result",
        run_id="r1",
        **fields,
    ):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        self.record("artifact", artifact_id, run_id=run_id, path=name, **fields)
        return path

    def agent(self):
        self.record(
            "agent",
            "checker",
            host_id="local",
            thread_id="thread-1",
            reported={"state": "working", "assignment": "Independent check"},
        )

    def observe(self, state="active", when=None, **extra):
        return {
            "observations": [
                {
                    "host_id": "local",
                    "thread_id": "thread-1",
                    "thread_status": state,
                    "observed_at": when or timestamp(-1),
                    "source": "simulated.protocol",
                    **extra,
                }
            ]
        }

    def test_history_pages_preserve_attribution_and_old_assignments(self):
        self.record("agent", "one", reported={"assignment": "Original assignment", "run_id": "r1"})
        self.record("agent", "two")
        self.record("communication", "handoff", from_agent_id="one", to_agent_id="two")
        for i in range(105):
            self.record("agent", "one", reported={"assignment": f"Work {i}", "run_id": "r2"})
        first = self.store.history(agent_id="one", limit=50)
        self.assertEqual(first["total"], 107)
        pages = list(first["events"])
        cursor = first["next_before"]
        self.record("agent", "one", reported={"assignment": "New during pagination"})
        while cursor:
            page = self.store.history(agent_id="one", before=cursor, limit=50)
            pages.extend(page["events"])
            cursor = page["next_before"]
        self.assertEqual(len(pages), 107)
        self.assertEqual(len({e["seq"] for e in pages}), 107)
        self.assertEqual(pages[-1]["summary"], "one: Original assignment")
        self.assertEqual(pages[-1]["run_id"], "r1")
        self.assertEqual(self.store.history(agent_id="two")["total"], 2)
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO events(at,kind,entity_id,data) VALUES(?,?,?,?)",
                (timestamp(), "agent", "legacy", '{"summary":"Legacy update","agent_id":null}'),
            )
        self.assertEqual(self.store.history(agent_id="legacy")["events"][0]["agent_id"], "legacy")
        self.assertEqual(self.store.entities()[0]["events"][-1]["entity_id"], "legacy")

    def test_history_rejects_invalid_queries(self):
        for args in ({"limit": 0}, {"limit": 101}, {"before": -1}, {"agent_id": "a' OR 1=1"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.store.history(**args)

    def test_multiple_agreed_decisions_keep_attribution_evidence_and_original_run(self):
        self.record(
            "run", "r1", goal="Test the specified contrast", decision="Earlier single conclusion"
        )
        self.record("agent", "methods")
        self.record("agent", "checker")
        self.output(b"agreement evidence")
        for i in range(2):
            self.record(
                "decision",
                f"d{i}",
                run_id="r1",
                title=f"Agreement {i}",
                summary=f"Scoped agreement {i}",
                agreed_by=["methods", "checker"],
                evidence_ids=["result"],
            )
        snapshot = self.store.snapshot({})
        self.assertEqual(snapshot["runs"][0]["goal"], "Test the specified contrast")
        self.assertEqual(snapshot["runs"][0]["decision"], "Earlier single conclusion")
        self.assertEqual(len(snapshot["decisions"]), 2)
        self.assertEqual(
            len(
                [
                    e
                    for e in self.store.history(agent_id="checker")["events"]
                    if e["kind"] == "decision"
                ]
            ),
            2,
        )
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.record("decision", "d0", summary="Different agreement")
        self.assertEqual(self.store.snapshot({})["decisions"][0]["summary"], "Scoped agreement 0")

    def test_agreements_require_named_registered_participants_and_same_run_evidence(self):
        self.record("run", "r1")
        self.record("run", "r2")
        self.record("agent", "methods")
        self.output()
        self.output(name="other.txt", artifact_id="other", run_id="r2")
        valid = {
            "run_id": "r1",
            "summary": "Bounded agreement",
            "agreed_by": ["methods"],
            "evidence_ids": ["result"],
        }
        for change in (
            {"agreed_by": []},
            {"agreed_by": ["missing"]},
            {"agreed_by": ["methods", "methods"]},
            {"evidence_ids": []},
            {"evidence_ids": ["missing"]},
            {"evidence_ids": ["other"]},
            {"evidence_ids": [{"id": "result"}]},
            {"summary": " "},
            {"run_id": "missing"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.record("decision", "bad", **{**valid, **change})
        self.assertEqual(self.store.snapshot({})["decisions"], [])
        with self.assertRaises(ValueError):
            self.record("run", "r1", goal={"invented": True})

    def test_parallel_batches_have_no_lost_writes_and_atomic_revisions(self):
        def write(index):
            self.store.record(
                [
                    {"kind": "run", "id": f"r{index}", "data": {"state": "planned"}},
                    {
                        "kind": "activity",
                        "id": f"a{index}",
                        "data": {"run_id": f"r{index}", "state": "agreed"},
                    },
                ]
            )

        with ThreadPoolExecutor(max_workers=8) as workers:
            list(workers.map(write, range(32)))
        entities, revision = self.store.entities()
        self.assertEqual(revision, 64)
        self.assertEqual(len(entities["run"]), 32)
        self.assertEqual(len(entities["activity"]), 32)
        self.assertEqual(len(entities["events"]), 64)
        self.assertEqual(len({event["seq"] for event in entities["events"]}), 64)

    def test_failed_batch_rolls_back_records_history_and_revision(self):
        before = self.store.entities()
        with self.assertRaises(ValueError):
            self.store.record(
                [
                    {"kind": "run", "id": "r1", "data": {}},
                    {"kind": "activity", "id": "bad", "data": {"run_id": "missing"}},
                ]
            )
        self.assertEqual(self.store.entities(), before)

    def test_uncertain_observations_never_become_idle(self):
        self.agent()
        cases = [
            ({}, "unknown"),
            (self.observe("active", timestamp(-301)), "stale"),
            (self.observe("idle", timestamp(60)), "future"),
            (self.observe("notLoaded"), "fresh"),
            (self.observe("unknown", source=None), "fresh"),
        ]
        for observation, freshness in cases:
            with self.subTest(observation=observation):
                result = self.store.snapshot(observation)
                self.assertEqual(result["status"]["state"], "unknown")
                agent = result["agents"][0]
                self.assertEqual(agent["runtime"]["state"], "unknown")
                self.assertEqual(agent["runtime"]["freshness"], freshness)
                self.assertEqual(agent["reported"]["state"], "working")

    def test_wrong_host_does_not_observe_registered_agent(self):
        self.agent()
        result = self.store.snapshot(self.observe(host_id="remote"))
        self.assertEqual(result["agents"][0]["runtime"]["state"], "unknown")

    def test_idle_observation_does_not_complete_reported_work(self):
        self.agent()
        result = self.store.snapshot(self.observe("idle"))
        self.assertEqual(result["status"]["state"], "idle")
        self.assertEqual(result["agents"][0]["reported"]["state"], "working")

    def test_unobserved_peer_keeps_all_idle_claim_unknown(self):
        self.agent()
        self.record("agent", "builder", host_id="local", thread_id="thread-2")
        self.assertEqual(self.store.snapshot(self.observe("idle"))["status"]["state"], "unknown")
        self.assertEqual(self.store.snapshot(self.observe("active"))["status"]["state"], "active")

    def test_runner_requires_its_own_source_and_fresh_timestamp(self):
        for source, when, expected in [
            ("self-report", timestamp(-1), "unknown"),
            ("pod.run-wrapper", timestamp(-30), "unknown"),
            ("pod.run-wrapper", timestamp(-1), "active"),
        ]:
            with self.subTest(source=source, when=when):
                self.store.record(
                    {
                        "kind": "run",
                        "id": "r1",
                        "data": {
                            "state": "running",
                            "runner": {"source": source, "observed_at": when},
                        },
                    },
                    runner=True,
                )
                result = self.store.snapshot({})
                self.assertEqual(result["runs"][0]["liveness"]["state"], expected)
                self.assertEqual(result["status"]["state"], expected)

    def test_terminal_run_cannot_be_reopened_or_runner_forged(self):
        self.record("run", "r1", state="completed")
        with self.assertRaises(ValueError):
            self.record("run", "r1", state="running")
        with self.assertRaises(ValueError):
            self.record("run", "r2", state="running", runner={"observed_at": timestamp()})

    def test_reported_work_cannot_inject_renderable_objects_and_name_updates_work(self):
        self.store.record(
            {"kind": "agent", "id": "peer", "data": {"reported": {"assignment": "Review"}}}
        )
        self.store.record({"kind": "agent", "id": "peer", "data": {"name": "Peer"}})
        with self.assertRaises(ValueError):
            self.store.record(
                {
                    "kind": "agent",
                    "id": "peer",
                    "data": {"reported": {"assignment": {"nested": "object"}}},
                }
            )
        agent = next(a for a in self.store.agents() if a["id"] == "peer")
        self.assertEqual(agent["reported"]["assignment"], "Review")
        self.assertEqual(agent["name"], "Peer")

    def test_communication_history_is_immutable_and_does_not_change_runtime(self):
        for identity in ("a", "b"):
            self.store.record({"kind": "agent", "id": identity, "data": {}})
        event = {
            "kind": "communication",
            "id": "handoff-1",
            "data": {"from_agent_id": "a", "to_agent_id": "b"},
        }
        self.store.record(event)
        before = self.store.snapshot({})
        with self.assertRaises(ValueError):
            self.store.record(event)
        after = self.store.snapshot({})
        self.assertEqual(before["communications"], after["communications"])
        self.assertEqual(after["communications"][0]["evidence_basis"], "reported_handoff")
        self.assertEqual(after["status"]["state"], "unknown")
        with self.assertRaises(ValueError):
            self.store.record(
                {
                    "kind": "communication",
                    "id": "self",
                    "data": {"from_agent_id": "a", "to_agent_id": "a"},
                }
            )
        with self.assertRaises(ValueError):
            self.store.record(
                {
                    "kind": "communication",
                    "id": "missing",
                    "data": {"from_agent_id": "a", "to_agent_id": "absent"},
                }
            )

    def test_native_and_reported_communication_id_collision_preserves_both_sources(self):
        for identity in ("a", "b"):
            self.store.record({"kind": "agent", "id": identity, "data": {}})
        self.store.record(
            {
                "kind": "communication",
                "id": "same",
                "data": {"from_agent_id": "a", "to_agent_id": "b"},
            }
        )
        native = {
            "id": "same",
            "at": timestamp(),
            "from_agent_id": "a",
            "to_agent_id": "b",
            "source": "codex.local_agent_message",
            "evidence_basis": "observed_local_message",
        }
        snapshot = self.store.snapshot({"communications": [native]})
        self.assertEqual(len(snapshot["communications"]), 2)
        self.assertEqual(
            {e["evidence_basis"] for e in snapshot["communications"]},
            {"reported_handoff", "observed_local_message"},
        )

    def test_artifact_activity_must_belong_to_same_run(self):
        self.record("run", "r1")
        self.record("run", "r2")
        self.record("activity", "a1", run_id="r1")
        (self.root / "result.txt").write_text("evidence")
        with self.assertRaises(ValueError):
            self.record("artifact", "result", run_id="r2", activity_id="a1", path="result.txt")

    def test_existing_artifact_and_activity_cannot_move_between_runs(self):
        self.record("run", "r1")
        self.record("run", "r2")
        self.record("activity", "a1", run_id="r1")
        self.output()
        for kind, entity_id in [("artifact", "result"), ("activity", "a1")]:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.record(kind, entity_id, run_id="r2")

    def test_hidden_credentials_and_traversal_are_not_exposed(self):
        for path in (
            "../outside",
            "/etc/passwd",
            ".env",
            "out/.hidden",
            "out/auth.json",
            "out/credentials.json",
            "id_rsa",
            "out/private.KEY",
            "x\\y",
            "x\x00y",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                module.safe_parts(path)

    def test_file_and_directory_symlinks_cannot_escape_pod(self):
        self.record("run", "r1")
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("not an output")
        (self.root / "direct.txt").symlink_to(outside / "secret.txt")
        (self.root / "directory").symlink_to(outside, target_is_directory=True)
        for name in ("direct.txt", "directory/secret.txt"):
            with (
                self.subTest(name=name),
                self.assertRaises(OSError),
                module.open_confined(self.root, name),
            ):
                self.fail("opened a symlink")
            for mutable in (True, False):
                with self.subTest(name=name, mutable=mutable), self.assertRaises(OSError):
                    self.record("artifact", "escape", run_id="r1", path=name, mutable=mutable)

    def test_non_regular_output_rejected_without_waiting_for_writer(self):
        self.record("run", "r1")
        os.mkfifo(self.root / "pipe")
        with self.assertRaises(ValueError), module.open_confined(self.root, "pipe"):
            self.fail("opened a FIFO")
        for mutable in (True, False):
            with self.subTest(mutable=mutable), self.assertRaises(ValueError):
                self.record("artifact", "pipe", run_id="r1", path="pipe", mutable=mutable)

    def test_unregistered_file_cannot_be_read(self):
        (self.root / "unregistered.txt").write_text("not registered")
        with self.assertRaises(KeyError):
            self.store.artifact("unregistered")

    def test_preview_hash_describes_the_same_open_file_as_content(self):
        self.record("run", "r1")
        path = self.output()
        replacement = self.root / "replacement.txt"
        replacement.write_bytes(b"replacement content")
        real_open = module.open_confined

        @contextmanager
        def replace_after_open(root, relative):
            with real_open(root, relative) as opened:
                os.replace(replacement, path)
                yield opened

        with patch.object(module, "open_confined", replace_after_open):
            preview = self.store.artifact("result")
        self.assertEqual(preview["text"], "original output")
        self.assertEqual(preview["sha256"], hashlib.sha256(preview["text"].encode()).hexdigest())

    def test_changing_open_file_rejected_instead_of_verified(self):
        self.record("run", "r1")
        path = self.output()
        real_open = module.open_confined

        @contextmanager
        def append_after_stat(root, relative):
            with real_open(root, relative) as opened:
                with path.open("ab") as writer:
                    writer.write(b" appended")
                yield opened

        with (
            patch.object(module, "open_confined", append_after_stat),
            self.assertRaises(ValueError),
        ):
            self.store.artifact("result")

    def test_growing_download_must_not_return_truncated_success(self):
        self.record("run", "r1")
        path = self.output(b"small")
        real_open = module.open_confined

        @contextmanager
        def grow_after_stat(root, relative):
            with real_open(root, relative) as opened:
                with path.open("ab") as writer:
                    writer.write(b"x" * 128)
                yield opened

        with (
            patch.object(module, "MAX_FILE", 64),
            patch.object(module, "open_confined", grow_after_stat),
            self.assertRaises(ValueError),
        ):
            self.store.artifact("result", download=True)

    def test_changed_immutable_output_cannot_reset_baseline_by_relabeling(self):
        self.record("run", "r1")
        path = self.output()
        original = self.store.entities()[0]["artifact"][0]["registered_sha256"]
        path.write_text("changed scientific evidence")
        self.record("artifact", "result", label="New display label")
        artifact = self.store.snapshot({})["artifacts"][0]
        self.assertEqual(artifact["registered_sha256"], original)
        self.assertEqual(artifact["state"], "changed")

    def test_growing_draft_registers_without_sealing_until_writer_finishes(self):
        self.record("run", "r1")
        path = self.root / "runner.log"
        path.write_bytes(b"first line\n")
        real_open = module.open_confined

        @contextmanager
        def append_after_stat(root, relative):
            with real_open(root, relative) as opened:
                with path.open("ab") as writer:
                    writer.write(b"concurrent output\n")
                yield opened

        with patch.object(module, "open_confined", append_after_stat):
            self.record("artifact", "log", run_id="r1", path="runner.log", mutable=True)
        draft = self.store.entities()[0]["artifact"][0]
        self.assertTrue(draft["mutable"])
        self.assertIsNone(draft["registered_sha256"])
        path.write_bytes(path.read_bytes() + b"finished\n")
        self.record("artifact", "log", mutable=False)
        sealed = self.store.entities()[0]["artifact"][0]
        self.assertEqual(sealed["registered_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        path.write_bytes(b"later change")
        self.assertEqual(self.store.artifact_meta(sealed)["state"], "changed")

    def test_sealing_growing_draft_is_rejected_atomically(self):
        self.record("run", "r1")
        path = self.output(mutable=True)
        before = self.store.entities()
        real_open = module.open_confined

        @contextmanager
        def append_after_stat(root, relative):
            with real_open(root, relative) as opened:
                with path.open("ab") as writer:
                    writer.write(b" concurrent output")
                yield opened

        with (
            patch.object(module, "open_confined", append_after_stat),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            self.record("artifact", "result", mutable=False)
        self.assertEqual(self.store.entities(), before)

    def test_metadata_does_not_hash_a_truncated_prefix_as_complete_file(self):
        self.record("run", "r1")
        path = self.output(b"small")
        artifact = self.store.entities()[0]["artifact"][0]
        real_open = module.open_confined

        @contextmanager
        def grow_after_stat(root, relative):
            with real_open(root, relative) as opened:
                with path.open("ab") as writer:
                    writer.write(b"x" * 128)
                yield opened

        with (
            patch.object(module, "MAX_FILE", 64),
            patch.object(module, "open_confined", grow_after_stat),
        ):
            try:
                metadata = self.store.artifact_meta(artifact)
            except ValueError:
                return
        self.assertIsNone(metadata["sha256"])
        self.assertNotEqual(metadata.get("integrity"), "verified")

    def test_utf8_preview_boundary_does_not_reject_valid_large_text(self):
        self.record("run", "r1")
        self.output(("a" * 7 + "🐝" + "continued").encode())
        with patch.object(module, "PREVIEW_BYTES", 9):
            preview = self.store.artifact("result")
        self.assertEqual(preview["text"], "a" * 7)
        self.assertTrue(preview["truncated"])


if __name__ == "__main__":
    unittest.main()
