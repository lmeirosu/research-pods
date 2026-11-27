"""Performance safeguards must preserve evidence, confinement and live updates."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research_pods.cli import dashboard as pod_dashboard
from research_pods.pod import registry as module
from research_pods.web import server as server


class OverheadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "pod.json").write_text(
            json.dumps({"schema_version": 1, "pod_id": "fixture", "agents": []})
        )
        self.store = module.Store(self.root)
        self.store.record(
            [
                {"kind": "run", "id": "r1", "data": {"owner": "checker"}},
                {"kind": "agent", "id": "checker", "data": {}},
            ]
        )
        self.path = self.root / "report.md"
        self.path.write_text("original evidence")

    def output(self):
        self.store.record(
            {"kind": "artifact", "id": "out", "data": {"run_id": "r1", "path": "report.md"}}
        )

    def test_unchanged_output_is_not_rehashed_and_duplicates_share_cache(self):
        self.output()
        self.store.record(
            {"kind": "artifact", "id": "alias", "data": {"run_id": "r1", "path": "report.md"}}
        )
        with patch.object(module.hashlib, "sha256", wraps=hashlib.sha256) as hashed:
            for _ in range(4):
                snapshot = self.store.snapshot({})
        self.assertEqual(hashed.call_count, 0)
        self.assertEqual({a["hash_basis"] for a in snapshot["artifacts"]}, {"unchanged_metadata"})
        self.assertTrue(all(a["verified_at"] for a in snapshot["artifacts"]))
        with patch.object(module.hashlib, "sha256", wraps=hashlib.sha256) as hashed:
            self.store.artifact("out")
            self.store.artifact_meta(snapshot["artifacts"][0], verify=True)
        self.assertEqual(hashed.call_count, 2)

    def test_same_size_edit_with_restored_mtime_and_atomic_replacement_invalidate(self):
        self.output()
        original = self.path.stat()
        self.path.write_text("modified evidence")
        os.utime(self.path, ns=(original.st_atime_ns, original.st_mtime_ns))
        changed = self.store.snapshot({})["artifacts"][0]
        self.assertEqual(changed["state"], "changed")
        self.assertEqual(changed["hash_basis"], "content")
        replacement = self.root / "replacement"
        replacement.write_text("original evidence")
        os.utime(replacement, ns=(original.st_atime_ns, original.st_mtime_ns))
        replacement.replace(self.path)
        self.assertEqual(self.store.snapshot({})["artifacts"][0]["state"], "present")

    def test_cached_file_deletion_and_symlink_are_not_verified(self):
        self.output()
        self.path.unlink()
        self.assertEqual(self.store.snapshot({})["artifacts"][0]["state"], "missing")
        self.path.symlink_to("/etc/hosts")
        self.assertEqual(self.store.snapshot({})["artifacts"][0]["state"], "missing")

    def test_viewers_share_snapshot_but_records_and_observations_invalidate(self):
        self.output()
        observer = server.Observer(self.store)
        with patch.object(self.store, "snapshot", wraps=self.store.snapshot) as snapshot:
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: observer.snapshot(), range(8)))
            self.assertEqual(snapshot.call_count, 1)
            self.assertEqual(len({r["generated_at"] for r in results}), 1)
            self.store.record({"kind": "run", "id": "r1", "data": {"goal": "New question"}})
            self.assertEqual(observer.snapshot()["runs"][0]["goal"], "New question")
            observer.generation += 1
            observer.snapshot()
            self.assertEqual(snapshot.call_count, 3)
        self.path.write_text("changed file")
        key, at, value = observer.cached
        observer.cached = (key, at - 2, value)
        self.assertEqual(observer.snapshot()["artifacts"][0]["state"], "changed")

    def test_manifest_and_runtime_freshness_are_rechecked_after_cache_expiry(self):
        self.store.record(
            {"kind": "agent", "id": "checker", "data": {"host_id": "local", "thread_id": "fixture"}}
        )
        observer = server.Observer(self.store)
        observation = {
            "host_id": "local",
            "thread_id": "fixture",
            "thread_status": "active",
            "observed_at": module.utcnow(),
        }
        observer.value = {"observations": [observation]}
        observer.last_poll = time.monotonic()
        self.assertEqual(observer.snapshot()["agents"][0]["runtime"]["state"], "active")
        observer.last_poll -= 6
        self.assertEqual(observer.snapshot()["agents"][0]["runtime"]["state"], "unknown")
        observer.last_poll = time.monotonic()
        config = self.store.config()
        config.update(name="Changed name", max_age_seconds=0)
        self.store.manifest.write_text(json.dumps(config))
        result = observer.snapshot()
        self.assertEqual(result["pod"]["name"], "Changed name")
        self.assertEqual(result["agents"][0]["runtime"]["state"], "unknown")

    def test_quiet_observer_backs_off_and_opening_view_wakes_it(self):
        observer = server.Observer(self.store)
        self.assertEqual(observer.poll_interval({}), 10)
        with patch.object(server, "atomic_private_json") as write:
            for _ in range(10):
                observer.save_observations({"observations": []})
            self.assertEqual(write.call_count, 1)
            observer.save_observations({"observations": [{"thread_status": "unknown"}]})
            self.assertEqual(write.call_count, 2)
        observer.snapshot()
        self.assertTrue(observer.wake.is_set())
        self.assertEqual(observer.poll_interval({}), 2)
        observer.last_view = float("-inf")
        self.assertEqual(
            observer.poll_interval(
                {"observations": [{"thread_status": "active", "observed_at": module.utcnow()}]}
            ),
            2,
        )
        self.assertEqual(
            observer.poll_interval(
                {
                    "observations": [
                        {"thread_status": "active", "observed_at": "2000-01-01T00:00:00Z"}
                    ]
                }
            ),
            10,
        )
        self.store.record(
            {
                "kind": "run",
                "id": "r1",
                "data": {
                    "state": "running",
                    "runner": {"source": "pod.run-wrapper", "observed_at": module.utcnow()},
                },
            },
            runner=True,
        )
        self.assertEqual(observer.poll_interval({}), 2)

    def test_agent_lookup_skips_full_registry_and_heartbeats_do_not_change_history_cursor(self):
        with patch.object(self.store, "entities", side_effect=AssertionError("full scan")):
            self.assertEqual(self.store.agents()[0]["id"], "checker")
        before = self.store.snapshot({})
        self.store.record(
            {"kind": "run", "id": "r1", "data": {"state": "running"}}, journal=False, runner=True
        )
        after = self.store.snapshot({})
        self.assertGreater(after["revision"], before["revision"])
        self.assertEqual(after["history_revision"], before["history_revision"])

    def test_short_report_reuses_output_and_preserves_sealed_evidence(self):
        args = SimpleNamespace(
            agent="checker",
            run="r1",
            summary="Checked; see report",
            state="idle",
            output=["report.md"],
            draft=True,
        )
        first = pod_dashboard.report(self.store, args)
        self.path.write_text("final evidence")
        args.draft = False
        final = pod_dashboard.report(self.store, args)
        self.assertEqual(first["output_ids"], final["output_ids"])
        self.assertEqual(len(self.store.snapshot({})["artifacts"]), 1)
        self.assertEqual(self.store.agents()[0]["reported"]["assignment"], args.summary)
        self.assertEqual(self.store.snapshot({})["artifacts"][0]["published_by"], "checker")
        self.path.write_text("changed final evidence")
        pod_dashboard.report(self.store, args)
        self.assertEqual(self.store.snapshot({})["artifacts"][0]["state"], "changed")
        args.draft = True
        with self.assertRaises(ValueError):
            pod_dashboard.report(self.store, args)

    def test_bad_report_is_atomic_and_does_not_fabricate_agents_or_runs(self):
        args = SimpleNamespace(
            agent="missing", run="r1", summary="Check", state="working", output=[], draft=False
        )
        before = self.store.entities()
        with self.assertRaises(ValueError):
            pod_dashboard.report(self.store, args)
        args.agent, args.output = "checker", ["missing.md"]
        with self.assertRaises(ValueError):
            pod_dashboard.report(self.store, args)
        self.assertEqual(self.store.entities(), before)

    def test_runner_notices_short_command_exit_without_waiting_for_heartbeat(self):
        args = SimpleNamespace(
            id="quick", title="Quick check", goal="Check receipt", owner="checker"
        )
        started = time.monotonic()
        result = pod_dashboard.run_process(self.store, args, [sys.executable, "-c", "pass"])
        elapsed = time.monotonic() - started
        self.assertEqual(result, 0)
        self.assertLess(elapsed, 2, "completion should not wait for the five-second heartbeat")
        self.assertEqual(self.store.snapshot({})["runs"][-1]["state"], "complete")

    def test_report_cli_links_existing_research_without_copying_its_body(self):
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve().parents[1] / "tools/pod_dashboard.py"),
                "report",
                str(self.root),
                "--agent",
                "checker",
                "--run",
                "r1",
                "--summary",
                "Checked; see report",
                "--state",
                "idle",
                "--output",
                "report.md",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)["output_ids"][0]
        snapshot = self.store.snapshot({})
        self.assertNotIn("original evidence", json.dumps(snapshot))
        self.assertEqual(self.store.artifact(output)["text"], "original evidence")
        self.assertEqual(snapshot["agents"][0]["runtime"]["state"], "unknown")
        self.assertEqual(snapshot["runs"][0]["state"], "planned")
        self.assertEqual(
            len(
                [
                    e
                    for e in self.store.history(agent_id="checker")["events"]
                    if e["kind"] == "artifact"
                ]
            ),
            1,
        )


if __name__ == "__main__":
    unittest.main()
