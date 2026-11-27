"""Append-only question ancestry, source pins and attributed interpretations."""

import hashlib
import json
import os
import stat
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from .._json import reject_constant, unique_object
from ..pod.registry import TERMINAL, identifier, read_evidence_records, safe_parts
from .validation import digest, fields, identity, text, timestamp

LINEAGE_INPUT = ("question_key", "parent_direction_id", "relation")
LINEAGE_STORED = (*LINEAGE_INPUT, "question_revision")
RELATIONS = ("refinement", "replacement", "branch", "reopening")
ROLES = ("measurement", "observation", "interpretation", "protocol")
SOURCE_FIELDS = (
    "kind",
    "path",
    "expected_sha256",
    "artifact_id",
    "run_id",
    "registered_at",
    "registered_updated_at",
    "mutable",
    "file_mtime_ns",
)
FINDING_FIELDS = (
    "direction_id",
    "author",
    "claim",
    "rival",
    "limits",
    "status",
    "measurement_ids",
    "observation_ids",
    "missing_inputs",
)
MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_VIEW_BYTES = 64 * 1024 * 1024
_HASHES = {}
_HASH_LOCK = threading.Lock()


def direction_fields(payload, state):
    result = {key: payload[key] for key in LINEAGE_INPUT if key in payload}
    if "question_key" in result:
        identity(result["question_key"])
        result["question_revision"] = 1 + sum(
            d.get("question_key") == result["question_key"] for d in state["directions"]
        )
    validate_direction(result, {d["id"] for d in state["directions"]})
    return result


def validate_direction(record, earlier):
    if ("question_key" in record) != ("question_revision" in record):
        raise ValueError("question_key and allocated question_revision must occur together")
    if "question_key" in record:
        identity(record["question_key"])
        if type(record["question_revision"]) is not int or record["question_revision"] < 1:
            raise ValueError("question_revision must be a positive integer")
    if ("parent_direction_id" in record) != ("relation" in record):
        raise ValueError("parent_direction_id and relation must occur together")
    if "parent_direction_id" in record:
        identity(record["parent_direction_id"])
        if record["parent_direction_id"] not in earlier:
            raise ValueError("parent_direction_id must reference an earlier direction")
        if not isinstance(record["relation"], str) or record["relation"] not in RELATIONS:
            raise ValueError("relation must be refinement, replacement, branch or reopening")


def validate_directions(directions):
    earlier, revisions = set(), {}
    for record in directions:
        validate_direction(record, earlier)
        if "question_key" in record:
            key = record["question_key"]
            revisions[key] = revisions.get(key, 0) + 1
            if record["question_revision"] != revisions[key]:
                raise ValueError(
                    f"{record['id']}: question_revision must increase within its explicit key"
                )
        earlier.add(record["id"])


def validate_source(value):
    fields(value, SOURCE_FIELDS)
    if value["kind"] not in ("artifact", "file"):
        raise ValueError("source kind must be artifact or file")
    safe_parts(value["path"])
    digest(value["expected_sha256"], nullable=value["kind"] == "artifact")
    for key in ("artifact_id", "run_id"):
        if value[key] is not None:
            identifier(value[key])
    if value["kind"] == "artifact" and (value["artifact_id"] is None or value["run_id"] is None):
        raise ValueError("registered sources require artifact_id and run_id")
    if value["kind"] == "file" and value["artifact_id"] is not None:
        raise ValueError("pod-local files cannot claim an artifact identity")
    for key in ("registered_at", "registered_updated_at"):
        if value[key] is not None:
            timestamp(value[key])
    if value["mutable"] is not None and type(value["mutable"]) is not bool:
        raise ValueError("source mutable must be a boolean or null")
    if value["file_mtime_ns"] is not None and type(value["file_mtime_ns"]) is not int:
        raise ValueError("file_mtime_ns must be an integer or null")
    if value["kind"] == "file" and any(
        value[k] is not None for k in ("registered_at", "registered_updated_at", "mutable")
    ):
        raise ValueError("pod-local files cannot claim registry metadata")


