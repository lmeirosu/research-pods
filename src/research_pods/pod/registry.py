"""Transactional pod records and explicitly registered, confined output files."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import sqlite3
import stat
import threading
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from .._json import reject_constant, unique_object
from .config import validate as validate_config

KINDS = {"agent", "run", "activity", "artifact", "link", "event", "communication", "decision"}
TERMINAL = {"complete", "completed", "failed", "cancelled", "stopped"}
ACTIVE = {"running", "active", "in_progress", "working"}
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
PROVIDER = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")
RUNTIME_STATES = ("active", "idle", "systemError", "ended")
MAX_FILE = 16 * 1024 * 1024
PREVIEW_BYTES = 128 * 1024
FIELDS = {
    "agent": {"name", "role", "provider", "host_id", "thread_id", "reported", "checkpoint"},
    "run": {
        "title",
        "goal",
        "state",
        "owner",
        "summary",
        "decision",
        "progress",
        "runner",
        "started_at",
        "finished_at",
    },
    "activity": {"run_id", "title", "kind", "state", "owner", "summary", "progress"},
    "artifact": {"run_id", "activity_id", "path", "label", "mutable", "state", "published_by"},
    "link": {"run_id", "source", "target", "kind", "label"},
    "event": {"run_id", "agent_id", "summary"},
    "decision": {"run_id", "title", "summary", "agreed_by", "evidence_ids"},
    "communication": {"from_agent_id", "to_agent_id", "kind", "run_id", "summary"},
}


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("IDs need 1–128 letters, numbers, dots, underscores or hyphens")
    return value


def provider_of(record):
    """Runtime provider of an agent or observation; legacy records without one are Codex."""
    return record.get("provider") or "codex"


def identity_key(record):
    """Provider-qualified runtime identity, so equal thread IDs on two hosts never merge."""
    return provider_of(record), record.get("host_id"), record.get("thread_id")


def age_seconds(value):
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if when.tzinfo is None:
            return None
        return (datetime.now(timezone.utc) - when).total_seconds()
    except (ValueError, TypeError, AttributeError):
        return None


def freshness(value, limit=300):
    age = age_seconds(value)
    return (
        "unknown" if age is None else "future" if age < 0 else "stale" if age > limit else "fresh"
    )


def atomic_private_json(path, data):
    import tempfile

    path = Path(path)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".write-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def managed_directory(root, relative):
    """Create a managed output directory without following any symlink component."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in safe_parts(relative):
            with suppress(FileExistsError):
                os.mkdir(part, 0o700, dir_fd=fd)
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def atomic_json_at(directory_fd, name, data):
    """Keep writes anchored to an already checked directory, including replacement."""
    import secrets

    temporary = ".write-" + secrets.token_hex(12)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=directory_fd)


def safe_parts(value):
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ValueError("artifact path must be a relative file path")
    path = Path(value)
    if path.is_absolute() or any(p in (".", "..") or p.startswith(".") for p in value.split("/")):
        raise ValueError("hidden files, absolute paths and traversal are not exposed")
    denied = {
        "credentials",
        "credentials.json",
        "auth.json",
        "secrets.json",
        "id_rsa",
        "id_ed25519",
    }
    if any(
        p.lower() in denied or p.lower().endswith((".pem", ".key", ".p12", ".pfx"))
        for p in path.parts
    ):
        raise ValueError("credential/configuration files are not exposed")
    return path.parts


@contextmanager
def open_confined(root, relative):
    """Walk with directory FDs so changing a symlink cannot escape the pod."""
    parts = safe_parts(relative)
    parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    file_fd = None
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("only regular files can be exposed")
        with os.fdopen(file_fd, "rb") as stream:
            file_fd = None
            yield stream, info
    finally:
        if file_fd is not None:
            os.close(file_fd)
        os.close(parent)


