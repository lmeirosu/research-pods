"""Independent feature-1 contract checks; no browser or model acquisition."""

import contextlib
import copy
import json
import secrets
import subprocess
import sys
import tempfile
import traceback
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.research import ledger as research
from research_pods.web import server as server

if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
import verify_research


class ResearchAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="research-adversarial-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.workspaces = []
        actual_mkdtemp = tempfile.mkdtemp

        def owned_workspace(*args, **kwargs):
            kwargs.setdefault("dir", self.base)
            folder = actual_mkdtemp(*args, **kwargs)
            self.workspaces.append(Path(folder).resolve())
            return folder

        self.workspace_patch = mock.patch.object(
            verify_research.tempfile, "mkdtemp", owned_workspace
        )
        self.workspace_patch.start()
        self.addCleanup(self.workspace_patch.stop)
        self.pod = self.base / "pod"
        self.pod.mkdir()
        (self.pod / "pod.json").write_text("{}", encoding="utf-8")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        research.apply(self.pod, "direction", self.proposal, 0)
        self.original = research.load(self.pod)

    def save(self, state):
        path = self.pod / "RESEARCH.json"
        path.write_text(json.dumps(state), encoding="utf-8")
        return path

    def choice(self):
        return {
            "direction_id": "d1",
            "option_id": "narrow",
            "author": "validator",
            "reason": "Inspect the actual target context.",
            "dissent": "Mechanism unresolved.",
        }

    def handle(self, *, authenticated=True, origin=None, host=None, method="GET"):
        token = secrets.token_urlsafe(32)
        handler = object.__new__(server.Handler)
        handler.server = SimpleNamespace(
            server_port=41991, token=token, store=SimpleNamespace(root=self.pod)
        )
        handler.path = "/api/research"
        handler.headers = {"Host": host or "127.0.0.1:41991"}
        if authenticated:
            handler.headers["Authorization"] = "Bearer " + token
        if origin:
            handler.headers["Origin"] = origin
        replies = []
        handler.send = lambda status, content, *args, **kwargs: replies.append((status, content))
        getattr(handler, "do_" + method)()
        self.assertEqual(len(replies), 1)
        return replies[0]

    def test_nested_corruption_is_rejected_before_read_or_append(self):
        corrupt = copy.deepcopy(self.original)
        corrupt["directions"][0]["options"] = {}
        path = self.save(corrupt)
        before = path.read_bytes()
        with self.subTest(operation="read"), self.assertRaises(ValueError):
            research.view(self.pod)
        with self.subTest(operation="append"):
            with self.assertRaises(ValueError):
                research.apply(self.pod, "direction", self.proposal, 1)
            self.assertEqual(path.read_bytes(), before)

    def test_choice_must_reference_a_recorded_option(self):
        corrupt = copy.deepcopy(self.original)
        corrupt["revision"] = 2
        corrupt["choices"] = [
            {
                **self.choice(),
                "option_id": "never-proposed",
                "id": "c1",
                "recorded_at": "2026-11-23T00:00:00+00:00",
            }
        ]
        self.save(corrupt)
        with self.assertRaises(ValueError):
            research.view(self.pod)

    def test_duplicate_direction_identity_is_rejected(self):
        corrupt = copy.deepcopy(self.original)
        corrupt["directions"].append(copy.deepcopy(corrupt["directions"][0]))
        corrupt["revision"] = 2
        self.save(corrupt)
        with self.assertRaises(ValueError):
            research.view(self.pod)

    def test_boolean_schema_is_not_version_one(self):
        corrupt = copy.deepcopy(self.original)
        corrupt["schema_version"] = True
        self.save(corrupt)
        with self.assertRaises(ValueError):
            research.load(self.pod)

    def test_invalid_nested_record_is_an_api_error(self):
        corrupt = copy.deepcopy(self.original)
        corrupt["directions"][0]["options"] = {}
        self.save(corrupt)
        status, body = self.handle()
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_show_does_not_report_nonexistent_or_nonpod_as_empty(self):
        ordinary = self.base / "ordinary"
        ordinary.mkdir()
        for candidate in (self.base / "absent", ordinary):
            with self.subTest(path=candidate.name):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "tools/pod_research.py"), "show", str(candidate)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_read_does_not_follow_symlinked_pod_root(self):
        alias = self.base / "alias"
        alias.symlink_to(self.pod, target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            research.view(alias)

    def test_write_does_not_follow_symlinked_ancestor(self):
        alias = self.base / "via"
        alias.symlink_to(self.base, target_is_directory=True)
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises((ValueError, OSError)):
            research.apply(alias / "pod", "choose", self.choice(), 1)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_ledger_requires_the_documented_utf8_encoding(self):
        (self.pod / "RESEARCH.json").write_bytes(json.dumps(self.original).encode("utf-16"))
        with self.assertRaises(ValueError):
            research.load(self.pod)

    def test_cli_contribution_requires_utf8(self):
        contribution = self.base / "contribution.json"
        contribution.write_bytes(json.dumps(self.proposal).encode("utf-16"))
        before = (self.pod / "RESEARCH.json").read_bytes()
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/pod_research.py"),
                "direction",
                str(self.pod),
                "--file",
                str(contribution),
                "--at",
                "1",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_cli_contribution_rejects_duplicate_fields(self):
        contribution = self.base / "contribution.json"
        raw = json.dumps(self.proposal)
        contribution.write_text(raw[:-1] + ', "author": "replacement-author"}', encoding="utf-8")
        before = (self.pod / "RESEARCH.json").read_bytes()
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/pod_research.py"),
                "direction",
                str(self.pod),
                "--file",
                str(contribution),
                "--at",
                "1",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_existing_pod_without_research_state_still_works(self):
        (self.pod / "RESEARCH.json").unlink()
        status, body = self.handle()
        self.assertEqual(status, 200)
        self.assertEqual(body["revision"], 0)
        self.assertIsNone(body["current"])
        self.assertFalse((self.pod / "RESEARCH.json").exists())

    def test_api_authentication_origin_and_read_only_guards(self):
        self.assertEqual(self.handle(authenticated=False)[0], 401)
        self.assertEqual(self.handle(origin="https://foreign.invalid")[0], 403)
        self.assertEqual(self.handle(host="foreign.invalid")[0], 403)
        self.assertEqual(self.handle(method="POST")[0], 404)
        status, body = self.handle()
        self.assertEqual(status, 200)
        self.assertEqual(body["current"]["id"], "d1")

    def test_leaf_symlink_stays_blocked(self):
        state = self.pod / "RESEARCH.json"
        state.unlink()
        target = self.base / "external.json"
        target.write_text(json.dumps(self.original), encoding="utf-8")
        before = target.read_bytes()
        state.symlink_to(target)
        self.assertEqual(self.handle()[0], 400)
        with self.assertRaises((ValueError, OSError)):
            research.apply(self.pod, "choose", self.choice(), 1)
        self.assertEqual(target.read_bytes(), before)

    def test_browser_timeout_diagnostic_omits_launch_credential(self):
        marker = "validator-synthetic-credential"
        actual_run = subprocess.run

        def timeout_browser(command, *args, **kwargs):
            if command[0] == "node":
                raise subprocess.TimeoutExpired(command, 45)
            return actual_run(command, *args, **kwargs)

        # Only the browser/viewer is substituted; the authored CLI computation runs.
        with (
            mock.patch.object(verify_research.subprocess, "run", timeout_browser),
            mock.patch.object(
                verify_research.server,
                "launch",
                return_value={"url": "http://127.0.0.1:41991/#token=" + marker},
            ),
            mock.patch.object(
                verify_research.server,
                "request",
                side_effect=lambda *_: research.view(self.workspaces[-1] / "pod"),
            ),
            mock.patch.object(verify_research.server, "stop", return_value={"stopped": True}),
            self.assertRaisesRegex(RuntimeError, "Research browser check timed out") as caught,
        ):
            verify_research.verify(self.base / "timeout.json", browser=True)
        self.assertNotIn(marker, str(caught.exception))
        rendered = "".join(
            traceback.format_exception(
                type(caught.exception), caught.exception, caught.exception.__traceback__
            )
        )
        self.assertNotIn(marker, rendered)

    def test_existing_report_is_unchanged_and_no_work_starts(self):
        output = self.base / "preserved.json"
        original = b'{"status":"passed","prior_attempt":"preserve-exactly"}\n'
        output.write_bytes(original)
        with (
            mock.patch.object(verify_research, "exercise") as exercise,
            self.assertRaises(FileExistsError),
        ):
            verify_research.verify(output)
        exercise.assert_not_called()
        self.assertEqual(output.read_bytes(), original)
        self.assertEqual(self.workspaces, [])

    def test_failed_replay_retains_safe_evidence_and_private_recovery(self):
        marker = "synthetic-private-dashboard-token"

        def fail_launch(pod):
            (pod / ".pod" / "dashboard.json").write_text(json.dumps({"token": marker}))
            raise RuntimeError("fixture viewer launch failed")

        output = self.base / "failed.json"
        with (
            mock.patch.object(verify_research.server, "launch", side_effect=fail_launch),
            self.assertRaisesRegex(RuntimeError, "fixture viewer launch failed"),
        ):
            verify_research.verify(output)
        report = json.loads(output.read_text())
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["error_type"], "RuntimeError")
        recovery = Path(report["recovery_workspace"])
        self.assertTrue(recovery.is_dir())
        self.assertEqual(recovery.stat().st_mode & 0o077, 0)
        evidence = output.parent / report["preserved_evidence"]
        required = {
            "pod.json",
            "RESEARCH.json",
            "measurement.md",
            "workflow-input.json",
            "analyze.py",
            "check.py",
            "audit_replay.py",
            "reading-source.md",
            "result.json",
            "audit-brief.json",
            "runs/workflow-computation/runner.log",
            "runs/workflow-computation/runner-receipt.json",
            "runs/audit-replay/runner.log",
            "runs/audit-replay/runner-receipt.json",
        }
        files = {str(path.relative_to(evidence)) for path in evidence.rglob("*") if path.is_file()}
        self.assertEqual(required - files, set())
        self.assertEqual(
            files,
            {
                name
                for name in verify_research.EVIDENCE_FILES
                if (recovery / "pod" / name).is_file()
            },
        )
        for relative in files:
            self.assertEqual(
                (evidence / relative).read_bytes(), (recovery / "pod" / relative).read_bytes()
            )
            self.assertNotIn(marker.encode(), (evidence / relative).read_bytes())
        self.assertNotIn(marker, output.read_text())
        receipt = json.loads(
            (evidence / "runs/workflow-computation/runner-receipt.json").read_text()
        )
        self.assertEqual(receipt["returncode"], 0)
        self.assertEqual(receipt["state"], "complete")

    def test_shutdown_failure_preserves_primary_error(self):
        output = self.base / "primary-failure.json"
        with (
            mock.patch.object(verify_research.server, "launch", return_value={}),
            mock.patch.object(
                verify_research.server, "request", side_effect=ValueError("primary read failure")
            ),
            mock.patch.object(
                verify_research.server, "stop", side_effect=RuntimeError("shutdown failure")
            ),
            self.assertRaisesRegex(ValueError, "primary read failure"),
        ):
            verify_research.verify(output)
        report = json.loads(output.read_text())
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["error_type"], "ValueError")
        self.assertTrue(Path(report["recovery_workspace"]).exists())

    def test_success_cleans_workspace_but_preserves_replay_evidence(self):
        output = self.base / "success.json"
        with (
            mock.patch.object(verify_research.server, "launch", return_value={}),
            mock.patch.object(
                verify_research.server,
                "request",
                side_effect=lambda *_: research.view(self.workspaces[-1] / "pod"),
            ),
            mock.patch.object(verify_research.server, "stop", return_value={"stopped": True}),
        ):
            verify_research.verify(output)
        report = json.loads(output.read_text())
        self.assertEqual(report["status"], "passed")
        self.assertFalse(report["replay"]["criterion_met"])
        self.assertEqual(report["runner_receipt"]["returncode"], 0)
        self.assertEqual(len(self.workspaces), 1)
        self.assertFalse(self.workspaces[0].exists())
        evidence = output.parent / report["preserved_evidence"]
        self.assertTrue((evidence / "runs/workflow-computation/runner.log").is_file())

    def test_preexisting_evidence_is_never_overwritten(self):
        output = self.base / "attempt.json"
        evidence = self.base / "attempt-evidence"
        evidence.mkdir()
        prior = evidence / "RESEARCH.json"
        original = b"preserved evidence from an earlier attempt\n"
        prior.write_bytes(original)

        def exercise(pod, output, browser):
            pod.mkdir()
            (pod / "RESEARCH.json").write_text("new attempt")
            return {"status": "passed"}

        with (
            mock.patch.object(verify_research, "exercise", side_effect=exercise),
            contextlib.suppress(FileExistsError),
        ):
            verify_research.verify(output)
        self.assertEqual(prior.read_bytes(), original)

    def test_evidence_copy_failure_preserves_primary_error_and_failed_report(self):
        output = self.base / "copy-failure.json"
        with (
            mock.patch.object(
                verify_research.server, "launch", side_effect=ValueError("primary launch failure")
            ),
            mock.patch.object(
                verify_research.shutil,
                "copyfile",
                side_effect=OSError("fixture evidence copy failure"),
            ),
        ):
            try:
                verify_research.verify(output)
            except Exception as exc:
                failure = exc
            else:
                self.fail("The injected failure must not pass")
        with self.subTest(check="primary exception"):
            self.assertIsInstance(failure, ValueError)
            self.assertEqual(str(failure), "primary launch failure")
        with self.subTest(check="failed report"):
            report = json.loads(output.read_text())
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["error_type"], "ValueError")
            self.assertTrue(Path(report["recovery_workspace"]).exists())


if __name__ == "__main__":
    unittest.main()
