"""Independent finite-work closure probes; no scientific-grading oracle."""

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod import closure as closure
from research_pods.pod.registry import Store


class ClosureAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "pod.json").write_text('{"schema_version":1}')
        self.store = Store(self.root)
        self.store.record({"kind": "run", "id": "analysis", "data": {"state": "running"}})
        self.selected = []
        self.originals = {}
        self.add_artifact("observations", b"1,2,3\n", "source")
        self.add_artifact("estimate", b'{"finite_list_mean":2}\n', "result")
        self.add_artifact(
            "response",
            b"Mean of these three values is 6/3 = 2; retain all three.\n",
            "peer-response",
        )
        self.payload = {
            "run_id": "analysis",
            "title": "Mean of the supplied three observations",
            "author": "Fixture owner",
            "review_artifact_id": "response",
            "artifacts": self.selected,
            "contributions": [
                {
                    "owner": "Fixture owner",
                    "state": "received",
                    "artifact_ids": ["observations", "estimate", "response"],
                    "note": "Only the declared finite calculation is supplied.",
                }
            ],
            "amends": None,
            "limitations": ["Constructed local integrity probe, not a population estimate."],
        }

    def add_artifact(self, artifact_id, raw, role, run_id="analysis"):
        (self.root / artifact_id).write_bytes(raw)
        self.store.record(
            {"kind": "artifact", "id": artifact_id, "data": {"run_id": run_id, "path": artifact_id}}
        )
        pin = hashlib.sha256(raw).hexdigest()
        self.selected.append({"artifact_id": artifact_id, "expected_sha256": pin, "role": role})
        self.originals[artifact_id] = raw

    def package_bytes(self, closure_id):
        folder = self.root / "closures" / closure_id
        return {
            str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()
        }

    def test_every_copy_survives_original_rewrite_and_deletion_without_finishing_run(self):
        before_runs = self.store.entities()[0]["run"]
        sealed = closure.seal_work(self.store, "original", self.payload)
        frozen = self.package_bytes("original")
        for item in sealed["manifest"]["artifacts"]:
            original_id = item["artifact_id"]
            path = self.root / item["path"]
            self.assertEqual(path.read_bytes(), self.originals[original_id])
            self.assertNotEqual(path.stat().st_ino, (self.root / original_id).stat().st_ino)
        (self.root / "observations").write_bytes(b"100,200,300\n")
        (self.root / "estimate").unlink()
        self.assertEqual(self.package_bytes("original"), frozen)
        view = closure.closure_view(self.store, "original")
        self.assertEqual((view["state"], view["completion"]), ("sealed", "complete"))
        self.assertEqual(self.store.entities()[0]["run"], before_runs)

    def test_current_bytes_cannot_replace_the_original_registered_pin(self):
        changed = b"9,9,9\n"
        (self.root / "observations").write_bytes(changed)
        payload = copy.deepcopy(self.payload)
        payload["artifacts"][0]["expected_sha256"] = hashlib.sha256(changed).hexdigest()
        before = self.store.entities()
        with self.assertRaises(ValueError):
            closure.seal_work(self.store, "repin", payload)
        self.assertEqual(self.store.entities(), before)
        self.assertEqual(closure.closure_view(self.store, "repin")["completion"], "not-assessed")

    def test_mutable_source_with_matching_bytes_is_not_a_sealed_source(self):
        self.store.record(
            {
                "kind": "artifact",
                "id": "draft",
                "data": {"run_id": "analysis", "path": "observations", "mutable": True},
            }
        )
        payload = copy.deepcopy(self.payload)
        payload["artifacts"][0]["artifact_id"] = "draft"
        payload["contributions"][0]["artifact_ids"][0] = "draft"
        with self.assertRaises(ValueError):
            closure.seal_work(self.store, "draft-input", payload)
        self.assertEqual(
            closure.closure_view(self.store, "draft-input")["completion"], "not-assessed"
        )

    def test_late_file_does_not_resolve_pending_and_amendment_keeps_old_bytes(self):
        self.store.record(
            {
                "kind": "artifact",
                "id": "late",
                "data": {"run_id": "analysis", "path": "late", "state": "planned"},
            }
        )
        payload = copy.deepcopy(self.payload)
        payload["contributions"].append(
            {
                "owner": "Designated writer",
                "state": "pending",
                "artifact_ids": ["late"],
                "note": "Awaiting the input.",
            }
        )
        (self.root / "late").write_bytes(b"The observations are explicitly synthetic.\n")
        old = closure.seal_work(self.store, "pending", payload)
        frozen = self.package_bytes("pending")
        self.assertEqual(
            old["completion"],
            "incomplete",
            "File arrival alone is neither a sealed artifact nor a substantive response",
        )
        self.store.record(
            {
                "kind": "artifact",
                "id": "late",
                "data": {"run_id": "analysis", "path": "late", "state": "ready"},
            }
        )
        self.store.record({"kind": "run", "id": "amendment", "data": {"state": "running"}})
        new_payload = copy.deepcopy(payload)
        new_payload.update(run_id="amendment", amends="pending")
        new_payload["artifacts"].append(
            {
                "artifact_id": "late",
                "role": "source",
                "expected_sha256": hashlib.sha256((self.root / "late").read_bytes()).hexdigest(),
            }
        )
        new_payload["contributions"][-1]["state"] = "received"
        new = closure.seal_work(self.store, "received", new_payload)
        self.assertEqual(new["completion"], "complete")
        self.assertEqual(new["manifest"]["amendment"]["manifest_sha256"], old["manifest_sha256"])
        self.assertTrue(
            all(item["original_run_id"] == "analysis" for item in new["manifest"]["artifacts"])
        )
        self.assertEqual(self.package_bytes("pending"), frozen)
        self.assertEqual(closure.closure_view(self.store, "pending")["completion"], "incomplete")

    def test_no_contributors_and_unselected_received_contributor_are_distinct(self):
        payload = copy.deepcopy(self.payload)
        payload["contributions"] = []
        view = closure.seal_work(self.store, "unassessed", payload)
        self.assertEqual((view["state"], view["completion"]), ("sealed", "not-assessed"))
        self.store.record(
            {
                "kind": "artifact",
                "id": "unselected",
                "data": {"run_id": "analysis", "path": "observations"},
            }
        )
        payload["contributions"] = [
            {
                "owner": "Writer",
                "state": "received",
                "artifact_ids": ["unselected"],
                "note": "Not actually selected.",
            }
        ]
        with self.assertRaises(ValueError):
            closure.seal_work(self.store, "false-received", payload)

    def test_duplicate_identity_preserves_all_frozen_bytes_and_registered_entities(self):
        closure.seal_work(self.store, "same", self.payload)
        frozen = self.package_bytes("same")
        entities = self.store.entities()
        replacement = copy.deepcopy(self.payload)
        replacement["title"] = "Substitute conclusion"
        with self.assertRaises((ValueError, OSError)):
            closure.seal_work(self.store, "same", replacement)
        self.assertEqual(self.package_bytes("same"), frozen)
        self.assertEqual(self.store.entities(), entities)

    def test_generated_manifest_and_file_ids_cannot_adopt_existing_planned_records(self):
        for index, suffix in enumerate(("manifest", "file-1", "file-3")):
            closure_id = f"collision-{index}"
            path = f"closures/{closure_id}/" + (
                "manifest.json" if suffix == "manifest" else "files/" + suffix[-1]
            )
            self.store.record(
                {
                    "kind": "artifact",
                    "id": f"closure-{closure_id}-{suffix}",
                    "data": {
                        "run_id": "analysis",
                        "path": path,
                        "state": "planned",
                        "label": "Prior reservation",
                    },
                }
            )
            before = self.store.entities()
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                closure.seal_work(self.store, closure_id, self.payload)
            self.assertEqual(self.store.entities(), before)
            view = closure.closure_view(self.store, closure_id)
            self.assertNotEqual(view["state"], "sealed")
            self.assertEqual(view["completion"], "not-assessed")

    def test_two_simultaneous_creators_have_one_published_identity(self):
        start = Barrier(2)

        def attempt():
            store = Store(self.root)
            start.wait(timeout=10)
            try:
                return closure.seal_work(store, "contended", self.payload)["state"]
            except (ValueError, OSError):
                return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [
                future.result(timeout=20) for future in [pool.submit(attempt), pool.submit(attempt)]
            ]
        self.assertCountEqual(results, ["sealed", "rejected"])
        view = closure.closure_view(self.store, "contended")
        self.assertEqual((view["state"], view["completion"]), ("sealed", "complete"))
        self.assertEqual(len(view["manifest"]["artifacts"]), 3)

    def test_file_write_and_replacement_during_open_capture_are_detected(self):
        real_open = closure.open_confined
        for index, replace in enumerate((False, True)):
            touched = []

            @contextmanager
            def interleave(root, path, touched=touched, replace=replace):
                with real_open(root, path) as (stream, initial):
                    if path == "observations" and not touched:
                        touched.append(path)
                        if replace:
                            (self.root / path).unlink()
                        (self.root / path).write_bytes(b"4,5,6\n")
                    yield stream, initial

            (self.root / "observations").write_bytes(self.originals["observations"])
            before = self.store.entities()
            closure_id = f"interleaved-{index}"
            with patch.object(closure, "open_confined", interleave), self.assertRaises(ValueError):
                closure.seal_work(self.store, closure_id, self.payload)
            self.assertEqual(touched, ["observations"])
            self.assertEqual(self.store.entities(), before)
            status = json.loads((self.root / f"closures/{closure_id}/capture.json").read_bytes())
            self.assertEqual(status["state"], "failed")
            self.assertEqual(closure.closure_view(self.store, closure_id)["state"], "not-published")

    def test_contribution_arriving_between_copies_does_not_change_the_declared_scope(self):
        self.store.record(
            {
                "kind": "artifact",
                "id": "writer-note",
                "data": {"run_id": "analysis", "path": "writer-note", "state": "planned"},
            }
        )
        payload = copy.deepcopy(self.payload)
        payload["contributions"].append(
            {
                "owner": "Late writer",
                "state": "pending",
                "artifact_ids": ["writer-note"],
                "note": "Not yet received by the dependent owner.",
            }
        )
        read = closure._read
        arrived = []

        def interleave(root, path, limit):
            raw = read(root, path, limit)
            if path == "observations" and not arrived:
                arrived.append(True)
                (self.root / "writer-note").write_bytes(b"Now available, but not reviewed.\n")
                self.store.record(
                    {
                        "kind": "artifact",
                        "id": "writer-note",
                        "data": {"run_id": "analysis", "path": "writer-note", "state": "ready"},
                    }
                )
            return raw

        with patch.object(closure, "_read", side_effect=interleave):
            view = closure.seal_work(self.store, "late-arrival", payload)
        self.assertEqual(arrived, [True])
        self.assertEqual(view["completion"], "incomplete")
        self.assertEqual(view["manifest"]["payload"]["contributions"][-1]["state"], "pending")
        self.assertNotIn(
            "writer-note", [item["artifact_id"] for item in view["manifest"]["artifacts"]]
        )

    def test_second_copy_failure_preserves_partial_and_requires_new_identity(self):
        write = closure._write

        def fail_second(directory_fd, name, raw):
            if name == "2":
                raise OSError("controlled second-copy failure")
            return write(directory_fd, name, raw)

        before = self.store.entities()
        with (
            patch.object(closure, "_write", side_effect=fail_second),
            self.assertRaisesRegex(OSError, "second-copy"),
        ):
            closure.seal_work(self.store, "partial", self.payload)
        self.assertEqual(self.store.entities(), before)
        frozen = self.package_bytes("partial")
        self.assertEqual(frozen["files/1"], self.originals["observations"])
        self.assertEqual(json.loads(frozen["capture.json"])["state"], "failed")
        self.assertNotIn("manifest.json", frozen)
        with self.assertRaises((ValueError, OSError)):
            closure.seal_work(self.store, "partial", self.payload)
        self.assertEqual(self.package_bytes("partial"), frozen)
        self.assertEqual(closure.closure_view(self.store, "partial")["completion"], "not-assessed")

    def test_generated_collision_arriving_at_registration_rolls_back_earlier_batch_entries(self):
        record = self.store.record
        prior = []

        def interleave(records, **kwargs):
            record(
                {
                    "kind": "artifact",
                    "id": "closure-race-file-2",
                    "data": {
                        "run_id": "analysis",
                        "path": "someone-elses-future-file",
                        "state": "planned",
                    },
                }
            )
            prior.append(self.store.entities())
            return record(records, **kwargs)

        with (
            patch.object(self.store, "record", side_effect=interleave),
            self.assertRaises(ValueError),
        ):
            closure.seal_work(self.store, "race", self.payload)
        self.assertEqual(len(prior), 1)
        self.assertEqual(self.store.entities(), prior[0])
        self.assertTrue((self.root / "closures/race/manifest.json").exists())
        view = closure.closure_view(self.store, "race")
        self.assertEqual((view["state"], view["completion"]), ("not-published", "not-assessed"))
        self.assertEqual(
            json.loads((self.root / "closures/race/capture.json").read_bytes())["state"], "failed"
        )

    def test_missing_copy_and_changed_copy_surface_distinct_failure_details(self):
        for closure_id in ("missing", "changed"):
            sealed = closure.seal_work(self.store, closure_id, self.payload)
            path = self.root / sealed["manifest"]["artifacts"][1]["path"]
            path.unlink()
            if closure_id == "changed":
                path.write_bytes(b'{"finite_list_mean":200}\n')
            view = closure.closure_view(self.store, closure_id)
            self.assertEqual(
                (view["state"], view["completion"]), ("integrity-error", "not-assessed")
            )
            self.assertEqual(view["recorded_completion"], "complete")
            self.assertEqual(
                [item["state"] for item in view["artifacts"]],
                ["verified", "integrity-error", "verified"],
            )
            error = view["artifacts"][1]["error"]
            self.assertIn("No such file" if closure_id == "missing" else "bytes changed", error)

    def test_copy_changed_after_first_registration_hash_cannot_acquire_a_fresh_pin(self):
        meta = self.store.artifact_meta
        interleaved = []

        def change_second(record, **kwargs):
            result = meta(record, **kwargs)
            if record["id"] == "closure-register-file-1" and not interleaved:
                interleaved.append(True)
                path = self.root / "closures/register/files/2"
                path.unlink()
                path.write_bytes(b'{"finite_list_mean":200}\n')
            return result

        before = self.store.entities()
        with (
            patch.object(self.store, "artifact_meta", side_effect=change_second),
            self.assertRaisesRegex(ValueError, "expected hash"),
        ):
            closure.seal_work(self.store, "register", self.payload)
        self.assertEqual(interleaved, [True])
        self.assertEqual(self.store.entities(), before)
        self.assertEqual(closure.closure_view(self.store, "register")["state"], "not-published")
        self.assertTrue((self.root / "closures/register/manifest.json").exists())
        self.assertEqual(
            json.loads((self.root / "closures/register/capture.json").read_bytes())["state"],
            "failed",
        )


if __name__ == "__main__":
    unittest.main()
