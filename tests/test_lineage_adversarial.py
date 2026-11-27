"""Independent lineage counterexamples; disposable software evidence only."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod.registry import Store
from research_pods.research import ledger as research


class LineageAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lineage-adversarial-")
        self.addCleanup(self.temp.cleanup)
        self.pod = Path(self.temp.name).resolve()
        (self.pod / "pod.json").write_text("{}", encoding="utf-8")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.apply("direction", self.proposal)
        self.store = Store(self.pod)
        self.store.record(
            [
                {
                    "kind": "run",
                    "id": name,
                    "data": {"goal": "Original run question", "state": "planned"},
                }
                for name in ("run-a", "run-b")
            ]
        )
        self.measurement = self.pod / "measurement.txt"
        self.observation = self.pod / "observation.json"
        self.measurement.write_text(
            "Prespecified software comparison, version one.", encoding="utf-8"
        )
        self.observation.write_text(
            '{"criterion_met":false,"scope":"synthetic fixture"}', encoding="utf-8"
        )
        self.store.record(
            [
                {
                    "kind": "artifact",
                    "id": "measure-a",
                    "data": {"run_id": "run-a", "path": "measurement.txt"},
                },
                {
                    "kind": "artifact",
                    "id": "observe-a",
                    "data": {"run_id": "run-a", "path": "observation.json"},
                },
            ]
        )

    def apply(self, operation, payload):
        return research.apply(self.pod, operation, payload, research.load(self.pod)["revision"])[
            "record"
        ]

    def direction(self, **extra):
        return self.apply("direction", {**self.proposal, **extra})

    def source(
        self, *, direction_id="d1", role="measurement", artifact_id="measure-a", run_id="run-a"
    ):
        return self.apply(
            "source",
            {
                "direction_id": direction_id,
                "role": role,
                "author": "validator",
                "source": {"kind": "artifact", "artifact_id": artifact_id, "run_id": run_id},
            },
        )

    def file_source(self, path, *, direction_id="d1", role="measurement", digest=None, run_id=None):
        if digest is None:
            digest = hashlib.sha256((self.pod / path).read_bytes()).hexdigest()
        source = {"kind": "file", "path": path, "expected_sha256": digest}
        if run_id is not None:
            source["run_id"] = run_id
        return self.apply(
            "source",
            {"direction_id": direction_id, "role": role, "author": "validator", "source": source},
        )

    def finding(self, measurement, observation, **extra):
        return self.apply(
            "finding",
            {
                "direction_id": "d1",
                "author": "validator",
                "claim": "The recorded criterion was false.",
                "rival": "The fixture does not establish a real experimental effect.",
                "limits": "Software association only.",
                "status": "interpreted",
                "measurement_ids": [measurement],
                "observation_ids": [observation],
                "missing_inputs": [],
                **extra,
            },
        )

    def assert_rejected_unchanged(self, operation, payload):
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises((ValueError, OSError)):
            self.apply(operation, payload)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_child_of_legacy_keeps_parent_choice_and_run_historical(self):
        self.apply(
            "choose",
            {
                "direction_id": "d1",
                "option_id": "narrow",
                "author": "validator",
                "reason": "Inspect sensitivity.",
                "dissent": "No independent review claimed.",
            },
        )
        before = research.load(self.pod)
        registry, revision = self.store.entities()
        child = self.direction(
            question_key="revised-question", parent_direction_id="d1", relation="refinement"
        )
        after = research.view(self.pod)
        self.assertEqual(child["question_revision"], 1)
        self.assertEqual(after["directions"][0], before["directions"][0])
        self.assertNotIn("question_key", after["directions"][0])
        self.assertEqual(after["choices"], before["choices"])
        self.assertIsNone(after["choice"])
        self.assertEqual(self.store.entities(), (registry, revision))

    def test_invalid_parent_pairs_reject_atomically(self):
        for extra in (
            {"parent_direction_id": "d999", "relation": "branch"},
            {"parent_direction_id": "d2", "relation": "branch"},
            {"parent_direction_id": "d1"},
            {"relation": "reopening"},
        ):
            with self.subTest(extra=extra):
                self.assert_rejected_unchanged("direction", {**self.proposal, **extra})

    def test_same_key_concurrent_revision_has_one_winner(self):
        self.direction(question_key="question-a")
        payload = self.pod / "next-question.json"
        payload.write_text(
            json.dumps(
                {
                    **self.proposal,
                    "question_key": "question-a",
                    "parent_direction_id": "d2",
                    "relation": "refinement",
                }
            )
        )
        at = str(research.load(self.pod)["revision"])
        command = [
            sys.executable,
            str(ROOT / "tools/pod_research.py"),
            "direction",
            str(self.pod),
            "--file",
            str(payload),
            "--at",
            at,
        ]
        jobs = [
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(2)
        ]
        for job in jobs:
            job.communicate(timeout=15)
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1])
        linked = [
            item
            for item in research.load(self.pod)["directions"]
            if item.get("question_key") == "question-a"
        ]
        self.assertEqual([item["question_revision"] for item in linked], [1, 2])

    def test_wrong_registered_artifact_run_pair_rejects_atomically(self):
        self.assert_rejected_unchanged(
            "source",
            {
                "direction_id": "d1",
                "role": "observation",
                "author": "validator",
                "source": {"kind": "artifact", "artifact_id": "observe-a", "run_id": "run-b"},
            },
        )

    def test_secret_traversal_and_symlink_sources_reject_atomically(self):
        (self.pod / "linked.txt").symlink_to(self.measurement)
        (self.pod / "via").symlink_to(self.pod, target_is_directory=True)
        for path in (
            ".env",
            ".pod/dashboard.json",
            "credentials.json",
            "../outside.txt",
            str(self.measurement),
            "linked.txt",
            "via/measurement.txt",
        ):
            with self.subTest(path=path):
                self.assert_rejected_unchanged(
                    "source",
                    {
                        "direction_id": "d1",
                        "role": "measurement",
                        "author": "validator",
                        "source": {"kind": "file", "path": path, "expected_sha256": "0" * 64},
                    },
                )

    def test_finding_cannot_borrow_another_questions_links_silently(self):
        measurement = self.source()["id"]
        observation = self.source(role="observation", artifact_id="observe-a")["id"]
        self.direction(question_key="different", parent_direction_id="d1", relation="branch")
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.finding(measurement, observation, direction_id="d2")
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_finding_roles_cannot_be_interchanged(self):
        measurement = self.source()["id"]
        observation = self.source(role="observation", artifact_id="observe-a")["id"]
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.finding(observation, measurement)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_unresolved_finding_preserves_explicit_missing_observation(self):
        measurement = self.source()["id"]
        finding = self.finding(
            measurement,
            "unused",
            status="unresolved",
            observation_ids=[],
            missing_inputs=[{"role": "observation", "reason": "No observation acquired."}],
        )
        self.assertEqual(finding["status"], "unresolved")
        self.assertEqual(finding["observation_ids"], [])
        self.assertEqual(finding["missing_inputs"][0]["reason"], "No observation acquired.")

    def test_interpreted_finding_cannot_omit_observation(self):
        measurement = self.source()["id"]
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.finding(measurement, "unused", observation_ids=[])
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_correction_appends_without_replacing_original_finding(self):
        measurement = self.source()["id"]
        observation = self.source(role="observation", artifact_id="observe-a")["id"]
        original = self.finding(measurement, observation)
        corrected = self.finding(
            measurement,
            observation,
            supersedes=original["id"],
            claim="Only the synthetic fixture criterion was false.",
        )
        findings = research.load(self.pod)["findings"]
        self.assertEqual(findings, [original, corrected])
        self.assertEqual(corrected["supersedes"], original["id"])

    def test_current_byte_change_does_not_repin_historical_source(self):
        original = self.file_source("measurement.txt")
        before = (self.pod / "RESEARCH.json").read_bytes()
        self.measurement.write_text("A different contract at the same path.")
        view = research.view(self.pod)
        self.assertEqual(view["sources"][0], original)
        self.assertEqual(view["source_health"][original["id"]]["state"], "changed")
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_registered_seal_is_preserved_if_file_changes_before_attachment(self):
        original_digest = hashlib.sha256(self.measurement.read_bytes()).hexdigest()
        self.measurement.write_text("A replacement contract before this association.")
        linked = self.source()
        self.assertEqual(linked["source"]["expected_sha256"], original_digest)
        self.assertEqual(research.view(self.pod)["source_health"][linked["id"]]["state"], "changed")

    def test_artifact_and_file_links_to_same_source_are_visible_as_shared(self):
        first = self.source(role="observation", artifact_id="observe-a")
        self.direction(question_key="second-question", parent_direction_id="d1", relation="branch")
        second = self.file_source("observation.json", direction_id="d2", role="observation")
        health = research.view(self.pod)["source_health"]
        self.assertIn("d2", health[first["id"]]["shared_with"])
        self.assertIn("d1", health[second["id"]]["shared_with"])

    def test_unpinned_planned_artifact_is_not_retroactively_pinned(self):
        self.store.record(
            {
                "kind": "artifact",
                "id": "planned-observation",
                "data": {"run_id": "run-a", "path": "future-observation.json", "state": "planned"},
            }
        )
        original = self.source(role="observation", artifact_id="planned-observation")
        self.assertIsNone(original["source"]["expected_sha256"])
        self.assertEqual(
            research.view(self.pod)["source_health"][original["id"]]["state"], "missing"
        )
        (self.pod / "future-observation.json").write_text('{"criterion_met":false}')
        self.store.record(
            {"kind": "artifact", "id": "planned-observation", "data": {"state": "complete"}}
        )
        later = research.view(self.pod)
        self.assertEqual(later["sources"][0], original)
        self.assertNotEqual(later["source_health"][original["id"]]["state"], "matching")

    def test_cached_source_hash_does_not_bypass_symlink_recheck(self):
        linked = self.file_source("measurement.txt")
        self.assertEqual(
            research.view(self.pod)["source_health"][linked["id"]]["state"], "matching"
        )
        outside = self.pod / "different-file.txt"
        outside.write_text("Substitute content.")
        self.measurement.unlink()
        self.measurement.symlink_to(outside)
        health = research.view(self.pod)["source_health"][linked["id"]]
        self.assertNotEqual(health["state"], "matching")
        self.assertTrue(health["limitations"])

    def test_changed_contract_limits_finding_without_rewriting_authored_claim(self):
        measurement = self.source()["id"]
        observation = self.source(role="observation", artifact_id="observe-a")["id"]
        original = self.finding(measurement, observation)
        self.measurement.write_text("Criterion changed after interpretation.")
        view = research.view(self.pod)
        self.assertEqual(view["findings"][0], original)
        self.assertEqual(view["finding_health"][original["id"]]["state"], "limited")
        self.assertTrue(view["finding_health"][original["id"]]["limitations"])

    def test_real_replay_association_is_retrospective_despite_old_file_mtime(self):
        command = [
            sys.executable,
            str(ROOT / "tools/pod_dashboard.py"),
            "run",
            str(self.pod),
            "--id",
            "actual-replay",
            "--goal",
            "Compute the authored context comparison",
            "--",
            sys.executable,
            str(ROOT / "examples/replay.py"),
            "workflow",
        ]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads((self.pod / "runs/actual-replay/runner.log").read_text())
        self.assertFalse(output["workflow"]["criterion_met"])
        os.utime(self.measurement, (946684800, 946684800))
        linked = self.file_source("measurement.txt", run_id="actual-replay")
        health = research.view(self.pod)["source_health"][linked["id"]]
        self.assertEqual(health["timing"], "after_run")
        self.assertEqual(health["receipt"]["state"], "complete")
        receipt_path = self.pod / "runs/actual-replay/runner-receipt.json"
        receipt = json.loads(receipt_path.read_text())
        receipt["run_id"] = "run-b"
        receipt_path.write_text(json.dumps(receipt))
        self.assertEqual(
            research.view(self.pod)["source_health"][linked["id"]]["timing"], "unknown"
        )

    def test_replacement_receipt_cannot_reclassify_a_retrospective_link(self):
        command = [
            sys.executable,
            str(ROOT / "tools/pod_dashboard.py"),
            "run",
            str(self.pod),
            "--id",
            "actual-replay",
            "--goal",
            "Compute the authored context comparison",
            "--",
            sys.executable,
            str(ROOT / "examples/replay.py"),
            "workflow",
        ]
        subprocess.run(command, capture_output=True, text=True, check=True, timeout=30)
        linked = self.file_source("measurement.txt", run_id="actual-replay")
        before = research.view(self.pod)["source_health"][linked["id"]]
        self.assertEqual(before["timing"], "after_run")
        path = self.pod / "runs/actual-replay/runner-receipt.json"
        receipt = json.loads(path.read_text())
        attached = datetime.fromisoformat(linked["recorded_at"])
        receipt["started_at"] = (attached + timedelta(milliseconds=1)).isoformat()
        receipt["finished_at"] = (attached + timedelta(milliseconds=2)).isoformat()
        path.write_text(json.dumps(receipt))
        self.store.record(
            {
                "kind": "artifact",
                "id": "replacement-receipt",
                "data": {
                    "run_id": "actual-replay",
                    "path": "runs/actual-replay/runner-receipt.json",
                },
            }
        )
        # The substituted dates are past by inspection; rejecting future dates alone is insufficient.
        time.sleep(0.02)
        after = research.view(self.pod)["source_health"][linked["id"]]
        self.assertNotEqual(after["timing"], "before_run")
        self.assertTrue(after["limitations"])

    def test_beta7_ledger_loads_without_migration_write(self):
        before = (self.pod / "RESEARCH.json").read_bytes()
        state = research.load(self.pod)
        research.view(self.pod)
        self.assertNotIn("question_key", state["directions"][0])
        self.assertNotIn("question_revision", state["directions"][0])
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
