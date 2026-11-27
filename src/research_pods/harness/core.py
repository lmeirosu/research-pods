"""Small immutable task specifications, source snapshots and readiness checks."""

import importlib.metadata
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .storage import (
    MAX_JSON,
    MAX_TOTAL,
    Tree,
    digest,
    encode,
    identifier,
    parse_json,
    parts,
    pod_tree,
)

SCIENCE_FIELDS = (
    "question",
    "unit",
    "estimand",
    "outcomes",
    "exclusions",
    "splits",
    "intervention",
    "evaluation",
)
CLASSES = {"operational", "scientific", "authority"}
LIMITATIONS = [
    "Readiness is bounded software evidence, not scientific acceptance or permission to execute.",
    "The manifest is not a sandbox or a spending/resource enforcement mechanism.",
    "Environment identity covers Python and distribution metadata, not all library bytes or external services.",
    "Only declared local files are pinned; undeclared imports, external inputs and network state are outside this adapter.",
    "The native runner hash identifies observed package source, not loaded bytecode or all imported dependencies; custom runners execute their captured source bytes.",
]


def now():
    return datetime.now(timezone.utc).isoformat()


def text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 8000 or "\x00" in value:
        raise ValueError(f"{name} must be nonempty text of at most 8000 characters")
    return value


def fields(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"{label} requires exactly: {', '.join(names)}")


def strings(value, name, limit=128):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"{name} must be a list of at most {limit} strings")
    for item in value:
        text(item, name)


def command(value, files, label):
    fields(value, ("script", "args"), label)
    if value["script"] is not None:
        if value["script"] not in files or files[value["script"]]["kind"] != "code":
            raise ValueError(f"{label}.script must reference a pinned code file")
        if not files[value["script"]]["path"].endswith(".py"):
            raise ValueError("this adapter requires Python .py scripts")
    strings(value["args"], f"{label}.args")
    for arg in value["args"]:
        if (
            (arg.startswith("{") or arg.endswith("}"))
            and arg != "{output}"
            and not (arg.startswith("{file:") and arg.endswith("}") and arg[6:-1] in files)
        ):
            raise ValueError(f"{label}: unsupported or unknown argument placeholder {arg}")


def specification(value):
    fields(
        value,
        (
            "schema_version",
            "id",
            "title",
            "science",
            "files",
            "command",
            "checks",
            "environment",
            "authority",
            "limitations",
        ),
        "specification",
    )
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("unsupported harness schema_version")
    identifier(value["id"])
    text(value["title"], "title")
    fields(value["science"], SCIENCE_FIELDS, "science")
    for key, item in value["science"].items():
        if item is not None:
            text(item, f"science.{key}")
    if not isinstance(value["files"], list) or not 1 <= len(value["files"]) <= 128:
        raise ValueError("files needs 1–128 pinned local files")
    files, paths = {}, set()
    for item in value["files"]:
        fields(item, ("id", "path", "kind"), "file")
        name = identifier(item["id"])
        parts(item["path"])
        if item["kind"] not in ("code", "data", "environment", "contract", "context"):
            raise ValueError("unknown file kind")
        if name in files or item["path"] in paths:
            raise ValueError("duplicate file ID or path")
        files[name] = item
        paths.add(item["path"])
    command(value["command"], files, "command")
    if value["command"]["script"] is None:
        raise ValueError("task command needs a script")
    if not isinstance(value["checks"], list) or len(value["checks"]) > 16:
        raise ValueError("checks must be a list of at most 16 checks")
    seen = set()
    for item in value["checks"]:
        fields(item, ("id", "script", "args", "required", "scope"), "check")
        name = identifier(item["id"])
        if name in seen:
            raise ValueError("duplicate check ID")
        seen.add(name)
        if type(item["required"]) is not bool:
            raise ValueError("check.required must be boolean")
        text(item["scope"], "check.scope")
        command({key: item[key] for key in ("script", "args")}, files, f"check {name}")
    for key in ("environment", "authority"):
        text(value[key], key)
    strings(value["limitations"], "limitations")
    if len(encode(value)) > MAX_JSON:
        raise ValueError("specification exceeds 1 MiB")
    return parse_json(encode(value))


def environment():
    executable = Path(sys.executable).resolve()
    with Tree(executable.parent) as tree:
        executable_hash = tree.hash_file(executable.name)
    inventory = []
    for dist in importlib.metadata.distributions():
        name = dist.metadata.get("Name")
        if name:
            inventory.append(
                {
                    "name": name.lower(),
                    "version": dist.version,
                    "record_sha256": digest((dist.read_text("RECORD") or "").encode()),
                }
            )
    inventory = list(
        {
            (item["name"], item["version"], item["record_sha256"]): item for item in inventory
        }.values()
    )
    inventory.sort(key=lambda x: (x["name"], x["version"], x["record_sha256"]))
    return {
        "executable": str(executable),
        "executable_sha256": executable_hash,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "distributions_sha256": digest(encode(inventory)),
    }


