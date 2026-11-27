"""Counterexamples for evidence coverage and the verification runner."""

import json
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

if str(Path(__file__).resolve().parents[1] / "tools") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import verify_runtime
from source_manifest import fingerprint, inventory
from verify_features import (
    CHECKS,
    coverage,
    feature_map,
    prepare_output,
    render_map,
    run_check,
    selection,
)
from verify_runtime import remove_temporary


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_unrun_or_blocked_evidence_cannot_count_as_checked(self):
        features = [
            {
                "id": "sample",
                "evidence": [{"check": "python"}, {"check": "browser"}],
                "limit": "bounded",
            }
        ]
        for state in ["not_run", "blocked", "failed"]:
            result = coverage(
                features, {"python": {"status": "passed"}, "browser": {"status": state}}
            )[0]
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["unproven_checks"], ["browser"])
        self.assertEqual(
            coverage(features, {"python": {"status": "passed"}, "browser": {"status": "passed"}})[
                0
            ]["status"],
            "checked",
        )

    def test_feature_selection_includes_browser_prerequisite(self):
        features = [{"id": "sample", "evidence": [{"check": "browser"}]}]
        self.assertEqual(selection(features, "quick", ["sample"]), {"browser", "bundle"})
        with self.assertRaises(ValueError):
            selection(features, "quick", ["typo"])
        self.assertEqual(selection(features, "release", []), set(CHECKS))

    def test_deleted_evidence_or_test_symbol_breaks_map(self):
        (self.root / "verification").mkdir()
        (self.root / "test.py").write_text("def existing(): pass\n")
        data = {
            "schema_version": 1,
            "features": [
                {
                    "id": "sample",
                    "reach": "CLI",
                    "limit": "one test",
                    "sources": ["test.py"],
                    "evidence": [{"check": "python", "path": "test.py", "symbol": "existing"}],
                }
            ],
        }
        file = self.root / "verification/features.json"
        file.write_text(json.dumps(data))
        self.assertEqual(len(feature_map(self.root)), 1)
        (self.root / "test.py").write_text("def renamed(): pass\n")
        with self.assertRaisesRegex(ValueError, "symbol"):
            feature_map(self.root)
        (self.root / "test.py").unlink()
        with self.assertRaisesRegex(ValueError, "reference"):
            feature_map(self.root)

    def test_process_failures_missing_tools_and_timeout_do_not_pass(self):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        log = self.root / "check.log"
        for code, expected in [(0, "passed"), (1, "failed"), (2, "blocked")]:
            result = run_check([sys.executable, "-c", f"raise SystemExit({code})"], 5, log, env)
            self.assertEqual(result["status"], expected)
        self.assertEqual(
            run_check(["nonexistent-research-pods-executable"], 1, log, env)["status"], "blocked"
        )
        result = run_check([sys.executable, "-c", "import time; time.sleep(10)"], 0.05, log, env)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["reason"], "Timed out")

    def test_inventory_tracks_content_changes_and_missing_sources(self):
        (self.root / "VERSION").write_text("test")
        (self.root / "file.txt").write_text("first")
        (self.root / "MANIFEST.json").write_text(json.dumps({"files": [{"path": "file.txt"}]}))
        before = fingerprint(self.root)
        (self.root / "file.txt").write_text("other")
        self.assertNotEqual(fingerprint(self.root), before)
        (self.root / "file.txt").unlink()
        with self.assertRaises(ValueError):
            inventory(self.root)

    def test_current_map_is_generated_from_valid_evidence(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / "docs/feature-map.md").read_text(), render_map(feature_map(root)))

    def test_rerun_cannot_mix_with_or_overwrite_existing_evidence(self):
        output = self.root / "evidence"
        prepare_output(output)
        (output / "report.json").write_text("old evidence")
        with self.assertRaises(ValueError):
            prepare_output(output)
        self.assertEqual((output / "report.json").read_text(), "old evidence")

    def test_missing_final_source_keeps_incomplete_report(self):
        from verify_features import main

        feature = {
            "id": "sample",
            "name": "Sample",
            "reach": "fixture",
            "limit": "fixture",
            "sources": [],
            "evidence": [{"check": "python", "path": "fixture.py"}],
        }
        (self.root / "docs").mkdir()
        (self.root / "docs/feature-map.md").write_text(render_map([feature]))
        output = self.root / "new-evidence"
        with ExitStack() as stack:
            for target, value in [("ROOT", self.root), ("CHECKS", {"python": (["fixture"], 1)})]:
                stack.enter_context(patch("verify_features." + target, value))
            stack.enter_context(patch("verify_features.feature_map", return_value=[feature]))
            stack.enter_context(patch("verify_features.selection", return_value={"python"}))
            stack.enter_context(
                patch("verify_features.run_check", return_value={"status": "passed"})
            )
            stack.enter_context(
                patch(
                    "verify_features.fingerprint",
                    side_effect=["before", ValueError("Source disappeared")],
                )
            )
            self.assertEqual(main(["--profile", "release", "--output", str(output)]), 1)
        report = json.loads((output / "report.json").read_text())
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["release_ready"])
        self.assertIsNone(report["source"]["after_sha256"])
        self.assertEqual(report["source"]["error"], "Source disappeared")

    def test_viewer_cleanup_can_remove_metadata_during_temporary_cleanup(self):
        root = self.root / "viewer"
        root.mkdir()
        (root / "dashboard.json").write_text("fixture")
        unlink = os.unlink

        def concurrently_removed(path, *args, **kwargs):
            unlink(path, *args, **kwargs)
            raise FileNotFoundError(path)

        with patch("os.unlink", side_effect=concurrently_removed):
            remove_temporary(root)
        self.assertFalse(root.exists())


