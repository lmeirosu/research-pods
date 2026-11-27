"""Independent revision, evidence and reuse probes; no semantic judge or acquisition."""

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods import harness


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class HarnessImpactAdversarialTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="impact-adverse-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.pod, self.project = self.root / "pod", self.root / "project"
        self.pod.mkdir()
        self.project.mkdir()
        (self.pod / "pod.json").write_text('{"schema_version":1,"agents":[]}')
        (self.project / "data.json").write_text('{"A":[0,0],"B":[4,4,4,4,4,4]}')
        self.write_task()
        (self.project / "check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            'ok=len(x["A"])==2 and sum(x["A"])==0 and len(x["B"])==6 and sum(x["B"])==24\n'
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass" if ok else "fail",'
            '"summary":"Exact constructed input counts and totals",'
            '"limitations":["This input check does not validate the estimator"]}))\n'
        )
        self.spec = {
            "schema_version": 1,
            "id": "units",
            "title": "Independent descriptive fixture",
            "science": dict.fromkeys(
                harness.SCIENCE_FIELDS, "Constructed records only; no population inference."
            ),
            "files": [
                {"id": name, "path": name + suffix, "kind": kind}
                for name, suffix, kind in [
                    ("task", ".py", "code"),
                    ("check", ".py", "code"),
                    ("data", ".json", "data"),
                ]
            ],
            "command": {"script": "task", "args": ["{file:data}", "{output}"]},
            "checks": [
                {
                    "id": "fixture",
                    "script": "check",
                    "args": ["{file:data}", "{output}"],
                    "required": True,
                    "scope": "Check the supplied input counts and totals only",
                }
            ],
            "environment": "Current interpreter and standard library.",
            "authority": "Authorized disposable local tests; no network or acquisition.",
            "limitations": [
                "Passing this software fixture does not establish scientific validity."
            ],
        }
        self.spec["science"]["unit"] = "Each of the two independent units has equal weight."
        self.spec["science"]["estimand"] = (
            "Mean of the two unit means; the exact fixture answer is 2."
        )

    def write_task(self, pooled=False, pretty=False):
        estimate = (
            "sum(sum(v) for v in x.values())/sum(len(v) for v in x.values())"
            if pooled
            else "sum(sum(v)/len(v) for v in x.values())/len(x)"
        )
        (self.project / "task.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            f'result={{"estimate":{estimate},"units":"fixture response units"}}\n'
            f'Path(sys.argv[2],"result.json").write_text(json.dumps(result,indent={2 if pretty else None!r}))\n'
        )

    def write_tolerance_check(self, tolerance):
        (self.project / "check.py").write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "x=json.loads(Path(sys.argv[1]).read_text())\n"
            "observed=sum(sum(v) for v in x.values())/sum(len(v) for v in x.values())\n"
            f"ok=abs(observed-2)<={tolerance!r}\n"
            'Path(sys.argv[2],"check.json").write_text(json.dumps({"status":"pass" if ok else "fail",'
            f'"summary":"Pooled estimate compared with independently expected 2; tolerance {tolerance}",'
            '"limitations":["A relaxed bound does not repair the wrong quantity"]}))\n'
        )

    def create(self, spec=None):
        return harness.create(self.pod, spec or self.spec, self.project)

    def revise(self, previous=1, spec=None):
        candidate = spec or self.spec
        delta = harness.diff(self.pod, candidate["id"], previous, candidate, self.project)
        return harness.revise(
            self.pod,
            candidate["id"],
            previous,
            candidate,
            self.project,
            reason="Explicit fixture change",
            change=delta["classes"],
        )

    def pair(self):
        self.create()
        self.write_task(pretty=True)
        self.revise()

    def payload(self, ident="review", revision=2, reuse="preserve-intended-contrast", **changes):
        result = {
            "id": ident,
            "author": "Independent validator fixture",
            "against": harness.diff_revisions(self.pod, "units", revision - 1, revision)[
                "review_basis"
            ],
            "claim": "The equal-unit descriptive contrast named in the saved science contract.",
            "effect": "Representation-only fixture change; numerical meaning retained for this named use.",
            "reuse": reuse,
            "basis": "Two unit means 0 and 4 average to 2; no new execution is claimed by this note.",
            "checks_to_rerun": [],
            "evidence": [],
            "exposure": [],
            "limitations": ["Authored reasoning and matching bytes do not certify science."],
            "supersedes": None,
        }
        result.update(changes)
        return result

    def record(self, payload, revision=2):
        return harness.record_impact(self.pod, "units", revision, payload)

    def view(self, revision=2, ident=None):
        return harness.impact_view(self.pod, "units", revision, impact_id=ident)

    def assert_unassessed(self, view):
        self.assertEqual(view["effective_reuse"], "unassessed", view)
        self.assertFalse(view["comparability_established"])
        self.assertFalse(view["authority_granted"])

    def exposure(self, target="evaluation-set", source=True):
        return {
            "target": target,
            "actor": "fixture analyst",
            "source": {"revision": 1, "file_id": "data"} if source else None,
            "kind": "targets",
            "use": "development",
            "observed_at": None,
            "stage": "Reported access before adaptation; exact observation time unknown",
            "access_boundary": "procedural",
            "note": "Constructed report of same-user target access, not enforced isolation.",
        }

    def test_legacy_and_unselected_records_do_not_grant_reuse_or_block_execution(self):
        self.create()
        original = (self.pod / "harnesses/units/v000001/manifest.json").read_bytes()
        self.assert_unassessed(self.view(1))
        first = harness.run(self.pod, "units", 1, "legacy")
        self.assertEqual(first["execution"], "complete", first)
        self.assert_unassessed(first["impact"])
        self.write_task(pretty=True)
        self.revise()
        self.record(self.payload())
        available = self.view()
        self.assertEqual([r["id"] for r in available["available_assessments"]], ["review"])
        self.assertIsNone(available["selected"])
        self.assert_unassessed(available)
        second = harness.run(self.pod, "units", 2, "unselected")
        self.assertEqual(second["execution"], "complete", second)
        self.assert_unassessed(second["impact"])
        for run in ["legacy", "unselected"]:
            value = json.loads((self.pod / f"runs/{run}/outputs/result.json").read_text())
            self.assertEqual(value["estimate"], 2)
        self.assertEqual(
            (self.pod / "harnesses/units/v000001/manifest.json").read_bytes(), original
        )

    def test_explicit_unknown_is_not_upgraded_by_successful_execution(self):
        self.pair()
        self.record(
            self.payload(
                reuse="unassessed",
                effect="Scientific effect has not been inspected.",
                basis="Open assumption; this local probe does not establish reuse.",
            )
        )
        value = harness.run(self.pod, "units", 2, "unknown-impact", impact_id="review")
        self.assertEqual(value["status"], "pass", value)
        self.assertEqual(value["execution"], "complete")
        self.assertEqual(value["impact"]["reported_reuse"], "unassessed")
        self.assert_unassessed(value["impact"])

    def test_wrong_revision_pair_or_basis_cannot_be_applied(self):
        self.pair()
        original = self.payload()
        self.record(original)
        for field in ["from_manifest_sha256", "to_manifest_sha256", "diff_sha256"]:
            bad = copy.deepcopy(original)
            bad["id"] = "wrong-" + field.replace("_", "-")
            bad["against"][field] = "0" * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.record(bad)
        candidate = copy.deepcopy(self.spec)
        candidate["checks"][0]["scope"] = "Reworded scope must have a distinct revision identity."
        self.revise(2, candidate)
        stale = copy.deepcopy(original)
        stale["id"] = "stale-pair"
        with self.assertRaises(ValueError):
            self.record(stale, 3)
        self.assert_unassessed(self.view(3, "review"))
        for start, end in [(1, 1), (1, 3), (3, 2)]:
            with self.subTest(pair=(start, end)), self.assertRaises(ValueError):
                harness.diff_revisions(self.pod, "units", start, end)

    def test_other_harness_and_changed_live_candidate_do_not_inherit_review(self):
        self.pair()
        review = self.payload()
        saved_diff = harness.diff_revisions(self.pod, "units", 1, 2)
        self.record(review)
        other = copy.deepcopy(self.spec)
        other["id"] = "other"
        self.create(other)
        other["title"] = "A different saved revision pair"
        self.revise(1, other)
        with self.assertRaises(ValueError):
            harness.record_impact(self.pod, "other", 2, review)
        self.write_task(pooled=True)
        self.assertEqual(harness.diff_revisions(self.pod, "units", 1, 2), saved_diff)
        attempted = harness.run(self.pod, "units", 2, "changed-candidate", impact_id="review")
        self.assertEqual(attempted["status"], "fail", attempted)
        self.assertEqual(attempted["execution"], "blocked")

    def test_changed_or_missing_evidence_downgrades_without_repinning(self):
        self.pair()
        evidence = self.pod / "reasoning.txt"
        evidence.write_text("Observed representation-only comparison of the declared fixture.")
        expected = sha(evidence)
        review = self.payload(evidence=[{"path": "reasoning.txt", "sha256": expected}])
        self.record(review)
        healthy = self.view(ident="review")
        self.assertEqual(healthy["effective_reuse"], "preserve-intended-contrast")
        evidence.write_text("Changed basis: the comparison no longer supports the same claim.")
        changed = self.view(ident="review")
        self.assertEqual(changed["reported_reuse"], "preserve-intended-contrast")
        self.assert_unassessed(changed)
        self.assertEqual(changed["basis_health"]["state"], "changed")
        self.assertIn(expected, json.dumps(changed["selected"]))
        evidence.unlink()
        missing = self.view(ident="review")
        self.assert_unassessed(missing)
        self.assertEqual(missing["basis_health"]["state"], "missing")
        value = harness.run(self.pod, "units", 2, "missing-basis", impact_id="review")
        self.assertEqual(value["execution"], "complete", value)
        self.assert_unassessed(value["impact"])

    def test_check_plan_binds_actual_endpoint_checks_without_claiming_execution(self):
        self.pair()
        self.record(self.payload(checks_to_rerun=[{"revision": 2, "check_id": "fixture"}]))
        self.assertFalse((self.pod / "runs").exists())
        for ref in [{"revision": 2, "check_id": "absent"}, {"revision": 9, "check_id": "fixture"}]:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.record(self.payload("bad-check", checks_to_rerun=[ref]))
        self.assertFalse((self.pod / "runs").exists())

    def test_code_only_quantity_change_passes_weak_check_but_does_not_establish_comparability(self):
        self.create()
        first = harness.run(self.pod, "units", 1, "equal")
        self.assertEqual(first["status"], "pass", first)
        self.write_task(pooled=True)
        self.revise()
        delta = harness.diff_revisions(self.pod, "units", 1, 2)
        self.assertIn("operational", delta["classes"])
        self.assertFalse(delta["comparability_established"])
        self.assertEqual(
            harness.load(self.pod, "units", 1)["science_sha256"],
            harness.load(self.pod, "units", 2)["science_sha256"],
        )
        self.record(
            self.payload(
                reuse="unassessed",
                effect="Pooling changes unit weighting.",
                basis="Independent unit mean is 2; row mean is 24/8=3.",
            )
        )
        second = harness.run(self.pod, "units", 2, "pooled", impact_id="review")
        self.assertEqual(second["status"], "pass", second)
        self.assert_unassessed(second["impact"])
        self.assertEqual(
            json.loads((self.pod / "runs/equal/outputs/result.json").read_text())["estimate"], 2
        )
        self.assertEqual(
            json.loads((self.pod / "runs/pooled/outputs/result.json").read_text())["estimate"], 3
        )

    def test_weaker_check_and_changed_scope_preserve_original_failure(self):
        self.write_task(pooled=True)
        self.write_tolerance_check(0.1)
        self.spec["checks"][0]["scope"] = (
            "Reject error greater than 0.1 against equal-unit expectation 2."
        )
        self.create()
        strict = harness.run(self.pod, "units", 1, "strict")
        self.assertEqual(strict["status"], "fail", strict)
        self.assertEqual(strict["execution"], "blocked")
        old_path = self.pod / "runs/strict/harness-receipt.json"
        old_bytes, old_sha = old_path.read_bytes(), sha(old_path)
        self.write_tolerance_check(1.0)
        revised = copy.deepcopy(self.spec)
        revised["checks"][0]["scope"] = (
            "Allow error up to 1; does not reject this known wrong quantity."
        )
        self.revise(spec=revised)
        record = self.payload(
            reuse="unassessed",
            effect="Changed tolerance and scope lost the correct rejection.",
            basis="Error abs(3-2)=1 fails 0.1 but passes 1.",
            checks_to_rerun=[{"revision": 1, "check_id": "fixture"}],
            evidence=[{"path": "runs/strict/harness-receipt.json", "sha256": old_sha}],
        )
        self.record(record)
        weak = harness.run(self.pod, "units", 2, "weak", impact_id="review")
        self.assertEqual(weak["status"], "pass", weak)
        self.assert_unassessed(weak["impact"])
        self.assertEqual(old_path.read_bytes(), old_bytes)
        self.assertEqual(strict["checks"][0]["status"], "fail")
        self.assertEqual(weak["checks"][0]["status"], "pass")
        revised["checks"][0]["required"] = False
        self.revise(2, revised)
        self.assert_unassessed(self.view(3, "review"))

    def test_cumulative_exposure_survives_supersession_and_revision_changes(self):
        self.pair()
        self.record(
            self.payload("access", reuse="new-exploratory-analysis", exposure=[self.exposure()])
        )
        initial = harness.run(self.pod, "units", 2, "before-correction", impact_id="access")
        receipt = self.pod / "runs/before-correction/harness-receipt.json"
        original = receipt.read_bytes()
        self.record(self.payload("corrected", reuse="unassessed", supersedes="access", exposure=[]))
        revised = copy.deepcopy(self.spec)
        revised["title"] = "Later revision with different exposure label"
        self.revise(2, revised)
        self.record(
            self.payload(
                "later",
                revision=3,
                reuse="new-exploratory-analysis",
                exposure=[self.exposure("different-authored-target", source=False)],
            ),
            3,
        )
        current = self.view(3, "later")
        entries = {item["record_id"]: item for item in current["exposure_history"]}
        self.assertIn("access", entries)
        self.assertIn("later", entries)
        event = entries["access"]["events"][0]
        self.assertEqual(event["target"], "evaluation-set")
        self.assertEqual(event["use"], "development")
        self.assertIsNone(event["observed_at"])
        self.assertEqual(event["access_boundary"], "procedural")
        self.assertEqual(entries["later"]["events"][0]["target"], "different-authored-target")
        self.assertEqual(receipt.read_bytes(), original)
        self.assertNotIn("later", {e["record_id"] for e in initial["impact"]["exposure_history"]})
        self.assertFalse(current["comparability_established"])

    def test_missing_or_corrupt_selected_record_is_unassessed_without_new_run_gate(self):
        self.pair()
        self.record(self.payload())
        path = self.pod / "harnesses/units/impacts/review.json"
        path.chmod(0o600)
        path.write_text("{broken stored record")
        for name in ["review", "not-recorded"]:
            with self.subTest(selection=name):
                value = harness.run(self.pod, "units", 2, "selection-" + name, impact_id=name)
                self.assertEqual(value["execution"], "complete", value)
                self.assert_unassessed(value["impact"])
                self.assertTrue(value["impact"]["limitations"])

    def test_explicit_selection_of_superseded_judgment_exposes_direct_correction(self):
        self.pair()
        self.record(self.payload("prior"))
        prior_path = self.pod / "harnesses/units/impacts/prior.json"
        prior_bytes = prior_path.read_bytes()
        self.record(
            self.payload(
                "correction",
                reuse="new-exploratory-analysis",
                supersedes="prior",
                effect="Correction narrows reuse to an exploratory comparison.",
            )
        )
        old = self.view(ident="prior")
        self.assertEqual(old["reported_reuse"], "preserve-intended-contrast")
        self.assert_unassessed(old)
        self.assertIn("correction", json.dumps(old["basis_health"]))
        new = self.view(ident="correction")
        self.assertEqual(new["reported_reuse"], "new-exploratory-analysis")
        self.assertEqual(new["effective_reuse"], "new-exploratory-analysis")
        self.assertFalse(new["comparability_established"])
        self.assertEqual(prior_path.read_bytes(), prior_bytes)

    def test_exposure_bound_rejects_overflow_without_silent_truncation(self):
        self.pair()
        events = [self.exposure(f"target-{i}", source=False) for i in range(16)]
        self.record(self.payload("bounded", exposure=events))
        with self.assertRaises(ValueError):
            self.record(
                self.payload(
                    "overflow", exposure=events + [self.exposure("target-16", source=False)]
                )
            )
        view = self.view(ident="bounded")
        entries = {item["record_id"]: item for item in view["exposure_history"]}
        self.assertEqual(len(entries["bounded"]["events"]), 16)
        self.assertNotIn("overflow", entries)


