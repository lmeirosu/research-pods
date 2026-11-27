"""Disposable admission and provenance probes; no real pod or acquisition."""

import hashlib
import json
import os
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
from research_pods.harness import execution
from research_pods.pod import runner
from research_pods.pod.registry import Store, identifier


class RunnerPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="validator-runner-admission-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def pod(self, label):
        root = self.root / label
        root.mkdir()
        (root / "pod.json").write_text('{"schema_version":1,"agents":[]}')
        return root, Store(root)

    def attempt(self, root, store, run_id):
        marker = root / "side-effect.json"
        command = [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import os,time;from pathlib import Path;"
            'Path("side-effect.json").write_text(str(os.getpid()));time.sleep(0.2)',
        ]
        options = SimpleNamespace(
            id=run_id,
            title="Admission control fixture",
            goal="Write one disposable marker",
            owner="validator-fixture",
        )
        processes = []
        original_popen = runner.subprocess.Popen

        def started_child(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            processes.append(process)
            deadline = time.monotonic() + 5
            while not marker.exists():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise AssertionError("Fixture child did not reach its marker")
                time.sleep(0.005)
            return process

        error, code = None, None
        try:
            with patch.object(runner.subprocess, "Popen", side_effect=started_child):
                try:
                    code = runner.run_process(store, options, command)
                except (ValueError, OSError) as exc:
                    error = f"{type(exc).__name__}: {exc}"
        finally:
            alive = [p for p in processes if p.poll() is None]
            for process in alive:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)

        entities, _ = store.entities()
        record = next((r for r in entities["run"] if r["id"] == run_id), None)
        receipt_path = root / "runs" / run_id / "runner-receipt.json"
        receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else None
        observed = {
            "error": error,
            "returncode": code,
            "launched": len(processes),
            "side_effect": marker.exists(),
            "orphan_children": len(alive),
            "run_state": record.get("state") if record else None,
            "receipt_state": receipt.get("state") if receipt else None,
            "receipt_registered": any(
                a["id"] == run_id + "-receipt"
                and a["run_id"] == run_id
                and a["path"] == f"runs/{run_id}/runner-receipt.json"
                for a in entities["artifact"]
            ),
        }
        self.assertEqual(observed["orphan_children"], 0, observed)
        return observed

    def assert_rejected_without_execution(self, observed):
        self.assertIsNotNone(observed["error"], observed)
        self.assertEqual(observed["launched"], 0, observed)
        self.assertFalse(observed["side_effect"], observed)
        self.assertNotIn(observed["run_state"], ("running", "complete", "completed"), observed)
        self.assertNotIn(observed["receipt_state"], ("complete", "completed"), observed)

    def test_safe_boundary_id_executes_and_publishes_truthful_receipt(self):
        root, store = self.pod("boundary-control")
        observed = self.attempt(root, store, "r" * 120)
        self.assertIsNone(observed["error"], observed)
        self.assertEqual(observed["returncode"], 0, observed)
        self.assertEqual(observed["launched"], 1, observed)
        self.assertTrue(observed["side_effect"], observed)
        self.assertEqual(observed["run_state"], "complete", observed)
        self.assertEqual(observed["receipt_state"], "complete", observed)
        self.assertTrue(observed["receipt_registered"], observed)

    def test_long_supported_ids_do_not_execute_if_rejected(self):
        for size in (121, 128):
            with self.subTest(length=size):
                root, store = self.pod(f"long-{size}")
                run_id = "r" * size
                self.assertEqual(identifier(run_id), run_id)
                observed = self.attempt(root, store, run_id)
                if observed["error"] is not None:
                    self.assert_rejected_without_execution(observed)
                else:
                    self.assertEqual(observed["returncode"], 0, observed)
                    self.assertTrue(observed["side_effect"], observed)
                    self.assertEqual(observed["run_state"], "complete", observed)
                    self.assertEqual(observed["receipt_state"], "complete", observed)
                    self.assertTrue(observed["receipt_registered"], observed)

    def test_generated_artifact_collision_rejects_before_child_start(self):
        for suffix in ("log", "receipt"):
            with self.subTest(collision=suffix):
                root, store = self.pod("collision-" + suffix)
                (root / "old.txt").write_bytes(b"Preserve the prior registered evidence.\n")
                store.record(
                    [
                        {"kind": "run", "id": "old", "data": {"state": "complete"}},
                        {
                            "kind": "artifact",
                            "id": "new-" + suffix,
                            "data": {"run_id": "old", "path": "old.txt"},
                        },
                    ]
                )
                before, _ = store.entities()
                observed = self.attempt(root, store, "new")
                after, _ = store.entities()
                self.assertEqual(
                    next(a for a in after["artifact"] if a["id"] == "new-" + suffix),
                    before["artifact"][0],
                    observed,
                )
                self.assertEqual(
                    next(r for r in after["run"] if r["id"] == "old"), before["run"][0]
                )
                self.assertEqual(
                    (root / "old.txt").read_bytes(), b"Preserve the prior registered evidence.\n"
                )
                self.assert_rejected_without_execution(observed)

    def test_runner_pin_identifies_bytes_that_were_executed(self):
        target = self.root / "fixture_runner.py"
        original = b"OBSERVED = 'original'\n"
        replacement = b"OBSERVED = 'replacement'\n"
        target.write_bytes(original)
        actual_read = execution.Tree.read
        swapped = []

        def swap_after_read(tree, relative, *args, **kwargs):
            raw = actual_read(tree, relative, *args, **kwargs)
            if tree.root == self.root and relative == target.name and not swapped:
                self.assertEqual(raw, original)
                target.write_bytes(replacement)
                swapped.append(True)
            return raw

        with patch.object(execution.Tree, "read", swap_after_read):
            try:
                loaded, pin = execution._runner(target)
            except ValueError as exc:
                self.assertRegex(str(exc).lower(), r"changed|unsupported|custom|disabled")
                return
        self.assertEqual(swapped, [True], "The intended read/load boundary was not exercised")
        meanings = {
            hashlib.sha256(original).hexdigest(): "original",
            hashlib.sha256(replacement).hexdigest(): "replacement",
        }
        self.assertIn(pin["sha256"], meanings)
        self.assertEqual(
            loaded.OBSERVED,
            meanings[pin["sha256"]],
            {
                "executed": loaded.OBSERVED,
                "pin_describes": meanings[pin["sha256"]],
                "recorded_sha256": pin["sha256"],
            },
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