def validate_finding(record, sources, prior_findings):
    fields(record, (*FINDING_FIELDS, "id", "recorded_at"), ("supersedes",))
    for key in ("author", "claim", "rival", "limits"):
        text(record[key], key)
    if record["status"] not in ("interpreted", "unresolved"):
        raise ValueError("finding status must be interpreted or unresolved")
    missing = record["missing_inputs"]
    if not isinstance(missing, list) or len(missing) > 16:
        raise ValueError("missing_inputs must be a list of at most 16 explicit gaps")
    missing_roles = set()
    for item in missing:
        fields(item, ("role", "reason"))
        if item["role"] not in ("measurement", "observation"):
            raise ValueError("missing input role must be measurement or observation")
        text(item["reason"], "missing input reason")
        missing_roles.add(item["role"])
    if missing and record["status"] != "unresolved":
        raise ValueError("a finding with missing inputs must be unresolved")
    for role in ("measurement", "observation"):
        refs = record[role + "_ids"]
        if not isinstance(refs, list) or len(refs) > 64:
            raise ValueError(f"{role}_ids must be a list of at most 64 source IDs")
        seen = set()
        for ref in refs:
            identity(ref)
            if ref in seen:
                raise ValueError("finding source references must be unique")
            seen.add(ref)
            source = sources.get(ref)
            if (
                not source
                or source["direction_id"] != record["direction_id"]
                or source["role"] != role
            ):
                raise ValueError(f"{ref} must be a {role} source for the exact finding direction")
        if not refs and role not in missing_roles:
            raise ValueError(f"a missing {role} requires an explicit missing_inputs entry")
    if "supersedes" in record:
        identity(record["supersedes"])
        prior = prior_findings.get(record["supersedes"])
        if not prior or prior["direction_id"] != record["direction_id"]:
            raise ValueError("supersedes must reference an earlier finding for the same direction")


def validate_records(state):
    directions = {d["id"] for d in state["directions"]}
    sources, findings = {}, {}
    for collection, prefix in (("sources", "s"), ("findings", "f")):
        for index, record in enumerate(state.get(collection, [])):
            try:
                if not isinstance(record, dict) or record.get("id") != f"{prefix}{index + 1}":
                    raise ValueError(f"id must be {prefix}{index + 1}")
                identity(record.get("direction_id"))
                if record["direction_id"] not in directions:
                    raise ValueError("direction_id must reference a recorded snapshot")
                timestamp(record.get("recorded_at"))
                if collection == "sources":
                    fields(
                        record, ("id", "recorded_at", "direction_id", "role", "author", "source")
                    )
                    text(record["author"], "author")
                    if record["role"] not in ROLES:
                        raise ValueError(
                            "source role must be measurement, observation, interpretation or protocol"
                        )
                    validate_source(record["source"])
                    sources[record["id"]] = record
                else:
                    validate_finding(record, sources, findings)
                    findings[record["id"]] = record
            except ValueError as exc:
                raise ValueError(f"{collection}[{index}]: {exc}") from None


@contextmanager
def open_source(directory_fd, path):
    parts = safe_parts(path)
    parent, file_fd = os.dup(directory_fd), None
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("source must be a regular file")
        with os.fdopen(file_fd, "rb") as stream:
            file_fd = None
            yield stream, info
    finally:
        if file_fd is not None:
            os.close(file_fd)
        os.close(parent)


def source(payload, state, root, *, directory_fd):
    fields(payload, ("direction_id", "role", "author", "source"))
    identity(payload["direction_id"])
    if payload["direction_id"] not in {d["id"] for d in state["directions"]}:
        raise ValueError("source direction_id must reference a recorded snapshot")
    if payload["role"] not in ROLES:
        raise ValueError("source role must be measurement, observation, interpretation or protocol")
    author = text(payload["author"], "author")
    raw = payload["source"]
    if not isinstance(raw, dict):
        raise ValueError("source must be an object")
    saved = dict.fromkeys(SOURCE_FIELDS)
    if raw.get("kind") == "artifact":
        fields(raw, ("kind", "artifact_id", "run_id"))
        for key in ("artifact_id", "run_id"):
            identifier(raw[key])
        registered = read_evidence_records(root, directory_fd=directory_fd)
        artifact = registered["artifact"].get(raw["artifact_id"])
        if (
            not artifact
            or raw["run_id"] not in registered["run"]
            or artifact.get("run_id") != raw["run_id"]
        ):
            raise ValueError("artifact_id and run_id must match an existing registered pair")
        saved.update(
            raw,
            path=artifact.get("path"),
            expected_sha256=artifact.get("registered_sha256"),
            registered_at=artifact.get("created_at"),
            registered_updated_at=artifact.get("updated_at"),
            mutable=artifact.get("mutable", False),
        )
    elif raw.get("kind") == "file":
        fields(raw, ("kind", "path", "expected_sha256"), ("run_id",))
        saved.update(raw)
        if "run_id" in raw:
            identifier(raw["run_id"])
            if raw["run_id"] not in read_evidence_records(root, directory_fd=directory_fd)["run"]:
                raise ValueError("source run_id must reference an existing registered run")
    else:
        raise ValueError("source kind must be artifact or file")
    validate_source(saved)
    try:
        with open_source(directory_fd, saved["path"]) as (_, info):
            saved["file_mtime_ns"] = info.st_mtime_ns
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise ValueError(f"Source path is unavailable or traverses a symlink: {exc}") from None
    item = {
        "id": f"s{len(state.get('sources', [])) + 1}",
        "direction_id": payload["direction_id"],
        "role": payload["role"],
        "author": author,
        "source": saved,
    }
    state.setdefault("sources", []).append(item)
    return item


