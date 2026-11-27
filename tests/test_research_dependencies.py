"""Research/pod dependency boundaries and fresh-interpreter read entries; local fixtures only."""

import ast
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = SRC / "research_pods"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
from research_pods import _json
from research_pods.pod import registry
from research_pods.research import audits, ledger, lineage, memory, validation

FEATURES = ("lineage", "audits", "memory", "reading", "validation")
LEDGER = "research_pods.research.ledger"


def imported(path, source_root=SRC):
    """Absolute names imported anywhere in a module, including function bodies."""
    package = list(path.relative_to(source_root).with_suffix("").parts[:-1])
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names, dynamic = set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            prefix = ".".join([*base, *([node.module] if node.module else [])])
            names.add(prefix)
            names.update(f"{prefix}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call):
            target = (
                node.func.attr
                if isinstance(node.func, ast.Attribute)
                else getattr(node.func, "id", None)
            )
            if target in ("import_module", "__import__"):
                dynamic.append(node.lineno)
    return names, dynamic


def reaches(names, target):
    return sorted(name for name in names if name == target or name.startswith(target + "."))


class ImportBoundaryTests(unittest.TestCase):
    def test_import_resolution_sees_relative_and_function_local_forms(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "research_pods" / "research" / "probe.py"
            path.parent.mkdir(parents=True)
            path.write_text(
                "def later():\n    from . import ledger\n    from .ledger import text\n"
                "    import research_pods.research.ledger\n    from ..pod import registry\n"
                '    __import__("research_pods.research.ledger")\n'
            )
            names, dynamic = imported(path, Path(tmp))
        self.assertIn(LEDGER, reaches(names, LEDGER))
        self.assertIn("research_pods.research.ledger.text", names)
        self.assertIn("research_pods.pod.registry", names)
        self.assertEqual(dynamic, [6])

    def test_research_features_never_import_the_ledger(self):
        for name in FEATURES:
            path = PACKAGE / "research" / f"{name}.py"
            names, dynamic = imported(path)
            with self.subTest(module=name):
                self.assertEqual(reaches(names, LEDGER), [])
                self.assertEqual(dynamic, [])

    def test_pod_package_never_imports_research_or_command_adapters(self):
        for path in sorted((PACKAGE / "pod").glob("*.py")):
            names, dynamic = imported(path)
            with self.subTest(module=path.name):
                self.assertEqual(reaches(names, "research_pods.research"), [])
                self.assertEqual(reaches(names, "research_pods.cli"), [])
                self.assertEqual(dynamic, [])

    def test_core_contexts_import_only_the_standard_library_and_declared_internals(self):
        allowed = {
            "research": (
                "research_pods.research",
                "research_pods._json",
                "research_pods.pod.registry",
            ),
            "pod": ("research_pods.pod", "research_pods._json"),
        }
        for context, internal in allowed.items():
            for path in sorted((PACKAGE / context).glob("*.py")):
                names, _ = imported(path)
                unexpected = sorted(
                    name
                    for name in names
                    if name.split(".")[0] not in sys.stdlib_module_names
                    and not any(reaches([name], prefix) for prefix in internal)
                )
                with self.subTest(module=f"{context}/{path.name}"):
                    self.assertEqual(unexpected, [])

    def test_primitive_modules_depend_only_on_the_standard_library(self):
        for path in (PACKAGE / "research" / "validation.py", PACKAGE / "_json.py"):
            names, dynamic = imported(path)
            with self.subTest(module=path.name):
                self.assertEqual(reaches(names, "research_pods"), [])
                self.assertEqual(dynamic, [])

    def test_research_owns_no_registry_storage_access(self):
        for path in sorted((PACKAGE / "research").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            names, _ = imported(path)
            strings = [
                node.value
                for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            ]
            identifiers = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
            identifiers |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
            with self.subTest(module=path.name):
                self.assertEqual(reaches(names, "sqlite3"), [])
                self.assertFalse(
                    [s for s in strings if "select" in s.lower() and "entities" in s.lower()]
                )
                self.assertNotIn("dashboard.sqlite3", strings)
                self.assertNotIn("Store", identifiers)
        self.assertIn(
            "research_pods.pod.registry.read_evidence_records",
            imported(PACKAGE / "research" / "lineage.py")[0],
        )
        self.assertFalse(hasattr(lineage, "registry"))

    def test_feature_modules_carry_no_root_reading_forwarders(self):
        self.assertFalse(hasattr(audits, "brief"))
        self.assertFalse(hasattr(memory, "query"))
        self.assertTrue(callable(ledger.audit_brief))
        self.assertTrue(callable(ledger.memory_query))

    def test_fresh_interpreter_loads_each_module_without_reverse_edges(self):
        probe = (
            "import json, sys; sys.path.insert(0, sys.argv[1]); import importlib; "
            "importlib.import_module(sys.argv[2]); "
            'print(json.dumps(sorted(m for m in sys.modules if m.startswith("research_pods"))))'
        )
        forbidden = {
            "research_pods._json": (
                "research_pods.research",
                "research_pods.pod",
                "research_pods.cli",
            ),
            "research_pods.research.validation": ("research_pods.pod", LEDGER, "research_pods.cli"),
            "research_pods.pod.registry": ("research_pods.research", "research_pods.cli"),
            **{
                f"research_pods.research.{name}": (LEDGER, "research_pods.cli")
                for name in ("lineage", "audits", "memory", "reading")
            },
        }
        for module, absent in forbidden.items():
            completed = subprocess.run(
                [sys.executable, "-I", "-B", "-c", probe, str(SRC), module],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            with self.subTest(module=module):
                self.assertEqual(completed.returncode, 0, completed.stderr)
                loaded = json.loads(completed.stdout)
                self.assertIn(module, loaded)
                for prefix in absent:
                    self.assertEqual(reaches(loaded, prefix), [])


class SharedPrimitiveTests(unittest.TestCase):
    def test_existing_callers_bind_the_single_moved_implementation(self):
        for owner, names in (
            (ledger, ("text", "identity", "fields")),
            (lineage, ("text", "identity", "fields", "timestamp", "digest")),
        ):
            for name in names:
                with self.subTest(owner=owner.__name__, name=name):
                    self.assertIs(getattr(owner, name), getattr(validation, name))
        for owner in (ledger, lineage, registry):
            for name in ("unique_object", "reject_constant"):
                with self.subTest(owner=owner.__name__, name=name):
                    self.assertIs(getattr(owner, name), getattr(_json, name))

    def test_strict_json_hooks_reject_existing_duplicate_and_nonfinite_cases(self):
        def load(raw):
            return json.loads(
                raw, object_pairs_hook=_json.unique_object, parse_constant=_json.reject_constant
            )

        self.assertEqual(
            load('{"author":"Researcher Δ","nested":{"a":1}}'),
            {"author": "Researcher Δ", "nested": {"a": 1}},
        )
        for raw in (
            '{"author":"A","author":"B"}',
            '{"revision": 3, "revision": 3}',
            '{"score":NaN}',
            '{"revision": Infinity}',
            '{"revision": -Infinity}',
            '{"a":{"id":"d1","id":"d1"}}',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                load(raw)

    def test_moved_field_validators_keep_existing_rejections(self):
        for value in (None, [], {}, True, "", "   ", "x" * 12001, "\ud800"):
            with self.subTest(text=repr(value)[:40]), self.assertRaises(ValueError):
                validation.text(value, "field")
        self.assertEqual(validation.text("  kept  ", "field"), "kept")
        for value in (None, True, "", "-a", "_a", "d.1", "a/b", "a" * 65):
            with self.subTest(identity=value), self.assertRaises(ValueError):
                validation.identity(value)
        self.assertEqual(validation.identity("a" * 64), "a" * 64)
        for value in ([], {"a": 1, "extra": 2}, {}):
            with self.subTest(fields=value), self.assertRaises(ValueError):
                validation.fields(value, ("a",))
        validation.fields({"a": 1, "b": 2}, ("a",), ("b",))
        for value in (
            None,
            1,
            "",
            "not a time",
            "2020-01-01T00:00:00",
            " 2020-01-01T00:00:00+00:00",
        ):
            with self.subTest(timestamp=value), self.assertRaises(ValueError):
                validation.timestamp(value)
        self.assertEqual(
            validation.timestamp("2020-01-01T00:00:00Z").utcoffset().total_seconds(), 0
        )
        for value in (None, "A" * 64, "a" * 63, 1):
            with self.subTest(digest=value), self.assertRaises(ValueError):
                validation.digest(value)
        validation.digest(None, nullable=True)
        validation.digest("a" * 64)

    def test_research_and_registry_identifier_policies_remain_distinct(self):
        cases = (
            ("run.1", False, True),
            ("a" * 64, True, True),
            ("a" * 65, False, True),
            ("a" * 128, False, True),
            ("a" * 129, False, False),
            ("-a", False, False),
        )
        for value, research_accepts, registry_accepts in cases:
            for check, accepts in (
                (validation.identity, research_accepts),
                (registry.identifier, registry_accepts),
            ):
                with self.subTest(value=value[:12], check=check.__module__):
                    if accepts:
                        self.assertEqual(check(value), value)
                    else:
                        with self.assertRaises(ValueError):
                            check(value)

    def test_direction_recorded_at_policy_stays_separate_from_timestamp(self):
        padded = " 2020-01-01T00:00:00+00:00 "
        option = {key: f"{key} text" for key in ledger.OPTION_FIELDS}
        direction = {
            **{key: f"{key} text" for key in ledger.DIRECTION_FIELDS if key != "options"},
            "options": [
                {**option, "id": "a", "kind": "continue"},
                {**option, "id": "b", "kind": "stop"},
            ],
            "id": "d1",
            "recorded_at": padded,
        }
        state = {"schema_version": 1, "revision": 1, "directions": [direction], "choices": []}
        self.assertIs(ledger.validate(state), state)
        with self.assertRaises(ValueError):
            validation.timestamp(padded)


class ReadEntryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "pod"
        self.root.mkdir()
        (self.root / "pod.json").write_text('{"schema_version":1}')
        option = {key: f"Authored {key}." for key in ledger.OPTION_FIELDS}
        self.apply(
            "direction",
            {
                "aim": "Authored dependency fixture.",
                "question": "Does the fixture stay scoped?",
                "trigger": "Software boundary test.",
                "author": "fixture",
                "options": [
                    {**option, "id": "keep", "kind": "continue"},
                    {**option, "id": "stop", "kind": "stop"},
                ],
            },
        )
        for name, role in (
            ("measurement.txt", "measurement"),
            ("observations.json", "observation"),
            ("unrelated.txt", "protocol"),
        ):
            raw = f"Authored fixture bytes for {name}.".encode()
            (self.root / name).write_bytes(raw)
            self.apply(
                "source",
                {
                    "direction_id": "d1",
                    "role": role,
                    "author": "fixture",
                    "source": {
                        "kind": "file",
                        "path": name,
                        "expected_sha256": hashlib.sha256(raw).hexdigest(),
                    },
                },
            )
        self.apply(
            "finding",
            {
                "direction_id": "d1",
                "author": "fixture",
                "claim": "Fixture claim.",
                "rival": "Fixture rival.",
                "limits": "Software checks only.",
                "status": "interpreted",
                "measurement_ids": ["s1"],
                "observation_ids": ["s2"],
                "missing_inputs": [],
            },
        )
        self.apply(
            "audit",
            {
                "finding_id": "f1",
                "source_ids": ["s1", "s2"],
                "check": "Fixture check.",
                "bound": "Two named files.",
                "exclusions": "Everything else.",
                "author": "fixture",
            },
        )
        self.apply(
            "memory",
            {
                "kind": "scientific",
                "direction_id": "d1",
                "statement": "Fixture memory.",
                "context": "Fixture context.",
                "basis_refs": [{"kind": "finding", "id": "f1"}],
                "missing_basis": [],
                "uncertainty": "Unestablished transfer.",
                "revise_when": "New evidence.",
                "author": "fixture",
                "relations": [],
            },
        )
        self.revision = ledger.load(self.root)["revision"]

    def apply(self, operation, payload):
        return ledger.apply(self.root, operation, payload, ledger.load(self.root)["revision"])[
            "record"
        ]

    def cli(self, *args):
        program = (
            "import sys; sys.path.insert(0, sys.argv[1]); from research_pods.cli import main; "
            "raise SystemExit(main(sys.argv[2:]))"
        )
        return subprocess.run(
            [sys.executable, "-I", "-B", "-c", program, str(SRC), "research", *args],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            cwd=self.temp.name,
        )

    def test_both_read_entries_work_from_a_fresh_interpreter_without_writing(self):
        before = (self.root / "RESEARCH.json").read_bytes()
        brief = self.cli("audit-brief", str(self.root), "--request", "a1")
        query = self.cli("memory-query", str(self.root), "--kind", "scientific")
        for completed in (brief, query):
            self.assertEqual(completed.returncode, 0, completed.stderr)
        brief, query = json.loads(brief.stdout), json.loads(query.stdout)
        self.assertEqual(
            (brief["request"]["id"], brief["finding"]["id"], brief["question"]["id"]),
            ("a1", "f1", "d1"),
        )
        self.assertEqual([s["id"] for s in brief["sources"]], ["s1", "s2"])
        self.assertEqual({s["health"]["state"] for s in brief["sources"]}, {"matching"})
        self.assertEqual(
            brief["append"],
            {"operation": "audit-result", "request_id": "a1", "expected_revision": self.revision},
        )
        self.assertEqual(brief["scope"], audits.SCOPE)
        self.assertEqual(set(brief), set(ledger.audit_brief(self.root, "a1")))
        self.assertEqual(
            query["filters"],
            {"question": None, "kind": "scientific", "limit": 10, "max_chars": 12000},
        )
        self.assertEqual(
            (query["order"], query["matched_count"], query["returned_count"]),
            ("newest_recorded_first", 1, 1),
        )
        self.assertEqual([r["id"] for r in query["records"]], ["m1"])
        self.assertEqual(query["records"][0]["health"]["basis_source_ids"], ["s1", "s2"])
        self.assertEqual(
            query["used_chars"],
            len(json.dumps(query["records"][0], ensure_ascii=False, separators=(",", ":"))),
        )
        self.assertEqual(
            (query["scope"], query["budget_scope"]), (memory.SCOPE, memory.BUDGET_SCOPE)
        )
        self.assertEqual(set(query), set(ledger.memory_query(self.root, kind="scientific")))
        self.assertEqual((self.root / "RESEARCH.json").read_bytes(), before)
        self.assertFalse((self.root / ".pod").exists())

    def test_fresh_interpreter_read_errors_stay_readable_and_nonzero(self):
        for args in (
            ("audit-brief", str(self.root), "--request", "a99"),
            ("audit-brief", str(self.root), "--request", "not.an.id"),
            ("memory-query", str(self.root), "--question", "d99"),
            ("memory-query", str(self.root), "--limit", "0"),
        ):
            completed = self.cli(*args)
            with self.subTest(args=args[0::2]):
                self.assertEqual(completed.returncode, 1)
                self.assertEqual(completed.stdout, "")
                self.assertNotIn("Traceback", completed.stderr)
                self.assertTrue(completed.stderr.strip())

    def test_reads_keep_the_directory_opened_before_loading(self):
        other = self.root.parent / "other"
        other.mkdir()
        (other / "pod.json").write_text('{"schema_version":1}')
        for name in ("measurement.txt", "observations.json"):
            (other / name).write_bytes(b"Different bytes at the replacement path.")
        original, load = self.root.parent / "original", ledger._load

        def replace_root(directory_fd):
            state = load(directory_fd)
            self.root.rename(original)
            self.root.symlink_to(other, target_is_directory=True)
            return state

        reads = {
            "audit_brief": lambda: ledger.audit_brief(self.root, "a1")["sources"],
            "memory_query": lambda: ledger.memory_query(self.root)["records"][0]["health"][
                "basis_sources"
            ],
        }
        for name, read in reads.items():
            with self.subTest(entry=name):
                with patch.object(ledger, "_load", side_effect=replace_root):
                    sources = read()
                self.assertTrue(self.root.is_symlink())
                self.root.unlink()
                original.rename(self.root)
                self.assertEqual([s["id"] for s in sources], ["s1", "s2"])
                self.assertEqual({s["health"]["state"] for s in sources}, {"matching"})
        self.assertFalse((other / "RESEARCH.json").exists())


if __name__ == "__main__":
    unittest.main()
