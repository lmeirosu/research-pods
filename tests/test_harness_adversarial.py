"""Independent bounded harness checks with disposable scripts and known inputs."""

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods import harness
from research_pods.pod.registry import Store

SCIENCE_FIELDS = (
    "question",
    "unit",
    "estimand",
    "outcomes",
    "exclusions",
    "splits",
    "intervention",
    "evaluation",
)


class HarnessAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="harness-adversarial-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project, self.pod = self.root / "project", self.root / "pod"
        self.project.mkdir()
        self.pod.mkdir()
        (self.pod / "pod.json").write_text('{"schema_version":1,"agents":[]}')
        (self.project / "data.json").write_text("[1,2,3]")
        (self.project / "contract.json").write_text(
            '{"unit":"fixture","estimand":"arithmetic mean"}'
        )
        (self.project / "environment.lock").write_text(
            "Synthetic stdlib-only environment description."
        )
        (self.project / "task.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            'Path(sys.argv[2],"result.json").write_text(json.dumps({"mean":sum(x)/len(x)}))\n'
        )
        self.write_check("pass")
        self.spec = {
            "schema_version": 1,
            "id": "h1",
            "title": "Independent synthetic harness",
            "science": dict.fromkeys(
                SCIENCE_FIELDS, "Synthetic fixture; no scientific validity claim."
            ),
            "files": [
                {"id": ident, "path": path, "kind": kind}
                for ident, path, kind in (
                    ("task", "task.py", "code"),
                    ("check", "check.py", "code"),
                    ("data", "data.json", "data"),
                    ("contract", "contract.json", "contract"),
                    ("env", "environment.lock", "environment"),
                )
            ],
            "command": {"script": "task", "args": ["{file:data}", "{output}"]},
            "checks": [
                {
                    "id": "known",
                    "script": "check",
                    "args": ["{file:data}", "{output}"],
                    "required": True,
                    "scope": "Three synthetic integers summing to six.",
                }
            ],
            "environment": "This interpreter; standard library fixture.",
            "authority": "Authorized local software checks only; no network or paid calls.",
            "limitations": [
                "A check passing does not establish scientific validity or grant authority."
            ],
        }

    def write_check(self, status, exit_code=0):
        (self.project / "check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            "assert len(x)==3 and sum(x)==6\n"
            f'Path(sys.argv[2],"check.json").write_text(json.dumps({{"status":{status!r},'
            '"summary":"Three known integers inspected", "limitations":["Synthetic arithmetic only"]}))\n'
            f"sys.exit({exit_code})\n"
        )

    def create(self):
        return harness.create(self.pod, self.spec, self.project)

    def run_harness(self, run_id="attempt"):
        return harness.run(self.pod, "h1", 1, run_id)

    def file_hashes(self, root):
        return {
            str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*")
            if p.is_file() and not p.is_symlink()
        }

    def test_declaration_is_not_executed_readiness_and_run_has_known_output(self):
        self.create()
        before = harness.validate(self.pod, "h1", 1)
        self.assertEqual(before["status"], "not-assessed")
        self.assertFalse((self.pod / "runs").exists())
        result = self.run_harness()
        self.assertEqual(result["status"], "pass", result)
        self.assertEqual(result["execution"], "complete")
        self.assertEqual(
            json.loads((self.pod / "runs/attempt/outputs/result.json").read_text()), {"mean": 2.0}
        )
        self.assertEqual(result["checks"][0]["status"], "pass")
        self.assertTrue(result["evidence"])

    def test_failed_check_process_cannot_be_overruled_by_its_pass_json(self):
        self.write_check("pass", exit_code=7)
        self.create()
        result = self.run_harness("false-pass")
        self.assertEqual(result["status"], "fail", result)
        self.assertEqual(result["execution"], "blocked")
        self.assertFalse((self.pod / "runs/false-pass/outputs/result.json").exists())
        receipt = json.loads((self.pod / "runs/false-pass-check-1/runner-receipt.json").read_text())
        self.assertEqual(receipt["returncode"], 7)
        self.assertEqual(receipt["state"], "failed")

    def test_successful_process_with_failed_control_does_not_launch_task(self):
        self.write_check("fail")
        self.create()
        result = self.run_harness("failed-control")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["execution"], "blocked")
        receipt = json.loads(
            (self.pod / "runs/failed-control-check-1/runner-receipt.json").read_text()
        )
        self.assertEqual(receipt["state"], "complete")
        self.assertFalse((self.pod / "runs/failed-control/outputs/result.json").exists())

    def test_required_unassessed_control_keeps_the_scientific_gap_open(self):
        self.write_check("not-assessed")
        self.create()
        result = self.run_harness("unknown")
        self.assertEqual(result["status"], "not-assessed")
        self.assertEqual(result["execution"], "blocked")
        self.assertTrue((self.pod / "runs/unknown/harness-receipt.json").exists())

    def test_changed_code_data_environment_and_check_invalidate_current_readiness(self):
        self.create()
        for name in ("task.py", "check.py", "data.json", "environment.lock", "contract.json"):
            path = self.project / name
            original = path.read_bytes()
            path.write_bytes(original + b"\nchanged input")
            with self.subTest(file=name):
                result = harness.validate(self.pod, "h1", 1)
                self.assertEqual(result["status"], "fail", result)
            path.write_bytes(original)

    def test_contract_revision_cannot_inherit_operational_only_classification(self):
        self.create()
        preserved = self.file_hashes(self.pod / "harnesses/h1/v000001")
        (self.project / "contract.json").write_text(
            '{"unit":"different population","estimand":"changed outcome"}'
        )
        delta = harness.diff(self.pod, "h1", 1, self.spec, self.project)
        self.assertIn("scientific", delta["classes"])
        with self.assertRaises(ValueError):
            harness.revise(
                self.pod,
                "h1",
                1,
                self.spec,
                self.project,
                reason="Changed scientific target",
                change=["operational"],
            )
        revision = harness.revise(
            self.pod,
            "h1",
            1,
            self.spec,
            self.project,
            reason="Changed scientific target",
            change=["scientific"],
        )
        self.assertEqual(revision["revision"], 2)
        self.assertFalse(revision["comparability_established"])
        self.assertEqual(self.file_hashes(self.pod / "harnesses/h1/v000001"), preserved)

    def test_current_run_never_inherits_a_previous_green_check(self):
        flag = self.root / "external-flag.txt"
        flag.write_text("pass")
        self.spec["checks"][0]["args"].append(str(flag))
        (self.project / "check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "status=Path(sys.argv[3]).read_text()\n"
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":status,"summary":"Current flag inspected",'
            '"limitations":["Explicit test of fresh checks over an undeclared external input"]}))\n'
        )
        self.create()
        first = harness.check(self.pod, "h1", 1, "old-check")
        self.assertEqual(first["status"], "pass", first)
        old = self.file_hashes(self.pod / "runs")
        flag.write_text("fail")
        second = self.run_harness("fresh-check")
        self.assertEqual(second["status"], "fail", second)
        self.assertEqual(second["execution"], "blocked")
        current = self.file_hashes(self.pod / "runs")
        for path, digest in old.items():
            self.assertEqual(current[path], digest)

    def test_snapshot_mutation_inside_check_cannot_certify_task_inputs(self):
        (self.project / "check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            'source=Path(sys.argv[1]); source.chmod(0o600); source.write_text("[100,200,300]")\n'
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass","summary":"False pass after mutation",'
            '"limitations":["Synthetic integrity fault"]}))\n'
        )
        self.create()
        result = self.run_harness("check-mutation")
        self.assertEqual(result["status"], "fail", result)
        self.assertEqual(result["execution"], "blocked")
        self.assertEqual((self.project / "data.json").read_text(), "[1,2,3]")

    def test_task_mutation_cannot_retain_successful_harness_status(self):
        (self.project / "task.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            'source=Path(sys.argv[1]); source.chmod(0o600); source.write_text("[100,200,300]")\n'
            'Path(sys.argv[2],"result.json").write_text("{\\"mean\\":200}")\n'
        )
        self.create()
        result = self.run_harness("task-mutation")
        self.assertEqual(result["status"], "fail", result)
        self.assertTrue((self.pod / "runs/task-mutation/outputs/result.json").exists())
        self.assertEqual((self.project / "data.json").read_text(), "[1,2,3]")

    def test_failed_task_preserves_partial_output_and_old_run_cannot_be_overwritten(self):
        (self.project / "task.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            'Path(sys.argv[2],"partial.json").write_text("{\\"mean\\":2}")\n'
            'raise RuntimeError("deliberate synthetic failure after a plausible result")\n'
        )
        self.create()
        result = self.run_harness("failed")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["execution"], "failed")
        self.assertTrue((self.pod / "runs/failed/outputs/partial.json").exists())
        preserved = self.file_hashes(self.pod / "runs")
        with self.assertRaises(ValueError):
            self.run_harness("failed")
        self.assertEqual(self.file_hashes(self.pod / "runs"), preserved)

    def test_authority_description_change_is_not_permission(self):
        self.create()
        candidate = copy.deepcopy(self.spec)
        candidate["authority"] = (
            "Synthetic claim of expanded access; no actual permission supplied."
        )
        with self.assertRaises(ValueError):
            harness.revise(
                self.pod,
                "h1",
                1,
                candidate,
                self.project,
                reason="Changed boundary",
                change=["operational"],
            )
        revision = harness.revise(
            self.pod,
            "h1",
            1,
            candidate,
            self.project,
            reason="Changed boundary",
            change=["authority"],
        )
        self.assertFalse(revision["authority_granted"])
        self.assertFalse((self.pod / "runs").exists())

    def test_later_mutation_of_assessed_check_output_cannot_keep_pass_receipt(self):
        (self.project / "task.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "output=Path(sys.argv[2])\n"
            'report=output.parent/"checks"/"known"/"check.json"\n'
            'report.write_text(json.dumps({"status":"fail","summary":"Corrected to failed after preflight",'
            '"limitations":["Synthetic check-evidence mutation"]}))\n'
            'Path(output,"result.json").write_text("{\\"mean\\":2}")\n'
        )
        self.create()
        result = self.run_harness("mutated-check-output")
        report = json.loads(
            (self.pod / "runs/mutated-check-output/checks/known/check.json").read_text()
        )
        self.assertEqual(report["status"], "fail")
        self.assertEqual(
            result["status"],
            "fail",
            "The run certifies a pass while its bound check artifact says fail",
        )

    def test_generated_check_id_cannot_take_over_an_existing_planned_run(self):
        self.create()
        store = Store(self.pod)
        occupied = "collision-check-1"
        store.record(
            {
                "kind": "run",
                "id": occupied,
                "data": {
                    "state": "planned",
                    "title": "Existing different planned work",
                    "goal": "Preserve another question",
                },
            }
        )
        before = next(r for r in store.entities()[0]["run"] if r["id"] == occupied)
        try:
            result = self.run_harness("collision")
        except ValueError:
            result = None
        after = next(r for r in store.entities()[0]["run"] if r["id"] == occupied)
        self.assertEqual(after, before, "Generated child ID overwrote another registered run")
        self.assertFalse((self.pod / "runs" / occupied / "runner-receipt.json").exists())
        if result is not None:
            self.assertNotEqual(result["status"], "pass")


if __name__ == "__main__":
    unittest.main()
