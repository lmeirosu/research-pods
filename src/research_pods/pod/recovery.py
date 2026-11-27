"""Read pod status and recovery evidence without launching agents or experiments.

Python 3.10+, standard library only. See `init`, `capture` and `show --help`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from urllib.parse import quote

RESOURCES = files("research_pods").joinpath("resources")
WORK_STATES = {"working", "waiting", "blocked", "done", "unassigned"}
RECORD_ERRORS = (OSError, ValueError, KeyError, TypeError)


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


def entries(value: object, field: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    return value


def text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonempty text")
    return value


def timestamp(value: object) -> datetime:
    when = datetime.fromisoformat(text(value, "timestamp").replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("timestamp needs a timezone")
    return when.astimezone(timezone.utc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def local_path(root: Path, value: object) -> Path:
    name = text(value, "path")
    if Path(name).is_absolute():
        raise ValueError("record paths must be relative to the pod directory")
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("record path escapes the pod directory")
    return path


def max_age(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError("max_age_seconds must be a positive finite number")
    return value


def freshness(observed_at: object, now: datetime, limit: float) -> dict:
    try:
        age = (now - timestamp(observed_at)).total_seconds()
    except (ValueError, TypeError, OverflowError):
        return {"freshness": "unknown", "age_seconds": None}
    state = "future" if age < 0 else ("stale" if age > limit else "fresh")
    return {"freshness": state, "age_seconds": round(age, 1)}


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def observation_map(value: dict) -> dict:
    if value.get("schema_version") != 1:
        raise ValueError("unsupported observation schema")
    result = {}
    for entry in entries(value.get("observations"), "observations"):
        if not isinstance(entry, dict):
            raise ValueError("observation must be an object")
        key = (
            entry.get("provider") or "codex",
            text(entry.get("host_id"), "host_id"),
            text(entry.get("thread_id"), "thread_id"),
        )
        if key in result:
            raise ValueError("duplicate thread observation")
        text(entry.get("thread_status"), "thread_status")
        result[key] = entry
    return result


def capture(source: Path, output: Path, observed_at: str) -> None:
    """Import only returned threads; absent peers retain their previous age."""
    when = timestamp(observed_at)
    if when > now_utc():
        raise ValueError("observed_at cannot be in the future")
    value = read_json(source)
    if "content" in value:
        if value.get("isError"):
            raise ValueError("Codex returned an error; no observations captured")
        blocks = entries(value["content"], "content")
        texts = [b["text"] for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        if len(texts) != 1:
            raise ValueError("expected one text block containing a wait_threads response")
        value = json.loads(texts[0])
    if not isinstance(value, dict):
        raise ValueError("expected a wait_threads response object")
    polls = entries(value.get("polls"), "polls")
    if not polls:
        raise ValueError("no snapshots returned; previous observations unchanged")
    observations = observation_map(read_json(output)) if output.exists() else {}
    incoming = set()
    for poll in polls:
        if not isinstance(poll, dict) or not isinstance(poll.get("thread"), dict):
            raise ValueError("snapshot needs a thread object")
        thread = poll["thread"]
        key = ("codex", text(thread.get("hostId"), "hostId"), text(thread.get("id"), "thread id"))
        if key in incoming:
            raise ValueError("duplicate snapshot for host/thread")
        incoming.add(key)
        if key in observations and timestamp(observations[key]["observed_at"]) > when:
            raise ValueError("refusing to replace a newer observation")
        state = thread.get("status")
        if isinstance(state, dict):
            state = state.get("type")
        text(state, "thread status")
        turn = poll.get("latestTurn") or {}
        if not isinstance(turn, dict):
            raise ValueError("latestTurn must be an object or null")
        observations[key] = {
            "host_id": key[1],
            "thread_id": key[2],
            "observed_at": when.isoformat(),
            "thread_status": state,
            "turn_status": turn.get("status"),
            "turn_id": turn.get("id"),
            "source": "codex.wait_threads",
        }
    atomic_json(output, {"schema_version": 1, "observations": list(observations.values())})


def checkpoint(root: Path, name: str, limit: float, now: datetime) -> dict:
    result = {"path": name, "work_state": "unknown", "issues": [], "references": []}
    try:
        path = local_path(root, name)
        result["resolved_path"] = str(path)
        value = read_json(path)
        if value.get("schema_version") != 1:
            raise ValueError("unsupported checkpoint schema")
        result.update(freshness(value.get("updated_at"), now, limit))
        for field in ("assignment", "next_action"):
            result[field] = value.get(field) or ""
            if not isinstance(result[field], str) or not result[field].strip():
                result["issues"].append(f"missing {field}")
        for field in ("completed", "unresolved"):
            result[field] = entries(value.get(field), field)
        if value.get("work_state") not in WORK_STATES:
            raise ValueError("unknown checkpoint work_state")
        result["work_state"] = value["work_state"]
        references = entries(value.get("references"), "references")
        if not references:
            result["issues"].append("no pinned references; source verification outstanding")
        for ref in references:
            if not isinstance(ref, dict):
                raise ValueError("reference must be an object")
            target = local_path(root, ref["path"])
            expected = ref.get("sha256")
            if (
                not isinstance(expected, str)
                or len(expected) != 64
                or any(c not in "0123456789abcdef" for c in expected)
            ):
                state = "unpinned"
            elif not target.is_file():
                state = "missing"
            else:
                state = "match" if digest(target) == expected else "changed"
            result["references"].append({"path": ref["path"], "status": state})
            if state != "match":
                result["issues"].append(f"{ref['path']}: {state}")
    except RECORD_ERRORS as exc:
        result.update(freshness="unknown", age_seconds=None)
        result["issues"].append(str(exc))
    return result


def inspect(manifest: Path, now: datetime) -> dict:
    root = manifest.resolve().parent
    config = read_json(manifest)
    if config.get("schema_version") != 1:
        raise ValueError("unsupported pod schema")
    limit = max_age(config["max_age_seconds"])
    result = {
        "pod_id": text(config.get("pod_id"), "pod_id"),
        "generated_at": now.isoformat(),
        "scope": "Local observations; no live connection, process-liveness or scientific verdict.",
        "agents": [],
        "jobs": [],
        "issues": [],
    }
    for field in ("pod_note", "scientific_review"):
        path = local_path(root, config[field])
        result[field] = str(path)
        if not path.is_file():
            result["issues"].append(f"missing {field}: {path}")
    try:
        observations = observation_map(read_json(local_path(root, config["agent_observations"])))
    except RECORD_ERRORS as exc:
        observations = {}
        result["issues"].append(f"agent observations unavailable: {exc}")
    roster = entries(config.get("agents"), "agents")
    database = root / ".pod/dashboard.sqlite3"
    if database.is_file() and not database.is_symlink() and not database.parent.is_symlink():
        from contextlib import closing

        try:
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
                registered = [
                    json.loads(row[0])
                    for row in db.execute("SELECT data FROM entities WHERE kind='agent'")
                ]
            merged = {agent["id"]: agent for agent in roster}
            for agent in registered:
                merged[agent["id"]] = {**merged.get(agent["id"], {}), **agent}
                merged[agent["id"]].setdefault("kind", "subagent")
                merged[agent["id"]].setdefault("checkpoint", f"checkpoints/{agent['id']}.json")
            roster = list(merged.values())
            cached = observation_map(read_json(local_path(root, ".pod/observations.json")))
            for key, value in cached.items():
                old = observations.get(key, {})
                if value.get("observed_at") and (
                    not old.get("observed_at")
                    or timestamp(value["observed_at"]) > timestamp(old["observed_at"])
                ):
                    observations[key] = value
        except (*RECORD_ERRORS, sqlite3.Error) as exc:
            result["issues"].append(f"saved dashboard records unavailable: {exc}")
    identities, ids = set(), set()
    for agent in roster:
        if not isinstance(agent, dict):
            raise ValueError("agent must be an object")
        agent_id = text(agent.get("id"), "agent id")
        if agent_id in ids:
            raise ValueError("duplicate agent id")
        ids.add(agent_id)
        if agent.get("kind") not in ("project_chat", "subagent"):
            raise ValueError("agent kind must be project_chat or subagent")
        host, thread = agent.get("host_id"), agent.get("thread_id")
        provider = agent.get("provider") or "codex"
        linked = all(isinstance(x, str) and x.strip() for x in (host, thread))
        key = (provider, host, thread) if linked else None
        if linked and key in identities:
            raise ValueError("same thread assigned to multiple roster entries")
        identities.add(key)
        obs = observations.get(key, {})
        age = freshness(obs.get("observed_at"), now, limit)
        raw = obs.get("thread_status", "unknown")
        state = (
            raw
            if age["freshness"] == "fresh" and raw in ("active", "idle", "systemError", "ended")
            else "unknown"
        )
        result["agents"].append(
            {
                **agent,
                **age,
                "runtime_state": state,
                "last_observed_state": raw,
                "observed_at": obs.get("observed_at"),
                "turn_status": obs.get("turn_status"),
                "runtime_source": obs.get("source"),
                "evidence_basis": obs.get("evidence_basis"),
                "provider": provider,
                "thread_url": f"thread://{quote(thread, safe='')}?hostId={quote(host, safe='')}"
                if linked and provider == "codex"
                else None,
                "checkpoint": checkpoint(root, agent["checkpoint"], limit, now),
            }
        )
        if not linked:
            result["issues"].append(f"{agent_id}: missing actual thread/host identity")
    ids = set()
    for job in entries(config.get("jobs"), "jobs"):
        if not isinstance(job, dict):
            raise ValueError("job must be an object")
        job_id = text(job.get("id"), "job id")
        if job_id in ids:
            raise ValueError("duplicate job id")
        ids.add(job_id)
        item = {
            **job,
            "state": "unknown",
            "last_recorded_state": "unknown",
            "freshness": "unknown",
            "issues": [],
        }
        try:
            path = local_path(root, job["status_path"])
            record = read_json(path)
            time_field = job.get("timestamp_field")
            observed = (
                record.get(time_field)
                if time_field
                else datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
            )
            item.update(freshness(observed, now, max_age(job.get("max_age_seconds", limit))))
            raw = text(record.get(job.get("state_field", "status")), "job state")
            progress_fields = entries(job.get("progress_fields", []), "progress_fields")
            item.update(
                last_recorded_state=raw,
                observed_at=observed,
                time_basis=f"field:{time_field}" if time_field else "file_mtime_proxy",
                progress={k: record[k] for k in progress_fields if k in record},
            )
            if item["freshness"] == "fresh":
                item["state"] = raw
        except RECORD_ERRORS as exc:
            item["issues"].append(str(exc))
        result["jobs"].append(item)
    return result


def cell(value: object) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "&#124;")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("\n", " ")
    )


def markdown(result: dict) -> str:
    lines = [
        f"# Pod status: {cell(result['pod_id'])}",
        "",
        f"View generated {result['generated_at']}. Rerun to reassess age.",
        result["scope"],
        "",
        "| Agent | Runtime observation | Reported assignment / recovery |",
        "|---|---|---|",
    ]
    notes = []
    for agent in result["agents"]:
        label = cell(agent["id"])
        if agent["thread_url"]:
            label = f"[{label}]({agent['thread_url']})"
        cp = agent["checkpoint"]
        runtime = f"{agent['runtime_state']}; {agent['freshness']}; last {agent['last_observed_state']} at {agent['observed_at']}"
        work = f"{cp['work_state']} ({cp['freshness']}); {cp.get('assignment', 'unknown')}. Next: {cp.get('next_action', 'unknown')}"
        lines.append(f"| {label} ({cell(agent['kind'])}) | {cell(runtime)} | {cell(work)} |")
        notes.append(f"\nCheckpoint for {cell(agent['id'])}: {cell(cp['path'])}")
        notes.extend(f"\nRecovery issue: {cell(issue)}" for issue in cp["issues"])
        if cp.get("unresolved"):
            notes.append(f"\nUnresolved: {cell(cp['unresolved'])}")
    lines.extend(notes)
    lines.extend(["", "| Job / owner | Execution record | Progress |", "|---|---|---|"])
    notes = []
    for job in result["jobs"]:
        state = f"{job['state']}; {job['freshness']}; last {job['last_recorded_state']} at {job.get('observed_at')}; {job.get('time_basis', 'unknown')}"
        lines.append(
            f"| {cell(job['id'])} / {cell(job.get('owner', 'unknown'))} | {cell(state)} | {cell(job.get('progress', {}))} |"
        )
        notes.extend(f"\nJob issue: {cell(issue)}" for issue in job["issues"])
    lines.extend(notes)
    lines.extend(
        [
            "",
            f"Scientific note: {cell(result['pod_note'])}",
            f"Scientific review: {cell(result['scientific_review'])}",
        ]
    )
    lines.extend(f"\nAttention: {cell(issue)}" for issue in result["issues"])
    return "\n".join(lines) + "\n"


def initialize(directory: Path, name: str) -> None:
    """Refuse existing pods; remove our incomplete creation if writing fails."""
    if directory.exists() or directory.is_symlink():
        raise ValueError("init requires a new directory; existing pods are never overwritten")
    notes = {
        name: (RESOURCES.joinpath("templates", name)).read_bytes()
        for name in ("POD.md", "REVIEW.md")
    }
    config = read_json(RESOURCES.joinpath("templates", "pod.json"))
    config.update(
        pod_id=text(name, "pod name"),
        framework_version=(RESOURCES.joinpath("VERSION")).read_text().strip(),
    )
    cp = read_json(RESOURCES.joinpath("templates", "CHECKPOINT.json"))
    directory.mkdir(parents=True)
    try:
        for filename, content in notes.items():
            (directory / filename).write_bytes(content)
        atomic_json(directory / "pod.json", config)
        atomic_json(directory / "checkpoints/convener.json", cp)
        (directory / "observations").mkdir()
    except BaseException:
        shutil.rmtree(directory)
        raise
