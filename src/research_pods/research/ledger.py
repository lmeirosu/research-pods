"""Portable research decisions. Recording a choice never starts an experiment."""

from __future__ import annotations

import fcntl
import json
import os
import secrets
import stat
from contextlib import contextmanager, suppress
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from .._json import reject_constant, unique_object
from . import audits, lineage, memory, reading
from .validation import fields, identity, text

MAX_BYTES = 2 * 1024 * 1024
DIRECTION_FIELDS = ("aim", "question", "trigger", "author", "options")
OPTION_FIELDS = (
    "id",
    "kind",
    "proposal",
    "rival",
    "observation",
    "favorable",
    "adverse",
    "ambiguous",
    "scope",
)
CHOICE_FIELDS = ("direction_id", "option_id", "reason", "dissent", "author")
KINDS = ("continue", "alternative", "explore", "stop", "defer")
COLLECTIONS = (
    "directions",
    "choices",
    "sources",
    "findings",
    "audits",
    "audit_results",
    "memories",
    "readings",
)


def read_regular(path, *, dir_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise ValueError("Research input must be a regular file no larger than 2 MiB")
        raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Research input exceeds 2 MiB")
        return raw


def empty():
    return {"schema_version": 1, "revision": 0, "directions": [], "choices": []}


def validate(value):
    """Validate version 1 without normalizing or discarding preserved records."""
    fields(value, ("schema_version", "revision", "directions", "choices"), COLLECTIONS[2:])
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("schema_version must be the integer 1")
    if type(value["revision"]) is not int or value["revision"] < 0:
        raise ValueError("revision must be a nonnegative integer")
    for name in COLLECTIONS:
        if not isinstance(value.get(name, []), list):
            raise ValueError(f"{name} must be a list")
    if value["revision"] != sum(len(value.get(name, [])) for name in COLLECTIONS):
        raise ValueError("revision must match the number of recorded research entries")
    directions = {}
    for name, required, optional, prefix in (
        ("directions", DIRECTION_FIELDS, ("note",), "d"),
        ("choices", CHOICE_FIELDS, (), "c"),
    ):
        for index, record in enumerate(value[name]):
            location = f"{name}[{index}]"
            try:
                fields(
                    record,
                    (*required, "id", "recorded_at"),
                    (*optional, *lineage.LINEAGE_STORED) if name == "directions" else optional,
                )
                if identity(record["id"]) != f"{prefix}{index + 1}":
                    raise ValueError(f"id must be {prefix}{index + 1}")
                timestamp = text(record["recorded_at"], "recorded_at", 64)
                try:
                    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                except ValueError:
                    raise ValueError(
                        "recorded_at must be an ISO timestamp with a timezone"
                    ) from None
                if parsed.tzinfo is None:
                    raise ValueError("recorded_at must include a timezone")
                for key in (*required, *optional):
                    if key != "options" and key in record:
                        text(record[key], key)
                if name == "directions":
                    options = record["options"]
                    validate_options(options)
                    directions[record["id"]] = {option["id"] for option in options}
                else:
                    for key in ("direction_id", "option_id"):
                        identity(record[key])
                    if record["direction_id"] not in directions:
                        raise ValueError("direction_id must reference an existing direction")
                    if record["option_id"] not in directions[record["direction_id"]]:
                        raise ValueError(
                            "option_id must reference an option in the selected direction"
                        )
            except ValueError as exc:
                raise ValueError(f"{location}: {exc}") from None
    lineage.validate_directions(value["directions"])
    lineage.validate_records(value)
    audits.validate_records(value)
    memory.validate_records(value)
    reading.validate_records(value)
    return value


def validate_options(options):
    if not isinstance(options, list) or not 2 <= len(options) <= 8:
        raise ValueError(
            "Compare between two and eight alternatives; their scientific difference needs judgment"
        )
    seen = set()
    for index, option in enumerate(options):
        try:
            fields(option, OPTION_FIELDS)
            for key, value in option.items():
                text(value, key)
            identity(option["id"])
            if option["id"] in seen or option["kind"] not in KINDS:
                raise ValueError("Alternative IDs must be unique and kinds recognized")
            seen.add(option["id"])
        except ValueError as exc:
            raise ValueError(f"options[{index}]: {exc}") from None


def read_json(path, *, dir_fd=None):
    raw = read_regular(path, dir_fd=dir_fd)
    try:
        return json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant
        )
    except RecursionError:
        raise ValueError("Research JSON nesting is too deep") from None


