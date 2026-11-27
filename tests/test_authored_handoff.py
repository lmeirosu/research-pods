"""Executed authored handoff: wrong, corrected and amended values with a pending peer."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/consequential-handoff"
PEER = "Peer slot in authored fixture"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


class AuthoredHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="authored-handoff-")
        cls.attempt = Path(cls.temp.name).resolve() / "attempt"
        cls.completed = subprocess.run(
            [sys.executable, "-B", str(EXAMPLE / "replay.py"), "--output", str(cls.attempt)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        cls.pod = cls.attempt / "pod"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.assertEqual(
            self.completed.returncode, 0, self.completed.stdout + self.completed.stderr
        )

    def manifest(self, closure):
        return load(self.pod / "closures" / closure / "manifest.json")

    def test_three_values_use_distinct_revisions_runs_and_sources(self):
        values = {}
        for run_id, revision in (("initial", 1), ("corrected", 2), ("amended", 3)):
            receipt = load(self.pod / "runs" / run_id / "harness-receipt.json")
            result = load(self.pod / "runs" / run_id / "outputs/result.json")
            self.assertEqual(
                (receipt["status"], receipt["execution"], receipt["harness"]["revision"]),
                ("pass", "complete", revision),
            )
            self.assertEqual(
                result["input_sha256"], digest(self.pod / "runs" / run_id / "work/data.json")
            )
            values[run_id] = (
                result["value"],
                result["meets_stipulated_threshold"],
                result["source_version"],
            )
        self.assertEqual(
            values,
            {
                "initial": (0.5, True, "s1"),
                "corrected": (3.5, False, "s1"),
                "amended": (1.5, True, "s2"),
            },
        )
        self.assertEqual(
            (self.pod / "runs/corrected/work/candidate.py").read_bytes(),
            (self.pod / "runs/amended/work/candidate.py").read_bytes(),
        )
        self.assertNotEqual(
            digest(self.pod / "runs/corrected/work/data.json"),
            digest(self.pod / "runs/amended/work/data.json"),
        )
        self.assertEqual(load(self.pod / "runs/amended/work/data.json")["targets"], [4, 7])

    def test_seeded_quantity_and_n_minus_one_fail_the_executed_known_answer_check(self):
        for folder, observed in (("initial-quantity-check", 0.5), ("challenge-n-minus-1", 7.0)):
            with self.subTest(folder=folder):
                self.assertEqual(load(self.pod / folder / "check.json")["status"], "fail")
                answers = load(self.pod / folder / "observations.json")["known_answers"]
                self.assertEqual((answers[0]["expected"], answers[0]["actual"]), (3.5, observed))
        self.assertEqual(
            load(self.pod / "runs/initial/checks/structure/check.json")["status"], "pass"
        )
        self.assertEqual(
            load(self.pod / "runs/corrected/checks/structure/check.json")["status"], "pass"
        )
        self.assertIn(
            b"/ (len(errors) - 1)", (self.pod / "challenge-n-minus-1/candidate.py").read_bytes()
        )
        self.assertEqual(
            (self.pod / "initial-quantity-check/candidate.py").read_bytes(),
            (self.pod / "runs/initial/work/candidate.py").read_bytes(),
        )

    def test_peer_response_stays_pending_in_both_sealed_snapshots(self):
        for closure in ("incomplete-01", "amendment-01"):
            with self.subTest(closure=closure):
                manifest = self.manifest(closure)
                self.assertEqual(manifest["completion"], "incomplete")
                peer = [
                    item for item in manifest["payload"]["contributions"] if item["owner"] == PEER
                ]
                self.assertEqual(
                    [(item["state"], item["artifact_ids"]) for item in peer], [("pending", [])]
                )
                received = {
                    artifact
                    for item in manifest["payload"]["contributions"]
                    if item["state"] == "received"
                    for artifact in item["artifact_ids"]
                }
                self.assertFalse(
                    received
                    & {"check-corrected", "challenge-check", "result-corrected", "result-amended"}
                )
        summary = load(self.attempt / "summary.json")
        self.assertEqual(
            (summary["peer_response"], summary["completion"]), ("pending", "incomplete")
        )

    def test_amendment_follows_capture_and_preserves_predecessor_bytes(self):
        original = self.manifest("incomplete-01")
        amendment = self.manifest("amendment-01")
        saved = load(self.attempt / "incomplete-snapshot.json")
        self.assertEqual(
            digest(self.pod / "closures/incomplete-01/manifest.json"), saved["manifest_sha256"]
        )
        self.assertEqual(amendment["amendment"]["id"], "incomplete-01")
        self.assertEqual(amendment["amendment"]["manifest_sha256"], saved["manifest_sha256"])
        started = load(self.pod / "runs/amended/runner-receipt.json")["started_at"]
        self.assertLess(original["captured_at"], started)
        original_ids = {item["artifact_id"] for item in original["artifacts"]}
        self.assertFalse(original_ids & {"source-s2", "result-amended", "source-amendment-note"})
        self.assertTrue(
            {"result-initial", "quantity-check-initial", "result-corrected", "challenge-check"}
            <= original_ids
        )
        for manifest in (original, amendment):
            for item in manifest["artifacts"]:
                self.assertEqual(
                    digest(self.pod / item["path"]), item["expected_sha256"], item["path"]
                )
        pending = [
            item
            for item in original["payload"]["contributions"]
            if item["artifact_ids"] == ["pending-source-note"]
        ]
        self.assertEqual([item["state"] for item in pending], ["pending"])

    def test_replay_pins_only_declared_inputs_and_no_historical_notes(self):
        sources = load(self.attempt / "replay-provenance.json")["sources"]
        local = {name.rsplit("/", 1)[1] for name in sources if name.startswith("examples/")}
        self.assertEqual(
            local,
            {
                "candidate.py",
                "check.py",
                "quantity_check.py",
                "data.json",
                "MEASUREMENT.md",
                "EXPLANATION.md",
                "run.py",
                "stages.py",
                "replay.py",
            },
        )
        self.assertTrue(load(self.attempt / "replay-receipt.json")["source_pins_unchanged"])
        self.assertFalse((EXAMPLE / "contributions.json").exists())
        for name in ("run.py", "stages.py", "replay.py"):
            text = (EXAMPLE / name).read_text()
            self.assertNotIn("contributions.json", text)
            self.assertNotIn("recorded", text)

    def test_late_source_before_incomplete_capture_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="handoff-order-") as temporary:
            attempt = Path(temporary).resolve() / "attempt"
            program = (
                "import sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\n"
                "from run import prepare\nfrom stages import repair, amend_data\n"
                "attempt = Path(sys.argv[2])\nattempt.mkdir()\nprepare(attempt)\nrepair(attempt)\n"
                "try:\n    amend_data(attempt)\nexcept AssertionError as exc:\n    print(exc)\n    raise SystemExit(3)\n"
            )
            completed = subprocess.run(
                [sys.executable, "-B", "-c", program, str(EXAMPLE), str(attempt)],
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(completed.returncode, 3, completed.stdout + completed.stderr)
            self.assertIn("incomplete snapshot must precede late data", completed.stdout)
            self.assertEqual(load(attempt / "project/data.json")["targets"], [4, 3])
            self.assertFalse((attempt / "pod/review/source-note.md").exists())
            self.assertFalse((attempt / "pod/runs/amended").exists())

    def test_existing_or_checkout_output_is_rejected_without_change(self):
        with tempfile.TemporaryDirectory(prefix="handoff-existing-") as temporary:
            existing = Path(temporary).resolve()
            marker = existing / "prior.txt"
            marker.write_bytes(b"prior attempt\n")
            for output in (existing, ROOT / "examples/handoff-output-must-not-exist"):
                with self.subTest(output=output):
                    completed = subprocess.run(
                        [sys.executable, "-B", str(EXAMPLE / "replay.py"), "--output", str(output)],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertNotEqual(completed.returncode, 0)
            self.assertEqual(marker.read_bytes(), b"prior attempt\n")
            self.assertEqual(sorted(path.name for path in existing.iterdir()), ["prior.txt"])
        self.assertFalse((ROOT / "examples/handoff-output-must-not-exist").exists())


if __name__ == "__main__":
    unittest.main()
