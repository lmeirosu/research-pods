import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research_pods.research import ledger as research

ROOT = Path(__file__).resolve().parents[1]


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "pod.json").write_text("{}")
        self.proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())

    def add_direction(self):
        return research.apply(
            self.root, "direction", self.proposal, research.load(self.root)["revision"]
        )

    def choice(self):
        return {
            "direction_id": "d1",
            "option_id": "narrow",
            "author": "methods",
            "reason": "Calibration does not transfer.",
            "dissent": "The failure mechanism remains unresolved.",
        }

    def test_direction_and_dissent_survive_without_starting_a_run(self):
        self.add_direction()
        research.apply(self.root, "choose", self.choice(), 1)
        value = research.view(self.root)
        self.assertEqual(value["choice"]["dissent"], self.choice()["dissent"])
        self.assertFalse((self.root / "runs").exists())
        self.add_direction()
        self.assertIsNone(research.view(self.root)["choice"])
        self.assertEqual(len(research.load(self.root)["choices"]), 1)

    def test_stale_and_missing_choices_do_not_change_evidence(self):
        self.add_direction()
        before = (self.root / "RESEARCH.json").read_bytes()
        for at, change in [(0, {}), (1, {"option_id": "unknown"}), (1, {"direction_id": "d9"})]:
            with self.assertRaises(ValueError):
                research.apply(self.root, "choose", {**self.choice(), **change}, at)
            self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_invalid_option_rejects_entire_direction(self):
        for key, value in [("kind", "vote"), ("id", "bad/path"), ("rival", "")]:
            bad = copy.deepcopy(self.proposal)
            bad["options"][1][key] = value
            with self.assertRaises(ValueError):
                research.apply(self.root, "direction", bad, 0)
            self.assertFalse((self.root / "RESEARCH.json").exists())

    def test_corrupt_or_symlinked_ledger_never_resets(self):
        state = self.root / "RESEARCH.json"
        state.write_text("{broken")
        with self.assertRaises(ValueError):
            self.add_direction()
        self.assertEqual(state.read_text(), "{broken")
        state.unlink()
        other = self.root / "other.json"
        other.write_text("{}")
        state.symlink_to(other)
        with self.assertRaises(OSError):
            self.add_direction()
        self.assertEqual(other.read_text(), "{}")

    def test_concurrent_editors_have_one_winner(self):
        input_path = self.root / "input.json"
        input_path.write_text(json.dumps(self.proposal))
        command = [
            sys.executable,
            str(ROOT / "tools/pod_research.py"),
            "direction",
            str(self.root),
            "--file",
            str(input_path),
            "--at",
            "0",
        ]
        jobs = [
            subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(2)
        ]
        results = [job.communicate(timeout=10) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1], results)
        self.assertEqual(research.load(self.root)["revision"], 1)
        self.assertTrue(any(b"Stale revision" in err for _, err in results), results)

    def test_empty_pod_and_boolean_revision(self):
        self.assertIsNone(research.view(self.root)["current"])
        with self.assertRaises(ValueError):
            research.apply(self.root, "direction", self.proposal, False)

    def saved_history(self):
        self.proposal = {
            **self.proposal,
            "note": "Authored optional note for persisted-history controls.",
        }
        self.add_direction()
        research.apply(self.root, "choose", self.choice(), 1)
        self.add_direction()
        return research.load(self.root)

    def assert_corrupt_preserved(self, raw, message="Invalid research ledger"):
        path = self.root / "RESEARCH.json"
        path.write_bytes(raw)
        for read in (research.load, research.view):
            with self.assertRaisesRegex(ValueError, message):
                read(self.root)
            self.assertEqual(path.read_bytes(), raw)
        with self.assertRaisesRegex(ValueError, message):
            research.apply(self.root, "direction", self.proposal, 3)
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(list(self.root.glob(".research-*")), [])

    def test_valid_history_loads_without_normalizing_or_losing_old_choices(self):
        state = self.saved_history()
        self.assertEqual(state["directions"][0]["note"], self.proposal["note"])
        del state["directions"][0]["note"]
        state["directions"][0]["question"] = "  Preserved historical wording  "
        state["directions"][0]["recorded_at"] = "2026-11-23T10:00:00Z"
        path = self.root / "RESEARCH.json"
        raw = json.dumps(state).encode()
        path.write_bytes(raw)
        self.assertEqual(research.load(self.root), state)
        self.assertIsNone(research.view(self.root)["choice"])
        self.assertEqual(path.read_bytes(), raw)
        choice = {**self.choice(), "direction_id": "d2"}
        research.apply(self.root, "choose", choice, 3)
        research.apply(self.root, "choose", {**choice, "option_id": "retain"}, 4)
        result = research.view(self.root)
        self.assertEqual(result["choice"]["id"], "c3")
        self.assertEqual(result["choices"][0], state["choices"][0])

    def test_nested_persisted_corruption_is_rejected_without_reset(self):
        state = self.saved_history()
        cases = [
            (("schema_version",), True),
            (("schema_version",), 1.0),
            (("schema_version",), 2),
            (("revision",), True),
            (("revision",), 3.0),
            (("revision",), -1),
            (("revision",), 4),
            (("directions",), {}),
            (("choices",), None),
            (("directions", 0), None),
            (("directions", 0), {}),
            (("directions", 1, "id"), "d1"),
            (("directions", 0, "id"), "d9"),
            (("directions", 0, "id"), True),
            (("directions", 0, "aim"), []),
            (("directions", 0, "question"), " "),
            (("directions", 0, "trigger"), "x" * 12001),
            (("directions", 0, "author"), False),
            (("directions", 0, "note"), None),
            (("directions", 0, "question"), "\ud800"),
            (("directions", 0, "recorded_at"), None),
            (("directions", 0, "recorded_at"), "yesterday"),
            (("directions", 0, "recorded_at"), "2026-11-23"),
            (("directions", 0, "recorded_at"), "2026-11-23T10:00:00"),
            (("directions", 0, "options"), None),
            (("directions", 0, "options"), {}),
            (("directions", 0, "options"), []),
            (("directions", 0, "options"), [state["directions"][0]["options"][0]]),
            (("directions", 0, "options"), state["directions"][0]["options"] * 5),
            (("directions", 0, "options", 0), "broken"),
            (("directions", 0, "options", 0, "id"), "bad/path"),
            (("directions", 0, "options", 0, "id"), " transfer "),
            (("directions", 0, "options", 0, "id"), "narrow"),
            (("directions", 0, "options", 0, "kind"), "vote"),
            (("directions", 0, "options", 0, "kind"), []),
            (("directions", 0, "options", 0, "scope"), {}),
            (("choices", 0), []),
            (("choices", 0), {}),
            (("choices", 0, "id"), "c2"),
            (("choices", 0, "id"), False),
            (("choices", 0, "direction_id"), "d99"),
            (("choices", 0, "direction_id"), []),
            (("choices", 0, "option_id"), "absent"),
            (("choices", 0, "option_id"), {}),
            (("choices", 0, "reason"), ""),
            (("choices", 0, "dissent"), None),
            (("choices", 0, "author"), 1),
            (("choices", 0, "recorded_at"), "invalid"),
        ]
        for path, replacement in cases:
            with self.subTest(path=path, replacement=repr(replacement)[:80]):
                bad = copy.deepcopy(state)
                parent = bad
                for part in path[:-1]:
                    parent = parent[part]
                parent[path[-1]] = replacement
                self.assert_corrupt_preserved(json.dumps(bad).encode())

    def test_missing_and_unknown_fields_are_not_silently_discarded(self):
        state = self.saved_history()
        for path in ((), ("directions", 0), ("directions", 0, "options", 0), ("choices", 0)):
            original = state
            for part in path:
                original = original[part]
            for field in (*original, "unexpected"):
                if field == "note":
                    continue
                with self.subTest(path=path, field=field):
                    bad = copy.deepcopy(state)
                    record = bad
                    for part in path:
                        record = record[part]
                    if field == "unexpected":
                        record[field] = "future data must not be silently ignored"
                    else:
                        del record[field]
                    self.assert_corrupt_preserved(json.dumps(bad).encode())

    def test_choice_reference_is_scoped_to_its_direction(self):
        state = self.saved_history()
        state["directions"][0]["options"][1]["id"] = "other"
        self.assert_corrupt_preserved(json.dumps(state).encode(), "choices\\[0\\].*option_id")

    def test_duplicate_choice_ids_and_empty_history_revision_are_rejected(self):
        state = self.saved_history()
        state["choices"].append(copy.deepcopy(state["choices"][0]))
        state["revision"] += 1
        self.assert_corrupt_preserved(json.dumps(state).encode(), "choices\\[1\\].*id must be c2")
        self.assert_corrupt_preserved(json.dumps({**research.empty(), "revision": 1}).encode())

    def test_invalid_json_encoding_duplicates_and_numbers_are_rejected(self):
        state = self.saved_history()
        raw = json.dumps(state)
        cases = [
            b"",
            b"{broken",
            b"null",
            b"[]",
            b"\xff",
            raw.encode("utf-16"),
            raw.replace('"revision": 3', '"revision": 3, "revision": 3').encode(),
            raw.replace('"id": "d1"', '"id": "d1", "id": "d1"').encode(),
            raw.replace('"revision": 3', '"revision": NaN').encode(),
            raw.replace('"revision": 3', '"revision": Infinity').encode(),
            ("[" * 2000 + "]" * 2000).encode(),
        ]
        for index, bad in enumerate(cases):
            with self.subTest(index=index):
                self.assert_corrupt_preserved(bad)

    def test_malformed_choice_payloads_fail_as_readable_errors(self):
        self.add_direction()
        before = (self.root / "RESEARCH.json").read_bytes()
        for key in self.choice():
            for value in (None, [], {}, True, ""):
                with self.subTest(key=key, value=value):
                    with self.assertRaises(ValueError):
                        research.apply(self.root, "choose", {**self.choice(), key: value}, 1)
                    self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        for expected in (True, False, 1.0, -1, "1", None):
            with self.assertRaises(ValueError):
                research.apply(self.root, "choose", self.choice(), expected)
        with self.assertRaisesRegex(ValueError, "Unknown research operation"):
            research.apply(self.root, "absent", self.choice(), 1)
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)

    def test_nonexistent_or_non_pod_directories_do_not_look_empty(self):
        ordinary = self.root / "ordinary"
        ordinary.mkdir()
        for root in (self.root / "absent", ordinary, self.root / "pod.json"):
            for read in (research.load, research.view):
                with self.assertRaisesRegex(ValueError, "existing pod directory"):
                    read(root)
            with self.assertRaises(ValueError):
                research.apply(root, "direction", self.proposal, 0)
        self.assertEqual(research.load(self.root), research.empty())
        self.assertFalse((self.root / "RESEARCH.json").exists())
        self.assertFalse((self.root / ".research.lock").exists())

    def test_symlinked_root_or_manifest_are_rejected(self):
        link = self.root / "linked-pod"
        link.symlink_to(self.root, target_is_directory=True)
        for read in (research.load, research.view):
            with self.assertRaises(ValueError):
                read(link)
        with self.assertRaises(ValueError):
            research.apply(link, "direction", self.proposal, 0)
        manifest = self.root / "pod.json"
        other = self.root / "other.json"
        other.write_text("{}")
        manifest.unlink()
        manifest.symlink_to(other)
        with self.assertRaises(ValueError):
            research.load(self.root)
        with self.assertRaises(ValueError):
            research.apply(self.root, "direction", self.proposal, 0)
        self.assertEqual(other.read_text(), "{}")
        self.assertFalse((self.root / "RESEARCH.json").exists())

    def test_symlinked_ancestor_is_rejected_for_reads_and_writes(self):
        pod = self.root / "pod"
        pod.mkdir()
        (pod / "pod.json").write_text("{}")
        research.apply(pod, "direction", self.proposal, 0)
        before = (pod / "RESEARCH.json").read_bytes()
        alias = self.root / "via"
        alias.symlink_to(self.root, target_is_directory=True)
        for read in (research.load, research.view):
            with self.assertRaises((ValueError, OSError)):
                read(alias / "pod")
        with self.assertRaises((ValueError, OSError)):
            research.apply(alias / "pod", "choose", self.choice(), 1)
        self.assertEqual((pod / "RESEARCH.json").read_bytes(), before)

    def test_shared_json_reader_preserves_utf8_and_rejects_ambiguous_inputs(self):
        path = self.root / "input.json"
        value = {"author": "Researcher Δ", "question": "Preserve multilingual text"}
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(research.read_json(path), value)
        for raw in (
            json.dumps(value).encode("utf-16"),
            b'{"author":"A","author":"B"}',
            b'{"score":NaN}',
            b"{broken",
        ):
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                research.read_json(path)

    def test_symlinked_or_nonregular_lock_and_ledger_are_rejected(self):
        other = self.root / "other.json"
        other.write_text("preserve this")
        for name in (".research.lock", "RESEARCH.json"):
            path = self.root / name
            for kind in ("symlink", "dangling", "fifo", "directory"):
                with self.subTest(name=name, kind=kind):
                    if kind in ("symlink", "dangling"):
                        path.symlink_to(other if kind == "symlink" else self.root / "missing")
                    elif kind == "fifo":
                        os.mkfifo(path)
                    else:
                        path.mkdir()
                    with self.assertRaises((ValueError, OSError)):
                        research.apply(self.root, "direction", self.proposal, 0)
                    self.assertEqual(other.read_text(), "preserve this")
                    if kind == "directory":
                        path.rmdir()
                    else:
                        path.unlink()
        self.assertFalse((self.root / "RESEARCH.json").exists())

    def test_failed_atomic_replacement_or_size_limit_preserves_ledger(self):
        self.add_direction()
        path = self.root / "RESEARCH.json"
        before = path.read_bytes()
        with (
            patch.object(research.os, "replace", side_effect=OSError("replace failed")),
            self.assertRaisesRegex(OSError, "replace failed"),
        ):
            research.apply(self.root, "choose", self.choice(), 1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.root.glob(".research-*")), [])
        with (
            patch.object(research, "MAX_BYTES", len(before) + 10),
            self.assertRaisesRegex(ValueError, "ledger exceeds"),
        ):
            research.apply(self.root, "choose", self.choice(), 1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.root.glob(".research-*")), [])
        research.apply(self.root, "choose", self.choice(), 1)
        self.assertEqual(research.load(self.root)["revision"], 2)

    def test_lock_replacement_while_waiting_does_not_commit(self):
        original = research.fcntl.flock

        def replace_lock(fd, operation):
            original(fd, operation)
            path = self.root / ".research.lock"
            path.unlink()
            path.write_text("replacement")

        with (
            patch.object(research.fcntl, "flock", side_effect=replace_lock),
            self.assertRaisesRegex(ValueError, "lock changed while waiting"),
        ):
            research.apply(self.root, "direction", self.proposal, 0)
        self.assertFalse((self.root / "RESEARCH.json").exists())
        self.assertEqual((self.root / ".research.lock").read_text(), "replacement")

    def test_symlink_introduced_before_commit_is_not_replaced(self):
        other = self.root / "other.json"
        other.write_text("preserve this")
        original = research.OPERATIONS["direction"]

        def insert_symlink(payload, state, root):
            result = original(payload, state, root)
            (root / "RESEARCH.json").symlink_to(other)
            return result

        with (
            patch.dict(research.OPERATIONS, direction=insert_symlink),
            self.assertRaisesRegex(ValueError, "not a symlink"),
        ):
            research.apply(self.root, "direction", self.proposal, 0)
        self.assertTrue((self.root / "RESEARCH.json").is_symlink())
        self.assertEqual(other.read_text(), "preserve this")
        self.assertEqual(list(self.root.glob(".research-*")), [])

    def test_pod_path_replacement_cannot_redirect_a_locked_write(self):
        pod, original, other = (self.root / name for name in ("pod", "original", "other"))
        for directory in (pod, other):
            directory.mkdir()
            (directory / "pod.json").write_text("{}")
        load = research._load

        def replace_root(fd):
            state = load(fd)
            pod.rename(original)
            pod.symlink_to(other, target_is_directory=True)
            return state

        with patch.object(research, "_load", side_effect=replace_root):
            research.apply(pod, "direction", self.proposal, 0)
        self.assertEqual(research.load(original)["revision"], 1)
        self.assertEqual(research.load(other), research.empty())
        self.assertFalse((other / ".research.lock").exists())
