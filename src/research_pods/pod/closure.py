"""Bounded copied work snapshots over the existing artifact registry.

Publication is the create-only registered manifest pin, never a candidate file.
Completeness is relative to declared contributions, not scientific acceptance.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re

from .registry import (
    MAX_FILE,
    Store,
    atomic_json_at,
    identifier,
    managed_directory,
    open_confined,
    utcnow,
)

MAX_INPUT = 64 * 1024
MAX_MANIFEST = 256 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_ARTIFACTS = 32
ROLES = {"source", "result", "interpretation", "peer-response"}
LIMITS = [
    "Completion covers only the declared contributions; it does not establish scientific validity or approval.",
    "Named writers and responses are attributed reports, not proof of identity, independence or writer inactivity.",
    "Copies preserve registered bytes; cross-file scientific coherence is assessed in the review note.",
]


def _object(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise ValueError(f"{label} requires exactly: {keys}")


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 8000:
        raise ValueError(f"{label} needs nonempty text of at most 8000 characters")


def _list(value, limit, label, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= limit:
        raise ValueError(f"{label} needs {minimum}–{limit} entries")


def _pin(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 hash")


def _id(value):
    identifier(value)
    if len(value) > 96:
        raise ValueError("closure IDs may contain at most 96 characters")
    return value


def _decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"non-finite JSON value: {value}")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def _encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()


def _payload(value):
    _object(
        value,
        "run_id title author review_artifact_id artifacts contributions amends limitations",
        "snapshot",
    )
    if len(_encode(value)) > MAX_INPUT:
        raise ValueError("snapshot input exceeds 64 KiB")
    identifier(value["run_id"])
    identifier(value["review_artifact_id"])
    for key in ("title", "author"):
        _text(value[key], key)
    _list(value["artifacts"], MAX_ARTIFACTS, "artifacts", 1)
    selected = set()
    for item in value["artifacts"]:
        _object(item, "artifact_id expected_sha256 role", "selected artifact")
        identifier(item["artifact_id"])
        _pin(item["expected_sha256"])
        if not isinstance(item["role"], str) or item["role"] not in ROLES:
            raise ValueError(
                "artifact role must be source, result, interpretation or peer-response"
            )
        if item["artifact_id"] in selected:
            raise ValueError("selected artifact IDs must be unique")
        selected.add(item["artifact_id"])
    if value["review_artifact_id"] not in selected:
        raise ValueError("review_artifact_id must be selected")
    _list(value["contributions"], 32, "contributions")
    for item in value["contributions"]:
        _object(item, "owner state artifact_ids note", "contribution")
        _text(item["owner"], "contribution owner")
        _text(item["note"], "contribution note")
        if not isinstance(item["state"], str) or item["state"] not in ("received", "pending"):
            raise ValueError("contribution state must be received or pending")
        refs = item["artifact_ids"]
        _list(refs, 32, "contribution artifact_ids", 1 if item["state"] == "received" else 0)
        for ref in refs:
            identifier(ref)
        if len(set(refs)) != len(refs):
            raise ValueError("contribution artifact IDs must be unique")
        if item["state"] == "received" and set(refs) - selected:
            raise ValueError("received contributions must reference selected artifacts")
    if value["amends"] is not None:
        _id(value["amends"])
    _list(value["limitations"], 32, "limitations")
    for item in value["limitations"]:
        _text(item, "limitation")


def _completion(payload):
    if any(item["state"] == "pending" for item in payload["contributions"]):
        return "incomplete"
    return "complete" if payload["contributions"] else "not-assessed"


def _read(root, path, limit):
    with open_confined(root, path) as (stream, initial):
        if initial.st_size > limit:
            raise ValueError(f"file exceeds snapshot byte bound: {path}")
        raw = stream.read(limit + 1)
        if len(raw) > limit or Store.fingerprint(initial) != Store.fingerprint(
            os.fstat(stream.fileno())
        ):
            raise ValueError(f"file changed during capture: {path}")

        with open_confined(root, path) as (_, current):
            if Store.fingerprint(initial) != Store.fingerprint(current):
                raise ValueError(f"file replaced during capture: {path}")
    return raw


def _write(directory_fd, name, raw):
    fd = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400, dir_fd=directory_fd
    )
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _artifact_record(entity_id, run_id, path, label):
    return {
        "kind": "artifact",
        "id": entity_id,
        "data": {"run_id": run_id, "path": path, "label": label, "mutable": False},
    }


def seal_work(store, closure_id, payload):
    """Copy exact registered evidence and publish a new named snapshot once."""
    _id(closure_id)
    _payload(payload)
    payload = _decode(_encode(payload))
    entities, revision = store.entities()
    artifacts = {item["id"]: item for item in entities["artifact"]}
    runs = {item["id"]: item for item in entities["run"]}
    if payload["run_id"] not in runs:
        raise ValueError("snapshot run_id must be registered")
    for contribution in payload["contributions"]:
        if any(ref not in artifacts for ref in contribution["artifact_ids"]):
            raise ValueError(
                "contribution references an unknown artifact; use an empty list for unavailable work"
            )
    for item in payload["artifacts"]:
        source = artifacts.get(item["artifact_id"])
        if (
            not source
            or source.get("mutable")
            or source.get("registered_sha256") != item["expected_sha256"]
        ):
            raise ValueError(
                f"selected artifact needs its original sealed pin: {item['artifact_id']}"
            )
    amendment = None
    if payload["amends"] is not None:
        if payload["amends"] == closure_id:
            raise ValueError("an amendment needs a new identity")
        prior = closure_view(store, payload["amends"])
        if prior["state"] != "sealed":
            raise ValueError("amends must name an intact published snapshot")
        amendment = {key: prior[key] for key in ("id", "manifest_artifact_id", "manifest_sha256")}
        amendment["run_id"] = prior["manifest"]["payload"]["run_id"]
    prefix = f"closure-{closure_id}"
    base = f"closures/{closure_id}"
    manifest_id = prefix + "-manifest"
    generated = [manifest_id] + [
        f"{prefix}-file-{i}" for i in range(1, len(payload["artifacts"]) + 1)
    ]
    if any(entity_id in artifacts for entity_id in generated):
        raise ValueError("generated artifact ID already exists")
    with managed_directory(store.root, "closures") as parent:
        os.mkdir(closure_id, 0o700, dir_fd=parent)
        directory = os.open(closure_id, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        try:
            try:
                atomic_json_at(
                    directory,
                    "capture.json",
                    {"state": "capturing", "id": closure_id, "at": utcnow()},
                )
                os.mkdir("files", 0o700, dir_fd=directory)
                files = os.open(
                    "files", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
                )
                copies, total, records, expected = [], 0, [], {}
                try:
                    for index, item in enumerate(payload["artifacts"], 1):
                        source = artifacts[item["artifact_id"]]
                        raw = _read(store.root, source["path"], MAX_FILE)
                        if _digest(raw) != item["expected_sha256"]:
                            raise ValueError(f"original artifact changed: {item['artifact_id']}")
                        total += len(raw)
                        if total > MAX_TOTAL:
                            raise ValueError("snapshot exceeds 64 MiB aggregate bound")
                        _write(files, str(index), raw)
                        path, snapshot_id = f"{base}/files/{index}", generated[index]
                        copies.append(
                            {
                                **item,
                                "snapshot_artifact_id": snapshot_id,
                                "path": path,
                                "bytes": len(raw),
                                "original_path": source["path"],
                                "original_run_id": source["run_id"],
                                "original_registered_at": source.get("created_at"),
                                "original_updated_at": source.get("updated_at"),
                            }
                        )
                        records.append(
                            _artifact_record(
                                snapshot_id,
                                payload["run_id"],
                                path,
                                f"{closure_id}: {item['artifact_id']}",
                            )
                        )
                        expected[snapshot_id] = item["expected_sha256"]
                finally:
                    os.close(files)
                manifest = {
                    "schema_version": 1,
                    "id": closure_id,
                    "captured_at": utcnow(),
                    "registry_revision": revision,
                    "payload": payload,
                    "artifacts": copies,
                    "completion": _completion(payload),
                    "amendment": amendment,
                    "publication_basis": "The registered manifest pin publishes this candidate; file existence alone does not.",
                    "limitations": LIMITS,
                }
                raw = _encode(manifest)
                if len(raw) > MAX_MANIFEST:
                    raise ValueError("snapshot manifest exceeds 256 KiB")
                _write(directory, "manifest.json", raw)
                expected[manifest_id] = _digest(raw)

                records.append(
                    _artifact_record(
                        manifest_id,
                        payload["run_id"],
                        base + "/manifest.json",
                        f"{closure_id}: work snapshot",
                    )
                )
                store.record(records, create_only=True, expected_artifact_hashes=expected)
            except BaseException as exc:
                with contextlib.suppress(OSError):
                    atomic_json_at(
                        directory,
                        "capture.json",
                        {
                            "state": "failed",
                            "id": closure_id,
                            "at": utcnow(),
                            "error": f"{type(exc).__name__}: {str(exc)[:2000]}",
                        },
                    )
                raise
        finally:
            os.close(directory)
    return closure_view(store, closure_id)


def closure_view(store, closure_id):
    """Verify frozen bytes; never repair them from a live source."""
    _id(closure_id)
    prefix, base = f"closure-{closure_id}", f"closures/{closure_id}"
    manifest_id = prefix + "-manifest"
    entities, _ = store.entities()
    registered = {item["id"]: item for item in entities["artifact"]}
    entry = registered.get(manifest_id)
    result = {
        "id": closure_id,
        "state": "not-published",
        "completion": "not-assessed",
        "recorded_completion": None,
        "manifest_artifact_id": manifest_id,
        "manifest_sha256": None,
        "manifest": None,
        "artifacts": [],
        "limitations": list(LIMITS),
    }
    if not entry or not entry.get("registered_sha256"):
        result["limitations"].append(
            "No registered manifest pin publishes this snapshot; candidates or failed captures are not completion."
        )
        return result
    result["state"] = "integrity-error"
    try:
        if entry.get("mutable") or entry["path"] != base + "/manifest.json":
            raise ValueError("registered manifest identity does not match the snapshot")
        raw = _read(store.root, entry["path"], MAX_MANIFEST)
        if _digest(raw) != entry["registered_sha256"]:
            raise ValueError("registered manifest bytes changed")
        manifest = _decode(raw)
        if (
            not isinstance(manifest, dict)
            or type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != 1
            or manifest.get("id") != closure_id
        ):
            raise ValueError("invalid snapshot manifest identity or version")
        payload = manifest["payload"]
        _payload(payload)
        if payload["run_id"] != entry["run_id"] or manifest["completion"] != _completion(payload):
            raise ValueError("snapshot completion or run does not match declarations")
        copies = manifest["artifacts"]
        _list(copies, MAX_ARTIFACTS, "snapshot artifacts", 1)
        if len(copies) != len(payload["artifacts"]):
            raise ValueError("snapshot copies do not match selection")
        total = 0
        for index, (item, selected) in enumerate(zip(copies, payload["artifacts"], strict=True), 1):
            if (
                not isinstance(item, dict)
                or any(item.get(key) != value for key, value in selected.items())
                or item.get("path") != f"{base}/files/{index}"
                or item.get("snapshot_artifact_id") != f"{prefix}-file-{index}"
            ):
                raise ValueError("snapshot copy identity does not match selection")
            if type(item.get("bytes")) is not int or not 0 <= item["bytes"] <= MAX_FILE:
                raise ValueError("invalid snapshot byte count")
            total += item["bytes"]
        if total > MAX_TOTAL:
            raise ValueError("snapshot aggregate byte bound exceeded")
        result.update(
            manifest=manifest,
            manifest_sha256=entry["registered_sha256"],
            recorded_completion=manifest["completion"],
        )
        result["limitations"].extend(payload["limitations"])
        for item in copies:
            checked = {**item, "state": "verified"}
            try:
                record = registered.get(item["snapshot_artifact_id"])
                if (
                    not record
                    or record.get("mutable")
                    or record.get("path") != item["path"]
                    or record.get("run_id") != payload["run_id"]
                    or record.get("registered_sha256") != item["expected_sha256"]
                ):
                    raise ValueError("copy registration is missing or inconsistent")
                raw = _read(store.root, item["path"], MAX_FILE)
                if len(raw) != item["bytes"] or _digest(raw) != item["expected_sha256"]:
                    raise ValueError("frozen copy bytes changed")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                checked.update(state="integrity-error", error=str(exc))
            result["artifacts"].append(checked)
        if all(item["state"] == "verified" for item in result["artifacts"]):
            result.update(state="sealed", completion=manifest["completion"])
        else:
            result["limitations"].append(
                "Frozen evidence is damaged or unavailable; recorded completion is historical, not currently verified."
            )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["limitations"].append(f"Snapshot verification failed: {exc}")
    return result
