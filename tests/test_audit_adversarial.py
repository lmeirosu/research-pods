"""Independent bounded-audit contract checks using disposable synthetic evidence."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod.registry import Store
from research_pods.research import ledger as research


class AuditAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="audit-adversarial-")
        self.addCleanup(self.temp.cleanup)
        self.pod = Path(self.temp.name).resolve()
        (self.pod / "pod.json").write_text("{}")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.apply("direction", self.proposal)
        self.sources = {}
        for name, role, content in (
            ("measurement.txt", "measurement", "Synthetic rule: count must be at least 30 of 36."),
            ("observations.json", "observation", '{"count":13,"total":36}'),
            ("counterexample.json", "observation", '{"row":1,"counterexample":true}'),
            ("report.txt", "interpretation", "Synthetic test report; not a real scientific audit."),
        ):
            path = self.pod / name
            path.write_text(content)
            record = self.apply(
                "source",
                {
                    "direction_id": "d1",
                    "role": role,
                    "author": "validator",
                    "source": {
                        "kind": "file",
                        "path": name,
                        "expected_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    },
                },
            )
            self.sources[record["id"]] = record
        self.finding_payload = {
            "direction_id": "d1",
            "author": "validator",
            "claim": "The synthetic criterion failed.",
            "rival": "The fixture does not reproduce a neural experiment.",
            "limits": "Synthetic software test only.",
            "status": "interpreted",
            "measurement_ids": ["s1"],
            "observation_ids": ["s2"],
            "missing_inputs": [],
        }
        self.apply("finding", self.finding_payload)

    def apply(self, operation, payload):
        return research.apply(self.pod, operation, payload, research.load(self.pod)["revision"])[
            "record"
        ]

    def request_payload(self, **extra):
        return {
            "finding_id": "f1",
            "source_ids": ["s1", "s2", "s3"],
            "author": "validator",
            "check": "Check only the declared synthetic arithmetic and counterexample.",
            "bound": "Three named files, less than 1 KiB; no external process.",
            "exclusions": "No neural integrity or causal-validity assessment.",
            **extra,
        }

    def request(self, **extra):
        return self.apply("audit", self.request_payload(**extra))

    def inspection(self, source_id, mode="content", digest=None):
        return {
            "source_id": source_id,
            "mode": mode,
            "observed_sha256": self.sources[source_id]["source"]["expected_sha256"]
            if digest is None
            else digest,
        }

    def result_payload(self, **extra):
        return {
            "request_id": "a1",
            "author": "validator",
            "answer": "The synthetic arithmetic supports the limited claim.",
            "conclusion": "supported_within_scope",
            "coverage": "complete",
            "coverage_note": "All three requested synthetic inputs inspected.",
            "inspected_sources": [self.inspection(s) for s in ("s1", "s2", "s3")],
            "method": "Direct inspection of the named synthetic values.",
            "bound_status": "within",
            "limitations": "Reported inspection is not independent scientific validation.",
            "report_source_id": "s4",
            **extra,
        }

    def result(self, **extra):
        return self.apply("audit-result", self.result_payload(**extra))

    def saved(self, record_id, state=None):
        state = research.load(self.pod) if state is None else state
        for value in state.values():
            if isinstance(value, list):
                for record in value:
                    if isinstance(record, dict) and record.get("id") == record_id:
                        return record
        self.fail("Missing saved record " + record_id)

    def reject(self, operation, payload):
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.apply(operation, payload)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_unknown_and_duplicate_request_references_reject_atomically(self):
        for extra in (
            {"finding_id": "f999"},
            {"source_ids": ["s1", "s999"]},
            {"source_ids": ["s1", "s1"]},
        ):
            with self.subTest(extra=extra):
                self.reject("audit", self.request_payload(**extra))

    def test_partial_challenge_preserves_uninspected_remainder(self):
        self.request()
        result = self.result(
            conclusion="challenged",
            coverage="partial",
            inspected_sources=[self.inspection("s3")],
            bound_status="reached",
            answer="One counterexample challenges the stated subclaim.",
            coverage_note="Only the counterexample was inspected; s1 and s2 remain unchecked.",
        )
        self.assertEqual(result["coverage"], "partial")
        self.assertEqual(result["conclusion"], "challenged")
        self.assertEqual(result["bound_status"], "reached")
        self.assertEqual(len(result["inspected_sources"]), 1)

    def test_partial_support_is_not_forced_into_complete_coverage(self):
        self.request()
        result = self.result(
            coverage="partial",
            inspected_sources=[self.inspection("s2")],
            answer="Only the displayed count is supported within this inspection.",
            coverage_note="s2 only; the rule and counterexample remain unread.",
        )
        self.assertEqual(result["conclusion"], "supported_within_scope")
        self.assertEqual(result["coverage"], "partial")

    def test_complete_cannot_omit_a_requested_source(self):
        self.request()
        self.reject(
            "audit-result",
            self.result_payload(inspected_sources=[self.inspection("s1"), self.inspection("s2")]),
        )

    def test_content_digest_cannot_substitute_current_or_unknown_bytes(self):
        self.request()
        (self.pod / "observations.json").write_text('{"count":36,"total":36}')
        different = hashlib.sha256((self.pod / "observations.json").read_bytes()).hexdigest()
        for observed in (different, None, "0" * 64):
            with self.subTest(observed=observed):
                inspected = [
                    self.inspection("s1"),
                    {"source_id": "s2", "mode": "content", "observed_sha256": observed},
                    self.inspection("s3"),
                ]
                self.reject("audit-result", self.result_payload(inspected_sources=inspected))

    def test_metadata_drift_or_absence_can_support_a_partial_challenge(self):
        self.request()
        for observed in ("0" * 64, None):
            with self.subTest(observed=observed):
                result = self.result(
                    conclusion="challenged",
                    coverage="partial",
                    inspected_sources=[
                        {"source_id": "s2", "mode": "metadata", "observed_sha256": observed}
                    ],
                    answer="The target content could not be established from this metadata check.",
                    coverage_note="Metadata only for s2; no source content inspected.",
                )
                self.assertEqual(result["inspected_sources"][0]["mode"], "metadata")
                self.assertEqual(result["inspected_sources"][0]["observed_sha256"], observed)

    def test_inspection_cannot_expand_or_double_count_the_request(self):
        self.request()
        for inspected in (
            [self.inspection("s1"), self.inspection("s2"), self.inspection("s4")],
            [self.inspection("s1"), self.inspection("s1", mode="metadata")],
        ):
            with self.subTest(inspected=inspected):
                self.reject(
                    "audit-result",
                    self.result_payload(coverage="partial", inspected_sources=inspected),
                )

    def test_empty_inspection_requires_none_and_not_assessed(self):
        self.request()
        for conclusion, coverage in (
            ("supported_within_scope", "none"),
            ("challenged", "none"),
            ("unresolved", "none"),
            ("not_assessed", "partial"),
        ):
            with self.subTest(conclusion=conclusion, coverage=coverage):
                self.reject(
                    "audit-result",
                    self.result_payload(
                        conclusion=conclusion,
                        coverage=coverage,
                        inspected_sources=[],
                        report_source_id=None,
                        no_assessment_reason="No inspection was possible.",
                    ),
                )
        valid = self.result(
            conclusion="not_assessed",
            coverage="none",
            inspected_sources=[],
            report_source_id=None,
            no_assessment_reason="No requested revision was available.",
            coverage_note="No content or metadata assessed.",
            bound_status="unknown",
        )
        self.assertIsNone(valid["report_source_id"])
        self.assertEqual(valid["conclusion"], "not_assessed")

    def test_no_report_exception_does_not_cover_actual_inspection(self):
        self.request()
        self.reject("audit-result", self.result_payload(report_source_id=None))
        self.reject(
            "audit-result",
            self.result_payload(
                conclusion="not_assessed",
                coverage="none",
                inspected_sources=[],
                report_source_id=None,
            ),
        )

    def test_inspection_with_none_coverage_is_rejected(self):
        self.request()
        self.reject("audit-result", self.result_payload(coverage="none"))

    def test_report_must_have_a_saved_pin(self):
        store = Store(self.pod)
        store.record({"kind": "run", "id": "fixture", "data": {"state": "planned"}})
        (self.pod / "draft.txt").write_text("An unsealed report draft.")
        store.record(
            {
                "kind": "artifact",
                "id": "draft",
                "data": {"run_id": "fixture", "path": "draft.txt", "mutable": True},
            }
        )
        draft = self.apply(
            "source",
            {
                "direction_id": "d1",
                "role": "interpretation",
                "author": "validator",
                "source": {"kind": "artifact", "artifact_id": "draft", "run_id": "fixture"},
            },
        )
        self.request()
        self.reject("audit-result", self.result_payload(report_source_id=draft["id"]))
        self.reject("audit-result", self.result_payload(report_source_id="s999"))

    def test_correction_requires_reason_and_the_exact_same_request(self):
        self.request()
        original = self.result()
        self.reject("audit-result", self.result_payload(corrects_result_id=original["id"]))
        self.request(
            revises_request_id="a1", check="Inspect the same inputs under a clarified check."
        )
        self.reject(
            "audit-result",
            self.result_payload(
                request_id="a2",
                corrects_result_id=original["id"],
                correction_reason="This is a different scope.",
            ),
        )
        corrected = self.result(
            corrects_result_id=original["id"],
            correction_reason="Corrected the stated answer.",
            answer="The arithmetic remains supported only within the named scope.",
        )
        self.assertEqual(self.saved(original["id"]), original)
        self.assertEqual(corrected["corrects_result_id"], original["id"])

    def test_disagreement_and_revised_request_do_not_overwrite_history(self):
        original_request = self.request()
        first = self.result()
        second = self.result(
            conclusion="challenged", answer="Another auditor challenges the scope of the claim."
        )
        revision = self.request(
            revises_request_id="a1", bound="The same three inputs, one additional metadata check."
        )
        self.assertEqual(self.saved(first["id"]), first)
        self.assertEqual(self.saved(second["id"]), second)
        self.assertEqual(self.saved(original_request["id"]), original_request)
        self.assertEqual(revision["revises_request_id"], original_request["id"])
        self.assertNotIn("corrects_result_id", second)

    def test_request_and_result_do_not_execute_or_mutate_findings_choices_runs(self):
        self.apply(
            "choose",
            {
                "direction_id": "d1",
                "option_id": "narrow",
                "author": "validator",
                "reason": "A recorded choice only.",
                "dissent": "No independent review claimed.",
            },
        )
        store = Store(self.pod)
        store.record(
            {
                "kind": "run",
                "id": "closed",
                "data": {"state": "complete", "goal": "Preserve this closed run."},
            }
        )
        registry = store.entities()
        before = research.load(self.pod)
        with (
            mock.patch.object(subprocess, "run") as run,
            mock.patch.object(subprocess, "Popen") as popen,
        ):
            self.request()
            self.result()
        run.assert_not_called()
        popen.assert_not_called()
        after = research.load(self.pod)
        for key in ("directions", "choices", "sources", "findings"):
            self.assertEqual(before[key], after[key])
        self.assertEqual(store.entities(), registry)
        self.assertFalse((self.pod / "runs").exists())

    def test_current_drift_never_rewrites_declared_inspection_or_pin(self):
        self.request()
        original = self.result()
        before = (self.pod / "RESEARCH.json").read_bytes()
        (self.pod / "observations.json").write_text("Different current observation bytes.")
        (self.pod / "report.txt").unlink()
        view = research.view(self.pod)
        self.assertEqual(self.saved(original["id"], view), original)
        self.assertEqual(view["sources"][1], self.sources["s2"])
        self.assertEqual(view["audit_result_health"][original["id"]]["state"], "limited")
        self.assertTrue(view["audit_result_health"][original["id"]]["limitations"])
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_missing_target_can_be_requested_without_becoming_assessed(self):
        (self.pod / "observations.json").unlink()
        requested = self.request()
        self.assertEqual(requested["source_ids"], ["s1", "s2", "s3"])
        view = research.view(self.pod)
        self.assertEqual(view["source_health"]["s2"]["state"], "missing")

    def test_saved_malformed_audit_records_are_rejected_without_reset(self):
        self.request()
        self.result()
        original = research.load(self.pod)
        cases = [
            ("a1", "source_ids", ["s1", "s999"]),
            ("a1", "finding_id", "f999"),
            ("a1", "bound", ""),
            ("a1", "revises_request_id", "a1"),
            ("ar1", "coverage", "none"),
            ("ar1", "report_source_id", None),
            ("ar1", "request_id", "a999"),
            (
                "ar1",
                "inspected_sources",
                [{"source_id": "s2", "mode": "content", "observed_sha256": "0" * 64}],
            ),
        ]
        for record_id, field, value in cases:
            bad = copy.deepcopy(original)
            self.saved(record_id, bad)[field] = value
            raw = json.dumps(bad).encode()
            (self.pod / "RESEARCH.json").write_bytes(raw)
            with self.subTest(record=record_id, field=field):
                with self.assertRaises(ValueError):
                    research.view(self.pod)
                with self.assertRaises(ValueError):
                    research.apply(self.pod, "audit", self.request_payload(), original["revision"])
                self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), raw)

    def test_brief_retains_exact_finding_and_scans_only_requested_sources(self):
        from research_pods.research import lineage as research_lineage

        request = self.request()
        original_finding = self.saved("f1")
        self.apply(
            "finding",
            {
                **self.finding_payload,
                "claim": "A later corrected interpretation.",
                "supersedes": "f1",
            },
        )
        self.apply(
            "direction",
            {
                **self.proposal,
                "question": "A different later question.",
                "parent_direction_id": "d1",
                "relation": "branch",
            },
        )
        raw_marker = "RAW-CONTENT-SHOULD-NOT-APPEAR-IN-BRIEF"
        (self.pod / "observations.json").write_text(raw_marker)
        observed_paths = []
        actual_inspect = research_lineage.inspect_file

        def inspect(directory_fd, path, budget):
            observed_paths.append(path)
            return actual_inspect(directory_fd, path, budget)

        before = (self.pod / "RESEARCH.json").read_bytes()
        with (
            mock.patch.object(research_lineage, "inspect_file", side_effect=inspect),
            mock.patch.object(subprocess, "run") as run,
            mock.patch.object(subprocess, "Popen") as popen,
        ):
            brief = research.audit_brief(self.pod, request["id"])
        self.assertEqual(brief["finding"], original_finding)
        self.assertEqual(brief["question"]["id"], "d1")
        self.assertEqual([source["id"] for source in brief["sources"]], ["s1", "s2", "s3"])
        self.assertEqual(
            set(observed_paths), {"measurement.txt", "observations.json", "counterexample.json"}
        )
        self.assertNotIn(raw_marker, json.dumps(brief))
        self.assertEqual(brief["sources"][1]["health"]["state"], "changed")
        self.assertEqual(brief["append"]["request_id"], request["id"])
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)
        run.assert_not_called()
        popen.assert_not_called()

    def test_beta8_ledger_read_does_not_migrate_or_invent_an_audit(self):
        before = (self.pod / "RESEARCH.json").read_bytes()
        research.view(self.pod)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