def capture(spec, project):
    payloads, pins, total = {}, [], 0
    with Tree(project) as tree:
        for item in spec["files"]:
            raw = tree.read(item["path"])
            total += len(raw)
            if total > MAX_TOTAL:
                raise ValueError(
                    "snapshot exceeds 64 MiB; use a bounded project adapter for larger inputs"
                )
            payloads[item["path"]] = raw
            pins.append({**item, "sha256": digest(raw), "bytes": len(raw)})
        project = str(tree.root)
    return project, pins, payloads


def version_path(harness_id, revision):
    identifier(harness_id)
    if type(revision) is not int or not 1 <= revision <= 999999:
        raise ValueError("revision must be an integer from 1 to 999999")
    return f"harnesses/{harness_id}/v{revision:06d}"


def _saved(tree, harness_id, revision):
    path = version_path(harness_id, revision)
    raw = tree.read(path + "/manifest.json", MAX_JSON)
    expected = tree.read(path + "/manifest.sha256", 65).decode("ascii").strip()
    if expected != digest(raw):
        raise ValueError("saved manifest changed from its construction pin")
    value = parse_json(raw)
    fields(
        value,
        (
            "schema_version",
            "spec",
            "revision",
            "parent_sha256",
            "created_at",
            "reason",
            "change",
            "project",
            "files",
            "environment",
            "science_sha256",
        ),
        "saved manifest",
    )
    spec = specification(value["spec"])
    if (
        type(value["schema_version"]) is not int
        or value["schema_version"] != 1
        or spec["id"] != harness_id
    ):
        raise ValueError("saved harness identity/schema mismatch")
    if type(value["revision"]) is not int or value["revision"] != revision:
        raise ValueError("saved harness revision mismatch")
    for key in ("created_at", "reason", "project"):
        text(value[key], key)
    stamp = datetime.fromisoformat(value["created_at"])
    if stamp.tzinfo is None:
        raise ValueError("manifest timestamp needs timezone")
    if not Path(value["project"]).is_absolute():
        raise ValueError("saved project must be absolute")
    strings(value["change"], "change", 3)
    if not set(value["change"]) <= CLASSES or len(set(value["change"])) != len(value["change"]):
        raise ValueError("invalid change classification")
    if not isinstance(value["files"], list) or len(value["files"]) != len(spec["files"]):
        raise ValueError("saved files mismatch")
    for item, source in zip(value["files"], spec["files"], strict=True):
        fields(item, ("id", "path", "kind", "sha256", "bytes"), "saved file")
        if any(item[k] != source[k] for k in source):
            raise ValueError("saved file identity mismatch")
        if not isinstance(item["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", item["sha256"]):
            raise ValueError("invalid saved SHA256")
        if type(item["bytes"]) is not int or not 0 <= item["bytes"] <= 16 * 1024 * 1024:
            raise ValueError("invalid saved byte size")
    fields(
        value["environment"],
        ("executable", "executable_sha256", "python", "platform", "distributions_sha256"),
        "saved environment",
    )
    for key, item in value["environment"].items():
        text(item, f"environment.{key}")
    for key in ("executable_sha256", "distributions_sha256"):
        if not re.fullmatch("[0-9a-f]{64}", value["environment"][key]):
            raise ValueError("invalid saved environment hash")
    if sum(f["bytes"] for f in value["files"]) > MAX_TOTAL:
        raise ValueError("saved snapshot exceeds 64 MiB")
    if value["science_sha256"] != digest(encode(spec["science"])):
        raise ValueError("science hash mismatch")
    if revision == 1:
        if value["parent_sha256"] is not None:
            raise ValueError("initial revision cannot have a parent")
    else:
        parent = tree.read(version_path(harness_id, revision - 1) + "/manifest.json", MAX_JSON)
        if value["parent_sha256"] != digest(parent):
            raise ValueError("parent manifest hash changed")
        pin = (
            tree.read(version_path(harness_id, revision - 1) + "/manifest.sha256", 65)
            .decode("ascii")
            .strip()
        )
        if pin != digest(parent):
            raise ValueError("parent construction pin changed")
    return value, digest(raw)


def load(root, harness_id, revision):
    with pod_tree(root) as tree:
        return _saved(tree, harness_id, revision)[0]


def _delta(old, spec, pins, runtime, project):
    changes = []
    if old["spec"]["science"] != spec["science"]:
        changes.append(("scientific", "science"))
    if old["spec"]["authority"] != spec["authority"]:
        changes.append(("authority", "authority"))
    before = {f["id"]: f for f in old["files"]}
    after = {f["id"]: f for f in pins}
    for key in sorted(before.keys() | after.keys()):
        if before.get(key) != after.get(key):
            kinds = {v["kind"] for v in (before.get(key), after.get(key)) if v}
            changes.append(
                ("scientific" if kinds & {"data", "contract"} else "operational", "file:" + key)
            )
    for key in ("title", "command", "checks", "environment", "limitations"):
        if old["spec"][key] != spec[key]:
            changes.append(("operational", key))
    if old["environment"] != runtime:
        changes.append(("operational", "runtime environment"))
    if old["project"] != project:
        changes.append(("operational", "project location"))
    return {
        "classes": sorted({c for c, _ in changes}),
        "changes": [{"class": c, "field": field} for c, field in changes],
        "comparability_established": False,
        "authority_granted": False,
    }


def diff(root, harness_id, revision, spec, project):
    spec = specification(spec)
    if spec["id"] != harness_id:
        raise ValueError("a revision must keep the same harness ID")
    project, pins, _ = capture(spec, project)
    return _delta(load(root, harness_id, revision), spec, pins, environment(), project)


def _write(root, spec, project, previous=None, reason="Initial task harness", change=None):
    spec = specification(spec)
    text(reason, "reason")
    project, pins, payloads = capture(spec, project)
    runtime = environment()
    with pod_tree(root) as tree, tree.lock():
        revision, parent = 1, None
        classes = []
        if previous is not None:
            old, parent = _saved(tree, spec["id"], previous)
            delta = _delta(old, spec, pins, runtime, project)
            classes = delta["classes"]
            if not classes:
                raise ValueError("no harness change to revise")
            if (
                not isinstance(change, (list, tuple))
                or not set(change) <= CLASSES
                or not set(classes) <= set(change)
            ):
                raise ValueError("record every detected change class: " + ", ".join(classes))
            classes = sorted(set(change))
            revision = previous + 1
        path = version_path(spec["id"], revision)
        tree.mkdir(path, exclusive=True)
        for name, raw in payloads.items():
            tree.write(path + "/files/" + name, raw)
        value = {
            "schema_version": 1,
            "spec": spec,
            "revision": revision,
            "parent_sha256": parent,
            "created_at": now(),
            "reason": reason,
            "change": classes,
            "project": project,
            "files": pins,
            "environment": runtime,
            "science_sha256": digest(encode(spec["science"])),
        }
        raw = encode(value)
        tree.write(path + "/manifest.json", raw)
        tree.write(path + "/manifest.sha256", (digest(raw) + "\n").encode())
    return {
        "harness_id": spec["id"],
        "revision": revision,
        "manifest_sha256": digest(raw),
        "path": path + "/manifest.json",
        "change": classes,
        "comparability_established": False,
        "authority_granted": False,
    }


def create(root, spec, project):
    return _write(root, spec, project)


def revise(root, harness_id, revision, spec, project, *, reason, change):
    if not isinstance(spec, dict) or spec.get("id") != harness_id:
        raise ValueError("a revision must keep the same harness ID")
    return _write(root, spec, project, revision, reason, change)


def validate(root, harness_id, revision, *, impact_id=None):
    from .impact import impact_view

    impact = impact_view(root, harness_id, revision, impact_id)
    checks, limits = [], list(LIMITATIONS)
    try:
        with pod_tree(root) as tree:
            value, sha = _saved(tree, harness_id, revision)
            for item in value["files"]:
                try:
                    raw = tree.read(version_path(harness_id, revision) + "/files/" + item["path"])
                    ok = digest(raw) == item["sha256"] and len(raw) == item["bytes"]
                    checks.append(
                        {"id": "snapshot:" + item["id"], "status": "pass" if ok else "fail"}
                    )
                except (OSError, ValueError) as exc:
                    checks.append(
                        {"id": "snapshot:" + item["id"], "status": "fail", "reason": str(exc)}
                    )
        try:
            with Tree(value["project"]) as project:
                for item in value["files"]:
                    try:
                        ok = digest(project.read(item["path"])) == item["sha256"]
                        checks.append(
                            {"id": "source:" + item["id"], "status": "pass" if ok else "fail"}
                        )
                    except (OSError, ValueError) as exc:
                        checks.append(
                            {"id": "source:" + item["id"], "status": "fail", "reason": str(exc)}
                        )
        except (OSError, ValueError) as exc:
            checks.append({"id": "project", "status": "fail", "reason": str(exc)})
        checks.append(
            {
                "id": "environment",
                "status": "pass" if environment() == value["environment"] else "fail",
            }
        )
        for key in SCIENCE_FIELDS:
            if value["spec"]["science"][key] is None:
                checks.append({"id": "science:" + key, "status": "not-assessed"})
        checks.extend(
            {
                "id": "check:" + c["id"],
                "status": "not-assessed",
                "required": c["required"],
                "scope": c["scope"],
            }
            for c in value["spec"]["checks"]
        )
        limits.extend(value["spec"]["limitations"])
        return {
            "harness_id": harness_id,
            "revision": revision,
            "manifest_sha256": sha,
            "integrity": "fail" if any(c["status"] == "fail" for c in checks) else "pass",
            "status": "fail" if any(c["status"] == "fail" for c in checks) else "not-assessed",
            "checks": checks,
            "limitations": limits,
            "impact": impact,
        }
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {
            "harness_id": harness_id,
            "revision": revision,
            "integrity": "fail",
            "status": "fail",
            "checks": [{"id": "manifest", "status": "fail", "reason": str(exc)}],
            "limitations": limits,
            "impact": impact,
        }