def _load(directory_fd):
    try:
        return validate(read_json("RESEARCH.json", dir_fd=directory_fd))
    except FileNotFoundError:
        return empty()
    except ValueError as exc:
        raise ValueError(
            f"Invalid research ledger: {exc}; restore the preserved source, do not reset it"
        ) from None


def load(root):
    with directory(root) as directory_fd:
        return _load(directory_fd)


def root_path(root):
    root = Path(root).absolute()
    if (
        root.is_symlink()
        or not root.is_dir()
        or (root / "pod.json").is_symlink()
        or not (root / "pod.json").is_file()
    ):
        raise ValueError("Use an existing pod directory containing pod.json")
    return root


@contextmanager
def directory(root):
    path = root_path(root)
    fd = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.stat("pod.json", dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("pod.json must be a regular file, not a symlink")
        yield fd
    finally:
        os.close(fd)


@contextmanager
def locked(root):

    with directory(root) as directory_fd:
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            fd = os.open(
                ".research.lock", flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd
            )
        except FileExistsError:
            fd = os.open(".research.lock", flags, dir_fd=directory_fd)
        with os.fdopen(fd, "r+") as lock:
            info = os.fstat(lock.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Research lock must be a regular file")
            fcntl.flock(lock, fcntl.LOCK_EX)
            current = os.stat(".research.lock", dir_fd=directory_fd, follow_symlinks=False)
            if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                raise ValueError("Research lock changed while waiting; reread before editing")
            yield directory_fd


def persist(root, value, *, dir_fd=None):
    if dir_fd is None:
        with directory(root) as directory_fd:
            return persist(root, value, dir_fd=directory_fd)
    raw = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    if len(raw) > MAX_BYTES:
        raise ValueError(
            "Research ledger exceeds 2 MiB; close this episode before starting another pod"
        )
    name = ".research-" + secrets.token_hex(12)
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        try:
            info = os.stat("RESEARCH.json", dir_fd=dir_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Research ledger must be a regular file, not a symlink")
        os.replace(name, "RESEARCH.json", src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(name, dir_fd=dir_fd)


def direction(payload, state, root):
    fields(payload, DIRECTION_FIELDS, ("note", *lineage.LINEAGE_INPUT))
    item = {key: text(payload[key], key) for key in ("aim", "question", "trigger", "author")}
    item.update(lineage.direction_fields(payload, state))
    if "note" in payload:
        item["note"] = text(payload["note"], "note")
    options = payload["options"]
    if not isinstance(options, list) or not 2 <= len(options) <= 8:
        raise ValueError(
            "Compare between two and eight alternatives; their scientific difference needs judgment"
        )
    item["options"] = []
    for option in options:
        fields(option, OPTION_FIELDS)
        clean = {key: text(value, key) for key, value in option.items()}
        item["options"].append(clean)
    validate_options(item["options"])
    item["id"] = f"d{len(state['directions']) + 1}"
    state["directions"].append(item)
    return item


def choose(payload, state, root):
    fields(payload, CHOICE_FIELDS)
    item = {key: text(value, key) for key, value in payload.items()}
    for key in ("direction_id", "option_id"):
        identity(item[key])
    current = state["directions"][-1] if state["directions"] else None
    if not current or item["direction_id"] != current["id"]:
        raise ValueError(
            "Choose only the current direction revision; inspect the changed question first"
        )
    if item["option_id"] not in {v["id"] for v in current["options"]}:
        raise ValueError("Selected alternative does not exist")
    item["id"] = f"c{len(state['choices']) + 1}"
    state["choices"].append(item)
    return item


OPERATIONS = {
    "direction": direction,
    "choose": choose,
    "source": lineage.source,
    "finding": lineage.finding,
    "audit": audits.audit,
    "audit-result": audits.audit_result,
    "memory": memory.memory,
    "reading": reading.reading,
}


def apply(root, operation, payload, expected):
    root = root_path(root)
    if type(expected) is not int or expected < 0:
        raise ValueError("Supply the nonnegative revision read from show")
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise ValueError("Unknown research operation")
    with locked(root) as directory_fd:
        state = _load(directory_fd)
        if state["revision"] != expected:
            raise ValueError(
                f"Stale revision: expected {expected}, current {state['revision']}; reread before editing"
            )
        options = {"directory_fd": directory_fd} if operation in ("source", "finding") else {}
        item = OPERATIONS[operation](deepcopy(payload), state, root, **options)
        item["recorded_at"] = datetime.now(timezone.utc).isoformat()
        state["revision"] += 1
        validate(state)
        persist(root, state, dir_fd=directory_fd)
        return {"revision": state["revision"], "record": item}


def view(root):
    with directory(root) as directory_fd:
        state = _load(directory_fd)
        evidence = lineage.health(root, state, directory_fd)
    current = state["directions"][-1] if state["directions"] else None
    choice = next(
        (v for v in reversed(state["choices"]) if current and v["direction_id"] == current["id"]),
        None,
    )
    return {
        **state,
        **evidence,
        **audits.health(state, evidence["source_health"]),
        **memory.health(state, evidence["source_health"]),
        **reading.health(state, evidence["source_health"]),
        "current": current,
        "choice": choice,
        "scope": "Recorded research judgments; no execution, approval or scientific certification.",
    }


def audit_brief(root, request_id):
    """Return one audit request with its finding, question and requested source health only."""
    identity(request_id)
    with directory(root) as directory_fd:
        state = _load(directory_fd)
        request = next((r for r in state.get("audits", []) if r["id"] == request_id), None)
        if request is None:
            raise ValueError("request_id must reference an existing audit request")
        finding = next(f for f in state["findings"] if f["id"] == request["finding_id"])
        direction = next(d for d in state["directions"] if d["id"] == finding["direction_id"])
        by_id = {s["id"]: s for s in state["sources"]}
        sources = [by_id[ref] for ref in request["source_ids"]]

        current = lineage.health(root, {"sources": sources, "findings": []}, directory_fd)
        question_fields = (
            "id",
            "aim",
            "question",
            "question_key",
            "question_revision",
            "parent_direction_id",
            "relation",
            "recorded_at",
        )
        return {
            "request": request,
            "finding": finding,
            "question": {key: direction[key] for key in question_fields if key in direction},
            "sources": [{**s, "health": current["source_health"][s["id"]]} for s in sources],
            "append": {
                "operation": "audit-result",
                "request_id": request_id,
                "expected_revision": state["revision"],
            },
            "scope": audits.SCOPE,
        }


def memory_query(root, *, question=None, kind="all", limit=10, max_chars=12000):
    """Return newest matching memories within a whole-record text budget, inspecting only their direct basis."""
    if not isinstance(kind, str) or kind not in ("all", "scientific", "operational"):
        raise ValueError("kind must be all, scientific or operational")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer between 1 and 100")
    if type(max_chars) is not int or not 1 <= max_chars <= 200000:
        raise ValueError("max_chars must be an integer between 1 and 200000")
    if question is not None:
        identity(question)
    with directory(root) as directory_fd:
        state = _load(directory_fd)
        index = memory.indexes(state)
        if question is not None and question not in index["direction"]:
            raise ValueError("question must identify an exact recorded direction snapshot")
        matched = [
            m
            for m in reversed(state.get("memories", []))
            if (kind == "all" or m["kind"] == kind)
            and (question is None or m.get("direction_id") == question)
        ]
        candidates = matched[:limit]
        wanted = {ref for item in candidates for ref in memory.basis(item, index)["source_ids"]}
        selected_sources = [s for s in state.get("sources", []) if s["id"] in wanted]
        inspected = lineage.health(
            root, {"sources": selected_sources, "findings": []}, directory_fd
        )
        derived = memory.health(
            state, inspected["source_health"], selected_ids={m["id"] for m in candidates}
        )["memory_health"]
        records, omitted, used, related = [], [], 0, set()
        for item in candidates:
            record = {**item, "health": derived[item["id"]]}
            size = len(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
            if used + size > max_chars:
                omitted.append({"id": item["id"], "reason": "text_budget"})
                continue
            records.append(record)
            used += size
            related.update(r["memory_id"] for r in item["relations"])
            related.update(r["id"] for r in item["basis_refs"] if r["kind"] == "memory")
            for key in ("shared_with", "contradicted_by", "superseded_by"):
                related.update(record["health"][key])
        returned = {item["id"] for item in records}
        related_omitted = [
            m["id"] for m in state.get("memories", []) if m["id"] in related - returned
        ]
        return {
            "filters": {"question": question, "kind": kind, "limit": limit, "max_chars": max_chars},
            "order": "newest_recorded_first",
            "matched_count": len(matched),
            "returned_count": len(records),
            "omitted_count": len(matched) - len(records),
            "records": records,
            "omitted": omitted,
            "record_limit_omitted_count": max(0, len(matched) - limit),
            "related_omitted_ids": related_omitted,
            "related_omitted_count": len(related_omitted),
            "used_chars": used,
            "budget_scope": memory.BUDGET_SCOPE,
            "scope": memory.SCOPE,
        }