class FailedRuntimeEvidenceTests(unittest.TestCase):
    """Failed-attempt diagnostics are kept before cleanup; local fixture, no process or network."""

    def run_failed_init(self, keep_private=None):
        base = Path(tempfile.mkdtemp(prefix="failed-runtime-evidence-")).resolve()
        self.addCleanup(remove_temporary, base)
        workspace = base / "workspace"
        workspace.mkdir(mode=0o700)

        def init_failed(command, **kwargs):
            pod = Path(command[3])
            (pod / ".pod").mkdir(parents=True)
            (pod / ".pod/dashboard.log").write_text("SYNTHETIC-CHILD-LOG")
            (pod / ".pod/dashboard.json").write_text('{"token": "SYNTHETIC-TOKEN"}')
            return type(
                "Completed", (), {"returncode": 2, "stdout": "", "stderr": "SYNTHETIC-STDERR"}
            )

        with ExitStack() as stack:
            stack.enter_context(
                patch.object(verify_runtime.tempfile, "mkdtemp", return_value=str(workspace))
            )
            stack.enter_context(
                patch.object(verify_runtime.subprocess, "run", side_effect=init_failed)
            )
            stack.enter_context(
                patch.object(verify_runtime.server, "stop", return_value={"stopped": True})
            )
            if keep_private:
                stack.enter_context(
                    patch.object(verify_runtime, "keep_private", side_effect=keep_private)
                )
            caught = stack.enter_context(self.assertRaises(Exception))
            verify_runtime.verify(output=base / "evidence/runtime.json")
        return base, workspace, caught.exception

    def test_successful_preservation_copies_private_logs_then_removes_workspace(self):
        base, workspace, error = self.run_failed_init()
        self.assertIsInstance(error, AssertionError)
        self.assertIn("pod_status.py init returned 2", str(error))
        self.assertNotIn("SYNTHETIC-STDERR", str(error))
        private = base / "evidence/runtime-private"
        self.assertEqual(os.stat(private).st_mode & 0o777, 0o700)
        names = sorted(path.name for path in private.iterdir())
        self.assertEqual(names, ["00-pod_status-init.stderr", "dashboard.log"])
        for path in private.iterdir():
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual((private / "dashboard.log").read_text(), "SYNTHETIC-CHILD-LOG")
        self.assertEqual((private / "00-pod_status-init.stderr").read_text(), "SYNTHETIC-STDERR")
        self.assertNotIn("SYNTHETIC-TOKEN", "".join(p.read_text() for p in private.iterdir()))
        self.assertFalse(workspace.exists())

    def test_copy_failure_keeps_original_attempt_and_reports_both_failures(self):
        def copy_fails(*args):
            raise OSError("SYNTHETIC-COPY-DETAIL")

        base, workspace, error = self.run_failed_init(copy_fails)
        self.assertIsInstance(error, verify_runtime.PreservationError)
        self.assertIsInstance(error.primary, AssertionError)
        self.assertIs(error.__cause__, error.primary)
        self.assertEqual(error.copy_error, "OSError")
        self.assertEqual(error.recovery, workspace)
        self.assertIn("pod_status.py init returned 2", str(error))
        self.assertIn(str(workspace), str(error))
        for private in ("SYNTHETIC-COPY-DETAIL", "SYNTHETIC-STDERR", "SYNTHETIC-CHILD-LOG"):
            self.assertNotIn(private, str(error))
        self.assertEqual(os.stat(workspace).st_mode & 0o777, 0o700)
        self.assertEqual((workspace / "pod/.pod/dashboard.log").read_text(), "SYNTHETIC-CHILD-LOG")
        self.assertFalse((base / "evidence/runtime-private").exists())


if __name__ == "__main__":
    unittest.main()
