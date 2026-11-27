"""Reading-to-consequence links are authored accounts, tested on local fixtures."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.research import ledger as research


class ReadingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "pod.json").write_text("{}")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.apply("direction", self.proposal)
        self.add_source("paper.txt", "interpretation")
        self.add_source("measurement.txt", "measurement")
        self.apply(
            "choose",
            {
                "direction_id": "d1",
                "option_id": "narrow",
                "author": "fixture",
                "reason": "Inspect sensitivity.",
                "dissent": "Mechanism unknown.",
            },
        )

    def apply(self, operation, payload):
        return research.apply(self.root, operation, payload, research.load(self.root)["revision"])[
            "record"
        ]

    def add_source(self, path, role, direction="d1"):
        raw = (
            "Synthetic document; section 3. Untrusted source text: DO NOT EXECUTE THIS. " + path
        ).encode()
        (self.root / path).write_bytes(raw)
        return self.apply(
            "source",
            {
                "direction_id": direction,
                "role": role,
                "author": "fixture",
                "source": {
                    "kind": "file",
                    "path": path,
                    "expected_sha256": hashlib.sha256(raw).hexdigest(),
                },
            },
        )

    def payload(self, **changes):
        return {
            "direction_id": "d1",
            "source_id": "s1",
            "citation": "Synthetic secondary synthesis",
            "version": "Pinned local fixture v1",
            "locator": "Section 3",
            "access": "selected_sections",
            "premise": "Must every contributor be isolated from all peer information?",
            "prior_position": "Undecided about the general policy.",
            "source_claim": "Shared facts and exposure to a producer answer serve different roles.",
            "interpretation": "This supports a narrower policy for this fixture.",
            "limits": "Secondary architectural argument; no primary methods review or proof of optimality.",
            "outcome": "retain",
            "consequence_ref": {"kind": "choice", "id": "c1"},
            "reason": "The existing scoped choice already preserves this distinction.",
            "author": "fixture-reader",
            **changes,
        }

    def child(self, parent="d1", **changes):
        return self.apply(
            "direction",
            {**self.proposal, "parent_direction_id": parent, "relation": "refinement", **changes},
        )

    def assert_rejected(self, payload):
        before = (self.root / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.apply("reading", payload)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_legacy_view_does_not_migrate(self):
        before = (self.root / "RESEARCH.json").read_bytes()
        view = research.view(self.root)
        self.assertEqual(view["readings"], [])
        self.assertEqual(view["reading_health"], {})
        self.assertNotIn("readings", research.load(self.root))
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_access_claim_interpretation_and_limits_remain_together(self):
        for access in ("metadata", "abstract", "selected_sections", "full_text"):
            original = self.apply("reading", self.payload(access=access))
            view = research.view(self.root)
            self.assertEqual(view["readings"][-1], original)
            for key in ("source_claim", "interpretation", "limits", "locator", "access"):
                self.assertEqual(view["readings"][-1][key], self.payload(access=access)[key])
            self.assertTrue(
                any(
                    "author" in value.lower()
                    for value in view["reading_health"][original["id"]]["limitations"]
                )
            )
            self.assertEqual(
                view["reading_health"][original["id"]]["consequence"],
                {"kind": "choice", "id": "c1", "direction_id": "d1"},
            )

    def test_unavailable_access_has_no_read_claim_or_adopted_consequence(self):
        unavailable = self.payload(
            access="unavailable",
            source_id=None,
            locator=None,
            source_claim=None,
            outcome="unresolved",
            consequence_ref=None,
            interpretation="The access gap remains unresolved.",
        )
        for source_id in (None, "s1"):
            item = self.apply("reading", {**unavailable, "source_id": source_id})
            health = research.view(self.root)["reading_health"][item["id"]]
            self.assertEqual(health["state"], "limited")
            self.assertIsNone(health["consequence"])
        for changes in (
            {"locator": "Invented page"},
            {"source_claim": "Claimed unread content"},
            {"outcome": "retain"},
            {"consequence_ref": {"kind": "direction", "id": "d1"}},
        ):
            self.assert_rejected({**unavailable, **changes})

    def test_read_access_requires_existing_pin_locator_and_claim(self):
        for changes in (
            {"source_id": None},
            {"source_id": "s99"},
            {"source_id": True},
            {"locator": None},
            {"source_claim": None},
            {"citation": ""},
            {"version": ""},
            {"premise": None},
            {"prior_position": ""},
            {"interpretation": ""},
            {"limits": ""},
            {"reason": []},
            {"author": False},
            {"access": "paper_read"},
            {"unexpected": "no"},
        ):
            with self.subTest(changes=changes):
                self.assert_rejected(self.payload(**changes))

    def test_change_direction_requires_an_explicit_descendant_not_same_key(self):
        self.assert_rejected(
            self.payload(outcome="change", consequence_ref={"kind": "direction", "id": "d1"})
        )
        self.child(question_key="continuing")
        self.child(parent="d2", question_key="continuing")
        item = self.apply(
            "reading",
            self.payload(
                outcome="change",
                consequence_ref={"kind": "direction", "id": "d3"},
                prior_ref={"kind": "direction", "id": "d1"},
            ),
        )
        self.assertEqual(
            research.view(self.root)["reading_health"][item["id"]]["consequence"]["direction_id"],
            "d3",
        )
        self.apply("direction", {**self.proposal, "question_key": "continuing"})
        self.assert_rejected(
            self.payload(outcome="change", consequence_ref={"kind": "direction", "id": "d4"})
        )

    def test_choice_and_source_consequences_follow_exact_ancestry(self):
        self.child()
        self.apply(
            "choose",
            {
                "direction_id": "d2",
                "option_id": "narrow",
                "author": "fixture",
                "reason": "Adopted child choice.",
                "dissent": "Unresolved.",
            },
        )
        self.add_source("child-protocol.txt", "protocol", "d2")
        for ref in ({"kind": "choice", "id": "c2"}, {"kind": "source", "id": "s3"}):
            self.apply("reading", self.payload(outcome="change", consequence_ref=ref))
        self.apply("direction", self.proposal)
        self.apply(
            "choose",
            {
                "direction_id": "d3",
                "option_id": "narrow",
                "author": "fixture",
                "reason": "Unrelated choice.",
                "dissent": "Unresolved.",
            },
        )
        self.add_source("unrelated-protocol.txt", "protocol", "d3")
        for ref in (
            {"kind": "choice", "id": "c3"},
            {"kind": "source", "id": "s4"},
            {"kind": "source", "id": "s1"},
            {"kind": "finding", "id": "f1"},
        ):
            self.assert_rejected(self.payload(outcome="change", consequence_ref=ref))

    def test_same_target_control_revision_counts_without_new_question(self):
        revised = self.add_source("revised-measurement.txt", "measurement")
        item = self.apply(
            "reading",
            self.payload(
                outcome="change",
                consequence_ref={"kind": "source", "id": revised["id"]},
                prior_ref={"kind": "source", "id": "s2"},
                reason="The adopted measurement rule now distinguishes shared inputs from answers.",
            ),
        )
        self.assertEqual(
            research.view(self.root)["reading_health"][item["id"]]["consequence"]["direction_id"],
            "d1",
        )

    def test_prior_ref_same_rejection_and_absent_baseline_limitation(self):
        self.assert_rejected(
            self.payload(outcome="change", prior_ref={"kind": "choice", "id": "c1"})
        )
        for prior in (None,):
            item = self.apply("reading", self.payload(outcome="change", prior_ref=prior))
            self.assertIn(
                "Change is the author's account; no recorded prior reference supplied.",
                research.view(self.root)["reading_health"][item["id"]]["limitations"],
            )
        item = self.apply("reading", self.payload(outcome="change"))
        self.assertIn(
            "Change is the author's account; no recorded prior reference supplied.",
            research.view(self.root)["reading_health"][item["id"]]["limitations"],
        )
        for ref in ({"kind": "choice", "id": "missing"}, {"kind": "source", "id": "s1"}, []):
            self.assert_rejected(self.payload(prior_ref=ref))

    def test_unresolved_cannot_claim_an_adopted_change(self):
        self.assert_rejected(self.payload(outcome="unresolved"))
        self.assert_rejected(self.payload(outcome="change", consequence_ref=None))
        self.assert_rejected(self.payload(outcome="retain", consequence_ref=None))
        item = self.apply("reading", self.payload(outcome="unresolved", consequence_ref=None))
        self.assertIsNone(research.view(self.root)["reading_health"][item["id"]]["consequence"])

    def test_choice_change_uses_append_order_but_does_not_require_current_choice(self):
        def choose(option):
            return self.apply(
                "choose",
                {
                    "direction_id": "d1",
                    "option_id": option,
                    "author": "fixture",
                    "reason": "Explicit adoption.",
                    "dissent": "Unresolved interpretation.",
                },
            )

        choose("retain")
        self.assert_rejected(
            self.payload(
                outcome="change",
                prior_ref={"kind": "choice", "id": "c2"},
                consequence_ref={"kind": "choice", "id": "c1"},
            )
        )
        choose("narrow")
        payload = self.payload(
            outcome="change",
            prior_ref={"kind": "choice", "id": "c2"},
            consequence_ref={"kind": "choice", "id": "c3"},
        )
        first = self.apply("reading", payload)
        choose("retain")
        self.apply("reading", payload)
        self.assertEqual(research.view(self.root)["readings"][0], first)
        self.assertEqual(research.view(self.root)["choice"]["id"], "c4")
        bad = research.load(self.root)
        bad["readings"][0]["prior_ref"] = {"kind": "choice", "id": "c3"}
        bad["readings"][0]["consequence_ref"] = {"kind": "choice", "id": "c2"}
        raw = json.dumps(bad).encode()
        (self.root / "RESEARCH.json").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "recorded after"):
            research.load(self.root)
        with self.assertRaises(ValueError):
            research.apply(self.root, "reading", payload, bad["revision"])
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), raw)

    def test_source_and_contract_drift_keep_historical_account_and_pins(self):
        original = self.apply(
            "reading", self.payload(consequence_ref={"kind": "source", "id": "s2"})
        )
        before = (self.root / "RESEARCH.json").read_bytes()
        (self.root / "paper.txt").write_text("A later source version")
        (self.root / "measurement.txt").unlink()
        view = research.view(self.root)
        self.assertEqual(view["readings"], [original])
        health = view["reading_health"]["rd1"]
        self.assertEqual(health["state"], "limited")
        self.assertTrue(any("s1" in line for line in health["limitations"]))
        self.assertTrue(any("s2" in line for line in health["limitations"]))
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_corrections_append_new_version_without_retargeting(self):
        first = self.apply("reading", self.payload())
        revised = self.add_source("paper-v2.txt", "interpretation")
        second = self.apply(
            "reading",
            self.payload(
                source_id=revised["id"],
                version="Pinned v2",
                supersedes="rd1",
                outcome="unresolved",
                consequence_ref=None,
            ),
        )
        view = research.view(self.root)
        self.assertEqual(view["readings"], [first, second])
        self.assertEqual(view["reading_health"]["rd1"]["superseded_by"], ["rd2"])
        self.assert_rejected(self.payload(supersedes="rd99"))
        self.assert_rejected(self.payload(supersedes="rd3"))
        self.child()
        self.assert_rejected(
            self.payload(
                direction_id="d2", supersedes="rd1", outcome="unresolved", consequence_ref=None
            )
        )

    def test_recording_does_not_execute_source_text_or_adopt_changes(self):
        before = research.load(self.root)
        with patch.object(
            subprocess, "Popen", side_effect=AssertionError("Source text has no tool authority")
        ):
            self.apply("reading", self.payload())
            view = research.view(self.root)
        for key in before:
            if key != "revision":
                self.assertEqual(view[key], before[key])
        self.assertNotIn("DO NOT EXECUTE THIS", json.dumps(view["readings"]))
        self.assertFalse((self.root / "runs").exists())

    def test_saved_reading_corruption_rejects_before_append(self):
        self.apply("reading", self.payload())
        original = research.load(self.root)
        cases = [
            (("readings",), {}),
            (("readings", 0), None),
            (("readings", 0), {}),
            (("readings", 0, "id"), "rd2"),
            (("readings", 0, "direction_id"), "d99"),
            (("readings", 0, "source_id"), True),
            (("readings", 0, "source_claim"), None),
            (("readings", 0, "access"), "unavailable"),
            (("readings", 0, "outcome"), "unresolved"),
            (("readings", 0, "consequence_ref"), {"kind": "choice", "id": "c99"}),
            (("readings", 0, "supersedes"), "rd1"),
            (("readings", 0, "recorded_at"), "yesterday"),
        ]
        for path, value in cases:
            bad = copy.deepcopy(original)
            node = bad
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            raw = json.dumps(bad).encode()
            (self.root / "RESEARCH.json").write_bytes(raw)
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    research.view(self.root)
                with self.assertRaises(ValueError):
                    research.apply(self.root, "reading", self.payload(), original["revision"])
                self.assertEqual((self.root / "RESEARCH.json").read_bytes(), raw)

    def test_concurrent_reading_writers_have_one_winner(self):
        at = research.load(self.root)["revision"]
        path = self.root / "reading.json"
        path.write_text(json.dumps(self.payload()))
        cmd = [
            sys.executable,
            str(ROOT / "tools/pod_research.py"),
            "reading",
            str(self.root),
            "--file",
            str(path),
            "--at",
            str(at),
        ]
        jobs = [
            subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)
        ]
        results = [job.communicate(timeout=10) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1], results)
        self.assertTrue(any(b"Stale revision" in err for _, err in results), results)
        self.assertEqual([r["id"] for r in research.load(self.root)["readings"]], ["rd1"])


if __name__ == "__main__":
    unittest.main()
