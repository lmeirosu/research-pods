"""Independent scoped-memory checks; all evidence here is disposable and synthetic."""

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


class MemoryAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="memory-adversarial-")
        self.addCleanup(self.temp.cleanup)
        self.pod = Path(self.temp.name).resolve()
        (self.pod / "pod.json").write_text("{}")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.apply("direction", self.proposal)
        self.sources = {}
        for name, role, content in (
            ("rule.txt", "measurement", "Synthetic criterion: at least 30 of 36."),
            ("counts.json", "observation", '{"count":13,"total":36}'),
            ("receipt.txt", "protocol", "Synthetic historical process: return code 0, runtime A."),
            ("report.txt", "interpretation", "Synthetic arithmetic audit: 13 is less than 30."),
        ):
            path = self.pod / name
            path.write_text(content)
            item = self.apply(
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
            self.sources[item["id"]] = item
        self.apply(
            "finding",
            {
                "direction_id": "d1",
                "author": "validator",
                "claim": "The synthetic criterion failed.",
                "rival": "The fixture says nothing about neural operation integrity.",
                "limits": "Synthetic software test only.",
                "status": "interpreted",
                "measurement_ids": ["s1"],
                "observation_ids": ["s2"],
                "missing_inputs": [],
            },
        )

    def apply(self, operation, payload):
        return research.apply(self.pod, operation, payload, research.load(self.pod)["revision"])[
            "record"
        ]

    def payload(self, **extra):
        return {
            "kind": "scientific",
            "direction_id": "d1",
            "statement": "The criterion failed in this fixture.",
            "context": "Synthetic count 13/36, rule at least 30; runtime A only.",
            "basis_refs": [{"kind": "finding", "id": "f1"}],
            "missing_basis": [],
            "uncertainty": "This does not identify the cause or transfer to runtime B.",
            "revise_when": "Reassess after a new representative observation and frozen rule.",
            "author": "validator",
            "relations": [],
            **extra,
        }

    def memory(self, **extra):
        return self.apply("memory", self.payload(**extra))

    def query(self, **options):
        return research.memory_query(self.pod, **options)

    def reject(self, payload):
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.apply("memory", payload)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def audit_result(self):
        self.apply(
            "audit",
            {
                "finding_id": "f1",
                "source_ids": ["s1", "s2"],
                "author": "validator",
                "check": "Check synthetic arithmetic.",
                "bound": "Two named files; no process.",
                "exclusions": "Causal inference.",
            },
        )
        return self.apply(
            "audit-result",
            {
                "request_id": "a1",
                "author": "validator",
                "answer": "The synthetic criterion failed.",
                "conclusion": "supported_within_scope",
                "coverage": "complete",
                "coverage_note": "Both named inputs.",
                "inspected_sources": [
                    {
                        "source_id": sid,
                        "mode": "content",
                        "observed_sha256": self.sources[sid]["source"]["expected_sha256"],
                    }
                    for sid in ("s1", "s2")
                ],
                "method": "Synthetic arithmetic fixture.",
                "bound_status": "within",
                "limitations": "No real experiment or independent acquisition.",
                "report_source_id": "s4",
            },
        )

    def test_unknown_duplicate_and_wrong_kind_basis_reject_atomically(self):
        for refs in (
            [{"kind": "finding", "id": "f999"}],
            [{"kind": "run", "id": "run-a"}],
            [{"kind": "source", "id": "f1"}],
            [{"kind": "source", "id": "s2"}] * 2,
            [{"kind": "memory", "id": "m1"}],
        ):
            with self.subTest(refs=refs):
                self.reject(self.payload(basis_refs=refs))

    def test_required_limits_and_unsupported_authority_fields_reject(self):
        for key in ("statement", "context", "uncertainty", "revise_when", "author"):
            with self.subTest(key=key):
                self.reject(self.payload(**{key: " "}))
        for extra in (
            {"kind": "verified"},
            {"current_verified": True},
            {"confidence": 1},
            {"health": {"state": "matching"}},
            {"direction_id": "d999"},
            {"missing_basis": [" "]},
        ):
            with self.subTest(extra=extra):
                self.reject(self.payload(**extra))
        missing = self.payload()
        del missing["direction_id"]
        self.reject(missing)

    def test_an_operational_source_or_scientific_basis_cannot_be_implied(self):
        self.reject(self.payload(kind="operational"))
        self.reject(self.payload(basis_refs=[{"kind": "direction", "id": "d1"}]))
        self.memory(kind="operational", basis_refs=[{"kind": "source", "id": "s3"}])
        self.reject(self.payload(basis_refs=[{"kind": "memory", "id": "m1"}]))
        unresolved = self.memory(
            basis_refs=[{"kind": "memory", "id": "m1"}],
            missing_basis=["No scientific evidence establishes this tentative proposition."],
        )
        self.assertEqual(
            unresolved["missing_basis"],
            ["No scientific evidence establishes this tentative proposition."],
        )

    def test_explicit_absence_of_evidence_does_not_require_fabricated_success(self):
        scientific = self.memory(
            basis_refs=[], missing_basis=["No representative observation yet."]
        )
        payload = self.payload(
            kind="operational",
            basis_refs=[],
            missing_basis=["No preserved receipt."],
            statement="An unconfirmed past failure was reported.",
        )
        del payload["direction_id"]
        operational = self.apply("memory", payload)
        self.assertEqual(scientific["basis_refs"], [])
        self.assertEqual(operational["basis_refs"], [])

    def test_stale_write_preserves_all_history(self):
        old = research.load(self.pod)["revision"]
        self.memory()
        before = (self.pod / "RESEARCH.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "Stale revision"):
            research.apply(self.pod, "memory", self.payload(), old)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_relations_require_earlier_records_reasons_and_same_kind_supersession(self):
        self.memory(kind="operational", basis_refs=[{"kind": "source", "id": "s3"}])
        for relation in (
            {"kind": "supersedes", "memory_id": "m1", "reason": "Cross-kind conversion."},
            {"kind": "contradicts", "memory_id": "m2", "reason": "Self reference."},
            {"kind": "contradicts", "memory_id": "m999", "reason": "Missing target."},
            {"kind": "contradicts", "memory_id": "m1", "reason": ""},
        ):
            with self.subTest(relation=relation):
                self.reject(self.payload(relations=[relation]))

    def test_saved_malformed_data_rejects_without_reset_or_partial_append(self):
        self.memory()
        self.memory(basis_refs=[{"kind": "finding", "id": "f1"}, {"kind": "memory", "id": "m1"}])
        original = research.load(self.pod)
        cases = [
            (0, "kind", "verified"),
            (0, "direction_id", "d999"),
            (0, "context", ""),
            (0, "basis_refs", [{"kind": "source", "id": "s999"}]),
            (0, "basis_refs", [{"kind": "memory", "id": "m2"}]),
            (
                0,
                "relations",
                [{"kind": "contradicts", "memory_id": "m2", "reason": "Future target."}],
            ),
            (1, "relations", [{"kind": "supersedes", "memory_id": "m1", "reason": ""}]),
        ]
        for index, field, value in cases:
            bad = copy.deepcopy(original)
            bad["memories"][index][field] = value
            raw = json.dumps(bad).encode()
            (self.pod / "RESEARCH.json").write_bytes(raw)
            with self.subTest(index=index, field=field):
                with self.assertRaises(ValueError):
                    self.query()
                with self.assertRaises(ValueError):
                    research.apply(self.pod, "memory", self.payload(), original["revision"])
                self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), raw)

    def test_recording_and_retrieval_do_not_execute_or_revise_scientific_history(self):
        store = Store(self.pod)
        store.record({"kind": "run", "id": "old", "data": {"state": "complete"}})
        before, registry = research.load(self.pod), store.entities()
        with (
            mock.patch.object(subprocess, "run") as run,
            mock.patch.object(subprocess, "Popen") as popen,
        ):
            self.memory(
                kind="operational",
                basis_refs=[{"kind": "source", "id": "s3"}],
                statement="A historical fixture reported a successful process.",
            )
            self.memory()
            for kind in ("all", "scientific", "operational"):
                self.query(kind=kind)
        run.assert_not_called()
        popen.assert_not_called()
        after = research.load(self.pod)
        for key in ("directions", "choices", "sources", "findings"):
            self.assertEqual(after[key], before[key])
        self.assertEqual(store.entities(), registry)
        self.assertFalse((self.pod / "runs").exists())

    def test_beta9_query_does_not_migrate_or_invent_memory(self):
        self.audit_result()
        before = (self.pod / "RESEARCH.json").read_bytes()
        result = self.query()
        self.assertEqual(result["matched_count"], 0)
        self.assertEqual(result["returned_count"], 0)
        self.assertEqual(result["omitted_count"], 0)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_successful_process_and_failed_scientific_criterion_remain_separate(self):
        operational = self.memory(
            kind="operational",
            basis_refs=[{"kind": "source", "id": "s3"}],
            statement="The synthetic receipt reported successful execution under runtime A.",
        )
        scientific = self.memory(
            statement="The synthetic scientific criterion failed despite process success."
        )
        self.apply(
            "direction",
            {
                **self.proposal,
                "question": "Transfer to a different runtime B?",
                "parent_direction_id": "d1",
                "relation": "branch",
            },
        )
        before = (self.pod / "RESEARCH.json").read_bytes()
        for kind, original in (("operational", operational), ("scientific", scientific)):
            result = self.query(kind=kind, question="d1")
            self.assertEqual(result["matched_count"], 1)
            item = result["records"][0]
            for key, value in original.items():
                self.assertEqual(item[key], value)
            self.assertNotIn(item["health"]["state"], ("verified", "current", "true"))
            self.assertEqual(item["direction_id"], "d1")
        self.assertEqual(self.query(question="d2")["matched_count"], 0)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_incoming_conflict_outside_question_filter_remains_visible(self):
        original = self.memory()
        self.apply(
            "direction",
            {
                **self.proposal,
                "question": "A different scoped question.",
                "parent_direction_id": "d1",
                "relation": "branch",
            },
        )
        self.memory(
            direction_id="d2",
            relations=[
                {
                    "kind": "contradicts",
                    "memory_id": "m1",
                    "reason": "Synthetic cross-question disagreement; transfer is disputed.",
                }
            ],
        )
        result = self.query(question="d1", limit=1)
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["omitted_count"], 0)
        self.assertEqual(result["records"][0]["id"], original["id"])
        self.assertIn("m2", result["records"][0]["health"]["contradicted_by"])
        self.assertIn("m2", result["related_omitted_ids"])

    def test_tiny_budget_does_not_return_claim_without_qualifications(self):
        self.memory()
        latest = self.memory(
            statement="A superficially positive synthetic claim.",
            context="X" * 4000,
            uncertainty="Critical limitation at the end of the record.",
            relations=[
                {
                    "kind": "contradicts",
                    "memory_id": "m1",
                    "reason": "Synthetic opposing interpretation.",
                }
            ],
        )
        tiny = self.query(limit=1, max_chars=1)
        self.assertEqual(tiny["records"], [])
        self.assertIn({"id": latest["id"], "reason": "text_budget"}, tiny["omitted"])
        self.assertEqual(tiny["matched_count"], tiny["returned_count"] + tiny["omitted_count"])
        full = self.query(limit=1, max_chars=200000)
        for key, value in latest.items():
            self.assertEqual(full["records"][0][key], value)
        self.assertIn("m1", full["related_omitted_ids"])

    def test_audit_basis_retains_drift_in_inputs_and_missing_report_without_repinning(self):
        self.audit_result()
        original = self.memory(basis_refs=[{"kind": "audit_result", "id": "ar1"}])
        before = (self.pod / "RESEARCH.json").read_bytes()
        (self.pod / "counts.json").write_text('{"count":36,"total":36}')
        (self.pod / "report.txt").unlink()
        item = self.query()["records"][0]
        self.assertEqual(item["health"]["state"], "limited")
        basis = {s["id"]: s for s in item["health"]["basis_sources"]}
        self.assertEqual(basis["s2"]["health"]["state"], "changed")
        self.assertEqual(basis["s4"]["health"]["state"], "missing")
        self.assertEqual(
            basis["s2"]["source"]["expected_sha256"],
            self.sources["s2"]["source"]["expected_sha256"],
        )
        for key, value in original.items():
            self.assertEqual(item[key], value)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_cross_question_audit_basis_exposes_origin_and_transfer_limit(self):
        self.audit_result()
        self.apply(
            "direction",
            {
                **self.proposal,
                "question": "Different population and runtime.",
                "parent_direction_id": "d1",
                "relation": "branch",
            },
        )
        self.memory(direction_id="d2", basis_refs=[{"kind": "audit_result", "id": "ar1"}])
        health = self.query(question="d2")["records"][0]["health"]
        self.assertIn("d1", [q["direction_id"] for q in health["basis_questions"]])
        self.assertTrue(any("transfer" in text.lower() for text in health["limitations"]))

    def test_memory_only_basis_is_not_recursively_expanded_or_counted_as_new_evidence(self):
        from research_pods.research import lineage as research_lineage

        self.memory()
        self.memory(
            basis_refs=[{"kind": "memory", "id": "m1"}],
            missing_basis=["This summary adds no direct evidence."],
        )
        with mock.patch.object(
            research_lineage, "inspect_file", side_effect=AssertionError("Recursive source read")
        ):
            item = self.query(limit=1)["records"][0]
        self.assertEqual(item["basis_refs"], [{"kind": "memory", "id": "m1"}])
        self.assertEqual(item["health"]["basis_source_ids"], [])
        self.assertEqual(item["health"]["state"], "limited")

    def test_source_replaced_by_symlink_is_unavailable_and_never_embedded(self):
        self.memory(basis_refs=[{"kind": "source", "id": "s2"}])
        secret = self.pod / "credentials.json"
        secret.write_text("SYNTHETIC-SECRET-MARKER")
        path = self.pod / "counts.json"
        path.unlink()
        path.symlink_to(secret)
        before = (self.pod / "RESEARCH.json").read_bytes()
        result = self.query()
        basis = result["records"][0]["health"]["basis_sources"][0]
        self.assertEqual(basis["health"]["state"], "unavailable")
        self.assertNotIn("SYNTHETIC-SECRET-MARKER", json.dumps(result))
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_superseded_finding_basis_exposes_revision_without_rewriting_memory(self):
        original = self.memory()
        revised_path = self.pod / "revised-counts.json"
        revised_path.write_text('{"count":31,"total":36}')
        revised_source = self.apply(
            "source",
            {
                "direction_id": "d1",
                "role": "observation",
                "author": "validator",
                "source": {
                    "kind": "file",
                    "path": revised_path.name,
                    "expected_sha256": hashlib.sha256(revised_path.read_bytes()).hexdigest(),
                },
            },
        )
        old = research.load(self.pod)["findings"][0]
        correction = {key: value for key, value in old.items() if key not in ("id", "recorded_at")}
        correction.update(
            claim="The previous interpretation needs a narrower scope.",
            supersedes="f1",
            observation_ids=[revised_source["id"]],
        )
        self.apply("finding", correction)
        before = (self.pod / "RESEARCH.json").read_bytes()
        self.assertEqual(research.view(self.pod)["finding_health"]["f1"]["superseded_by"], ["f2"])
        item = self.query()["records"][0]
        self.assertIn(
            "f2",
            json.dumps(item["health"]),
            "A cited finding revision is hidden from compact memory reuse",
        )
        self.assertEqual(item["health"]["state"], "limited")
        self.assertTrue(
            any("f1" in note and "f2" in note for note in item["health"]["limitations"])
        )
        self.assertEqual(
            item["health"]["basis_revisions"],
            [{"kind": "finding", "id": "f1", "relation": "superseded_by", "record_ids": ["f2"]}],
        )
        self.assertEqual(item["health"]["basis_source_ids"], ["s1", "s2"])
        for key, value in original.items():
            self.assertEqual(item[key], value)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)

    def test_identical_evidence_under_different_paths_remains_dependent_outside_filter(self):
        first = self.memory(basis_refs=[{"kind": "source", "id": "s2"}])
        duplicate = self.pod / "duplicate-counts.json"
        duplicate.write_bytes((self.pod / "counts.json").read_bytes())
        source = self.apply(
            "source",
            {
                "direction_id": "d1",
                "role": "observation",
                "author": "validator",
                "source": {
                    "kind": "file",
                    "path": duplicate.name,
                    "expected_sha256": hashlib.sha256(duplicate.read_bytes()).hexdigest(),
                },
            },
        )
        self.memory(kind="operational", basis_refs=[{"kind": "source", "id": source["id"]}])
        result = self.query(kind="scientific", limit=1)
        self.assertEqual(result["records"][0]["id"], first["id"])
        self.assertEqual(result["records"][0]["health"]["shared_with"], ["m2"])
        self.assertIn("m2", result["related_omitted_ids"])
        self.assertEqual(result["omitted_count"], 0)

    def test_corrected_audit_basis_exposes_revision_without_rewriting_memory(self):
        first = self.audit_result()
        original = self.memory(basis_refs=[{"kind": "audit_result", "id": "ar1"}])
        correction = {
            key: value for key, value in first.items() if key not in ("id", "recorded_at")
        }
        correction.update(
            conclusion="challenged",
            answer="The original scoped answer is challenged.",
            corrects_result_id="ar1",
            correction_reason="The original interpretation omitted a relevant limitation.",
        )
        self.apply("audit-result", correction)
        before = (self.pod / "RESEARCH.json").read_bytes()
        self.assertEqual(
            research.view(self.pod)["audit_result_health"]["ar1"]["corrected_by"], ["ar2"]
        )
        item = self.query()["records"][0]
        self.assertIn(
            "ar2",
            json.dumps(item["health"]),
            "A cited audit correction is hidden from compact memory reuse",
        )
        self.assertEqual(item["health"]["state"], "limited")
        self.assertTrue(
            any("ar1" in note and "ar2" in note for note in item["health"]["limitations"])
        )
        self.assertEqual(
            item["health"]["basis_revisions"],
            [
                {
                    "kind": "audit_result",
                    "id": "ar1",
                    "relation": "corrected_by",
                    "record_ids": ["ar2"],
                }
            ],
        )
        self.assertEqual(item["health"]["basis_source_ids"], ["s1", "s2", "s4"])
        for key, value in original.items():
            self.assertEqual(item[key], value)
        self.assertEqual((self.pod / "RESEARCH.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