class ImpactExampleOutputBoundaryTests(unittest.TestCase):
    """Only the entry-point output policy; scientific probes are mocked explicitly."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="impact-output-boundary-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        path = ROOT / "examples/harness-impact/run.py"
        spec = importlib.util.spec_from_file_location("_impact_output_boundary", path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        for name, value in [
            ("ROOT", self.checkout),
            ("source_pins", mock.Mock(return_value={})),
            ("mean_probe", mock.Mock(return_value={"scope": "mocked boundary test"})),
            ("exposure_probe", mock.Mock(return_value={"scope": "mocked boundary test"})),
        ]:
            patcher = mock.patch.object(self.module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def invoke(self, destination):
        args = [
            "impact-example",
            "--author",
            "Output boundary fixture",
            "--output",
            str(destination),
        ]
        with (
            mock.patch.object(sys, "argv", args),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            return self.module.main()

    def assert_rejected(self, destination):
        self.module.mean_probe.reset_mock()
        self.module.exposure_probe.reset_mock()
        with self.assertRaises((SystemExit, OSError, ValueError)) as caught:
            self.invoke(destination)
        if isinstance(caught.exception, SystemExit):
            self.assertNotEqual(caught.exception.code, 0)
        self.module.mean_probe.assert_not_called()
        self.module.exposure_probe.assert_not_called()

    def test_default_verification_descendant_and_new_external_output_are_allowed(self):
        for path in [
            self.checkout / ".verification/20261127T000000.000001Z/impact-workflow",
            self.root / "external-probe",
        ]:
            with self.subTest(path=path):
                self.assertEqual(self.invoke(path), 0)
                self.assertEqual(
                    json.loads((path / "summary.json").read_text())["status"], "completed"
                )

    def test_source_reserved_root_and_existing_output_are_rejected(self):
        for path in [
            self.checkout / "src/new-evidence",
            self.checkout / ".verification-other/new-evidence",
            self.checkout / ".verification",
        ]:
            with self.subTest(path=path):
                self.assert_rejected(path)
                self.assertFalse(path.exists())
        for path in [
            self.checkout / ".verification/stamp/impact-workflow",
            self.root / "existing-output",
        ]:
            path.mkdir(parents=True)
            sentinel = path / "original.txt"
            sentinel.write_text("Preserve the previous attempt.")
            with self.subTest(path=path):
                self.assert_rejected(path)
                self.assertEqual(sentinel.read_text(), "Preserve the previous attempt.")
                self.assertEqual(list(path.iterdir()), [sentinel])

    def test_symlinked_verification_root_or_child_cannot_escape_reservation(self):
        outside = self.root / "outside"
        outside.mkdir()
        reservation = self.checkout / ".verification"
        reservation.symlink_to(outside, target_is_directory=True)
        self.assert_rejected(reservation / "root-escape/impact-workflow")
        self.assertFalse((outside / "root-escape").exists())
        reservation.unlink()
        reservation.mkdir()
        (reservation / "jump").symlink_to(outside, target_is_directory=True)
        self.assert_rejected(reservation / "jump/child-escape")
        self.assertFalse((outside / "child-escape").exists())


if __name__ == "__main__":
    unittest.main()
