import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods import harness
from research_pods.harness import core, storage


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.pod = self.root / "pod"
        self.project = self.root / "project"
        self.pod.mkdir()
        self.project.mkdir()
        (self.pod / "pod.json").write_text(json.dumps({"schema_version": 1, "agents": []}))
        (self.project / "data.json").write_text("[2, 4, 6]")
        (self.project / "task.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            'Path(sys.argv[2],"result.json").write_text(json.dumps({"mean":sum(x)/len(x)}))\n'
        )
        (self.project / "check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass" if len(x)==3 else "fail",'
            '"summary":"Checked three fixture rows", "limitations":["No scientific inference checked"]}))\n'
        )
        self.spec = {
            "schema_version": 1,
            "id": "mean",
            "title": "Small arithmetic task",
            "science": dict.fromkeys(harness.SCIENCE_FIELDS, "Fixture only"),
            "files": [
                {"id": "task", "path": "task.py", "kind": "code"},
                {"id": "check", "path": "check.py", "kind": "code"},
                {"id": "data", "path": "data.json", "kind": "data"},
            ],
            "command": {"script": "task", "args": ["{file:data}", "{output}"]},
            "checks": [
                {
                    "id": "rows",
                    "script": "check",
                    "args": ["{file:data}", "{output}"],
                    "required": True,
                    "scope": "Fixture row count",
                }
            ],
            "environment": "Current Python; standard library only",
            "authority": "Authorized local fixture execution; no network or paid calls",
            "limitations": ["Software fixture, not research evidence"],
        }

    def create(self):
        return harness.create(self.pod, self.spec, self.project)

    def test_large_interpreter_is_streamed_without_relaxing_snapshot_limits(self):
        executable = self.root / "large-python"
        block = bytes(range(256)) * 4096
        expected = hashlib.sha256()
        with executable.open("wb") as output:
            for _ in range(17):
                output.write(block)
                expected.update(block)
            output.write(b"interpreter-tail")
            expected.update(b"interpreter-tail")
        self.assertGreater(executable.stat().st_size, storage.MAX_FILE)
        sizes = []
        original_fdopen = os.fdopen

        class ReadRecorder:
            def __init__(self, *args, **kwargs):
                self.stream = original_fdopen(*args, **kwargs)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.stream.__exit__(*args)

            def fileno(self):
                return self.stream.fileno()

            def read(self, size=-1):
                sizes.append(size)
                return self.stream.read(size)

        with patch.object(core.sys, "executable", str(executable)):
            with patch.object(storage.os, "fdopen", ReadRecorder):
                observed = core.environment()
            self.assertEqual(observed["executable_sha256"], expected.hexdigest())
            self.assertTrue(sizes)
            self.assertTrue(all(0 < size <= 1024 * 1024 for size in sizes), sizes)
            self.create()
            self.assertEqual(harness.validate(self.pod, "mean", 1)["integrity"], "pass")
            self.assertEqual(
                harness.load(self.pod, "mean", 1)["environment"]["executable_sha256"],
                expected.hexdigest(),
            )
        with storage.Tree(self.root) as tree, self.assertRaisesRegex(ValueError, "no larger than"):
            tree.read(executable.name)

    def test_streamed_environment_hash_rejects_nonregular_files_and_symlinks(self):
        source = self.root / "binary"
        source.write_bytes(b"python fixture")
        (self.root / "alias").symlink_to(source)
        (self.root / "directory").mkdir()
        os.mkfifo(self.root / "pipe")
        with storage.Tree(self.root) as tree:
            for name in ("alias", "directory", "pipe"):
                with self.subTest(name=name), self.assertRaises((OSError, ValueError)):
                    tree.hash_file(name)

    def test_streamed_environment_hash_rejects_midstream_growth(self):
        source = self.root / "binary"
        source.write_bytes(b"python fixture")
        original_fdopen = os.fdopen

        class GrowingReader:
            def __init__(self, *args, **kwargs):
                self.stream = original_fdopen(*args, **kwargs)
                self.changed = False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.stream.__exit__(*args)

            def fileno(self):
                return self.stream.fileno()

            def read(self, size):
                data = self.stream.read(size)
                if not self.changed:
                    self.changed = True
                    with source.open("ab") as output:
                        output.write(b"changed")
                return data

        with (
            storage.Tree(self.root) as tree,
            patch.object(storage.os, "fdopen", GrowingReader),
            self.assertRaisesRegex(ValueError, "changed while hashing"),
        ):
            tree.hash_file(source.name)

    def test_create_is_immutable_and_validation_does_not_claim_checks_ran(self):
        result = self.create()
        self.assertEqual(result["revision"], 1)
        with self.assertRaises(ValueError):
            self.create()
        value = harness.validate(self.pod, "mean", 1)
        self.assertEqual(value["status"], "not-assessed")
        self.assertEqual(value["integrity"], "pass")
        self.assertFalse((self.pod / "runs").exists())

    def test_real_run_preserves_pins_check_outputs_and_receipts(self):
        self.create()
        value = harness.run(self.pod, "mean", 1, "first")
        self.assertEqual(value["status"], "pass", value)
        self.assertEqual(value["execution"], "complete")
        self.assertEqual(
            json.loads((self.pod / "runs/first/outputs/result.json").read_text()), {"mean": 4}
        )
        self.assertTrue((self.pod / "runs/first/runner-receipt.json").exists())
        self.assertEqual(value["checks"][0]["status"], "pass")
        self.assertEqual(value["harness"]["revision"], 1)
        self.assertTrue(value["evidence"])
        with self.assertRaises(ValueError):
            harness.run(self.pod, "mean", 1, "first")

    def test_data_and_scientific_changes_require_recorded_scientific_revision(self):
        self.create()
        (self.project / "data.json").write_text("[3, 5, 7]")
        self.assertIn(
            "scientific", harness.diff(self.pod, "mean", 1, self.spec, self.project)["classes"]
        )
        self.assertEqual(harness.validate(self.pod, "mean", 1)["status"], "fail")
        with self.assertRaises(ValueError):
            harness.revise(
                self.pod,
                "mean",
                1,
                self.spec,
                self.project,
                reason="New sample",
                change=["operational"],
            )
        value = harness.revise(
            self.pod, "mean", 1, self.spec, self.project, reason="New sample", change=["scientific"]
        )
        self.assertEqual(value["revision"], 2)
        self.assertEqual(
            json.loads((self.pod / "harnesses/mean/v000001/files/data.json").read_text()), [2, 4, 6]
        )
        self.assertFalse(value["comparability_established"])

    def test_operational_and_authority_changes_are_separate(self):
        self.create()
        candidate = copy.deepcopy(self.spec)
        candidate["command"]["args"].append("extra")
        candidate["authority"] = "Larger described budget; description grants no permission"
        delta = harness.diff(self.pod, "mean", 1, candidate, self.project)
        self.assertEqual(set(delta["classes"]), {"operational", "authority"})
        with self.assertRaises(ValueError):
            harness.revise(
                self.pod,
                "mean",
                1,
                candidate,
                self.project,
                reason="Revise",
                change=["operational"],
            )
        value = harness.revise(
            self.pod, "mean", 1, candidate, self.project, reason="Revise", change=delta["classes"]
        )
        self.assertFalse(value["authority_granted"])

    def test_missing_or_unassessed_check_does_not_execute_task(self):
        self.spec["checks"][0]["script"] = None
        self.create()
        value = harness.run(self.pod, "mean", 1, "unassessed")
        self.assertEqual(value["status"], "not-assessed")
        self.assertEqual(value["execution"], "blocked")
        self.assertFalse((self.pod / "runs/unassessed/outputs/result.json").exists())
        self.assertTrue((self.pod / "runs/unassessed/harness-receipt.json").exists())

    def test_zero_exit_without_check_result_is_not_a_pass(self):
        (self.project / "check.py").write_text('print("all good")\n')
        self.create()
        value = harness.run(self.pod, "mean", 1, "missing-result")
        self.assertEqual(value["status"], "not-assessed")
        self.assertEqual(value["execution"], "blocked")
        self.assertTrue((self.pod / "runs/missing-result-check-1/runner.log").exists())

    def test_partial_failure_keeps_outputs_and_is_failed(self):
        (self.project / "task.py").write_text(
            'import sys\nfrom pathlib import Path\nPath(sys.argv[2],"partial.txt").write_text("partial")\n'
            'raise RuntimeError("deliberate failure")\n'
        )
        self.create()
        value = harness.run(self.pod, "mean", 1, "partial")
        self.assertEqual(value["status"], "fail")
        self.assertEqual(value["execution"], "failed")
        self.assertTrue((self.pod / "runs/partial/outputs/partial.txt").exists())
        self.assertIn("deliberate failure", (self.pod / "runs/partial/runner.log").read_text())

    def test_changed_source_and_corrupt_snapshot_block_execution(self):
        self.create()
        (self.project / "task.py").write_text('raise RuntimeError("changed")')
        value = harness.run(self.pod, "mean", 1, "changed")
        self.assertEqual(value["status"], "fail")
        self.assertEqual(value["execution"], "blocked")
        self.assertFalse((self.pod / "runs/changed/runner.log").exists())
        snapshot = self.pod / "harnesses/mean/v000001/files/data.json"
        snapshot.chmod(0o600)
        snapshot.write_text("[]")
        self.assertEqual(harness.validate(self.pod, "mean", 1)["integrity"], "fail")

    def test_strict_json_ids_paths_types_and_symlinks(self):
        for key, value in [("schema_version", True), ("id", "../bad")]:
            bad = copy.deepcopy(self.spec)
            bad[key] = value
            with self.assertRaises(ValueError):
                harness.create(self.pod, bad, self.project)
        bad = copy.deepcopy(self.spec)
        bad["checks"][0]["required"] = 1
        with self.assertRaises(ValueError):
            harness.create(self.pod, bad, self.project)
        bad = copy.deepcopy(self.spec)
        bad["command"]["shell"] = True
        with self.assertRaises(ValueError):
            harness.create(self.pod, bad, self.project)
        bad = copy.deepcopy(self.spec)
        bad["files"][0]["path"] = "../outside.py"
        with self.assertRaises(ValueError):
            harness.create(self.pod, bad, self.project)
        (self.project / "task.py").unlink()
        (self.project / "task.py").symlink_to(self.project / "check.py")
        with self.assertRaises((ValueError, OSError)):
            self.create()
        with self.assertRaises(ValueError):
            harness.parse_json('{"id":"a","id":"b"}')

    def test_root_ancestor_symlink_rejected(self):
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            harness.create(alias / "pod", self.spec, self.project)

    def test_science_unknown_and_empty_checks_remain_not_assessed(self):
        self.spec["science"]["unit"] = None
        self.spec["checks"] = []
        self.create()
        value = harness.run(self.pod, "mean", 1, "unknown")
        self.assertEqual(value["status"], "not-assessed")
        self.assertEqual(value["execution"], "blocked")

    def test_cli_duplicate_json_is_rejected_without_creating_harness(self):
        spec = self.root / "bad.json"
        spec.write_text('{"id":"a","id":"b"}')
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/pod_harness.py"),
                "init",
                str(self.pod),
                "--spec",
                str(spec),
                "--project",
                str(self.project),
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate", result.stderr.lower())
        self.assertFalse((self.pod / "harnesses").exists())

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "tools/pod_harness.py"), *map(str, args)],
            capture_output=True,
            text=True,
            timeout=20,
        )

    def test_actual_cli_template_create_validate_check_run_diff_and_revision(self):
        template = ROOT / "templates/harness"
        value = self.cli("init", self.pod, "--spec", template / "mean.json", "--project", template)
        self.assertEqual(value.returncode, 0, value.stderr)
        value = self.cli("validate", self.pod, "--harness", "arithmetic", "--revision", 1)
        self.assertEqual(value.returncode, 3, value.stderr)
        for action in ("check", "run"):
            value = self.cli(
                action,
                self.pod,
                "--harness",
                "arithmetic",
                "--revision",
                1,
                "--run-id",
                "cli-" + action,
            )
            self.assertEqual(value.returncode, 0, value.stderr + value.stdout)
            self.assertEqual(json.loads(value.stdout)["status"], "pass")
        output = json.loads((self.pod / "runs/cli-run/outputs/result.json").read_text())
        self.assertEqual(output["mean"], 4)
        candidate = json.loads((template / "mean.json").read_text())
        candidate["science"]["question"] = (
            "A revised arithmetic question; not a comparable research result"
        )
        specfile = self.root / "next.json"
        specfile.write_text(json.dumps(candidate))
        args = [
            self.pod,
            "--harness",
            "arithmetic",
            "--revision",
            1,
            "--spec",
            specfile,
            "--project",
            template,
        ]
        value = self.cli("diff", *args)
        self.assertEqual(json.loads(value.stdout)["classes"], ["scientific"])
        value = self.cli(
            "revise", *args, "--reason", "Explicitly changed question", "--change", "scientific"
        )
        self.assertEqual(value.returncode, 0, value.stderr)
        self.assertEqual(json.loads(value.stdout)["revision"], 2)

    def test_manifest_edits_do_not_silently_become_a_new_revision(self):
        self.create()
        path = self.pod / "harnesses/mean/v000001/manifest.json"
        value = json.loads(path.read_text())
        value["spec"]["command"]["args"].append("new argument")
        path.chmod(0o600)
        path.write_text(json.dumps(value))
        self.assertEqual(harness.validate(self.pod, "mean", 1)["integrity"], "fail")
        result = harness.run(self.pod, "mean", 1, "mutated-manifest")
        self.assertEqual(result["execution"], "blocked")
        self.assertEqual(result["status"], "fail")

    def test_concurrent_initialization_has_one_winner(self):
        spec = self.root / "spec.json"
        spec.write_text(json.dumps(self.spec))
        args = [
            sys.executable,
            str(ROOT / "tools/pod_harness.py"),
            "init",
            str(self.pod),
            "--spec",
            str(spec),
            "--project",
            str(self.project),
        ]
        jobs = [
            subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)
        ]
        outputs = [job.communicate(timeout=20) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 2], outputs)
        self.assertEqual(harness.validate(self.pod, "mean", 1)["integrity"], "pass")

    def test_stale_revision_cannot_replace_successor(self):
        self.create()
        candidate = copy.deepcopy(self.spec)
        candidate["title"] = "Changed title"
        harness.revise(
            self.pod,
            "mean",
            1,
            candidate,
            self.project,
            reason="Display repair",
            change=["operational"],
        )
        before = (self.pod / "harnesses/mean/v000002/manifest.json").read_bytes()
        candidate["title"] = "Other title"
        with self.assertRaises(ValueError):
            harness.revise(
                self.pod,
                "mean",
                1,
                candidate,
                self.project,
                reason="Stale change",
                change=["operational"],
            )
        self.assertEqual((self.pod / "harnesses/mean/v000002/manifest.json").read_bytes(), before)

    def test_later_task_cannot_silently_replace_assessed_check_evidence(self):
        (self.project / "task.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            'prior=Path(sys.argv[2]).parent/"checks/rows/check.json"\n'
            'prior.write_text("{}")\n'
        )
        self.create()
        value = harness.run(self.pod, "mean", 1, "rewritten-evidence")
        self.assertEqual(value["status"], "fail", value)
        self.assertEqual(value["execution"], "complete")
        self.assertTrue(
            any("Previously assessed evidence changed" in x for x in value["limitations"])
        )
        self.assertTrue(value["checks"][0]["result_sha256"])

    def test_nested_entrypoint_imports_its_pinned_sibling(self):
        (self.project / "analysis").mkdir()
        (self.project / "analysis/task.py").write_text(
            "import json,sys\nfrom pathlib import Path\nfrom helper import answer\n"
            'Path(sys.argv[2],"result.json").write_text(json.dumps({"mean":answer}))\n'
        )
        (self.project / "analysis/helper.py").write_text("answer = 4\n")
        self.spec["files"][0]["path"] = "analysis/task.py"
        self.spec["files"].append({"id": "helper", "path": "analysis/helper.py", "kind": "code"})
        self.create()
        value = harness.run(self.pod, "mean", 1, "nested")
        self.assertEqual(value["status"], "pass", value)
        self.assertEqual(
            json.loads((self.pod / "runs/nested/outputs/result.json").read_text()), {"mean": 4}
        )


if __name__ == "__main__":
    unittest.main()
