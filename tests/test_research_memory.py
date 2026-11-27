"""Scoped memory and retrieval contracts; no scientific or capability certification."""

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
from research_pods.pod.registry import Store
from research_pods.research import ledger as research
from research_pods.research import lineage as research_lineage


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "pod.json").write_text("{}")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.apply("direction", self.proposal)
        self.add_source("measurement.txt", "measurement")
        self.add_source("observation.txt", "observation")
        self.apply(
            "finding",
            {
                "direction_id": "d1",
                "author": "fixture",
                "claim": "The criterion failed.",
                "rival": "Only fixture behavior was observed.",
                "limits": "No external validity claim.",
                "status": "interpreted",
                "measurement_ids": ["s1"],
                "observation_ids": ["s2"],
                "missing_inputs": [],
            },
        )

    def apply(self, operation, payload):
        return research.apply(self.root, operation, payload, research.load(self.root)["revision"])[
            "record"
        ]

    def add_source(self, path, role, direction="d1"):
        raw = ("Unexpanded raw fixture data: " + path).encode()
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

    def payload(self, kind="scientific", **changes):
        return {
            "kind": kind,
            "direction_id": "d1",
            "statement": "The criterion failure leaves this interpretation unresolved.",
            "context": "Pinned fixture, runtime A, hardware B and this measurement only.",
            "basis_refs": [{"kind": "finding", "id": "f1"}]
            if kind == "scientific"
            else [{"kind": "source", "id": "s2"}],
            "missing_basis": [],
            "uncertainty": "Transfer to other contexts is unestablished.",
            "revise_when": "A bounded check in the target context changes the evidence.",
            "author": "fixture-author",
            "relations": [],
            **changes,
        }

    def query(self, **options):
        return research.memory_query(self.root, **options)

    def assert_rejected(self, payload):
        before = (self.root / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.apply("memory", payload)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_legacy_view_is_empty_without_migration(self):
        before = (self.root / "RESEARCH.json").read_bytes()
        view = research.view(self.root)
        self.assertEqual(view["memories"], [])
        self.assertEqual(view["memory_health"], {})
        self.assertEqual(self.query(question="d1")["matched_count"], 0)
        self.assertNotIn("memories", research.load(self.root))
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_scientific_requires_exact_question_and_evidence_or_explicit_gap(self):
        for changes in (
            {"direction_id": "latest"},
            {"direction_id": "d99"},
            {"direction_id": None},
            {"direction_id": True},
            {"basis_refs": []},
        ):
            self.assert_rejected(self.payload(**changes))
        missing_question = self.payload()
        del missing_question["direction_id"]
        self.assert_rejected(missing_question)
        entry = self.apply(
            "memory", self.payload(basis_refs=[], missing_basis=["No adequate observation exists."])
        )
        self.assertEqual(entry["id"], "m1")
        self.assertEqual(research.view(self.root)["memory_health"]["m1"]["state"], "limited")

    def test_operational_failure_retains_context_and_is_never_current_capability(self):
        payload = self.payload(
            "operational", statement="This parser failed for the pinned fixture under runtime A."
        )
        del payload["direction_id"]
        original = self.apply("memory", payload)
        result = self.query(kind="operational")
        record = result["records"][0]
        self.assertEqual(record["id"], original["id"])
        for key in ("statement", "context", "uncertainty", "revise_when"):
            self.assertEqual(record[key], original[key])
        self.assertIn("historical observations", result["scope"])
        self.assertIn("not current capability", result["scope"])
        self.assertNotIn("verified", record["health"]["state"])
        self.assertFalse(any(s["health"]["receipt"] for s in record["health"]["basis_sources"]))
        self.assert_rejected(
            self.payload("operational", basis_refs=[{"kind": "finding", "id": "f1"}])
        )

    def test_reference_validation_and_context_only_memories(self):
        self.apply("memory", self.payload("operational"))
        for refs in (
            [{"kind": "source", "id": "absent"}],
            [{"kind": "run", "id": "untracked"}],
            [{"kind": "memory", "id": "m2"}],
            [{"kind": "source", "id": True}],
            [{"kind": "finding", "id": "f1"}] * 2,
            [None],
            [],
            "s1",
        ):
            self.assert_rejected(self.payload(basis_refs=refs))
        self.assert_rejected(self.payload(basis_refs=[{"kind": "memory", "id": "m1"}]))
        record = self.apply(
            "memory",
            self.payload(
                basis_refs=[{"kind": "memory", "id": "m1"}],
                missing_basis=["An operational observation is not scientific evidence by itself."],
            ),
        )
        health = research.view(self.root)["memory_health"][record["id"]]
        self.assertEqual(health["basis_source_ids"], [])
        self.assertEqual(health["state"], "limited")

    def test_cross_question_basis_exposes_origin_without_inferred_transfer(self):
        self.apply(
            "direction",
            {
                **self.proposal,
                "question_key": "new-question",
                "parent_direction_id": "d1",
                "relation": "branch",
            },
        )
        self.apply("memory", self.payload(direction_id="d2"))
        result = self.query(question="d2")
        health = result["records"][0]["health"]
        self.assertTrue(any(q["direction_id"] == "d1" for q in health["basis_questions"]))
        self.assertTrue(any("transfer" in item.lower() for item in health["limitations"]))
        self.assertEqual(self.query(question="d1")["matched_count"], 0)
        with self.assertRaises(ValueError):
            self.query(question="new-question")

    def test_corrections_and_contradictions_preserve_old_records_and_kind(self):
        first = self.apply("memory", self.payload())
        second = self.apply(
            "memory",
            self.payload(
                statement="A contrary scoped interpretation.",
                relations=[
                    {
                        "kind": "contradicts",
                        "memory_id": "m1",
                        "reason": "A surviving rival changes interpretation.",
                    }
                ],
            ),
        )
        third = self.apply(
            "memory",
            self.payload(
                relations=[
                    {"kind": "supersedes", "memory_id": "m1", "reason": "Narrow the earlier claim."}
                ]
            ),
        )
        view = research.view(self.root)
        self.assertEqual(view["memories"], [first, second, third])
        self.assertEqual(view["memory_health"]["m1"]["contradicted_by"], ["m2"])
        self.assertEqual(view["memory_health"]["m1"]["superseded_by"], ["m3"])
        self.assert_rejected(
            self.payload(
                "operational",
                relations=[
                    {"kind": "supersedes", "memory_id": "m1", "reason": "Cannot convert kinds."}
                ],
            )
        )
        for relation in (
            {"kind": "supersedes", "memory_id": "m99", "reason": "Missing"},
            {"kind": "contradicts", "memory_id": "m4", "reason": "Self reference"},
            {"kind": "contradicts", "memory_id": "m1", "reason": ""},
        ):
            self.assert_rejected(self.payload(relations=[relation]))

    def test_scoped_filters_counts_and_related_entries_outside_window(self):
        self.apply("memory", self.payload())
        self.apply("memory", self.payload("operational"))
        self.apply(
            "memory",
            self.payload(
                relations=[
                    {"kind": "contradicts", "memory_id": "m1", "reason": "Explicit disagreement."}
                ]
            ),
        )
        result = self.query(question="d1", kind="scientific", limit=1)
        self.assertEqual([r["id"] for r in result["records"]], ["m3"])
        self.assertEqual(
            (result["matched_count"], result["returned_count"], result["omitted_count"]), (2, 1, 1)
        )
        self.assertEqual(result["record_limit_omitted_count"], 1)
        self.assertIn("m1", result["related_omitted_ids"])
        self.assertEqual(result["related_omitted_count"], len(result["related_omitted_ids"]))
        self.assertEqual(self.query(kind="operational")["matched_count"], 1)
        self.assertEqual(self.query(kind="all")["matched_count"], 3)

    def test_incoming_conflict_outside_kind_filter_is_visible(self):
        self.apply("memory", self.payload())
        self.apply(
            "memory",
            self.payload(
                "operational",
                relations=[
                    {
                        "kind": "contradicts",
                        "memory_id": "m1",
                        "reason": "This operational premise differs.",
                    }
                ],
            ),
        )
        result = self.query(kind="scientific", limit=1)
        self.assertEqual(result["records"][0]["health"]["contradicted_by"], ["m2"])
        self.assertIn("m2", result["related_omitted_ids"])
        self.assertEqual(result["omitted_count"], 0)

    def test_record_text_budget_never_truncates_qualifications_or_backfills_window(self):
        self.apply("memory", self.payload(context="A long context: " + "x" * 4000))
        self.apply("memory", self.payload(context="A different long context: " + "y" * 4000))
        tiny = self.query(limit=1, max_chars=1)
        self.assertEqual(tiny["records"], [])
        self.assertEqual(tiny["omitted"], [{"id": "m2", "reason": "text_budget"}])
        self.assertEqual((tiny["omitted_count"], tiny["record_limit_omitted_count"]), (2, 1))
        full = self.query(limit=2, max_chars=200000)
        sizes = [
            len(json.dumps(r, ensure_ascii=False, separators=(",", ":"))) for r in full["records"]
        ]
        exact = self.query(limit=2, max_chars=sizes[0])
        self.assertEqual([r["id"] for r in exact["records"]], ["m2"])
        self.assertEqual(exact["records"][0], full["records"][0])
        self.assertEqual(exact["used_chars"], sizes[0])
        self.assertEqual(exact["omitted"], [{"id": "m1", "reason": "text_budget"}])

    def test_source_drift_and_reused_basis_do_not_modify_memories_or_pins(self):
        self.apply("memory", self.payload())
        self.apply(
            "memory", self.payload("operational", basis_refs=[{"kind": "source", "id": "s1"}])
        )
        before = (self.root / "RESEARCH.json").read_bytes()
        (self.root / "measurement.txt").write_text("Changed after memory was recorded")
        view = research.view(self.root)
        self.assertEqual(view["memory_health"]["m1"]["state"], "limited")
        self.assertEqual(view["memory_health"]["m1"]["shared_with"], ["m2"])
        self.assertEqual(view["memory_health"]["m2"]["shared_with"], ["m1"])
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_direct_finding_revision_is_visible_without_reading_its_new_evidence(self):
        original = self.apply("memory", self.payload())
        self.add_source("new-observation.txt", "observation")
        prior = research.load(self.root)["findings"][0]
        revised = {key: value for key, value in prior.items() if key not in ("id", "recorded_at")}
        revised.update(supersedes="f1", observation_ids=["s3"], claim="A revised scoped claim.")
        self.apply("finding", revised)
        before = (self.root / "RESEARCH.json").read_bytes()
        inspect, seen = research_lineage.inspect_file, []

        def observe(directory_fd, path, budget):
            seen.append(path)
            return inspect(directory_fd, path, budget)

        with patch.object(research_lineage, "inspect_file", side_effect=observe):
            record = self.query()["records"][0]
        self.assertEqual(
            record["health"]["basis_revisions"],
            [{"kind": "finding", "id": "f1", "relation": "superseded_by", "record_ids": ["f2"]}],
        )
        self.assertEqual(record["health"]["basis_source_ids"], ["s1", "s2"])
        self.assertTrue(any("review" in item for item in record["health"]["limitations"]))
        self.assertNotIn("new-observation.txt", seen)
        for key, value in original.items():
            self.assertEqual(record[key], value)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_query_inspects_selected_direct_basis_only_without_running_or_creating_registry(self):
        self.apply("memory", self.payload())
        self.add_source("unrelated.txt", "protocol")
        self.apply(
            "memory", self.payload("operational", basis_refs=[{"kind": "source", "id": "s3"}])
        )
        before = (self.root / "RESEARCH.json").read_bytes()
        inspect, seen = research_lineage.inspect_file, []

        def observe(directory_fd, path, budget):
            seen.append(path)
            return inspect(directory_fd, path, budget)

        with (
            patch.object(research_lineage, "inspect_file", side_effect=observe),
            patch.object(
                subprocess, "Popen", side_effect=AssertionError("Memory cannot start a process")
            ),
        ):
            result = self.query(kind="operational")
        self.assertEqual(set(seen), {"unrelated.txt"})
        self.assertNotIn("Unexpanded raw fixture data", json.dumps(result))
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        self.assertFalse((self.root / "runs").exists())
        self.assertFalse((self.root / ".pod").exists())

    def test_operational_receipt_exposes_actual_observation_time(self):
        store = Store(self.root)
        receipt = {
            "run_id": "r1",
            "state": "failed",
            "returncode": 1,
            "started_at": "2020-01-01T00:00:00+00:00",
            "finished_at": "2020-01-01T00:00:01+00:00",
        }
        store.record(
            {
                "kind": "run",
                "id": "r1",
                "data": {
                    "state": "failed",
                    "started_at": receipt["started_at"],
                    "finished_at": receipt["finished_at"],
                    "runner": {"source": "pod.run-wrapper", "returncode": 1},
                },
            },
            runner=True,
        )
        folder = self.root / "runs" / "r1"
        folder.mkdir(parents=True)
        (folder / "runner-receipt.json").write_text(json.dumps(receipt))
        store.record(
            {
                "kind": "artifact",
                "id": "r1-receipt",
                "data": {"run_id": "r1", "path": "runs/r1/runner-receipt.json"},
            }
        )
        source = self.apply(
            "source",
            {
                "direction_id": "d1",
                "role": "observation",
                "author": "fixture",
                "source": {"kind": "artifact", "artifact_id": "r1-receipt", "run_id": "r1"},
            },
        )
        entry = self.apply(
            "memory",
            self.payload("operational", basis_refs=[{"kind": "source", "id": source["id"]}]),
        )
        basis = self.query(kind="operational")["records"][0]["health"]["basis_sources"][0]
        self.assertEqual(basis["health"]["receipt"]["finished_at"], receipt["finished_at"])
        self.assertNotEqual(entry["recorded_at"], receipt["finished_at"])

    def test_invalid_query_arguments_and_unknown_question_fail_readably(self):
        for options in (
            {"limit": True},
            {"limit": 0},
            {"limit": 101},
            {"max_chars": False},
            {"max_chars": 0},
            {"max_chars": 200001},
            {"kind": "verified"},
            {"kind": []},
            {"question": "d99"},
            {"question": True},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.query(**options)

    def test_saved_memory_corruption_is_rejected_before_any_append(self):
        self.apply("memory", self.payload())
        original = research.load(self.root)
        cases = [
            (("memories",), {}),
            (("memories", 0), None),
            (("memories", 0), {}),
            (("memories", 0), []),
            (("memories", 0, "id"), "m2"),
            (("memories", 0, "kind"), "fact"),
            (("memories", 0, "direction_id"), "d99"),
            (("memories", 0, "context"), ""),
            (("memories", 0, "missing_basis"), None),
            (("memories", 0, "basis_refs"), [{"kind": "memory", "id": "m1"}]),
            (
                ("memories", 0, "relations"),
                [{"kind": "supersedes", "memory_id": "m1", "reason": "Self"}],
            ),
            (("memories", 0, "recorded_at"), "yesterday"),
        ]
        for path, value in cases:
            bad = copy.deepcopy(original)
            parent = bad
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = value
            raw = json.dumps(bad).encode()
            (self.root / "RESEARCH.json").write_bytes(raw)
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    research.view(self.root)
                with self.assertRaises(ValueError):
                    research.apply(self.root, "memory", self.payload(), original["revision"])
                self.assertEqual((self.root / "RESEARCH.json").read_bytes(), raw)

    def test_concurrent_memory_appends_have_one_winner(self):
        at = research.load(self.root)["revision"]
        path = self.root / "memory.json"
        path.write_text(json.dumps(self.payload()))
        cmd = [
            sys.executable,
            str(ROOT / "tools/pod_research.py"),
            "memory",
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
        self.assertEqual([m["id"] for m in research.load(self.root)["memories"]], ["m1"])


if __name__ == "__main__":
    unittest.main()
