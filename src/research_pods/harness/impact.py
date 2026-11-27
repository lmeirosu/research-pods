"""Bounded, attributed impact judgments; no scientific or execution approval."""

import os
import re
from datetime import datetime

from .core import _delta, _saved, fields, now, strings, text, version_path
from .storage import digest, encode, identifier, parse_json, parts, pod_tree

MAX_RECORD = 32 * 1024
MAX_RECORDS = 32
REUSE = ("unassessed", "preserve-intended-contrast", "new-exploratory-analysis")
PAYLOAD = (
    "id",
    "author",
    "against",
    "claim",
    "effect",
    "reuse",
    "basis",
    "checks_to_rerun",
    "evidence",
    "exposure",
    "limitations",
    "supersedes",
)
META = ("schema_version", "harness_id", "recorded_at", "check_pins", "exposure_pins")
LIMITS = [
    "Reuse is a scoped contributor assertion, not established comparability or execution authority.",
    "Author names are attribution, not authenticated expertise or independent review.",
    "Checks-to-rerun are declared plans, not evidence of execution.",
    "Exposure history contains reported events only; absent or unreported access remains unknown.",
    "Targets and access boundaries are authored descriptions; no alias matching or isolation is established.",
]


def _sha(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("expected a lowercase SHA256")


def _revision(value):
    if type(value) is not int or not 1 <= value <= 999999:
        raise ValueError("invalid revision")


def _timestamp(value):
    text(value, "timestamp")
    if datetime.fromisoformat(value).tzinfo is None:
        raise ValueError("timestamp needs a timezone")


def _array(value, name, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError(f"{name} must contain at most {maximum} records")


def _payload(value):
    fields(value, PAYLOAD, "impact payload")
    identifier(value["id"])
    for key in ("author", "claim", "effect", "basis"):
        text(value[key], key)
    if value["reuse"] not in REUSE:
        raise ValueError("unknown reuse judgment")
    against = value["against"]
    fields(
        against,
        (
            "from_revision",
            "from_manifest_sha256",
            "to_revision",
            "to_manifest_sha256",
            "diff_sha256",
        ),
        "against",
    )
    for key in ("from_revision", "to_revision"):
        _revision(against[key])
    if against["from_revision"] != against["to_revision"] - 1:
        raise ValueError("impact requires adjacent saved revisions")
    for key in ("from_manifest_sha256", "to_manifest_sha256", "diff_sha256"):
        _sha(against[key])
    _array(value["checks_to_rerun"], "checks_to_rerun", 32)
    seen = set()
    for ref in value["checks_to_rerun"]:
        fields(ref, ("revision", "check_id"), "planned check")
        _revision(ref["revision"])
        identifier(ref["check_id"])
        key = (ref["revision"], ref["check_id"])
        if key in seen or ref["revision"] not in (against["from_revision"], against["to_revision"]):
            raise ValueError("planned checks must be distinct references at the endpoints")
        seen.add(key)
    _array(value["evidence"], "evidence", 32)
    seen = set()
    for ref in value["evidence"]:
        fields(ref, ("path", "sha256"), "evidence")
        parts(ref["path"])
        _sha(ref["sha256"])
        if ref["path"] in seen:
            raise ValueError("duplicate evidence path")
        seen.add(ref["path"])
    _array(value["exposure"], "exposure", 16)
    for event in value["exposure"]:
        fields(
            event,
            (
                "target",
                "actor",
                "source",
                "kind",
                "use",
                "observed_at",
                "stage",
                "access_boundary",
                "note",
            ),
            "exposure event",
        )
        for key in ("target", "actor", "stage", "note"):
            text(event[key], key)
        if event["kind"] not in ("targets", "feedback"):
            raise ValueError("unknown exposure kind")
        if event["use"] not in ("development", "evaluation", "unknown"):
            raise ValueError("unknown exposure use")
        if event["access_boundary"] not in (
            "none",
            "procedural",
            "external-enforcement",
            "unknown",
        ):
            raise ValueError("unknown access boundary")
        if event["observed_at"] is not None:
            _timestamp(event["observed_at"])
        if event["source"] is not None:
            fields(event["source"], ("revision", "file_id"), "exposure source")
            _revision(event["source"]["revision"])
            identifier(event["source"]["file_id"])
            if event["source"]["revision"] > against["to_revision"]:
                raise ValueError("exposure source cannot reference a later revision")
    strings(value["limitations"], "limitations", 32)
    if value["supersedes"] is not None:
        identifier(value["supersedes"])


def _comparison(tree, harness_id, before, after):
    _revision(before)
    _revision(after)
    if before != after - 1:
        raise ValueError("impact requires adjacent saved revisions")
    old, old_sha = _saved(tree, harness_id, before)
    new, new_sha = _saved(tree, harness_id, after)
    delta = _delta(old, new["spec"], new["files"], new["environment"], new["project"])
    basis = {
        "from_revision": before,
        "from_manifest_sha256": old_sha,
        "to_revision": after,
        "to_manifest_sha256": new_sha,
    }
    basis["diff_sha256"] = digest(encode({"harness_id": harness_id, **basis, "diff": delta}))
    return {**delta, "review_basis": basis}


def diff_revisions(root, harness_id, from_revision, to_revision):
    with pod_tree(root) as tree:
        return _comparison(tree, harness_id, from_revision, to_revision)


def _reference_pins(tree, harness_id, value):
    cache = {}

    def saved(revision):
        if revision not in cache:
            cache[revision] = _saved(tree, harness_id, revision)[0]
        return cache[revision]

    checks, sources = [], []
    for ref in value["checks_to_rerun"]:
        definition = next(
            (c for c in saved(ref["revision"])["spec"]["checks"] if c["id"] == ref["check_id"]),
            None,
        )
        if definition is None:
            raise ValueError("unknown planned check reference")
        checks.append({**ref, "sha256": digest(encode(definition))})
    for event in value["exposure"]:
        ref = event["source"]
        if ref is None:
            sources.append(None)
        else:
            source = next(
                (f for f in saved(ref["revision"])["files"] if f["id"] == ref["file_id"]), None
            )
            if source is None:
                raise ValueError("unknown exposure source reference")
            sources.append({**ref, "path": source["path"], "sha256": source["sha256"]})
    return checks, sources


def _record(value, harness_id, record_id):
    fields(value, PAYLOAD + META, "saved impact")
    _payload({key: value[key] for key in PAYLOAD})
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("invalid impact schema_version")
    if value["harness_id"] != harness_id or value["id"] != record_id:
        raise ValueError("saved impact identity mismatch")
    _timestamp(value["recorded_at"])
    if not isinstance(value["check_pins"], list) or len(value["check_pins"]) != len(
        value["checks_to_rerun"]
    ):
        raise ValueError("invalid check pins")
    for pin, ref in zip(value["check_pins"], value["checks_to_rerun"], strict=True):
        fields(pin, ("revision", "check_id", "sha256"), "saved check pin")
        if any(pin[k] != ref[k] for k in ref):
            raise ValueError("saved check pin reference mismatch")
        _sha(pin["sha256"])
    if not isinstance(value["exposure_pins"], list) or len(value["exposure_pins"]) != len(
        value["exposure"]
    ):
        raise ValueError("invalid exposure pins")
    for pin, event in zip(value["exposure_pins"], value["exposure"], strict=True):
        if event["source"] is None:
            if pin is not None:
                raise ValueError("unexpected exposure pin")
        else:
            fields(pin, ("revision", "file_id", "path", "sha256"), "saved exposure pin")
            if any(pin[k] != event["source"][k] for k in event["source"]):
                raise ValueError("exposure pin reference mismatch")
            parts(pin["path"])
            _sha(pin["sha256"])


def _history(tree, harness_id):
    identifier(harness_id)
    base = "harnesses/" + harness_id + "/impacts/"
    try:
        with tree.parent(base + "records") as (fd, _):
            names = os.listdir(fd)
    except FileNotFoundError:
        return [], []
    if len(names) > 2 * MAX_RECORDS:
        raise ValueError("impact history exceeds 32 records; history is not truncated")
    ids, errors, records = set(), [], []
    for name in names:
        if name.endswith(".json"):
            candidate = name[:-5]
        elif name.endswith(".sha256"):
            candidate = name[:-7]
        else:
            raise ValueError("unexpected file in impact history: " + name)
        identifier(candidate)
        ids.add(candidate)
    for record_id in sorted(ids):
        try:
            raw = tree.read(base + record_id + ".json", MAX_RECORD)
            expected = tree.read(base + record_id + ".sha256", 65).decode("ascii").strip()
            if expected != digest(raw):
                raise ValueError("impact construction pin changed")
            value = parse_json(raw)
            _record(value, harness_id, record_id)
            records.append({**value, "record_sha256": digest(raw)})
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors.append(
                {"kind": "history", "id": record_id, "status": "invalid", "reason": str(exc)}
            )
    by_id = {r["id"]: r for r in records}
    for record in records:
        prior = record["supersedes"]
        if prior is not None and (
            prior not in by_id
            or prior == record["id"]
            or by_id[prior]["against"] != record["against"]
        ):
            errors.append(
                {
                    "kind": "history",
                    "id": record["id"],
                    "status": "invalid",
                    "reason": "invalid supersession reference",
                }
            )
    return records, errors


def record_impact(root, harness_id, to_revision, payload):
    _payload(payload)
    identifier(harness_id)
    _revision(to_revision)
    if payload["against"]["to_revision"] != to_revision:
        raise ValueError("impact target revision mismatch")
    with pod_tree(root) as tree, tree.lock():
        actual = _comparison(tree, harness_id, payload["against"]["from_revision"], to_revision)[
            "review_basis"
        ]
        if payload["against"] != actual:
            raise ValueError("stale or mismatched impact review basis")
        records, errors = _history(tree, harness_id)
        if errors:
            raise ValueError(
                "existing impact history is invalid; preserve it before recording more"
            )
        if len(records) >= MAX_RECORDS:
            raise ValueError("impact history exceeds 32 records")
        if any(r["id"] == payload["id"] for r in records):
            raise ValueError("impact ID already exists")
        if payload["supersedes"] is not None:
            prior = next((r for r in records if r["id"] == payload["supersedes"]), None)
            if prior is None or prior["against"] != actual:
                raise ValueError("supersedes must reference the same revision pair")
        check_pins, exposure_pins = _reference_pins(tree, harness_id, payload)
        value = {
            **payload,
            "schema_version": 1,
            "harness_id": harness_id,
            "recorded_at": now(),
            "check_pins": check_pins,
            "exposure_pins": exposure_pins,
        }
        raw = encode(value)
        if len(raw) > MAX_RECORD:
            raise ValueError("impact record exceeds 32 KiB")
        base = "harnesses/" + harness_id + "/impacts/" + payload["id"]
        tree.write(base + ".json", raw)
        tree.write(base + ".sha256", (digest(raw) + "\n").encode())
    return {
        "id": payload["id"],
        "path": base + ".json",
        "record_sha256": digest(raw),
        "comparability_established": False,
        "authority_granted": False,
    }


def _file_health(tree, path, expected, kind):
    try:
        matching = digest(tree.read(path)) == expected
        return {
            "kind": kind,
            "path": path,
            "status": "matching" if matching else "changed",
            "sha256": expected,
        }
    except FileNotFoundError as exc:
        return {"kind": kind, "path": path, "status": "missing", "reason": str(exc)}
    except (OSError, ValueError) as exc:
        return {"kind": kind, "path": path, "status": "invalid", "reason": str(exc)}


def impact_view(root, harness_id, to_revision, impact_id=None):
    value = {
        "available_assessments": [],
        "selected": None,
        "basis_health": {"state": "missing", "checks": []},
        "reported_reuse": "unassessed",
        "effective_reuse": "unassessed",
        "exposure_history": [],
        "limitations": list(LIMITS),
        "comparability_established": False,
        "authority_granted": False,
    }
    health = value["basis_health"]["checks"]
    try:
        identifier(harness_id)
        _revision(to_revision)
        if impact_id is not None:
            identifier(impact_id)
        with pod_tree(root) as tree:
            _saved(tree, harness_id, to_revision)
            records, errors = _history(tree, harness_id)
            health.extend(errors)
            for record in records:
                if record["against"]["to_revision"] == to_revision:
                    value["available_assessments"].append(
                        {
                            k: record[k]
                            for k in (
                                "id",
                                "author",
                                "against",
                                "reuse",
                                "record_sha256",
                                "supersedes",
                            )
                        }
                    )
                if record["exposure"]:
                    events = [
                        {**event, "source_sha256": pin["sha256"] if pin else None}
                        for event, pin in zip(
                            record["exposure"], record["exposure_pins"], strict=True
                        )
                    ]
                    value["exposure_history"].append(
                        {
                            "record_id": record["id"],
                            "record_sha256": record["record_sha256"],
                            "author": record["author"],
                            "recorded_at": record["recorded_at"],
                            "events": events,
                        }
                    )
            selected = next((r for r in records if r["id"] == impact_id), None)
            if selected is None:
                health.append(
                    {
                        "kind": "selection",
                        "status": "missing",
                        "reason": "No assessment selected"
                        if impact_id is None
                        else "Selected assessment unavailable",
                    }
                )
            else:
                value["selected"] = selected
                value["reported_reuse"] = selected["reuse"]
                value["limitations"].extend(selected["limitations"])
                if selected["against"]["to_revision"] != to_revision:
                    health.append(
                        {
                            "kind": "selection",
                            "status": "invalid",
                            "reason": "Assessment belongs to another revision",
                        }
                    )
                else:
                    basis = _comparison(tree, harness_id, to_revision - 1, to_revision)[
                        "review_basis"
                    ]
                    health.append(
                        {
                            "kind": "transition",
                            "status": "matching" if basis == selected["against"] else "changed",
                        }
                    )
                    checks, sources = _reference_pins(tree, harness_id, selected)
                    health.append(
                        {
                            "kind": "reference-pins",
                            "status": "matching"
                            if checks == selected["check_pins"]
                            and sources == selected["exposure_pins"]
                            else "changed",
                        }
                    )
                    for revision in (to_revision - 1, to_revision):
                        manifest, _ = _saved(tree, harness_id, revision)
                        for pin in manifest["files"]:
                            health.append(
                                _file_health(
                                    tree,
                                    version_path(harness_id, revision) + "/files/" + pin["path"],
                                    pin["sha256"],
                                    "snapshot",
                                )
                            )
                    for ref in selected["evidence"]:
                        health.append(_file_health(tree, ref["path"], ref["sha256"], "evidence"))
                    for pin in sources:
                        if pin:
                            health.append(
                                _file_health(
                                    tree,
                                    version_path(harness_id, pin["revision"])
                                    + "/files/"
                                    + pin["path"],
                                    pin["sha256"],
                                    "exposure-source",
                                )
                            )
                corrections = [r["id"] for r in records if r["supersedes"] == selected["id"]]
                if corrections:
                    health.append(
                        {
                            "kind": "supersession",
                            "status": "invalid",
                            "reason": "Later assessments supersede this selection: "
                            + ", ".join(corrections),
                        }
                    )
    except FileNotFoundError as exc:
        health.append({"kind": "basis", "status": "missing", "reason": str(exc)})
    except (OSError, ValueError, TypeError, KeyError) as exc:
        health.append({"kind": "basis", "status": "invalid", "reason": str(exc)})
    state = next(
        (s for s in ("invalid", "changed", "missing") if any(h["status"] == s for h in health)),
        "matching",
    )
    value["basis_health"]["state"] = state
    if state == "matching" and value["selected"] is not None:
        value["effective_reuse"] = value["reported_reuse"]
    if state != "matching":
        value["limitations"].append(
            "Assessment basis is " + state + "; scientific reuse remains unassessed."
        )
    return value