def finding(payload, state, root, *, directory_fd):
    fields(payload, FINDING_FIELDS, ("supersedes",))
    item = dict(payload, id=f"f{len(state.get('findings', [])) + 1}")

    state.setdefault("findings", []).append(item)
    return item


def fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inspect_file(directory_fd, path, budget):
    result = {
        "actual_sha256": None,
        "checked_at": None,
        "hash_basis": "unavailable",
        "state": "unhashed",
        "limitations": [],
    }
    try:
        with open_source(directory_fd, path) as (stream, info):
            key = (os.fstat(directory_fd).st_dev, os.fstat(directory_fd).st_ino, path)
            mark = fingerprint(info)
            with _HASH_LOCK:
                cached = _HASHES.get(key)
            if cached and cached[0] == mark:
                result.update(
                    actual_sha256=cached[1],
                    checked_at=cached[2],
                    hash_basis="unchanged_metadata",
                    state="present",
                )
            elif info.st_size > MAX_SOURCE_BYTES:
                result["limitations"].append("Source exceeds the 16 MiB hashing limit.")
            elif info.st_size > budget[0]:
                result["limitations"].append(
                    "The bounded hashing budget for this view was exhausted."
                )
            else:
                raw = stream.read(min(MAX_SOURCE_BYTES, budget[0]) + 1)
                budget[0] = max(0, budget[0] - len(raw))
                if len(raw) > MAX_SOURCE_BYTES or len(raw) != info.st_size:
                    raise ValueError("source size changed while hashing")
                sha, checked = (
                    hashlib.sha256(raw).hexdigest(),
                    datetime.now(timezone.utc).isoformat(),
                )
                result.update(
                    actual_sha256=sha, checked_at=checked, hash_basis="content", state="present"
                )
                if fingerprint(os.fstat(stream.fileno())) != mark:
                    raise ValueError("source changed while hashing")
                with _HASH_LOCK:
                    if len(_HASHES) >= 4096:
                        _HASHES.pop(next(iter(_HASHES)))
                    _HASHES[key] = (mark, sha, checked)
            if fingerprint(os.fstat(stream.fileno())) != mark:
                raise ValueError("source changed during inspection")
    except FileNotFoundError:
        result.update(
            state="missing",
            actual_sha256=None,
            hash_basis="unavailable",
            checked_at=None,
            limitations=["The linked file is missing."],
        )
    except (OSError, ValueError) as exc:
        result.update(
            state="unavailable",
            actual_sha256=None,
            hash_basis="unavailable",
            checked_at=None,
            limitations=[f"Source could not be inspected: {exc}"],
        )
    return result


def receipt_for(run_id, registered, directory_fd, budget):
    expected_path = f"runs/{run_id}/runner-receipt.json"

    artifact = registered["artifact"].get(run_id + "-receipt")
    run = registered["run"].get(run_id)
    if (
        not artifact
        or not run
        or artifact.get("run_id") != run_id
        or artifact.get("path") != expected_path
        or artifact.get("mutable")
    ):
        return None
    expected = artifact.get("registered_sha256")
    try:
        digest(expected)
        inspected = inspect_file(directory_fd, expected_path, budget)
        if inspected["actual_sha256"] != expected:
            return None
        with open_source(directory_fd, expected_path) as (stream, info):
            if info.st_size > min(2 * 1024 * 1024, budget[0]):
                return None
            raw = stream.read(min(2 * 1024 * 1024, budget[0]) + 1)
            budget[0] = max(0, budget[0] - len(raw))
            if hashlib.sha256(raw).hexdigest() != expected:
                return None
        value = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant
        )
        if (
            not isinstance(value, dict)
            or value.get("run_id") != run_id
            or not isinstance(value.get("state"), str)
            or value["state"] not in TERMINAL
            or value["state"] != run.get("state")
        ):
            return None
        started, finished = timestamp(value.get("started_at")), timestamp(value.get("finished_at"))
        if (
            started > finished
            or started != timestamp(run.get("started_at"))
            or finished != timestamp(run.get("finished_at"))
        ):
            return None
        code = value.get("returncode")
        if code is not None and type(code) is not int:
            return None
        runner = run.get("runner")
        if runner is not None:
            if (
                not isinstance(runner, dict)
                or runner.get("source") != "pod.run-wrapper"
                or type(runner.get("returncode")) is not type(code)
                or runner.get("returncode") != code
            ):
                return None
        elif not (
            value["state"] == "failed"
            and code is None
            and isinstance(value.get("error"), str)
            and value["error"]
        ):
            return None
        return {
            "artifact_id": artifact["id"],
            "expected_sha256": expected,
            "started_at": value["started_at"],
            "finished_at": value["finished_at"],
            "state": value["state"],
            "returncode": code,
        }
    except (OSError, ValueError, RecursionError):
        return None


