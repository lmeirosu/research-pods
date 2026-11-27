"""Behavioral checks for uncertain status, partial capture and context recovery."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod import recovery as status

NOW = status.timestamp("2026-01-02T12:00:00Z")


class PodStatusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "pod"
        status.initialize(self.root, "example")
        self.manifest = self.root / "pod.json"
        self.config = status.read_json(self.manifest)
        self.config["agents"][0].update(thread_id="t1", host_id="local")
        self.write("pod.json", self.config)
        self.cp = status.read_json(self.root / "checkpoints/convener.json")
        self.cp.update(
            updated_at="2026-01-02T11:59:50Z",
            work_state="waiting",
            assignment="Check the predeclared contrast",
            next_action="Read the raw receipt",
            unresolved=["The null does not distinguish absence from assay failure."],
        )
        (self.root / "contract.md").write_text("frozen contract")
        self.cp["references"] = [
            {"path": "contract.md", "sha256": hashlib.sha256(b"frozen contract").hexdigest()}
        ]
        self.write("checkpoints/convener.json", self.cp)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))
        return path

    def response(self, thread="t1", host="local", state="active"):
        return {
            "polls": [
                {
                    "thread": {"id": thread, "hostId": host, "status": {"type": state}},
                    "latestTurn": {"id": "turn1", "status": "inProgress"},
                }
            ]
        }

    def capture(self, payload=None, when="2026-01-02T11:59:50Z"):
        source = self.write("incoming.json", self.response() if payload is None else payload)
        status.capture(source, self.root / "observations/codex.json", when)

    def inspect(self):
        return status.inspect(self.manifest, NOW)

    def test_saved_dashboard_registry_and_cache_are_read_without_server(self):
        import sqlite3

        private = self.root / ".pod"
        private.mkdir()
        with closing(sqlite3.connect(private / "dashboard.sqlite3")) as db, db:
            db.execute("CREATE TABLE entities (kind TEXT, data TEXT)")
            db.execute(
                "INSERT INTO entities VALUES (?, ?)",
                (
                    "agent",
                    json.dumps(
                        {
                            "id": "peer",
                            "host_id": "local",
                            "thread_id": "t2",
                            "checkpoint": "checkpoints/peer.json",
                        }
                    ),
                ),
            )
        self.write(
            ".pod/observations.json",
            {
                "schema_version": 1,
                "observations": [
                    {
                        "host_id": "local",
                        "thread_id": "t2",
                        "thread_status": "active",
                        "observed_at": "2026-01-02T11:59:55Z",
                        "source": "codex.local_lifecycle",
                    }
                ],
            },
        )
        before = (private / "dashboard.sqlite3").read_bytes()
        peer = next(a for a in self.inspect()["agents"] if a["id"] == "peer")
        self.assertEqual(peer["runtime_state"], "active")
        self.assertEqual(peer["runtime_source"], "codex.local_lifecycle")
        self.assertEqual(before, (private / "dashboard.sqlite3").read_bytes())

    def test_missing_snapshot_is_unknown_not_idle(self):
        a = self.inspect()["agents"][0]
        self.assertEqual(a["runtime_state"], "unknown")
        self.assertEqual(a["checkpoint"]["work_state"], "waiting")
        self.assertEqual(a["thread_url"], "thread://t1?hostId=local")

    def test_wrapped_response_and_scientific_caveat_survive(self):
        self.capture({"content": [{"type": "text", "text": json.dumps(self.response())}]})
        a = self.inspect()["agents"][0]
        self.assertEqual(a["runtime_state"], "active")
        self.assertEqual(a["checkpoint"]["references"][0]["status"], "match")
        self.assertIn("assay failure", status.markdown(self.inspect()))
        self.assertEqual(a["checkpoint"]["work_state"], "waiting")

    def test_partial_response_does_not_refresh_absent_peer(self):
        self.capture(when="2026-01-02T11:00:00Z")
        self.capture(self.response("t2"))
        a = self.inspect()["agents"][0]
        self.assertEqual((a["freshness"], a["runtime_state"]), ("stale", "unknown"))
        self.assertEqual(a["last_observed_state"], "active")

    def test_same_id_on_other_host_is_not_local_observation(self):
        self.capture(self.response(host="remote"))
        self.assertEqual(self.inspect()["agents"][0]["runtime_state"], "unknown")

    def test_unloaded_and_unrecognized_states_are_unknown(self):
        for state in ("notLoaded", "new-server-status"):
            self.capture(self.response(state=state))
            self.assertEqual(self.inspect()["agents"][0]["runtime_state"], "unknown")

    def test_idle_does_not_complete_assignment(self):
        self.capture(self.response(state="idle"))
        a = self.inspect()["agents"][0]
        self.assertEqual(a["runtime_state"], "idle")
        self.assertEqual(a["checkpoint"]["work_state"], "waiting")

    def test_older_capture_preserves_newer_observation(self):
        self.capture()
        path = self.root / "observations/codex.json"
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "newer"):
            self.capture(when="2026-01-01T12:00:00Z")
        self.assertEqual(before, path.read_bytes())

    def test_empty_malformed_and_error_capture_do_not_overwrite(self):
        self.capture()
        path = self.root / "observations/codex.json"
        before = path.read_bytes()
        for payload in (
            {"polls": []},
            {},
            {"polls": [None]},
            [],
            {"isError": True, "content": []},
            {"polls": "not-list"},
        ):
            with self.assertRaises(ValueError):
                self.capture(payload)
            self.assertEqual(before, path.read_bytes())

    def test_bad_batch_does_not_partially_commit(self):
        self.capture()
        path = self.root / "observations/codex.json"
        before = path.read_bytes()
        payload = self.response("t2")
        payload["polls"].append({"thread": {"id": "broken"}})
        with self.assertRaises(ValueError):
            self.capture(payload)
        self.assertEqual(before, path.read_bytes())

    def test_duplicate_batch_or_saved_identity_rejected(self):
        payload = self.response()
        payload["polls"] *= 2
        with self.assertRaises(ValueError):
            self.capture(payload)
        self.capture()
        path = self.root / "observations/codex.json"
        saved = status.read_json(path)
        saved["observations"] *= 2
        path.write_text(json.dumps(saved))
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            self.capture()
        self.assertEqual(before, path.read_bytes())

    def test_future_and_missing_timezone_are_not_fresh(self):
        for value in ("2026-01-02T12:00:01Z", "2026-01-02T12:00:00", None):
            self.assertNotEqual(status.freshness(value, NOW, 300)["freshness"], "fresh")
        with self.assertRaises(ValueError):
            self.capture(when="2999-01-01T00:00:00Z")

    def test_freshness_boundary_and_timezone_offset(self):
        self.assertEqual(
            status.freshness("2026-01-02T12:55:00+01:00", NOW, 300)["freshness"], "fresh"
        )
        self.assertEqual(status.freshness("2026-01-02T11:54:59Z", NOW, 300)["freshness"], "stale")

    def test_missing_changed_unpinned_sources(self):
        (self.root / "contract.md").write_text("changed")
        self.cp["references"].extend(
            [{"path": "missing.md", "sha256": "a" * 64}, {"path": "contract.md", "sha256": None}]
        )
        self.write("checkpoints/convener.json", self.cp)
        c = self.inspect()["agents"][0]["checkpoint"]
        self.assertEqual([r["status"] for r in c["references"]], ["changed", "missing", "unpinned"])
        self.assertEqual(len(c["issues"]), 3)

    def test_missing_checkpoint_and_corrupt_snapshot(self):
        (self.root / "checkpoints/convener.json").unlink()
        (self.root / "observations/codex.json").write_text("{partial")
        result = self.inspect()
        self.assertEqual(result["agents"][0]["runtime_state"], "unknown")
        self.assertTrue(result["agents"][0]["checkpoint"]["issues"])

    def test_wrong_shapes_are_reported_in_view(self):
        self.write("checkpoints/convener.json", [])
        self.write("observations/codex.json", [])
        result = self.inspect()
        self.assertEqual(result["agents"][0]["runtime_state"], "unknown")
        self.assertTrue(result["agents"][0]["checkpoint"]["issues"])

    def test_bad_reference_shape_is_reported(self):
        self.cp["references"] = [None]
        self.write("checkpoints/convener.json", self.cp)
        self.assertTrue(self.inspect()["agents"][0]["checkpoint"]["issues"])

    def test_path_and_symlink_escape_rejected(self):
        for path in ("../outside", str(self.root.parent)):
            with self.assertRaises(ValueError):
                status.local_path(self.root, path)
        (self.root / "escape").symlink_to(self.root.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            status.local_path(self.root, "escape/outside")

    def test_runner_evidence_over_stale_prose_and_read_only_render(self):
        (self.root / "POD.md").write_text("Old prose: BF16 starting")
        self.config["jobs"] = [
            {
                "id": "bf16",
                "owner": "root",
                "status_path": "run/status.json",
                "timestamp_field": "updated_at",
                "progress_fields": ["attempts"],
            }
        ]
        self.write("pod.json", self.config)
        self.write(
            "run/status.json",
            {"status": "completed", "updated_at": "2026-01-02T11:59:55Z", "attempts": 342},
        )
        before = {
            p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob("*") if p.is_file()
        }
        result = self.inspect()
        self.assertEqual(result["jobs"][0]["state"], "completed")
        self.assertEqual(result["jobs"][0]["progress"], {"attempts": 342})
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in before})

    def test_stale_future_or_missing_timestamp_cannot_assert_running(self):
        self.config["jobs"] = [
            {"id": "j", "status_path": "job.json", "timestamp_field": "updated_at"}
        ]
        self.write("pod.json", self.config)
        for when in ("2026-01-01T12:00:00Z", "2026-01-02T13:00:00Z", None):
            self.write("job.json", {"status": "running", "updated_at": when})
            self.assertEqual(self.inspect()["jobs"][0]["state"], "unknown")

    def test_legacy_mtime_is_labelled_as_proxy(self):
        self.config["jobs"] = [{"id": "j", "status_path": "job.json"}]
        self.write("pod.json", self.config)
        self.write("job.json", {"status": "running"})
        self.assertEqual(
            status.inspect(self.manifest, status.now_utc())["jobs"][0]["time_basis"],
            "file_mtime_proxy",
        )

    def test_missing_or_invalid_job_record_is_unknown(self):
        self.config["jobs"] = [{"id": "j", "status_path": "job.json"}]
        self.write("pod.json", self.config)
        self.assertEqual(self.inspect()["jobs"][0]["state"], "unknown")
        self.write("job.json", [])
        self.assertTrue(self.inspect()["jobs"][0]["issues"])

    def test_duplicate_roster_identity_and_id_rejected(self):
        for new in ({**self.config["agents"][0], "id": "second"}, self.config["agents"][0]):
            self.write("pod.json", {**self.config, "agents": [self.config["agents"][0], new]})
            with self.assertRaises(ValueError):
                self.inspect()

    def test_placeholder_identities_do_not_invent_threads(self):
        self.config["agents"][0].update(thread_id=None, host_id=None)
        self.write("pod.json", self.config)
        a = self.inspect()["agents"][0]
        self.assertIsNone(a["thread_url"])
        self.assertEqual(a["runtime_state"], "unknown")

    def test_host_in_thread_link_is_encoded(self):
        self.config["agents"][0]["host_id"] = "slingshot:env_test"
        self.write("pod.json", self.config)
        self.assertIn("hostId=slingshot%3Aenv_test", self.inspect()["agents"][0]["thread_url"])

    def test_invalid_age_limits_rejected(self):
        for age in (0, -1, True, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                status.max_age(age)

    def test_markdown_tables_and_escaped_labels(self):
        self.config["agents"].append({**self.config["agents"][0], "id": "peer", "thread_id": "t2"})
        self.write("pod.json", self.config)
        (self.root / "contract.md").unlink()
        lines = status.markdown(self.inspect()).splitlines()
        first = next(i for i, line in enumerate(lines) if line.startswith("| [convener]"))
        self.assertTrue(lines[first + 1].startswith("| [peer]"))
        self.assertEqual(status.cell("[x]|<script>"), "&#91;x&#93;&#124;&lt;script&gt;")

    def test_init_cannot_overwrite_existing_directory(self):
        before = self.manifest.read_bytes()
        with self.assertRaises(ValueError):
            status.initialize(self.root, "overwrite")
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_init_write_failure_leaves_no_partial_pod(self):
        target = self.root.parent / "new"
        with (
            patch.object(status, "atomic_json", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            status.initialize(target, "failure")
        self.assertFalse(target.exists())

    def test_atomic_capture_failure_preserves_previous(self):
        self.capture()
        path = self.root / "observations/codex.json"
        before = path.read_bytes()
        with (
            patch.object(status.os, "replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            self.capture(self.response(state="idle"))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_cli_workflow_and_error_exit(self):
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/pod_status.py"),
                "show",
                str(self.manifest),
                "--format",
                "json",
                "--now",
                NOW.isoformat(),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["pod_id"], "example")
        self.write("pod.json", {"schema_version": 999})
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools/pod_status.py"), "show", str(self.manifest)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
