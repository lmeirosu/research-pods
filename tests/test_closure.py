"""Bounded snapshot integrity; these checks do not judge scientific conclusions."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod import closure as closure
from research_pods.pod.registry import Store


class ClosureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "pod.json").write_text('{"schema_version":1}')
        self.store = Store(self.root)
        self.store.record({"kind": "run", "id": "run", "data": {}})
        self.selected = []
        for name, role in [("data", "source"), ("result", "result"), ("review", "peer-response")]:
            raw = (name + ": version one\n").encode()
            (self.root / name).write_bytes(raw)
            self.store.record(
                {"kind": "artifact", "id": name, "data": {"run_id": "run", "path": name}}
            )
            self.selected.append(
                {
                    "artifact_id": name,
                    "role": role,
                    "expected_sha256": hashlib.sha256(raw).hexdigest(),
                }
            )
        self.payload = {
            "run_id": "run",
            "title": "Finite task",
            "author": "Owner",
            "review_artifact_id": "review",
            "artifacts": self.selected,
            "contributions": [
                {
                    "owner": "Owner",
                    "state": "received",
                    "artifact_ids": ["data", "result", "review"],
                    "note": "Supplied",
                }
            ],
            "amends": None,
            "limitations": ["Authored finite example"],
        }

    def test_frozen_bytes_survive_original_writes_and_keep_provenance(self):
        view = closure.seal_work(self.store, "one", self.payload)
        self.assertEqual((view["state"], view["completion"]), ("sealed", "complete"))
        item = view["manifest"]["artifacts"][0]
        self.assertEqual(item["original_run_id"], "run")
        original = (self.root / item["path"]).read_bytes()
        (self.root / "data").write_text("late change")
        self.assertEqual((self.root / item["path"]).read_bytes(), original)
        self.assertEqual(closure.closure_view(self.store, "one")["state"], "sealed")
        self.assertNotEqual(
            (self.root / "data").stat().st_ino, (self.root / item["path"]).stat().st_ino
        )

    def test_pending_stays_pending_and_new_run_can_amend(self):
        self.store.record(
            {
                "kind": "artifact",
                "id": "late",
                "data": {"run_id": "run", "path": "late", "state": "planned"},
            }
        )
        self.payload["contributions"].append(
            {"owner": "Writer", "state": "pending", "artifact_ids": ["late"], "note": "Awaiting"}
        )
        old = closure.seal_work(self.store, "one", self.payload)
        self.assertEqual(old["completion"], "incomplete")
        (self.root / "late").write_text("Arrived")
        self.store.record({"kind": "run", "id": "run2", "data": {}})
        amendment = copy.deepcopy(self.payload)
        amendment.update(run_id="run2", amends="one")
        amendment["contributions"] = amendment["contributions"][:1]
        new = closure.seal_work(self.store, "two", amendment)
        self.assertEqual(new["completion"], "complete")
        self.assertEqual(new["manifest"]["amendment"]["manifest_sha256"], old["manifest_sha256"])
        self.assertEqual(closure.closure_view(self.store, "one")["completion"], "incomplete")

    def test_empty_contributions_are_not_assessed(self):
        self.payload["contributions"] = []
        self.assertEqual(
            closure.seal_work(self.store, "one", self.payload)["completion"], "not-assessed"
        )

    def test_corrupt_missing_or_symlink_copy_never_falls_back(self):
        for kind in ("changed", "missing", "symlink"):
            view = closure.seal_work(self.store, kind, self.payload)
            path = self.root / view["manifest"]["artifacts"][0]["path"]
            path.unlink()
            if kind == "changed":
                path.write_text("substitution")
            elif kind == "symlink":
                path.symlink_to(self.root / "data")
            broken = closure.closure_view(self.store, kind)
            self.assertEqual(
                (broken["state"], broken["completion"]), ("integrity-error", "not-assessed")
            )
            self.assertEqual(broken["recorded_completion"], "complete")

    def test_manifest_corruption_is_not_a_complete_snapshot(self):
        closure.seal_work(self.store, "one", self.payload)
        path = self.root / "closures/one/manifest.json"
        path.unlink()
        path.write_text("{}")
        broken = closure.closure_view(self.store, "one")
        self.assertEqual(
            (broken["state"], broken["completion"]), ("integrity-error", "not-assessed")
        )
        self.assertIsNone(broken["manifest"])

    def test_changed_unpinned_mutable_or_wrong_expected_source_rejected(self):
        for case in ("changed", "expected", "mutable", "planned"):
            with self.subTest(case=case):
                (self.root / "data").write_text("data: version one\n")
                payload = copy.deepcopy(self.payload)
                if case == "changed":
                    (self.root / "data").write_text("changed")
                elif case == "expected":
                    payload["artifacts"][0]["expected_sha256"] = "0" * 64
                else:
                    self.store.record(
                        {
                            "kind": "artifact",
                            "id": case,
                            "data": {
                                "run_id": "run",
                                "path": "result" if case == "mutable" else "absent",
                                **(
                                    {"mutable": True} if case == "mutable" else {"state": "planned"}
                                ),
                            },
                        }
                    )
                    payload["artifacts"][0]["artifact_id"] = case
                with self.assertRaises((ValueError, OSError)):
                    closure.seal_work(self.store, case, payload)
                self.assertEqual(
                    closure.closure_view(self.store, case)["completion"], "not-assessed"
                )

    def test_invalid_payloads_and_bounds(self):
        cases = [
            {"contributions": None},
            {"artifacts": []},
            {"author": ""},
            {"run_id": "unknown"},
            {"review_artifact_id": "missing"},
            {"amends": "missing"},
            {"extra": True},
            {
                "contributions": [
                    {"owner": "Writer", "state": "received", "artifact_ids": [], "note": "No work"}
                ]
            },
            {
                "contributions": [
                    {
                        "owner": "Writer",
                        "state": "received",
                        "artifact_ids": ["missing"],
                        "note": "No work",
                    }
                ]
            },
            {"artifacts": self.selected * 11},
            {"limitations": ["x"] * 33},
        ]
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                closure.seal_work(self.store, "invalid", {**self.payload, **changes})
        with self.assertRaises(ValueError):
            closure.seal_work(self.store, "../escape", self.payload)
        missing = dict(self.payload)
        del missing["contributions"]
        with self.assertRaises(ValueError):
            closure.seal_work(self.store, "missing", missing)

    def test_capture_failure_retains_diagnostics_without_registry_publication(self):
        before = self.store.entities()
        real_read = closure._read

        def fail(root, path, limit):
            if path == "result":
                raise OSError("injected read failure")
            return real_read(root, path, limit)

        with patch.object(closure, "_read", side_effect=fail), self.assertRaises(OSError):
            closure.seal_work(self.store, "one", self.payload)
        self.assertEqual(self.store.entities(), before)
        self.assertTrue((self.root / "closures/one/files/1").exists())
        status = json.loads((self.root / "closures/one/capture.json").read_text())
        self.assertEqual(status["state"], "failed")
        self.assertEqual(closure.closure_view(self.store, "one")["state"], "not-published")
        with self.assertRaises((FileExistsError, ValueError)):
            closure.seal_work(self.store, "one", self.payload)

    def test_candidate_drift_inside_registration_rolls_back_batch(self):
        real_record = self.store.record

        def mutate(records, **kwargs):
            path = self.root / "closures/one/files/1"
            path.unlink()
            path.write_text("later version")
            return real_record(records, **kwargs)

        before = self.store.entities()
        with patch.object(self.store, "record", side_effect=mutate), self.assertRaises(ValueError):
            closure.seal_work(self.store, "one", self.payload)
        self.assertEqual(self.store.entities(), before)
        self.assertEqual(closure.closure_view(self.store, "one")["state"], "not-published")

    def test_generated_planned_id_collision_is_atomic(self):
        self.store.record(
            {
                "kind": "artifact",
                "id": "closure-one-file-2",
                "data": {"run_id": "run", "path": "unrelated", "state": "planned"},
            }
        )
        before = self.store.entities()
        with self.assertRaisesRegex(ValueError, "already exists"):
            closure.seal_work(self.store, "one", self.payload)
        self.assertEqual(self.store.entities(), before)

    def test_racing_planned_id_cannot_be_taken_over_after_preflight(self):
        real_record = self.store.record
        collision = {
            "kind": "artifact",
            "id": "closure-one-file-2",
            "data": {"run_id": "run", "path": "unrelated", "state": "planned"},
        }
        after_collision = []

        def concurrent_record(records, **kwargs):
            real_record(collision)
            after_collision.append(self.store.entities())
            return real_record(records, **kwargs)

        with (
            patch.object(self.store, "record", side_effect=concurrent_record),
            self.assertRaisesRegex(ValueError, "already exists"),
        ):
            closure.seal_work(self.store, "one", self.payload)
        self.assertEqual(self.store.entities(), after_collision[0])
        self.assertEqual(closure.closure_view(self.store, "one")["state"], "not-published")

    def test_source_replacement_during_read_is_detected(self):
        real_open = closure.open_confined
        replaced = False

        @contextmanager
        def replace_during_read(root, path):
            nonlocal replaced
            with real_open(root, path) as (stream, info):
                if path == "data" and not replaced:
                    replaced = True

                    class ReplacingReader:
                        def fileno(self):
                            return stream.fileno()

                        def read(inner, size):
                            raw = stream.read(size)
                            (self.root / "data").unlink()
                            (self.root / "data").write_bytes(raw)
                            return raw

                    yield ReplacingReader(), info
                else:
                    yield stream, info

        with (
            patch.object(closure, "open_confined", side_effect=replace_during_read),
            self.assertRaisesRegex(ValueError, "changed|replaced"),
        ):
            closure.seal_work(self.store, "one", self.payload)
        self.assertEqual(closure.closure_view(self.store, "one")["state"], "not-published")

    def test_source_symlink_and_output_ancestor_symlink_rejected(self):
        (self.root / "data").unlink()
        (self.root / "data").symlink_to(self.root / "result")
        with self.assertRaises((OSError, ValueError)):
            closure.seal_work(self.store, "one", self.payload)
        (self.root / "closures").rename(self.root / "failed-captures")
        (self.root / "closures").symlink_to(self.root / "failed-captures")
        with self.assertRaises(OSError):
            closure.seal_work(self.store, "two", self.payload)

    def test_per_file_and_aggregate_bounds_never_publish(self):
        with patch.object(closure, "MAX_FILE", 8), self.assertRaisesRegex(ValueError, "byte bound"):
            closure.seal_work(self.store, "file-bound", self.payload)
        with (
            patch.object(closure, "MAX_TOTAL", 24),
            self.assertRaisesRegex(ValueError, "aggregate bound"),
        ):
            closure.seal_work(self.store, "total-bound", self.payload)
        for name in ("file-bound", "total-bound"):
            self.assertEqual(closure.closure_view(self.store, name)["completion"], "not-assessed")

    def test_amending_damaged_snapshot_requires_resolving_the_missing_basis(self):
        view = closure.seal_work(self.store, "one", self.payload)
        (self.root / view["manifest"]["artifacts"][0]["path"]).unlink()
        self.payload["amends"] = "one"
        with self.assertRaisesRegex(ValueError, "intact published"):
            closure.seal_work(self.store, "two", self.payload)

    def test_expected_hash_validation_rolls_back_and_keeps_default_merges(self):
        before = self.store.entities()
        with self.assertRaisesRegex(ValueError, "expected hash"):
            self.store.record(
                [
                    {"kind": "run", "id": "new", "data": {}},
                    {"kind": "artifact", "id": "wrong", "data": {"run_id": "run", "path": "data"}},
                ],
                create_only=True,
                expected_artifact_hashes={"wrong": "0" * 64},
            )
        self.assertEqual(self.store.entities(), before)
        self.store.record({"kind": "run", "id": "run", "data": {"title": "Still mergeable"}})
        self.assertEqual(self.store.entities()[0]["run"][0]["title"], "Still mergeable")

    def test_concurrent_sealing_same_identity_has_one_winner(self):
        def seal(_):
            try:
                return closure.seal_work(Store(self.root), "one", self.payload)["state"]
            except (ValueError, OSError):
                return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(seal, range(2))), ["sealed", "rejected"])

    def test_create_only_batch_preserves_existing_record_and_revision(self):
        before = self.store.entities()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.store.record(
                [
                    {"kind": "run", "id": "new", "data": {}},
                    {"kind": "run", "id": "run", "data": {"title": "substitution"}},
                ],
                create_only=True,
            )
        self.assertEqual(self.store.entities(), before)

    def test_cli_seals_and_views_same_snapshot_and_rejects_duplicate(self):
        payload = self.root / "payload.json"
        payload.write_text(json.dumps(self.payload))
        command = [sys.executable, str(ROOT / "tools/pod_dashboard.py")]
        sealed = subprocess.run(
            command + ["seal-work", str(self.root), "--id", "cli", "--file", str(payload)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(sealed.returncode, 0, sealed.stderr)
        viewed = subprocess.run(
            command + ["work-snapshot", str(self.root), "--id", "cli"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(viewed.returncode, 0, viewed.stderr)
        self.assertEqual(json.loads(viewed.stdout), json.loads(sealed.stdout))
        duplicate = subprocess.run(
            command + ["seal-work", str(self.root), "--id", "cli", "--file", str(payload)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(duplicate.returncode, 2)


if __name__ == "__main__":
    unittest.main()
