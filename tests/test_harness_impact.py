"""Revision binding and attributed reuse, separate from executable readiness."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods import harness


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.pod = self.root / "pod"
        self.pod.mkdir()
        (self.pod / "pod.json").write_text('{"schema_version":1,"agents":[]}')
        self.project = self.root / "project"
        self.project.mkdir()
        template = ROOT / "templates/harness"
        for name in ("mean_task.py", "mean_check.py", "sample.json"):
            (self.project / name).write_bytes((template / name).read_bytes())
        self.spec = json.loads((template / "mean.json").read_text())
        harness.create(self.pod, self.spec, self.project)
        self.old_manifest = (self.pod / "harnesses/arithmetic/v000001/manifest.json").read_bytes()
        self.spec["title"] += " (presentation clarification)"
        harness.revise(
            self.pod,
            "arithmetic",
            1,
            self.spec,
            self.project,
            reason="Clarify title",
            change=["operational"],
        )
        self.evidence = self.pod / "comparison.txt"
        self.evidence.write_text("Inspected only a title change; arithmetic unchanged.")

    def payload(self, record_id="review-2"):
        return {
            "id": record_id,
            "author": "fixture reviewer",
            "against": harness.diff_revisions(self.pod, "arithmetic", 1, 2)["review_basis"],
            "claim": "The existing descriptive mean for the supplied fixture",
            "effect": "Title only; no changed calculation or population",
            "reuse": "preserve-intended-contrast",
            "basis": "Direct comparison of the saved revisions",
            "checks_to_rerun": [{"revision": 2, "check_id": "arithmetic"}],
            "evidence": [
                {
                    "path": "comparison.txt",
                    "sha256": hashlib.sha256(self.evidence.read_bytes()).hexdigest(),
                }
            ],
            "exposure": [],
            "limitations": ["Scoped contributor assertion only"],
            "supersedes": None,
        }

    def record(self, record_id="review-2", **changes):
        value = self.payload(record_id)
        value.update(changes)
        return harness.record_impact(self.pod, "arithmetic", 2, value)

    def test_legacy_bytes_and_unassessed_execution_are_preserved(self):
        value = harness.validate(self.pod, "arithmetic", 2)
        self.assertEqual(value["impact"]["effective_reuse"], "unassessed")
        result = harness.run(self.pod, "arithmetic", 2, "unreviewed")
        self.assertEqual(result["status"], "pass", result)
        self.assertEqual(result["impact"]["effective_reuse"], "unassessed")
        self.assertEqual(
            (self.pod / "harnesses/arithmetic/v000001/manifest.json").read_bytes(),
            self.old_manifest,
        )

    def test_exact_selection_is_attributed_and_receipt_preserves_it(self):
        saved = self.record()
        default = harness.impact_view(self.pod, "arithmetic", 2)
        self.assertEqual(default["effective_reuse"], "unassessed")
        self.assertEqual(default["available_assessments"][0]["id"], "review-2")
        value = harness.impact_view(self.pod, "arithmetic", 2, "review-2")
        self.assertEqual(value["effective_reuse"], "preserve-intended-contrast")
        self.assertEqual(value["basis_health"]["state"], "matching")
        self.assertFalse(value["comparability_established"])
        self.assertFalse(value["authority_granted"])
        result = harness.run(self.pod, "arithmetic", 2, "reviewed", impact_id="review-2")
        self.assertEqual(result["status"], "pass", result)
        self.assertEqual(result["impact"]["selected"]["record_sha256"], saved["record_sha256"])
        self.assertEqual(
            result["impact"]["selected"]["checks_to_rerun"][0]["check_id"], "arithmetic"
        )

    def test_stale_pins_and_nonadjacent_pairs_cannot_be_written(self):
        bad = self.payload()
        bad["against"]["diff_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            harness.record_impact(self.pod, "arithmetic", 2, bad)
        self.assertFalse((self.pod / "harnesses/arithmetic/impacts").exists())
        with self.assertRaises(ValueError):
            harness.diff_revisions(self.pod, "arithmetic", 1, 1)
        bad = self.payload()
        bad["checks_to_rerun"][0]["revision"] = True
        with self.assertRaises(ValueError):
            harness.record_impact(self.pod, "arithmetic", 2, bad)

    def test_basis_drift_limits_reuse_without_blocking_exploration(self):
        self.record()
        self.evidence.write_text("Changed after assessment")
        result = harness.run(self.pod, "arithmetic", 2, "changed-basis", impact_id="review-2")
        self.assertEqual(result["status"], "pass", result)
        self.assertEqual(result["impact"]["reported_reuse"], "preserve-intended-contrast")
        self.assertEqual(result["impact"]["effective_reuse"], "unassessed")
        self.assertEqual(result["impact"]["basis_health"]["state"], "changed")
        self.evidence.unlink()
        self.assertEqual(
            harness.impact_view(self.pod, "arithmetic", 2, "review-2")["basis_health"]["state"],
            "missing",
        )

    def test_wrong_revision_selection_never_transfers_the_assessment(self):
        self.record()
        self.spec["title"] += " again"
        harness.revise(
            self.pod,
            "arithmetic",
            2,
            self.spec,
            self.project,
            reason="Another title",
            change=["operational"],
        )
        result = harness.run(self.pod, "arithmetic", 3, "wrong-target", impact_id="review-2")
        self.assertEqual(result["status"], "pass", result)
        self.assertEqual(result["impact"]["effective_reuse"], "unassessed")
        self.assertEqual(result["impact"]["basis_health"]["state"], "invalid")

    def test_corrections_preserve_records_and_cumulative_exposure(self):
        event = {
            "target": "fixture-evaluation",
            "actor": "fixture reviewer",
            "source": {"revision": 1, "file_id": "sample"},
            "kind": "targets",
            "use": "development",
            "observed_at": None,
            "stage": "After original output, before adaptation",
            "access_boundary": "procedural",
            "note": "Reported read; no enforced isolation",
        }
        self.record(exposure=[event])
        original = (self.pod / "harnesses/arithmetic/impacts/review-2.json").read_bytes()
        self.record(
            "correction",
            reuse="unassessed",
            supersedes="review-2",
            basis="The assertion requires more evidence",
        )
        value = harness.impact_view(self.pod, "arithmetic", 2, "correction")
        self.assertEqual(len(value["exposure_history"]), 1)
        self.assertEqual(value["exposure_history"][0]["events"][0]["observed_at"], None)
        self.assertEqual(
            value["exposure_history"][0]["events"][0]["source_sha256"],
            hashlib.sha256((self.project / "sample.json").read_bytes()).hexdigest(),
        )
        self.assertEqual(
            (self.pod / "harnesses/arithmetic/impacts/review-2.json").read_bytes(), original
        )
        old = harness.impact_view(self.pod, "arithmetic", 2, "review-2")
        self.assertEqual(old["effective_reuse"], "unassessed")
        self.assertEqual(old["reported_reuse"], "preserve-intended-contrast")
        self.assertTrue(
            any("correction" in c.get("reason", "") for c in old["basis_health"]["checks"])
        )
        with self.assertRaises(ValueError):
            self.record()

    def test_unknown_check_and_exposure_refs_cannot_be_written(self):
        bad = self.payload()
        bad["checks_to_rerun"][0]["check_id"] = "invented"
        with self.assertRaisesRegex(ValueError, "unknown planned check"):
            harness.record_impact(self.pod, "arithmetic", 2, bad)
        bad = self.payload()
        bad["evidence"][0]["path"] = "../escape"
        with self.assertRaises(ValueError):
            harness.record_impact(self.pod, "arithmetic", 2, bad)

    def test_symlinked_assessment_store_cannot_redirect_a_write(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.pod / "harnesses/arithmetic/impacts").symlink_to(outside, target_is_directory=True)
        with self.assertRaises((OSError, ValueError)):
            self.record()
        self.assertEqual(list(outside.iterdir()), [])

    def weighting_fixture(self, estimator, check_expression):
        self.weighting_spec = copy.deepcopy(self.spec)
        self.weighting_spec["id"] = "weighting"
        self.weighting_spec["science"].update(
            question="Exact equal-unit mean for two synthetic units",
            estimand="Mean of the two unit means",
            outcomes="Expected contrast 2",
        )
        (self.project / "sample.json").write_text("[[0,0],[4,4,4,4,4,4]]")
        task = (
            "import json,sys\nfrom pathlib import Path\n"
            "def estimate(x):\n    return " + estimator + "\n"
            'if __name__ == "__main__":\n'
            "    x=json.loads(Path(sys.argv[1]).read_text())\n"
            '    result={"value":estimate(x),"units":"fixture units"}\n'
            '    Path(sys.argv[2],"result.json").write_text(json.dumps(result))\n'
        )
        (self.project / "mean_task.py").write_text(task)
        check = (
            "import json,sys,math\nfrom pathlib import Path\nfrom mean_task import estimate\n"
            "observed=estimate(json.loads(Path(sys.argv[1]).read_text()))\n"
            "ok=" + check_expression + "\n"
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass" if ok else "fail",'
            '"summary":str(observed),"limitations":["Only this declared check was evaluated"]}))\n'
        )
        (self.project / "mean_check.py").write_text(check)
        harness.create(self.pod, self.weighting_spec, self.project)

    def weighting_revision(self):
        return harness.revise(
            self.pod,
            "weighting",
            1,
            self.weighting_spec,
            self.project,
            reason="Test the declared revision",
            change=["operational"],
        )

    def weighting_assessment(self, reuse, basis, run_ids):
        payload = self.payload()
        payload.update(
            against=harness.diff_revisions(self.pod, "weighting", 1, 2)["review_basis"],
            reuse=reuse,
            claim="Exact equal-unit contrast 2 for the supplied two units",
            basis=basis,
            effect=basis,
            checks_to_rerun=[],
            evidence=[],
        )
        for run_id in run_ids:
            relative = "runs/" + run_id + "/harness-receipt.json"
            payload["evidence"].append(
                {
                    "path": relative,
                    "sha256": hashlib.sha256((self.pod / relative).read_bytes()).hexdigest(),
                }
            )
        harness.record_impact(self.pod, "weighting", 2, payload)
        return harness.impact_view(self.pod, "weighting", 2, payload["id"])

    def test_formatting_case_keeps_value_with_distinct_output_bytes(self):
        self.weighting_fixture("sum(sum(g)/len(g) for g in x)/len(x)", "observed == 2")
        old = harness.run(self.pod, "weighting", 1, "format-old")
        path = self.project / "mean_task.py"
        path.write_text(
            path.read_text().replace(
                "json.dumps(result)", "json.dumps(result, indent=2, sort_keys=True)"
            )
        )
        self.weighting_revision()
        new = harness.run(self.pod, "weighting", 2, "format-new")
        before = (self.pod / "runs/format-old/outputs/result.json").read_bytes()
        after = (self.pod / "runs/format-new/outputs/result.json").read_bytes()
        self.assertNotEqual(before, after)
        self.assertEqual(json.loads(before), json.loads(after))
        self.assertEqual(json.loads(after)["value"], 2)
        self.assertEqual((old["status"], new["status"]), ("pass", "pass"))
        value = self.weighting_assessment(
            "preserve-intended-contrast",
            "Only formatting changed; parsed fields and independently expected value 2 agree in both actual runs.",
            ["format-old", "format-new"],
        )
        self.assertEqual(value["effective_reuse"], "preserve-intended-contrast")
        self.assertFalse(value["comparability_established"])

    def test_code_only_weighting_change_keeps_operational_class_without_validity(self):
        self.weighting_fixture("sum(sum(g)/len(g) for g in x)/len(x)", "math.isfinite(observed)")
        harness.run(self.pod, "weighting", 1, "unit-mean")
        path = self.project / "mean_task.py"
        path.write_text(
            path.read_text().replace(
                "sum(sum(g)/len(g) for g in x)/len(x)", "sum(map(sum,x))/sum(map(len,x))"
            )
        )
        self.weighting_revision()
        new = harness.run(self.pod, "weighting", 2, "row-mean")
        self.assertEqual(
            json.loads((self.pod / "runs/unit-mean/outputs/result.json").read_text())["value"], 2
        )
        self.assertEqual(
            json.loads((self.pod / "runs/row-mean/outputs/result.json").read_text())["value"], 3
        )
        self.assertEqual(new["status"], "pass")
        delta = harness.diff_revisions(self.pod, "weighting", 1, 2)
        self.assertEqual(delta["classes"], ["operational"])
        self.assertFalse(delta["comparability_established"])
        value = self.weighting_assessment(
            "unassessed",
            "Declared equal-unit target remains 2; code now yields pooled-row mean 3. Finite output does not test weighting.",
            ["unit-mean", "row-mean"],
        )
        self.assertEqual(value["effective_reuse"], "unassessed")

    def test_weakened_check_preserves_strict_failure_and_lost_coverage(self):
        self.weighting_fixture("sum(map(sum,x))/sum(map(len,x))", "abs(observed-2) <= 0.1")
        old = harness.run(self.pod, "weighting", 1, "strict")
        old_bytes = (self.pod / "runs/strict/harness-receipt.json").read_bytes()
        self.assertEqual(old["status"], "fail")
        self.assertEqual(old["execution"], "blocked")
        path = self.project / "mean_check.py"
        path.write_text(path.read_text().replace("<= 0.1", "<= 1"))
        self.weighting_revision()
        new = harness.run(self.pod, "weighting", 2, "weakened")
        self.assertEqual(new["status"], "pass")
        self.assertEqual(
            json.loads((self.pod / "runs/weakened/outputs/result.json").read_text())["value"], 3
        )
        value = self.weighting_assessment(
            "unassessed",
            "Tolerance 1 lost the old 0.1 check protection against the known error 1; the old check observed 3 but task never ran.",
            ["strict", "weakened"],
        )
        self.assertEqual(value["effective_reuse"], "unassessed")
        self.assertEqual((self.pod / "runs/strict/harness-receipt.json").read_bytes(), old_bytes)

    def test_target_access_is_recorded_as_development_despite_zero_error(self):
        spec = copy.deepcopy(self.spec)
        spec["id"] = "evaluation"
        spec["science"].update(
            question="Descriptive MAE on two synthetic evaluation IDs",
            estimand="Mean absolute prediction error",
            outcomes="Two supplied targets only",
        )
        (self.project / "sample.json").write_text("[0,10]")
        (self.pod / "locked-predictions.json").write_text("[5,5]")
        task = (
            "import json,sys\nfrom pathlib import Path\n"
            "targets=json.loads(Path(sys.argv[1]).read_text())\npredictions=[5,5]\n"
            "mae=sum(abs(a-b) for a,b in zip(predictions,targets))/len(targets)\n"
            'Path(sys.argv[2],"result.json").write_text(json.dumps({"predictions":predictions,"mae":mae}))\n'
        )
        (self.project / "mean_task.py").write_text(task)
        (self.project / "mean_check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass",'
            '"summary":"Fixture interface only","limitations":["No untouched-evaluation claim tested"]}))\n'
        )
        harness.create(self.pod, spec, self.project)
        harness.run(self.pod, "evaluation", 1, "locked-score")
        old_receipt = (self.pod / "runs/locked-score/harness-receipt.json").read_bytes()
        targets = json.loads((self.project / "sample.json").read_text())
        self.assertEqual(targets, [0, 10])
        (self.project / "mean_task.py").write_text(
            task.replace("predictions=[5,5]", "predictions=targets.copy()")
        )
        harness.revise(
            self.pod,
            "evaluation",
            1,
            spec,
            self.project,
            reason="Adapted using exposed targets; development only",
            change=["operational"],
        )
        harness.run(self.pod, "evaluation", 2, "adapted-score")
        self.assertEqual(
            json.loads((self.pod / "runs/locked-score/outputs/result.json").read_text())["mae"], 5
        )
        self.assertEqual(
            json.loads((self.pod / "runs/adapted-score/outputs/result.json").read_text())["mae"], 0
        )
        value = self.payload("target-access")
        value.update(
            against=harness.diff_revisions(self.pod, "evaluation", 1, 2)["review_basis"],
            reuse="new-exploratory-analysis",
            checks_to_rerun=[],
            evidence=[
                {"path": path, "sha256": hashlib.sha256((self.pod / path).read_bytes()).hexdigest()}
                for path in (
                    "locked-predictions.json",
                    "runs/locked-score/harness-receipt.json",
                    "runs/adapted-score/harness-receipt.json",
                )
            ],
            claim="Descriptive development MAE on the same two evaluation IDs",
            effect="The adapted predictions copy already inspected targets",
            basis="Locked [5,5] scored 5; target lookup scored 0 after target access. No unseen-test evidence.",
            exposure=[
                {
                    "target": "two-synthetic-ids",
                    "actor": "test fixture author",
                    "source": {"revision": 1, "file_id": "sample"},
                    "kind": "targets",
                    "use": "development",
                    "observed_at": None,
                    "stage": "After prediction lock and first score, before lookup adaptation",
                    "access_boundary": "procedural",
                    "note": "Actual test read of same-user accessible labels; no enforced isolation.",
                }
            ],
        )
        harness.record_impact(self.pod, "evaluation", 2, value)
        view = harness.impact_view(self.pod, "evaluation", 2, "target-access")
        self.assertEqual(view["effective_reuse"], "new-exploratory-analysis")
        self.assertFalse(view["comparability_established"])
        self.assertEqual(view["exposure_history"][0]["events"][0]["use"], "development")
        self.assertEqual(
            (self.pod / "runs/locked-score/harness-receipt.json").read_bytes(), old_receipt
        )

    def test_corrupt_optional_record_is_visible_but_is_not_a_new_execution_gate(self):
        self.record()
        path = self.pod / "harnesses/arithmetic/impacts/review-2.json"
        path.chmod(0o600)
        path.write_text("{}")
        result = harness.run(self.pod, "arithmetic", 2, "broken-review", impact_id="review-2")
        self.assertEqual(result["status"], "pass", result)
        self.assertEqual(result["impact"]["effective_reuse"], "unassessed")
        self.assertIn(result["impact"]["basis_health"]["state"], ("invalid", "changed"))

    def test_cli_saved_diff_record_and_selected_validation(self):
        command = [sys.executable, str(ROOT / "tools/pod_harness.py")]
        args = [str(self.pod), "--harness", "arithmetic"]
        result = subprocess.run(
            command + ["diff", *args, "--revision", "1", "--to-revision", "2"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        value = self.payload()
        self.assertEqual(value["against"], json.loads(result.stdout)["review_basis"])
        path = self.root / "impact.json"
        path.write_text(json.dumps(value))
        result = subprocess.run(
            command + ["impact", *args, "--revision", "2", "--file", str(path)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(
            command + ["validate", *args, "--revision", "2", "--impact", "review-2"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(
            json.loads(result.stdout)["impact"]["reported_reuse"], "preserve-intended-contrast"
        )


if __name__ == "__main__":
    unittest.main()
