"""Bounded audit record contracts; fixtures do not establish scientific validity."""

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
from research_pods.research import lineage as research_lineage


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "pod.json").write_text("{}")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.apply("direction", self.proposal)
        self.add_source("measurement.txt", "measurement")
        self.add_source("observations.json", "observation")
        self.apply(
            "finding",
            {
                "direction_id": "d1",
                "author": "fixture",
                "claim": "The declared criterion failed.",
                "rival": "The fixture has no external validity.",
                "limits": "Software checks only.",
                "status": "interpreted",
                "measurement_ids": ["s1"],
                "observation_ids": ["s2"],
                "missing_inputs": [],
            },
        )
        self.add_source("report.txt", "interpretation")

    def apply(self, operation, payload):
        return research.apply(self.root, operation, payload, research.load(self.root)["revision"])[
            "record"
        ]

    def add_source(self, path, role, direction="d1"):
        raw = ("Raw fixture contents: " + path).encode()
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

    def request(self, **changes):
        return {
            "finding_id": "f1",
            "source_ids": ["s1", "s2"],
            "check": "Does the preserved arithmetic support the failed criterion claim?",
            "bound": "Two named input files, at most 1 MiB, one local reconstruction.",
            "exclusions": "Neural operations, causal mechanism and welfare claims.",
            "author": "fixture-requester",
            **changes,
        }

    def inspection(self, source_id, mode="content", observed=None):
        source = next(s for s in research.load(self.root)["sources"] if s["id"] == source_id)
        return {
            "source_id": source_id,
            "mode": mode,
            "observed_sha256": observed
            if observed is not None
            else source["source"]["expected_sha256"],
        }

    def result(self, **changes):
        return {
            "request_id": "a1",
            "author": "fixture-auditor",
            "answer": "The declared arithmetic criterion failed within the inspected scope.",
            "conclusion": "supported_within_scope",
            "coverage": "complete",
            "coverage_note": "The declared two-file arithmetic check was completed.",
            "inspected_sources": [self.inspection("s1"), self.inspection("s2")],
            "method": "Local reconstruction from the named measurement and observations.",
            "bound_status": "within",
            "limitations": "No causal or welfare inference.",
            "report_source_id": "s3",
            **changes,
        }

    def assert_rejected(self, operation, payload):
        before = (self.root / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.apply(operation, payload)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_legacy_view_does_not_migrate_or_create_audit_state(self):
        before = (self.root / "RESEARCH.json").read_bytes()
        view = research.view(self.root)
        self.assertEqual(view["audits"], [])
        self.assertEqual(view["audit_results"], [])
        self.assertEqual(view["audit_health"], {})
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        self.assertNotIn("audits", research.load(self.root))

    def test_exact_finding_pins_request_and_result_without_changing_direction(self):
        original = research.load(self.root)
        request = self.apply("audit", self.request())
        self.assertEqual(request["id"], "a1")
        self.apply(
            "direction", {**self.proposal, "parent_direction_id": "d1", "relation": "refinement"}
        )
        result = self.apply("audit-result", self.result())
        view = research.view(self.root)
        self.assertEqual(view["audits"][0]["finding_id"], "f1")
        self.assertEqual(view["audit_results"], [result])
        self.assertEqual(view["findings"], original["findings"])
        self.assertEqual(view["sources"], original["sources"])
        self.assertEqual(view["current"]["id"], "d2")
        self.assertEqual(view["audit_health"]["a1"]["result_ids"], ["ar1"])
        self.assertEqual(view["audit_result_health"]["ar1"]["state"], "linked")

    def test_invalid_request_references_lists_and_fields_reject_atomically(self):
        for changes in (
            {"finding_id": "f99"},
            {"finding_id": []},
            {"source_ids": []},
            {"source_ids": ["s1", "s1"]},
            {"source_ids": ["missing"]},
            {"source_ids": [True]},
            {"source_ids": "s1"},
            {"source_ids": ["s1"] * 65},
            {"check": ""},
            {"bound": None},
            {"exclusions": []},
            {"author": False},
            {"unexpected": "no"},
        ):
            with self.subTest(changes=changes):
                self.assert_rejected("audit", self.request(**changes))

    def test_changed_and_missing_sources_allow_limited_request(self):
        (self.root / "measurement.txt").write_text("Changed since pinning")
        (self.root / "observations.json").unlink()
        self.apply("audit", self.request())
        view = research.view(self.root)
        self.assertEqual(view["audit_health"]["a1"]["state"], "no_result")
        self.assertTrue(view["audit_health"]["a1"]["limitations"])
        self.assertEqual(view["audit_results"], [])

    def test_scope_expansion_appends_request_and_results_cannot_expand_it(self):
        first = self.apply("audit", self.request())
        self.assert_rejected("audit-result", self.result(inspected_sources=[self.inspection("s3")]))
        revised = self.apply(
            "audit", self.request(source_ids=["s1", "s2", "s3"], revises_request_id="a1")
        )
        self.assertEqual(revised["id"], "a2")
        self.assertEqual(research.load(self.root)["audits"][0], first)
        self.assert_rejected("audit", self.request(revises_request_id="a99"))

    def test_partial_challenge_and_partial_support_are_permitted_and_limited(self):
        self.apply("audit", self.request())
        for conclusion in ("challenged", "supported_within_scope", "unresolved"):
            record = self.apply(
                "audit-result",
                self.result(
                    conclusion=conclusion,
                    coverage="partial",
                    coverage_note="Only the named subclaim was inspected; other rows remain unchecked.",
                    inspected_sources=[self.inspection("s2")],
                    bound_status="reached",
                ),
            )
            view = research.view(self.root)
            self.assertEqual(record["coverage"], "partial")
            self.assertEqual(view["audit_result_health"][record["id"]]["state"], "limited")
        self.assertEqual(
            research.view(self.root)["audit_health"]["a1"]["result_ids"], ["ar1", "ar2", "ar3"]
        )

    def test_no_inspection_requires_not_assessed_and_explicit_inline_exception(self):
        self.apply("audit", self.request())
        payload = self.result(
            coverage="none",
            inspected_sources=[],
            conclusion="not_assessed",
            report_source_id=None,
            no_assessment_reason="The authorized time bound was exhausted.",
            bound_status="reached",
        )
        for changes in (
            {"conclusion": "supported_within_scope"},
            {"conclusion": "challenged"},
            {"conclusion": "unresolved"},
            {"coverage": "partial"},
            {"no_assessment_reason": ""},
            {"no_assessment_reason": None},
        ):
            self.assert_rejected("audit-result", {**payload, **changes})
        without_reason = dict(payload)
        del without_reason["no_assessment_reason"]
        self.assert_rejected("audit-result", without_reason)
        result = self.apply("audit-result", payload)
        self.assertEqual(result["id"], "ar1")
        self.assertEqual(research.view(self.root)["audit_result_health"]["ar1"]["state"], "limited")

    def test_coverage_inspection_and_report_inconsistencies_reject(self):
        self.apply("audit", self.request())
        for changes in (
            {"request_id": "a99"},
            {"coverage": "none"},
            {"conclusion": "not_assessed"},
            {"inspected_sources": [self.inspection("s1")]},
            {"inspected_sources": [self.inspection("s1"), self.inspection("s1")]},
            {"inspected_sources": [None]},
            {"inspected_sources": True},
            {"report_source_id": None},
            {"report_source_id": "missing"},
            {"coverage_note": ""},
            {"method": []},
            {"bound_status": "verified"},
            {"limitations": ""},
            {"no_assessment_reason": "Contradicts content inspection."},
        ):
            with self.subTest(changes=changes):
                self.assert_rejected("audit-result", self.result(**changes))

    def test_changed_bytes_can_be_metadata_counterexample_but_not_replacement_content(self):
        self.apply("audit", self.request())
        changed = hashlib.sha256(b"Changed bytes").hexdigest()
        (self.root / "measurement.txt").write_bytes(b"Changed bytes")
        payload = self.result(
            coverage="partial",
            inspected_sources=[self.inspection("s1", observed=changed)],
            conclusion="challenged",
            coverage_note="Only file identity was checked.",
        )
        self.assert_rejected("audit-result", payload)
        payload["inspected_sources"][0]["mode"] = "metadata"
        record = self.apply("audit-result", payload)
        self.assertEqual(record["inspected_sources"][0]["observed_sha256"], changed)
        self.assertEqual(research.view(self.root)["audit_result_health"]["ar1"]["state"], "limited")

    def test_later_drift_keeps_reported_inspection_and_conclusion(self):
        self.apply("audit", self.request())
        original = self.apply("audit-result", self.result())
        before = (self.root / "RESEARCH.json").read_bytes()
        (self.root / "observations.json").write_text("Changed later")
        (self.root / "report.txt").unlink()
        view = research.view(self.root)
        self.assertEqual(view["audit_results"][0], original)
        self.assertEqual(view["audit_result_health"]["ar1"]["state"], "limited")
        self.assertTrue(
            any("s3" in item for item in view["audit_result_health"]["ar1"]["limitations"])
        )
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_historical_reported_pin_does_not_require_current_bytes(self):
        self.apply("audit", self.request())
        payload = self.result(
            limitations="The auditor reports reading the pinned revision earlier; current bytes differ."
        )
        (self.root / "observations.json").write_text("Changed before result was recorded")
        record = self.apply("audit-result", payload)
        self.assertEqual(record["inspected_sources"], payload["inspected_sources"])
        self.assertEqual(research.view(self.root)["audit_result_health"]["ar1"]["state"], "limited")

    def test_corrections_and_disagreement_preserve_prior_results(self):
        self.apply("audit", self.request())
        original = self.apply("audit-result", self.result())
        challenge = self.apply("audit-result", self.result(conclusion="challenged"))
        corrected = self.apply(
            "audit-result",
            self.result(
                conclusion="unresolved",
                corrects_result_id="ar1",
                correction_reason="The earlier answer exceeded the inspected claim.",
            ),
        )
        view = research.view(self.root)
        self.assertEqual(view["audit_results"], [original, challenge, corrected])
        self.assertEqual(view["audit_result_health"]["ar1"]["corrected_by"], ["ar3"])
        self.assertEqual(view["audit_result_health"]["ar2"]["corrected_by"], [])
        for changes in (
            {"corrects_result_id": "ar1"},
            {"correction_reason": "Missing target"},
            {"corrects_result_id": "ar99", "correction_reason": "Missing result"},
        ):
            self.assert_rejected("audit-result", self.result(**changes))
        self.apply("audit", self.request(revises_request_id="a1"))
        self.assert_rejected(
            "audit-result",
            self.result(request_id="a2", corrects_result_id="ar1", correction_reason="Wrong scope"),
        )

    def test_brief_is_read_only_scoped_metadata_with_no_dispatch(self):
        brief = research.audit_brief
        self.apply("audit", self.request())
        self.add_source("unrelated.txt", "protocol")
        before = (self.root / "RESEARCH.json").read_bytes()
        inspect = research_lineage.inspect_file
        seen = []

        def observe(directory_fd, path, budget):
            seen.append(path)
            return inspect(directory_fd, path, budget)

        with (
            patch.object(research_lineage, "inspect_file", side_effect=observe),
            patch.object(
                subprocess, "Popen", side_effect=AssertionError("No dispatch is authorized")
            ),
        ):
            value = brief(self.root, "a1")
        self.assertEqual(value["request"]["id"], "a1")
        self.assertEqual(value["finding"]["id"], "f1")
        self.assertEqual(value["question"]["id"], "d1")
        self.assertEqual([s["id"] for s in value["sources"]], ["s1", "s2"])
        self.assertEqual(set(seen), {"measurement.txt", "observations.json"})
        self.assertNotIn("Raw fixture contents", json.dumps(value))
        self.assertEqual(value["append"]["operation"], "audit-result")
        self.assertEqual(value["append"]["expected_revision"], research.load(self.root)["revision"])
        self.assertIn("authority", value["scope"])
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        self.assertFalse((self.root / "runs").exists())
        self.assertFalse((self.root / ".pod").exists())
        with self.assertRaises(ValueError):
            brief(self.root, "a99")

    def test_saved_audit_corruption_rejects_without_reset(self):
        self.apply("audit", self.request())
        self.apply("audit-result", self.result())
        original = research.load(self.root)
        cases = [
            (("audits",), {}),
            (("audit_results",), None),
            (("audits", 0, "id"), "a2"),
            (("audits", 0, "finding_id"), "f99"),
            (("audits", 0, "source_ids"), ["s1", "s1"]),
            (("audits", 0, "revises_request_id"), "a1"),
            (("audit_results", 0, "id"), True),
            (("audit_results", 0, "request_id"), []),
            (("audit_results", 0, "coverage"), "none"),
            (("audit_results", 0, "inspected_sources", 0, "mode"), "guessed"),
            (("audit_results", 0, "inspected_sources", 0, "observed_sha256"), "a" * 64),
            (("audit_results", 0, "report_source_id"), None),
            (("audit_results", 0, "recorded_at"), "yesterday"),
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
                    research.apply(self.root, "audit", self.request(), original["revision"])
                self.assertEqual((self.root / "RESEARCH.json").read_bytes(), raw)

    def test_concurrent_audit_requests_have_one_winner_and_stale_write_is_atomic(self):
        at = research.load(self.root)["revision"]
        path = self.root / "request.json"
        path.write_text(json.dumps(self.request()))
        command = [
            sys.executable,
            str(ROOT / "tools/pod_research.py"),
            "audit",
            str(self.root),
            "--file",
            str(path),
            "--at",
            str(at),
        ]
        jobs = [
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(2)
        ]
        results = [job.communicate(timeout=10) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1], results)
        self.assertTrue(any(b"Stale revision" in err for _, err in results), results)
        self.assertEqual([a["id"] for a in research.load(self.root)["audits"]], ["a1"])
        before = (self.root / "RESEARCH.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "Stale revision"):
            research.apply(self.root, "audit-result", self.result(), at)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