def _registry_rows(root, directory_fd, query, parameters=()):
    pod_fd = db_fd = None
    try:
        pod_fd = os.open(".pod", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory_fd)
        db_fd = os.open(
            "dashboard.sqlite3", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=pod_fd
        )
        info = os.fstat(db_fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("artifact registry must be a regular file")
        path = Path(root) / ".pod" / "dashboard.sqlite3"

        def unchanged():
            for actual, expected in (
                (Path(root), os.fstat(directory_fd)),
                (path.parent, os.fstat(pod_fd)),
                (path, info),
            ):
                current = actual.stat(follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (expected.st_dev, expected.st_ino):
                    raise ValueError("artifact registry path changed during inspection")

        unchanged()
        db = sqlite3.connect("file:" + quote(str(path), safe="/") + "?mode=ro", uri=True, timeout=1)
        try:
            rows = db.execute(query, parameters).fetchall()
        finally:
            db.close()
        unchanged()
        result = []
        for kind, entity_id, raw in rows:
            value = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
            if not isinstance(value, dict) or value.get("id") != entity_id:
                raise ValueError(f"invalid {kind} registry record")
            result.append((kind, entity_id, value))
        return result
    finally:
        if db_fd is not None:
            os.close(db_fd)
        if pod_fd is not None:
            os.close(pod_fd)


def read_evidence_records(root, *, directory_fd):
    """Read existing artifact and run rows, including committed WAL rows.

    Never creates the database, initializes its schema, writes records or checkpoints;
    SQLite may still create its own WAL sidecar files beside the database.
    """
    try:
        rows = _registry_rows(
            root,
            directory_fd,
            "SELECT kind,id,data FROM entities WHERE kind IN ('artifact','run') LIMIT 10001",
        )
        if len(rows) > 10000:
            raise ValueError("artifact registry exceeds the bounded inspection size")
        result = {"artifact": {}, "run": {}}
        for kind, entity_id, value in rows:
            result[kind][entity_id] = value
        return result
    except (OSError, sqlite3.Error, ValueError, RecursionError) as exc:
        raise ValueError(f"Artifact registry unavailable: {exc}") from None


def read_registered_agent(root, agent_id):
    """Return one agent's saved identity, or None, without creating or writing pod state.

    Registered records override a pod.json roster entry, as in the viewer. A pod
    without a dashboard database still resolves roster identities.
    """
    identifier(agent_id)
    directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            with open_confined(root, "pod.json") as (stream, info):
                if info.st_size > 1024 * 1024:
                    raise ValueError("pod.json is too large")
                config = validate_config(
                    json.loads(
                        stream.read(),
                        object_pairs_hook=unique_object,
                        parse_constant=reject_constant,
                    )
                )
        except (OSError, ValueError, RecursionError) as exc:
            raise ValueError(f"pod configuration unavailable: {exc}") from None
        result = next(
            (
                dict(agent)
                for agent in config.get("agents", [])
                if agent["id"] == agent_id and agent.get("host_id") and agent.get("thread_id")
            ),
            None,
        )
        try:
            rows = _registry_rows(
                root,
                directory_fd,
                "SELECT kind,id,data FROM entities WHERE kind='agent' AND id=?",
                (agent_id,),
            )
        except FileNotFoundError:
            rows = []
        except (OSError, sqlite3.Error, ValueError, RecursionError) as exc:
            raise ValueError(f"Agent registry unavailable: {exc}") from None
        for _, _, value in rows:
            result = {**(result or {}), **value}
        return result
    finally:
        os.close(directory_fd)


class Store:
    def __init__(self, pod):
        self._hashes = {}
        self._hash_lock = threading.Lock()
        pod = Path(pod).resolve()
        self.root = pod.parent if pod.name == "pod.json" else pod
        self.manifest = self.root / "pod.json"
        if not self.manifest.is_file():
            raise ValueError("pod.json is required; initialize the pod first")
        self.directory = self.root / ".pod"
        if self.directory.is_symlink():
            raise ValueError(".pod must not be a symlink")
        self.directory.mkdir(mode=0o700, exist_ok=True)
        self.database = self.directory / "dashboard.sqlite3"
        if self.database.is_symlink():
            raise ValueError("dashboard database must not be a symlink")
        with self.connect() as db:
            db.executescript("""
              PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS entities (
                kind TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY(kind,id));
              CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
                kind TEXT NOT NULL, entity_id TEXT NOT NULL, data TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);
              INSERT OR IGNORE INTO meta VALUES(1,0);
            """)
        os.chmod(self.database, 0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def config(self):
        config = json.loads(self.manifest.read_text(encoding="utf-8"))
        return validate_config(config)

    def _exists(self, db, kind, entity_id):
        return (
            db.execute("SELECT 1 FROM entities WHERE kind=? AND id=?", (kind, entity_id)).fetchone()
            is not None
        )

    def record(
        self,
        records,
        *,
        journal=True,
        runner=False,
        create_only=False,
        expected_artifact_hashes=None,
        new_ids=(),
    ):
        if type(create_only) is not bool:
            raise ValueError("create_only must be a boolean")
        expected_artifact_hashes = (
            {} if expected_artifact_hashes is None else expected_artifact_hashes
        )
        if not isinstance(expected_artifact_hashes, dict) or any(
            not isinstance(pin, str) or not re.fullmatch(r"[0-9a-f]{64}", pin)
            for pin in expected_artifact_hashes.values()
        ):
            raise ValueError("expected artifact hashes must be SHA-256 pins")
        records = records if isinstance(records, list) else [records]
        if not records or len(records) > 100:
            raise ValueError("record batch must contain 1–100 records")
        if len(json.dumps(records, allow_nan=False)) > 256 * 1024:
            raise ValueError("record batch is too large")
        new_ids = set(new_ids)
        if any(
            not isinstance(key, tuple) or len(key) != 2 or key[0] not in KINDS for key in new_ids
        ):
            raise ValueError("new IDs must identify record kinds and IDs")
        if new_ids and new_ids - {
            (r.get("kind"), r.get("id")) for r in records if isinstance(r, dict)
        }:
            raise ValueError("new IDs must occur in this record batch")
        if expected_artifact_hashes and set(expected_artifact_hashes) - {
            r.get("id") for r in records if isinstance(r, dict) and r.get("kind") == "artifact"
        }:
            raise ValueError("expected hash must name an artifact in this batch")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for record in records:
                if not isinstance(record, dict):
                    raise ValueError("record must be an object")
                kind, entity_id = record.get("kind"), identifier(record.get("id"))
                if kind not in KINDS:
                    raise ValueError("unsupported record kind")
                data = record.get("data")
                if not isinstance(data, dict) or set(data) - FIELDS[kind]:
                    raise ValueError(f"{kind}: data must contain only documented fields")
                row = db.execute(
                    "SELECT data FROM entities WHERE kind=? AND id=?", (kind, entity_id)
                ).fetchone()
                if (create_only or (kind, entity_id) in new_ids) and row is not None:
                    raise ValueError(f"{kind} ID already exists: {entity_id}")
                prior = json.loads(row[0]) if row else {}
                value = {**prior, **data, "id": entity_id, "updated_at": utcnow()}
                if prior.get("run_id") and value.get("run_id") != prior["run_id"]:
                    raise ValueError("an existing record cannot move to a different run")
                value.setdefault("created_at", value["updated_at"])
                if kind == "agent":
                    value.setdefault("name", entity_id)
                    if "provider" in value and (
                        not isinstance(value["provider"], str)
                        or not PROVIDER.fullmatch(value["provider"])
                    ):
                        raise ValueError(
                            "provider must be 1–32 lowercase letters, digits or hyphens"
                        )
                    reported = data.get("reported", {})
                    if not isinstance(reported, dict) or set(reported) - {
                        "state",
                        "assignment",
                        "run_id",
                        "activity_id",
                    }:
                        raise ValueError("reported work has unsupported fields")
                    if any(
                        not isinstance(item, str) or len(item) > 8000 for item in reported.values()
                    ):
                        raise ValueError(
                            "reported work fields must be text of at most 8000 characters"
                        )
                    if "reported" in data:
                        value["reported"] = {**reported, "updated_at": value["updated_at"]}
                if kind == "run":
                    value.setdefault("title", entity_id)
                    value.setdefault("state", "planned")
                    if prior.get("state") in TERMINAL and value["state"] != prior["state"]:
                        raise ValueError("terminal run state is preserved; create a new run ID")
                    if "runner" in data and not runner:
                        raise ValueError("runner observations belong to the run wrapper")
                if kind in ("activity", "artifact", "link", "decision"):
                    run_id = identifier(value.get("run_id"))
                    if not self._exists(db, "run", run_id):
                        raise ValueError(f"unknown run: {run_id}")
                if kind == "activity":
                    value.setdefault("title", entity_id)
                    value.setdefault("kind", "work")
                    value.setdefault("state", "planned")
                if kind == "artifact":
                    expected = expected_artifact_hashes.get(entity_id)
                    if expected and value.get("mutable"):
                        raise ValueError("expected artifact hash requires sealed bytes")
                    safe_parts(value.get("path"))
                    if value.get("published_by") and not self._exists(
                        db, "agent", identifier(value["published_by"])
                    ):
                        raise ValueError("output publisher must be a registered agent")
                    if "mutable" in value and type(value["mutable"]) is not bool:
                        raise ValueError("mutable must be a boolean")
                    if prior and prior.get("path") != value.get("path"):
                        raise ValueError("artifact paths are immutable; register a new artifact ID")
                    if prior and not prior.get("mutable") and value.get("mutable"):
                        raise ValueError(
                            "sealed artifacts cannot be made mutable; use a new artifact ID"
                        )
                    if value.get("activity_id"):
                        activity = db.execute(
                            "SELECT data FROM entities WHERE kind='activity' AND id=?",
                            (value["activity_id"],),
                        ).fetchone()
                        if not activity or json.loads(activity[0]).get("run_id") != value["run_id"]:
                            raise ValueError("artifact activity must belong to the same run")
                    try:
                        if value.get("mutable"):
                            with open_confined(self.root, value["path"]):
                                pass
                            value["registered_sha256"] = None
                        else:
                            meta = self.artifact_meta(value, verify=True)
                            if expected and meta.get("sha256") != expected:
                                raise ValueError(
                                    f"artifact differs from expected hash: {entity_id}"
                                )
                            value["registered_sha256"] = (
                                prior.get("registered_sha256")
                                if prior
                                and not prior.get("mutable")
                                and prior.get("registered_sha256")
                                else meta.get("sha256")
                            )
                    except FileNotFoundError:
                        if expected or value.get("state") != "planned":
                            raise ValueError(
                                "output does not exist; use state=planned for expected outputs"
                            ) from None
                if kind == "link":
                    for field in ("source", "target"):
                        ref = value.get(field, "")
                        parts = ref.split(":", 1) if isinstance(ref, str) else []
                        if (
                            len(parts) != 2
                            or parts[0] not in ("agent", "activity", "run", "artifact")
                            or not self._exists(db, parts[0], parts[1])
                        ):
                            raise ValueError(f"unknown link {field}: {ref}")
                    value.setdefault("kind", "reference")
                    value.setdefault("label", value["kind"])
                if kind == "decision":
                    if prior:
                        raise ValueError("agreed decisions are immutable; record a new decision ID")
                    value.setdefault("title", entity_id)
                    if not isinstance(value.get("summary"), str) or not value["summary"].strip():
                        raise ValueError("an agreed decision needs a nonempty summary")
                    for field, ref_kind in (("agreed_by", "agent"), ("evidence_ids", "artifact")):
                        refs = value.get(field)
                        if not isinstance(refs, list) or not 1 <= len(refs) <= 50:
                            raise ValueError(f"{field} needs 1–50 registered IDs")
                        for ref in refs:
                            identifier(ref)
                        if len(set(refs)) != len(refs):
                            raise ValueError(f"{field} must contain unique IDs")
                        for ref in refs:
                            saved = db.execute(
                                "SELECT data FROM entities WHERE kind=? AND id=?", (ref_kind, ref)
                            ).fetchone()
                            if not saved:
                                raise ValueError(f"unknown {field} reference: {ref}")
                            if (
                                field == "evidence_ids"
                                and json.loads(saved[0])["run_id"] != value["run_id"]
                            ):
                                raise ValueError("decision evidence must belong to the same run")
                if kind == "communication":
                    if prior:
                        raise ValueError(
                            "communication events are immutable; record a new event ID"
                        )
                    for field in ("from_agent_id", "to_agent_id"):
                        peer = identifier(value.get(field))
                        if not self._exists(db, "agent", peer):
                            raise ValueError(f"unknown registered agent: {peer}")
                    if value["from_agent_id"] == value["to_agent_id"]:
                        raise ValueError("communication requires two different agents")
                    if value.get("run_id") and not self._exists(
                        db, "run", identifier(value["run_id"])
                    ):
                        raise ValueError("communication run is not registered")
                    value.setdefault("kind", "handoff")
                    value.update(
                        at=value["created_at"],
                        source="pod.reported_handoff",
                        evidence_basis="reported_handoff",
                    )
                for field in (
                    "title",
                    "name",
                    "goal",
                    "summary",
                    "decision",
                    "role",
                    "label",
                    "state",
                    "owner",
                    "kind",
                    "host_id",
                    "thread_id",
                    "checkpoint",
                    "agent_id",
                    "published_by",
                ):
                    if field in value and (
                        not isinstance(value[field], str) or len(value[field]) > 8000
                    ):
                        raise ValueError(f"{field} must be text of at most 8000 characters")
                if "progress" in value and not isinstance(value["progress"], dict):
                    raise ValueError("progress must be an object")
                db.execute(
                    "INSERT OR REPLACE INTO entities VALUES(?,?,?)",
                    (kind, entity_id, json.dumps(value, allow_nan=False)),
                )
                if journal:
                    event = {
                        "run_id": value.get("run_id", entity_id if kind == "run" else None),
                        "agent_id": value.get(
                            "agent_id",
                            value.get(
                                "from_agent_id", value.get("published_by", value.get("owner"))
                            ),
                        ),
                        "summary": data.get("summary")
                        or f"{value.get('title', value.get('name', entity_id))}: {value.get('state', 'updated')}",
                    }

                    if kind == "agent":
                        event["agent_id"] = entity_id
                        if "reported" in data:
                            event.update(
                                run_id=reported.get("run_id"),
                                activity_id=reported.get("activity_id"),
                            )
                            event["summary"] = (
                                f"{value['name']}: {reported.get('assignment') or reported.get('state') or 'work updated'}"
                            )
                    if kind == "decision":
                        event.update(
                            title=value["title"],
                            agreed_by=value["agreed_by"],
                            evidence_ids=value["evidence_ids"],
                        )
                    if kind == "communication":
                        event["to_agent_id"] = value["to_agent_id"]
                    db.execute(
                        "INSERT INTO events(at,kind,entity_id,data) VALUES(?,?,?,?)",
                        (value["updated_at"], kind, entity_id, json.dumps(event)),
                    )
                db.execute("UPDATE meta SET revision=revision+1 WHERE id=1")

    def entities(self):
        with self.connect() as db:
            db.execute("BEGIN")
            rows = db.execute("SELECT kind,data FROM entities ORDER BY rowid").fetchall()
            revision = db.execute("SELECT revision FROM meta WHERE id=1").fetchone()[0]
            history = db.execute(
                "SELECT seq,at,kind,entity_id,data FROM events ORDER BY seq DESC LIMIT 100"
            ).fetchall()
        result = {kind: [] for kind in KINDS}
        for kind, data in rows:
            result[kind].append(json.loads(data))
        result["events"] = [self._event(row) for row in reversed(history)]
        return result, revision

    @staticmethod
    def _event(row):
        seq, at, kind, entity_id, raw = row
        data = json.loads(raw)
        if kind == "agent":
            data["agent_id"] = entity_id
        return dict(data, seq=seq, at=at, kind=kind, entity_id=entity_id)

    def history(self, *, agent_id=None, before=None, limit=50):
        """Read the saved journal with a stable sequence cursor, including older events."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if before is not None and (type(before) is not int or before < 1):
            raise ValueError("before must be a positive event sequence")
        clauses, args = [], []
        if agent_id is not None:
            identifier(agent_id)
            clauses.append("""((e.kind='agent' AND e.entity_id=?)
                OR json_extract(e.data,'$.agent_id')=?
                OR json_extract(e.data,'$.to_agent_id')=?
                OR EXISTS (SELECT 1 FROM json_each(e.data,'$.agreed_by') WHERE value=?)
                OR (e.kind='communication' AND EXISTS (
                    SELECT 1 FROM entities c WHERE c.kind='communication' AND c.id=e.entity_id
                    AND json_extract(c.data,'$.to_agent_id')=?)))""")
            args.extend([agent_id] * 5)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connect() as db:
            db.execute("BEGIN")
            total = db.execute("SELECT count(*) FROM events e" + where, args).fetchone()[0]
            if before is not None:
                clauses.append("e.seq < ?")
                args.append(before)
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            rows = db.execute(
                "SELECT e.seq,e.at,e.kind,e.entity_id,e.data FROM events e"
                + where
                + " ORDER BY e.seq DESC LIMIT ?",
                [*args, limit + 1],
            ).fetchall()
        page = rows[:limit]
        return {
            "events": [self._event(row) for row in page],
            "total": total,
            "next_before": page[-1][0] if len(rows) > limit else None,
        }

    def agents(self, data=None):
        if data is None:
            with self.connect() as db:
                data = {
                    "agent": [
                        json.loads(row[0])
                        for row in db.execute("SELECT data FROM entities WHERE kind='agent'")
                    ]
                }
        result = {}
        for agent in self.config().get("agents", []):
            if agent.get("host_id") and agent.get("thread_id"):
                result[agent["id"]] = {
                    **agent,
                    "name": agent["id"],
                    "role": agent.get("responsibility", ""),
                }
        for agent in data["agent"]:
            result[agent["id"]] = {**result.get(agent["id"], {}), **agent}
        return list(result.values())

    def revision(self):
        with self.connect() as db:
            return db.execute("SELECT revision FROM meta WHERE id=1").fetchone()[0]

    def has_live_runner(self):
        with self.connect() as db:
            rows = db.execute("SELECT data FROM entities WHERE kind='run'")
            return any(
                run.get("state") in ACTIVE
                and run.get("runner", {}).get("source") == "pod.run-wrapper"
                and freshness(run["runner"].get("observed_at"), 15) == "fresh"
                for run in (json.loads(row[0]) for row in rows)
            )

    @staticmethod
    def fingerprint(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def artifact_meta(self, artifact, *, verify=False):

        with open_confined(self.root, artifact["path"]) as (stream, info):
            key = (self.fingerprint(info), MAX_FILE)
            with self._hash_lock:
                cached = self._hashes.get(artifact["path"])
                reused = not verify and cached is not None and cached[0] == key
                if reused:
                    _, sha, verified_at = cached
                else:
                    raw = stream.read(MAX_FILE + 1) if info.st_size <= MAX_FILE else None
                    sha = (
                        hashlib.sha256(raw).hexdigest()
                        if raw is not None and len(raw) <= MAX_FILE
                        else None
                    )
                    verified_at = utcnow() if sha else None
                if self.fingerprint(info) != self.fingerprint(os.fstat(stream.fileno())):
                    raise ValueError("output changed while being hashed; retry")
                if not reused:
                    if len(self._hashes) >= 4096:
                        self._hashes.pop(next(iter(self._hashes)))
                    self._hashes[artifact["path"]] = (key, sha, verified_at)
            expected = artifact.get("registered_sha256")
            return {
                **artifact,
                "bytes": info.st_size,
                "sha256": sha,
                "media_type": mimetypes.guess_type(artifact["path"])[0]
                or "application/octet-stream",
                "state": "changed" if expected and expected != sha else "present",
                "integrity": "verified" if sha else "too_large_to_hash",
                "hash_basis": "unchanged_metadata"
                if reused and sha
                else "content"
                if sha
                else "unavailable",
                "verified_at": verified_at,
            }

    def artifact(self, entity_id, *, download=False):
        identifier(entity_id)
        with self.connect() as db:
            row = db.execute(
                "SELECT data FROM entities WHERE kind='artifact' AND id=?", (entity_id,)
            ).fetchone()
        if not row:
            raise KeyError("artifact is not registered")
        value = json.loads(row[0])
        with open_confined(self.root, value["path"]) as (stream, info):
            if download and info.st_size > MAX_FILE:
                raise ValueError(
                    "file exceeds the 16 MiB browser download limit; inspect it locally"
                )
            raw = stream.read(MAX_FILE + 1)
            if len(raw) > MAX_FILE and download:
                raise ValueError("file grew beyond the browser download limit")
            finished = os.fstat(stream.fileno())
            if (info.st_size, info.st_mtime_ns) != (finished.st_size, finished.st_mtime_ns):
                raise ValueError("output changed while being read; retry the preview")
        if download:
            return value, raw
        if b"\x00" in raw[:PREVIEW_BYTES]:
            raise ValueError("binary output; use the registered download")
        try:
            import codecs

            content = codecs.getincrementaldecoder("utf-8")().decode(
                raw[:PREVIEW_BYTES], final=len(raw) <= PREVIEW_BYTES
            )
        except UnicodeDecodeError:
            raise ValueError("output is not UTF-8 text; use the registered download") from None
        sha = hashlib.sha256(raw).hexdigest() if len(raw) <= MAX_FILE else None
        expected = value.get("registered_sha256")
        return {
            **value,
            "bytes": info.st_size,
            "sha256": sha,
            "state": "changed" if expected and expected != sha else "present",
            "media_type": mimetypes.guess_type(value["path"])[0] or "application/octet-stream",
            "text": content,
            "truncated": len(raw) > PREVIEW_BYTES,
        }

    def snapshot(self, observation):
        data, revision = self.entities()
        config = self.config()
        observed = {identity_key(o): o for o in observation.get("observations", [])}
        agents, issues = [], []
        for agent in self.agents(data):
            agent["provider"] = provider_of(agent)
            obs = observed.get(identity_key(agent), {})
            fresh = freshness(obs.get("observed_at"), config.get("max_age_seconds", 300))
            if observation.get("observer_fresh") is False:
                fresh = "observer_stale"
            raw = obs.get("thread_status", "unknown")
            state = raw if fresh == "fresh" and raw in RUNTIME_STATES else "unknown"
            agent["runtime"] = {
                "state": state,
                "last_observed_state": raw,
                "freshness": fresh,
                "observed_at": obs.get("observed_at"),
                "source": obs.get("source") or "unavailable",
                "evidence_basis": obs.get("evidence_basis", ""),
                "active_flags": obs.get("active_flags", []),
                "last_event": obs.get("last_event"),
            }
            agent.setdefault("reported", {})
            agents.append(agent)
        runs = data["run"]
        active_runs, unknown_runs = 0, 0
        for run in runs:
            runner = run.get("runner", {})
            if run.get("state") in ACTIVE:
                fresh = freshness(runner.get("observed_at"), 15)
                live = runner.get("source") == "pod.run-wrapper" and fresh == "fresh"
                if live:
                    active_runs += 1
                else:
                    unknown_runs += 1
                run["liveness"] = {"state": "active" if live else "unknown", "freshness": fresh}
            else:
                run["liveness"] = {
                    "state": "terminal" if run.get("state") in TERMINAL else "not_started"
                }
        artifacts = []
        for artifact in data["artifact"]:
            try:
                artifacts.append(self.artifact_meta(artifact))
            except (OSError, ValueError) as exc:
                artifacts.append(
                    {
                        **artifact,
                        "state": "planned" if artifact.get("state") == "planned" else "missing",
                        "error": str(exc),
                    }
                )
        active_agents = sum(a["runtime"]["state"] == "active" for a in agents)
        unknown_agents = sum(
            a["runtime"]["state"] not in ("active", "idle", "ended") for a in agents
        )
        if active_agents or active_runs:
            state, label = "active", "Active"
        elif unknown_agents or unknown_runs:
            state, label = "unknown", "Activity unknown"
        elif agents or runs:
            state, label = "idle", "Idle · no observed work running"
        else:
            state, label = "setup", "Setting up · no agents registered"
        diagnostics = observation.get("diagnostics", [])
        issues.extend(d.get("message", str(d)) for d in diagnostics)
        if observation.get("observer_fresh") is False:
            issues.append("Refreshing the runtime observer; previous runtime evidence is not live.")
        registered = {a["id"] for a in agents}
        communications = [
            item
            for item in (
                observation.get("communications", [])
                if observation.get("observer_fresh", True)
                else []
            )
            if item.get("from_agent_id") in registered
            and item.get("to_agent_id") in registered
            and item.get("from_agent_id") != item.get("to_agent_id")
        ]
        communications.extend(data["communication"])
        communications.sort(key=lambda item: item.get("at") or "")
        return {
            "schema_version": 1,
            "revision": revision,
            "history_revision": data["events"][-1]["seq"] if data["events"] else 0,
            "generated_at": utcnow(),
            "pod": {
                "id": config["pod_id"],
                "name": config.get("name", config["pod_id"]),
                "question": config.get("question", ""),
                "framework_version": config.get("framework_version"),
            },
            "status": {
                "state": state,
                "label": label,
                "active_agents": active_agents,
                "active_runs": active_runs,
            },
            "observer": {
                "state": "stale"
                if observation.get("observer_fresh") is False
                else "connected"
                if observation.get("observations") or not agents
                else "unavailable",
                "source": ", ".join(sorted({a["runtime"]["source"] for a in agents})),
                "observed_at": observation.get("polled_at"),
                "message": "; ".join(issues[:3]),
            },
            "agents": agents,
            "runs": runs,
            "decisions": data["decision"],
            "activities": data["activity"],
            "links": data["link"],
            "artifacts": artifacts,
            "events": data["events"],
            "issues": issues,
            "communications": communications[-100:],
            "communication_observer": (
                {"state": "unavailable", "message": "Runtime observer is refreshing."}
                if observation.get("observer_fresh") is False
                else observation.get(
                    "communication_observer",
                    {
                        "state": "unavailable",
                        "message": "No automatic communication observation is available.",
                    },
                )
            ),
        }
