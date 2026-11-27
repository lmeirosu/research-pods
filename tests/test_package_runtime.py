"""Behavior at installed runtime, configuration and storage error boundaries."""

import io
import json
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = str(Path(__file__).resolve().parents[1] / "src")
if SOURCE not in sys.path:
    sys.path.insert(0, SOURCE)

from research_pods.cli import dashboard
from research_pods.harness import core, execution
from research_pods.pod.registry import Store


class PackageRuntimeTests(unittest.TestCase):
    def test_native_runner_does_not_load_a_checkout_script(self):
        with patch.object(
            execution, "exec", create=True, side_effect=AssertionError("unexpected dynamic load")
        ):
            runner, pin = execution._runner()
        self.assertEqual(runner.__name__, "research_pods.pod.runner")
        self.assertEqual(Path(pin["path"]).name, "runner.py")

    def test_invalid_config_is_rejected_before_projection(self):
        for config in (
            {"schema_version": True},
            {"schema_version": 1, "agents": [None]},
            {"schema_version": 1, "agents": "someone"},
            {"schema_version": 1, "max_age_seconds": float("nan")},
            {"schema_version": 1, "agents": [{"id": "a"}, {"id": "a"}]},
        ):
            with self.subTest(config=config):
                store = Store.__new__(Store)
                store.manifest = SimpleNamespace(
                    read_text=lambda config=config, **kwargs: json.dumps(config)
                )
                with self.assertRaises(ValueError):
                    store.config()

    def test_minimal_legacy_config_remains_readable(self):
        store = Store.__new__(Store)
        store.manifest = SimpleNamespace(
            read_text=lambda **kwargs: '{"schema_version":1,"agents":[]}'
        )
        self.assertEqual(store.config(), {"schema_version": 1, "agents": []})

    def test_sqlite_failure_is_a_nonzero_cli_result(self):
        message = io.StringIO()
        with (
            patch.object(
                dashboard, "Store", side_effect=sqlite3.OperationalError("database is locked")
            ),
            redirect_stderr(message),
        ):
            self.assertEqual(dashboard.main(["snapshot", "/unused"]), 2)
        self.assertIn("database is locked", message.getvalue())

    def test_duplicate_import_search_paths_do_not_change_environment_identity(self):
        distribution = SimpleNamespace(
            metadata={"Name": "fixture"}, version="1.0", read_text=lambda name: "same record"
        )
        with patch.object(core.importlib.metadata, "distributions", return_value=[distribution]):
            one = core.environment()
        with patch.object(
            core.importlib.metadata, "distributions", return_value=[distribution, distribution]
        ):
            duplicate = core.environment()
        self.assertEqual(one, duplicate)

    def test_generated_artifact_reservation_is_atomic_between_writers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "pod.json").write_text('{"schema_version":1}')
            store = Store(root)
            store.record({"kind": "run", "id": "planned", "data": {"owner": "original"}})

            def reserve(owner):
                try:
                    store.record(
                        [
                            {"kind": "run", "id": "planned", "data": {"owner": owner}},
                            {
                                "kind": "artifact",
                                "id": "planned-log",
                                "data": {
                                    "run_id": "planned",
                                    "path": "runs/planned/runner.log",
                                    "state": "planned",
                                },
                            },
                        ],
                        new_ids={("artifact", "planned-log")},
                    )
                except ValueError:
                    return None
                return owner

            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(reserve, ("first", "second")))
            winners = [owner for owner in outcomes if owner]
            self.assertEqual(len(winners), 1)
            entities, _ = store.entities()
            self.assertEqual(entities["run"][0]["owner"], winners[0])
            self.assertEqual(len(entities["artifact"]), 1)


if __name__ == "__main__":
    unittest.main()
