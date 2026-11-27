"""Side-effect-free pod registry reads for research evidence; local SQLite fixtures only."""

import errno
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.pod import registry
from research_pods.pod.registry import Store, read_evidence_records
from research_pods.research import ledger

UNAVAILABLE = "^Artifact registry unavailable: "
REAL_CONNECT = sqlite3.connect


def open_descriptors():
    return sorted(os.listdir("/dev/fd"))


def recording_connect(connections, before=None):
    """Wrap the real SQLite connect: optionally swap paths first, and keep each connection for inspection."""

    def connect(*args, **kwargs):
        if before is not None:
            before()
        connections.append(REAL_CONNECT(*args, **kwargs))
        return connections[-1]

    return connect


class RegistryReadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.make_pod("pod")

    def make_pod(self, name):
        root = self.base / name
        root.mkdir()
        (root / "pod.json").write_text('{"schema_version":1}')
        return root

    def populate(self, root, label="original"):
        store = Store(root)
        (root / "measurement.txt").write_text(f"Authored {label} registry fixture.\n")
        store.record({"kind": "run", "id": "run-1", "data": {"state": "planned", "title": label}})
        store.record(
            {
                "kind": "artifact",
                "id": "measurement",
                "data": {"run_id": "run-1", "path": "measurement.txt"},
            }
        )
        store.record({"kind": "agent", "id": "agent-1", "data": {}})
        return store

    def database(self, root=None):
        return (root or self.root) / ".pod" / "dashboard.sqlite3"

    def read(self, root=None):
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            return read_evidence_records(self.root if root is None else root, directory_fd=fd)
        finally:
            os.close(fd)

    def assert_unavailable(self, pattern="", root=None):
        before = open_descriptors()
        with self.assertRaisesRegex(ValueError, UNAVAILABLE + pattern):
            self.read(root)
        self.assertEqual(open_descriptors(), before)

    def rewrite_row(self, kind, entity_id, data):
        with REAL_CONNECT(self.database()) as db:
            db.execute("UPDATE entities SET data=? WHERE kind=? AND id=?", (data, kind, entity_id))
        db.close()

    def stored_row(self, kind, entity_id):
        db = REAL_CONNECT(self.database())
        try:
            return db.execute(
                "SELECT data FROM entities WHERE kind=? AND id=?", (kind, entity_id)
            ).fetchone()[0]
        finally:
            db.close()

    def test_missing_storage_stays_absent_and_is_never_created(self):
        with mock.patch.object(
            Store, "__init__", side_effect=AssertionError("reads must not initialize storage")
        ):
            self.assert_unavailable()
            self.assertFalse((self.root / ".pod").exists())
            (self.root / ".pod").mkdir()
            self.assert_unavailable()
        self.assertEqual(os.listdir(self.root / ".pod"), [])

    def test_existing_rows_are_read_without_constructing_store(self):
        store = self.populate(self.root)
        data, revision = store.entities()
        expected = {kind: {item["id"]: item for item in data[kind]} for kind in ("artifact", "run")}
        raw = self.database().read_bytes()
        with mock.patch.object(
            Store, "__init__", side_effect=AssertionError("reads must not initialize storage")
        ):
            result = self.read()
        self.assertEqual(result, expected)
        self.assertEqual(set(result), {"artifact", "run"})
        self.assertEqual(
            result["artifact"]["measurement"]["registered_sha256"],
            hashlib.sha256((self.root / "measurement.txt").read_bytes()).hexdigest(),
        )
        self.assertEqual(self.database().read_bytes(), raw)
        self.assertEqual(store.entities()[1], revision)

    def test_caller_directory_descriptor_stays_open_after_success_and_failure(self):
        self.populate(self.root)
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            read_evidence_records(self.root, directory_fd=fd)
            with self.assertRaisesRegex(ValueError, UNAVAILABLE):
                read_evidence_records(self.base / "absent", directory_fd=fd)
            self.assertEqual(os.fstat(fd).st_ino, self.root.stat().st_ino)
        finally:
            os.close(fd)

    def test_corrupt_duplicate_nonfinite_and_mismatched_rows_reject_without_repair(self):
        self.populate(self.root)
        cases = [
            ("run", "run-1", "{broken"),
            ("run", "run-1", "[]"),
            ("run", "run-1", "null"),
            ("run", "run-1", '{"id":"run-1","id":"run-1"}'),
            ("run", "run-1", '{"id":"run-1","x":NaN}'),
            ("run", "run-1", '{"id":"run-1","x":-Infinity}'),
            ("run", "run-1", '{"state":"planned"}'),
            ("run", "run-1", '{"id":"run-2"}'),
            ("artifact", "measurement", '{"id":"other"}'),
            ("artifact", "measurement", "[" * 100000 + "]" * 100000),
        ]
        for kind, entity_id, bad in cases:
            original = self.stored_row(kind, entity_id)
            self.rewrite_row(kind, entity_id, bad)
            with self.subTest(kind=kind, data=bad[:40]):
                self.assert_unavailable()
                self.assertEqual(self.stored_row(kind, entity_id), bad)
            self.rewrite_row(kind, entity_id, original)
        self.assertEqual(set(self.read()["run"]), {"run-1"})

    def test_registry_symlinks_nonregular_files_and_mismatched_roots_reject_before_sqlite(self):
        self.populate(self.root)
        elsewhere = self.make_pod("elsewhere")
        self.populate(elsewhere, "forged")
        alias = self.base / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        never = AssertionError("rejected paths must not reach a SQLite pathname open")
        database, folder = self.database(), self.root / ".pod"
        with mock.patch.object(registry.sqlite3, "connect", side_effect=never):
            self.assert_unavailable("artifact registry path changed", root=elsewhere)
            self.assert_unavailable("artifact registry path changed", root=alias)
            database.rename(self.base / "kept.sqlite3")
            for kind, pattern in (
                ("file-symlink", rf"\[Errno {errno.ELOOP}\]"),
                ("directory", "artifact registry must be a regular file"),
                ("fifo", "artifact registry must be a regular file"),
            ):
                with self.subTest(kind=kind):
                    if kind == "file-symlink":
                        database.symlink_to(self.database(elsewhere))
                    elif kind == "directory":
                        database.mkdir()
                    else:
                        os.mkfifo(database)
                    self.assert_unavailable(pattern)
                    if kind == "directory":
                        database.rmdir()
                    else:
                        database.unlink()
            (self.base / "kept.sqlite3").rename(database)
            folder.rename(self.base / "kept-pod")
            folder.symlink_to(elsewhere / ".pod", target_is_directory=True)
            self.assert_unavailable(rf"\[Errno ({errno.ELOOP}|{errno.ENOTDIR})\]")
            folder.unlink()
            (self.base / "kept-pod").rename(folder)
        self.assertEqual(self.read()["run"]["run-1"]["title"], "original")

    def test_live_writer_committed_wal_rows_stay_visible(self):
        self.populate(self.root)
        raw = self.database().read_bytes()
        live = REAL_CONNECT(self.database())
        try:
            live.execute("PRAGMA wal_autocheckpoint=0")
            with live:
                live.execute(
                    "INSERT INTO entities VALUES(?,?,?)", ("run", "run-live", '{"id":"run-live"}')
                )
            self.assertGreater(Path(str(self.database()) + "-wal").stat().st_size, 0)
            result = self.read()
            self.assertEqual(set(result["run"]), {"run-1", "run-live"})
            self.assertEqual(set(result["artifact"]), {"measurement"})
            self.assertEqual(self.database().read_bytes(), raw)
        finally:
            live.close()

    def test_committed_wal_frames_are_read_without_rewriting_the_main_database(self):
        Store(self.root)
        snapshot = self.make_pod("snapshot")
        (snapshot / ".pod").mkdir()
        live = REAL_CONNECT(self.database())
        try:
            live.execute("PRAGMA wal_autocheckpoint=0")
            with live:
                live.execute(
                    "INSERT INTO entities VALUES(?,?,?)", ("run", "run-wal", '{"id":"run-wal"}')
                )
            for suffix in ("", "-wal", "-shm"):
                shutil.copy2(str(self.database()) + suffix, str(self.database(snapshot)) + suffix)
        finally:
            live.close()
        raw = self.database(snapshot).read_bytes()
        fd = os.open(snapshot, os.O_RDONLY | os.O_DIRECTORY)
        try:
            result = read_evidence_records(snapshot, directory_fd=fd)
        finally:
            os.close(fd)
        self.assertEqual(set(result["run"]), {"run-wal"})
        self.assertEqual(self.database(snapshot).read_bytes(), raw)
        self.assertGreater(Path(str(self.database(snapshot)) + "-wal").stat().st_size, 0)

    def test_path_replacement_before_sqlite_open_rejects_substituted_rows(self):
        self.populate(self.root)
        elsewhere = self.make_pod("elsewhere")
        self.populate(elsewhere, "forged")
        aside = self.base / "aside"

        def swap_database():
            self.database().rename(aside)
            self.database(elsewhere).rename(self.database())

        def restore_database():
            self.database().rename(self.database(elsewhere))
            for suffix in ("-wal", "-shm"):
                Path(str(self.database()) + suffix).unlink(missing_ok=True)
            aside.rename(self.database())

        def swap_folder():
            (self.root / ".pod").rename(aside)
            (elsewhere / ".pod").rename(self.root / ".pod")

        def restore_folder():
            (self.root / ".pod").rename(elsewhere / ".pod")
            aside.rename(self.root / ".pod")

        def swap_root():
            self.root.rename(aside)
            self.root.symlink_to(elsewhere, target_is_directory=True)

        def restore_root():
            self.root.unlink()
            aside.rename(self.root)

        for name, swap, restore in (
            ("database", swap_database, restore_database),
            ("directory", swap_folder, restore_folder),
            ("root", swap_root, restore_root),
        ):
            connections = []
            with self.subTest(replaced=name):
                before = open_descriptors()
                fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    with (
                        mock.patch.object(
                            registry.sqlite3,
                            "connect",
                            side_effect=recording_connect(connections, swap),
                        ),
                        self.assertRaisesRegex(
                            ValueError, UNAVAILABLE + "artifact registry path changed"
                        ),
                    ):
                        read_evidence_records(self.root, directory_fd=fd)
                finally:
                    os.close(fd)
                    restore()
                self.assertEqual(len(connections), 1)
                with self.assertRaises(sqlite3.ProgrammingError):
                    connections[0].execute("SELECT 1")
                self.assertEqual(open_descriptors(), before)
        self.assertEqual(self.read()["run"]["run-1"]["title"], "original")

    def test_injection_without_replacement_is_a_passing_control(self):
        self.populate(self.root)
        with mock.patch.object(registry.sqlite3, "connect", side_effect=REAL_CONNECT) as connect:
            result = self.read()
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(result["run"]["run-1"]["title"], "original")

    def test_row_bound_is_exact_and_ignores_other_record_kinds(self):
        Store(self.root)
        rows = [
            ("run" if i % 2 else "artifact", f"id-{i}", json.dumps({"id": f"id-{i}"}))
            for i in range(10000)
        ]
        rows += [("agent", f"agent-{i}", json.dumps({"id": f"agent-{i}"})) for i in range(5)]
        with REAL_CONNECT(self.database()) as db:
            db.executemany("INSERT INTO entities VALUES(?,?,?)", rows)
        db.close()
        result = self.read()
        self.assertEqual(len(result["artifact"]) + len(result["run"]), 10000)
        with REAL_CONNECT(self.database()) as db:
            db.execute(
                "INSERT INTO entities VALUES(?,?,?)", ("run", "id-overflow", '{"id":"id-overflow"}')
            )
        db.close()
        self.assert_unavailable("artifact registry exceeds the bounded inspection size")

    def test_storage_failures_close_the_connection_and_never_initialize(self):
        (self.root / ".pod").mkdir()
        cases = {
            "not-sqlite": lambda path: path.write_bytes(b"not a database " * 512),
            "no-entities": lambda path: self.create_other_table(path),
        }
        for name, make in cases.items():
            make(self.database())
            raw, connections = self.database().read_bytes(), []
            with self.subTest(database=name):
                with mock.patch.object(
                    registry.sqlite3, "connect", side_effect=recording_connect(connections)
                ):
                    self.assert_unavailable()
                with self.assertRaises(sqlite3.ProgrammingError):
                    connections[0].execute("SELECT 1")
                self.assertEqual(self.database().read_bytes(), raw)
            for path in self.database().parent.iterdir():
                path.unlink()

    def create_other_table(self, path):
        db = REAL_CONNECT(path)
        try:
            with db:
                db.execute("CREATE TABLE other(x)")
        finally:
            db.close()

    def test_research_view_reads_registered_evidence_without_constructing_store(self):
        self.populate(self.root)
        option = {key: f"Authored {key}." for key in ledger.OPTION_FIELDS}
        with mock.patch.object(
            Store, "__init__", side_effect=AssertionError("reads must not initialize storage")
        ):
            ledger.apply(
                self.root,
                "direction",
                {
                    "aim": "Fixture.",
                    "question": "Fixture?",
                    "trigger": "Test.",
                    "author": "fixture",
                    "options": [
                        {**option, "id": "a", "kind": "continue"},
                        {**option, "id": "b", "kind": "stop"},
                    ],
                },
                0,
            )
            ledger.apply(
                self.root,
                "source",
                {
                    "direction_id": "d1",
                    "role": "measurement",
                    "author": "fixture",
                    "source": {"kind": "artifact", "artifact_id": "measurement", "run_id": "run-1"},
                },
                1,
            )
            view = ledger.view(self.root)
        self.assertEqual(view["source_health"]["s1"]["state"], "matching")
        self.rewrite_row("run", "run-1", '{"id":"run-1","id":"run-1"}')
        health = ledger.view(self.root)["source_health"]["s1"]
        self.assertEqual(health["state"], "unavailable")
        self.assertTrue(
            any(
                item.startswith("Artifact registry unavailable: ") for item in health["limitations"]
            )
        )


if __name__ == "__main__":
    unittest.main()
