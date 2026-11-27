"""Lineage contracts use local fixtures, not new scientific observations."""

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
from research_pods.research import lineage as lineage


class LineageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "pod.json").write_text('{"schema_version":1}')
        example = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
        self.proposal = {
            key: example[key] for key in (*research.DIRECTION_FIELDS, "note") if key in example
        }

    def apply(self, operation, payload):
        return research.apply(self.root, operation, payload, research.load(self.root)["revision"])[
            "record"
        ]

    def direction(self, **fields):
        return self.apply("direction", {**self.proposal, **fields})

    def local_source(self, direction="d1", role="measurement", path="contract.txt", **fields):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists():
            file.write_text("Preserved source for a local software fixture.\n")
        source = {
            "kind": "file",
            "path": path,
            "expected_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
            **fields,
        }
        return self.apply(
            "source",
            {"direction_id": direction, "role": role, "author": "fixture-author", "source": source},
        )

    def registry(self):
        store = Store(self.root)
        store.record({"kind": "run", "id": "run-1", "data": {"state": "planned"}})
        return store

    def artifact_source(self, artifact="contract", run="run-1", direction="d1", role="measurement"):
        return self.apply(
            "source",
            {
                "direction_id": direction,
                "role": role,
                "author": "fixture-author",
                "source": {"kind": "artifact", "artifact_id": artifact, "run_id": run},
            },
        )

    def finding(self, **fields):
        return self.apply(
            "finding",
            {
                "direction_id": "d1",
                "author": "fixture-author",
                "claim": "The replay changes the next question.",
                "rival": "Task mix differs.",
                "limits": "Software replay only.",
                "status": "interpreted",
                "measurement_ids": ["s1"],
                "observation_ids": ["s2"],
                "missing_inputs": [],
                **fields,
            },
        )

    def assert_rejected(self, operation, payload):
        before = (self.root / "RESEARCH.json").read_bytes()
        with self.assertRaises(ValueError):
            self.apply(operation, payload)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_legacy_directions_remain_unlinked_without_read_migration(self):
        self.direction()
        before = (self.root / "RESEARCH.json").read_bytes()
        view = research.view(self.root)
        self.assertNotIn("question_key", view["directions"][0])
        self.assertEqual(view["sources"], [])
        self.assertEqual(view["findings"], [])
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        child = self.direction(
            question_key="new-question", parent_direction_id="d1", relation="branch"
        )
        self.assertEqual(child["question_revision"], 1)
        self.assertNotIn("question_key", research.load(self.root)["directions"][0])

    def test_explicit_identity_parent_and_key_revisions(self):
        self.direction(question_key="transfer")
        child = self.direction(
            question_key="transfer", parent_direction_id="d1", relation="refinement"
        )
        self.assertEqual(child["question_revision"], 2)
        self.direction(question_key="alternative", parent_direction_id="d1", relation="branch")
        reopen = self.direction(
            question_key="transfer", parent_direction_id="d2", relation="reopening"
        )
        self.assertEqual(reopen["question_revision"], 3)
        self.assertEqual(len(research.load(self.root)["directions"]), 4)
        self.assertIsNone(research.view(self.root)["choice"])
        for invalid in (
            {"parent_direction_id": "d99", "relation": "branch"},
            {"parent_direction_id": "d1"},
            {"relation": "replacement"},
            {"question_revision": 5},
            {"question_key": True},
            {"parent_direction_id": "d1", "relation": "similar"},
        ):
            self.assert_rejected("direction", {**self.proposal, **invalid})

    def test_concurrent_key_revisions_have_one_winner(self):
        self.direction(question_key="transfer")
        input_file = self.root / "input.json"
        input_file.write_text(
            json.dumps(
                {
                    **self.proposal,
                    "question_key": "transfer",
                    "parent_direction_id": "d1",
                    "relation": "refinement",
                }
            )
        )
        command = [
            sys.executable,
            str(ROOT / "tools/pod_research.py"),
            "direction",
            str(self.root),
            "--file",
            str(input_file),
            "--at",
            "1",
        ]
        jobs = [
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(2)
        ]
        results = [job.communicate(timeout=10) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1], results)
        self.assertTrue(any(b"Stale revision" in error for _, error in results), results)
        self.assertEqual(research.load(self.root)["directions"][-1]["question_revision"], 2)

    def test_local_pin_survives_changed_and_missing_bytes(self):
        self.direction()
        source = self.local_source()
        expected = source["source"]["expected_sha256"]
        first = research.view(self.root)["source_health"]["s1"]
        self.assertEqual(first["state"], "matching")
        (self.root / "contract.txt").write_text("Changed after attachment")
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["state"], "changed")
        (self.root / "contract.txt").unlink()
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["state"], "missing")
        self.assertEqual(
            research.load(self.root)["sources"][0]["source"]["expected_sha256"], expected
        )

    def test_registered_pin_is_not_replaced_by_changed_current_bytes(self):
        self.direction()
        store = self.registry()
        (self.root / "contract.txt").write_text("Original contract")
        store.record(
            {
                "kind": "artifact",
                "id": "contract",
                "data": {"run_id": "run-1", "path": "contract.txt"},
            }
        )
        expected = hashlib.sha256(b"Original contract").hexdigest()
        (self.root / "contract.txt").write_text("Changed before association")
        source = self.artifact_source()
        self.assertEqual(source["source"]["expected_sha256"], expected)
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["state"], "changed")
        for source in (
            {"kind": "artifact", "artifact_id": "contract", "run_id": "wrong-run"},
            {"kind": "artifact", "artifact_id": "absent", "run_id": "run-1"},
        ):
            self.assert_rejected(
                "source",
                {
                    "direction_id": "d1",
                    "role": "measurement",
                    "author": "fixture",
                    "source": source,
                },
            )

    def test_mutable_registered_artifact_never_looks_pinned(self):
        self.direction()
        store = self.registry()
        (self.root / "draft.txt").write_text("Draft")
        store.record(
            {
                "kind": "artifact",
                "id": "draft",
                "data": {"run_id": "run-1", "path": "draft.txt", "mutable": True},
            }
        )
        self.artifact_source("draft")
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["state"], "mutable")
        self.assertIsNone(research.load(self.root)["sources"][0]["source"]["expected_sha256"])
        store.record({"kind": "artifact", "id": "draft", "data": {"mutable": False}})
        self.assertNotEqual(research.view(self.root)["source_health"]["s1"]["state"], "matching")

    def test_registry_unavailable_does_not_erase_saved_source_or_initialize_database(self):
        self.direction()
        self.local_source()
        research.view(self.root)
        self.assertFalse((self.root / ".pod").exists())
        store = self.registry()
        store.record(
            {
                "kind": "artifact",
                "id": "contract",
                "data": {"run_id": "run-1", "path": "contract.txt"},
            }
        )
        self.artifact_source()
        (self.root / ".pod" / "dashboard.sqlite3").unlink()
        self.assertEqual(research.view(self.root)["source_health"]["s2"]["state"], "unavailable")
        self.assertFalse((self.root / ".pod" / "dashboard.sqlite3").exists())

    def test_cross_question_reuse_is_explicit_and_visible(self):
        self.direction(question_key="first")
        self.local_source(role="observation", path="observation.json")
        self.direction(question_key="second", parent_direction_id="d1", relation="branch")
        self.local_source(direction="d2", role="observation", path="observation.json")
        view = research.view(self.root)
        self.assertEqual(view["source_health"]["s1"]["shared_with"], ["d2"])
        self.assertEqual(view["source_health"]["s2"]["shared_with"], ["d1"])
        self.assertEqual(
            view["sources"][0]["source"]["expected_sha256"],
            view["sources"][1]["source"]["expected_sha256"],
        )

    def test_copied_content_at_distinct_paths_is_visible_across_questions(self):
        self.direction(question_key="first")
        self.local_source(role="observation", path="original.json")
        self.direction(question_key="second", parent_direction_id="d1", relation="branch")
        (self.root / "copy.json").write_bytes((self.root / "original.json").read_bytes())
        self.local_source(direction="d2", role="observation", path="copy.json")
        view = research.view(self.root)
        self.assertEqual(view["source_health"]["s1"]["shared_with"], ["d2"])
        self.assertEqual(view["source_health"]["s2"]["shared_with"], ["d1"])

    def test_missing_required_input_is_an_explicit_unresolved_finding(self):
        self.direction()
        self.local_source(role="observation", path="observation.json")
        finding = self.finding(
            status="unresolved",
            measurement_ids=[],
            observation_ids=["s1"],
            missing_inputs=[
                {"role": "measurement", "reason": "The original contract is unavailable."}
            ],
        )
        self.assertEqual(finding["status"], "unresolved")
        self.assertEqual(research.view(self.root)["finding_health"]["f1"]["state"], "limited")
        for change in (
            {"status": "interpreted"},
            {"missing_inputs": []},
            {"observation_ids": ["absent"]},
            {"measurement_ids": ["s1"]},
        ):
            payload = {
                key: value for key, value in finding.items() if key not in ("id", "recorded_at")
            }
            self.assert_rejected("finding", {**payload, **change})

    def test_finding_corrections_append_and_keep_exact_source_roles(self):
        self.direction()
        self.local_source()
        self.local_source(role="observation", path="observation.json")
        first = self.finding()
        self.finding(claim="A corrected limited interpretation.", supersedes="f1")
        view = research.view(self.root)
        self.assertEqual(view["findings"][0], first)
        self.assertEqual(view["finding_health"]["f1"]["superseded_by"], ["f2"])
        self.assertEqual(view["finding_health"]["f2"]["state"], "linked")
        self.direction()
        payload = {key: value for key, value in first.items() if key not in ("id", "recorded_at")}
        self.assert_rejected("finding", {**payload, "direction_id": "d2"})
        self.assert_rejected("finding", {**payload, "supersedes": "f99"})
        self.assert_rejected("finding", {**payload, "measurement_ids": ["s2"]})

    def test_post_run_association_requires_a_matching_terminal_receipt(self):
        self.direction()
        store = self.registry()
        folder = self.root / "runs" / "run-1"
        folder.mkdir(parents=True)
        receipt = {
            "run_id": "run-1",
            "state": "failed",
            "returncode": 1,
            "started_at": "2020-01-01T00:00:00+00:00",
            "finished_at": "2020-01-01T00:00:01+00:00",
        }
        store.record(
            {
                "kind": "run",
                "id": "run-1",
                "data": {
                    "state": receipt["state"],
                    "started_at": receipt["started_at"],
                    "finished_at": receipt["finished_at"],
                    "runner": {"source": "pod.run-wrapper", "returncode": receipt["returncode"]},
                },
            },
            runner=True,
        )
        (folder / "runner-receipt.json").write_text(json.dumps(receipt))
        store.record(
            {
                "kind": "artifact",
                "id": "run-1-receipt",
                "data": {"run_id": "run-1", "path": "runs/run-1/runner-receipt.json"},
            }
        )
        self.local_source(run_id="run-1")
        health = research.view(self.root)["source_health"]["s1"]
        self.assertEqual(health["timing"], "after_run")
        self.assertEqual(health["receipt"]["state"], "failed")
        before = (self.root / "RESEARCH.json").read_bytes()
        store.record(
            {"kind": "run", "id": "run-1", "data": {"started_at": "2021-01-01T00:00:00+00:00"}}
        )
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["timing"], "unknown")
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        store.record({"kind": "run", "id": "run-1", "data": {"started_at": receipt["started_at"]}})
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["timing"], "after_run")
        (folder / "runner-receipt.json").write_text("{}")
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["timing"], "unknown")

    def test_secret_traversal_and_symlink_sources_are_rejected(self):
        self.direction()
        target = self.root / "target.txt"
        target.write_text("source")
        (self.root / "alias.txt").symlink_to(target)
        (self.root / "via").symlink_to(self.root, target_is_directory=True)
        for path in (
            ".env",
            "../outside",
            "/outside",
            "credentials.json",
            "secret.key",
            "alias.txt",
            "via/target.txt",
        ):
            payload = {
                "direction_id": "d1",
                "role": "measurement",
                "author": "fixture",
                "source": {"kind": "file", "path": path, "expected_sha256": "a" * 64},
            }
            self.assert_rejected("source", payload)

    def test_missing_or_oversize_sources_cannot_appear_matching(self):
        self.direction()
        self.apply(
            "source",
            {
                "direction_id": "d1",
                "role": "measurement",
                "author": "fixture",
                "source": {"kind": "file", "path": "missing.txt", "expected_sha256": "a" * 64},
            },
        )
        with (self.root / "large.bin").open("wb") as file:
            file.truncate(16 * 1024 * 1024 + 1)
        self.apply(
            "source",
            {
                "direction_id": "d1",
                "role": "observation",
                "author": "fixture",
                "source": {"kind": "file", "path": "large.bin", "expected_sha256": "a" * 64},
            },
        )
        view = research.view(self.root)
        self.assertEqual(view["source_health"]["s1"]["state"], "missing")
        self.assertEqual(view["source_health"]["s2"]["state"], "unhashed")

    def test_cached_hash_retains_check_time_and_never_bypasses_symlink_check(self):
        self.direction()
        self.local_source()
        first = research.view(self.root)["source_health"]["s1"]
        second = research.view(self.root)["source_health"]["s1"]
        self.assertEqual(first["hash_basis"], "content")
        self.assertEqual(second["hash_basis"], "unchanged_metadata")
        self.assertEqual(first["checked_at"], second["checked_at"])
        target = self.root / "target.txt"
        (self.root / "contract.txt").rename(target)
        (self.root / "contract.txt").symlink_to(target)
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["state"], "unavailable")

    def test_view_hash_budget_keeps_source_explicitly_unhashed(self):
        self.direction()
        self.local_source()
        before = (self.root / "RESEARCH.json").read_bytes()
        with patch.object(lineage, "MAX_VIEW_BYTES", 1):
            health = research.view(self.root)["source_health"]["s1"]
        self.assertEqual(health["state"], "unhashed")
        self.assertIsNone(health["actual_sha256"])
        self.assertTrue(any("budget" in item for item in health["limitations"]))
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        self.assertEqual(research.view(self.root)["source_health"]["s1"]["state"], "matching")

    def test_saved_lineage_corruption_is_rejected_before_append(self):
        self.direction(question_key="q")
        self.local_source()
        self.local_source(role="observation", path="observation.json")
        self.finding()
        original = research.load(self.root)
        cases = [
            (("directions", 0, "question_revision"), True),
            (("directions", 0, "question_revision"), 2),
            (("sources", 0, "direction_id"), "d99"),
            (("sources", 0, "source", "expected_sha256"), "invalid"),
            (("sources", 0, "source", "path"), "../outside"),
            (("findings", 0, "observation_ids"), ["s1"]),
            (("findings", 0, "supersedes"), "f1"),
        ]
        for path, value in cases:
            bad = copy.deepcopy(original)
            node = bad
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = value
            raw = json.dumps(bad).encode()
            (self.root / "RESEARCH.json").write_bytes(raw)
            with self.subTest(path=path), self.assertRaises(ValueError):
                research.view(self.root)
            with self.assertRaises(ValueError):
                research.apply(self.root, "direction", self.proposal, original["revision"])
            self.assertEqual((self.root / "RESEARCH.json").read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