def health(root, state, directory_fd):
    sources = state.get("sources", [])
    registered, registry_error = {"artifact": {}, "run": {}}, None
    if any(s["source"]["kind"] == "artifact" or s["source"]["run_id"] for s in sources):
        try:
            registered = read_evidence_records(root, directory_fd=directory_fd)
        except ValueError as exc:
            registry_error = str(exc)
    budget, source_health, receipts = [MAX_VIEW_BYTES], {}, {}
    reused, shared_content = {}, {}
    for item in sources:
        pin = item["source"]
        reused.setdefault(pin["path"], set()).add(item["direction_id"])
        if pin["expected_sha256"] is not None:
            shared_content.setdefault(pin["expected_sha256"], set()).add(item["direction_id"])
    for item in sources:
        pin = item["source"]
        checked = inspect_file(directory_fd, pin["path"], budget)
        expected, actual = pin["expected_sha256"], checked["actual_sha256"]
        if actual is not None:
            if expected is None:
                checked["state"] = "unhashed"
                checked["limitations"].append(
                    "No expected digest was available when this source was linked."
                )
            else:
                checked["state"] = "matching" if actual == expected else "changed"
                if actual != expected:
                    checked["limitations"].append(
                        "Current bytes differ from the preserved expected digest."
                    )
        if pin["kind"] == "artifact":
            current = registered["artifact"].get(pin["artifact_id"])
            if registry_error or not current or pin["run_id"] not in registered["run"]:
                checked["state"] = "unavailable"
                checked["limitations"].append(
                    registry_error or "The registered artifact/run pair is unavailable."
                )
            elif current.get("path") != pin["path"] or current.get("run_id") != pin["run_id"]:
                checked["state"] = "unavailable"
                checked["limitations"].append(
                    "The registry no longer agrees with the saved source identity."
                )
            elif current.get("registered_sha256") != expected:
                if checked["state"] == "matching":
                    checked["state"] = "changed"
                checked["limitations"].append(
                    "The registry digest differs from the saved pin; this link was not repinned."
                )
            if current and current.get("mutable"):
                if checked["state"] not in ("missing", "unavailable"):
                    checked["state"] = "mutable"
                checked["limitations"].append("The registered artifact is mutable.")

        shared = reused[pin["path"]] | shared_content.get(pin["expected_sha256"], set())
        checked["shared_with"] = sorted(shared - {item["direction_id"]})
        checked["timing"], checked["receipt"] = "not_applicable", None
        if pin["run_id"]:
            run_id = pin["run_id"]
            if run_id not in receipts:
                receipts[run_id] = receipt_for(run_id, registered, directory_fd, budget)
            receipt = receipts[run_id]
            checked["receipt"] = receipt
            checked["timing"] = "unknown"
            if receipt:
                when = timestamp(item["recorded_at"])
                checked["timing"] = (
                    "before_run"
                    if when < timestamp(receipt["started_at"])
                    else "after_run"
                    if when >= timestamp(receipt["finished_at"])
                    else "during_run"
                )
            else:
                checked["limitations"].append(
                    "A matching registered terminal receipt is unavailable; association timing is unknown."
                )
        source_health[item["id"]] = checked
    finding_health = {}
    for item in state.get("findings", []):
        limitations = [f"Missing {m['role']}: {m['reason']}" for m in item["missing_inputs"]]
        for ref in (*item["measurement_ids"], *item["observation_ids"]):
            checked = source_health[ref]
            if checked["state"] != "matching" or checked["limitations"]:
                limitations.append(
                    f"{ref}: " + ("; ".join(checked["limitations"]) or checked["state"])
                )
        if item["status"] == "unresolved":
            limitations.append("The author recorded this interpretation as unresolved.")
        finding_health[item["id"]] = {
            "state": "limited" if limitations else "linked",
            "limitations": limitations,
            "superseded_by": [
                f["id"] for f in state.get("findings", []) if f.get("supersedes") == item["id"]
            ],
        }
    return {
        "sources": sources,
        "findings": state.get("findings", []),
        "source_health": source_health,
        "finding_health": finding_health,
    }
