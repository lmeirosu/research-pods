"""Scoped, attributed memory with bounded retrieval; no execution or truth ranking."""

from .validation import fields, identity, text, timestamp

MEMORY_FIELDS = (
    "kind",
    "statement",
    "context",
    "basis_refs",
    "missing_basis",
    "uncertainty",
    "revise_when",
    "author",
    "relations",
)
REF_COLLECTIONS = {
    "direction": "directions",
    "finding": "findings",
    "source": "sources",
    "audit_result": "audit_results",
    "memory": "memories",
}
SCOPE = (
    "Operational notes are historical observations, not current capability or live process status. "
    "Recording time is not observation time; only cited receipt/report evidence supplies observation times. "
    "Scientific positions are attributed interpretations, not approval or independent corroboration. "
    "Failures apply to their stated context, not a global capability ban. "
    "Memory grants no execution, acquisition or spending authority. "
    "No matching memory means no matching record, not absence of a phenomenon or capability. "
    "Counts describe the filters; related omitted IDs may fall outside those filters."
)
BUDGET_SCOPE = (
    "max_chars bounds the sum of compact JSON characters in complete returned records, "
    "including health and qualifications; envelope and omission metadata are separate."
)


def indexes(state):
    result = {
        kind: {item["id"]: item for item in state.get(collection, [])}
        for kind, collection in REF_COLLECTIONS.items()
    }
    result["audit"] = {item["id"]: item for item in state.get("audits", [])}
    return result


def validate_record(record, index, earlier):
    fields(record, (*MEMORY_FIELDS, "id", "recorded_at"), ("direction_id",))
    if record["kind"] not in ("scientific", "operational"):
        raise ValueError("memory kind must be scientific or operational")
    for key in ("statement", "context", "uncertainty", "revise_when", "author"):
        text(record[key], key)
    if "direction_id" in record:
        identity(record["direction_id"])
        if record["direction_id"] not in index["direction"]:
            raise ValueError("direction_id must identify an exact recorded question snapshot")
    elif record["kind"] == "scientific":
        raise ValueError("scientific memory requires an exact direction_id")
    gaps = record["missing_basis"]
    if not isinstance(gaps, list) or len(gaps) > 16:
        raise ValueError("missing_basis must be a list of at most 16 explicit gaps")
    for gap in gaps:
        text(gap, "missing basis")
    refs = record["basis_refs"]
    if not isinstance(refs, list) or len(refs) > 64:
        raise ValueError("basis_refs must be a list of at most 64 unique references")
    seen, primary = set(), False
    for ref in refs:
        fields(ref, ("kind", "id"))
        if not isinstance(ref["kind"], str) or ref["kind"] not in REF_COLLECTIONS:
            raise ValueError(
                "basis kind must be direction, finding, source, audit_result or memory"
            )
        identity(ref["id"])
        targets = earlier if ref["kind"] == "memory" else index[ref["kind"]]
        key = (ref["kind"], ref["id"])
        if key in seen or ref["id"] not in targets:
            raise ValueError(
                "basis references must be unique and existing; memory references must be earlier"
            )
        seen.add(key)
        primary |= ref["kind"] == "source" or (
            record["kind"] == "scientific" and ref["kind"] in ("finding", "audit_result")
        )
    if not primary and not gaps:
        raise ValueError(
            "memory needs primary evidence or explicit missing_basis; question/memory references are contextual"
        )
    relations = record["relations"]
    if not isinstance(relations, list) or len(relations) > 64:
        raise ValueError("relations must be a list of at most 64 explicit links")
    seen = set()
    for relation in relations:
        fields(relation, ("kind", "memory_id", "reason"))
        if relation["kind"] not in ("contradicts", "supersedes"):
            raise ValueError("relation kind must be contradicts or supersedes")
        identity(relation["memory_id"])
        text(relation["reason"], "relation reason")
        prior = earlier.get(relation["memory_id"])
        key = (relation["kind"], relation["memory_id"])
        if prior is None or key in seen:
            raise ValueError("relations must uniquely reference earlier memories")
        if relation["kind"] == "supersedes" and prior["kind"] != record["kind"]:
            raise ValueError("supersession must stay within the same memory kind")
        seen.add(key)


def validate_records(state):
    index, earlier = indexes({**state, "memories": []}), {}
    for number, record in enumerate(state.get("memories", []), 1):
        try:
            if not isinstance(record, dict) or record.get("id") != f"m{number}":
                raise ValueError(f"id must be m{number}")
            timestamp(record.get("recorded_at"))
            validate_record(record, index, earlier)
            earlier[record["id"]] = record
        except ValueError as exc:
            raise ValueError(f"memories[{number - 1}]: {exc}") from None


def memory(payload, state, root):
    fields(payload, MEMORY_FIELDS, ("direction_id",))
    record = dict(payload, id=f"m{len(state.get('memories', [])) + 1}")
    state.setdefault("memories", []).append(record)
    return record


def basis(record, index):
    """Resolve named evidence records, never recursively expand other memories."""
    sources, questions, limitations, revisions = {}, {}, [], []

    def revised(ref, field, relation):
        ids = [item["id"] for item in index[ref["kind"]].values() if item.get(field) == ref["id"]]
        if ids:
            revisions.append({**ref, "relation": relation, "record_ids": ids})
            limitations.append(
                f"{ref['id']}: a direct basis has recorded revisions ({', '.join(ids)}); "
                "review the cited basis. The historical memory and its original evidence remain unchanged."
            )

    def question(direction_id, ref):
        if direction_id is None:
            return
        direction = index["direction"][direction_id]
        item = questions.setdefault(
            direction_id,
            {"direction_id": direction_id, "question": direction["question"], "refs": []},
        )
        for key in ("question_key", "question_revision"):
            if key in direction:
                item[key] = direction[key]
        if ref not in item["refs"]:
            item["refs"].append(ref)

    for ref in record["basis_refs"]:
        target = index[ref["kind"]][ref["id"]]
        ids = []
        if ref["kind"] == "source":
            ids = [ref["id"]]
        elif ref["kind"] == "finding":
            ids = [*target["measurement_ids"], *target["observation_ids"]]
            revised(ref, "supersedes", "superseded_by")
            if target["status"] == "unresolved":
                limitations.append(
                    f"{ref['id']}: the cited finding remains authored as unresolved."
                )
            limitations.extend(
                f"{ref['id']}: missing {gap['role']}: {gap['reason']}"
                for gap in target["missing_inputs"]
            )
        elif ref["kind"] == "audit_result":
            revised(ref, "corrects_result_id", "corrected_by")
            request = index["audit"][target["request_id"]]
            ids = list(request["source_ids"])
            if target["report_source_id"] is not None:
                ids.append(target["report_source_id"])
            question(index["finding"][request["finding_id"]]["direction_id"], ref)
            if target["coverage"] != "complete" or target["conclusion"] in (
                "unresolved",
                "not_assessed",
            ):
                limitations.append(
                    f"{ref['id']}: reported {target['conclusion']} with {target['coverage']} coverage: {target['coverage_note']}"
                )
            if target["bound_status"] != "within":
                limitations.append(
                    f"{ref['id']}: declared audit bound status is {target['bound_status']}."
                )
        elif ref["kind"] == "memory":
            limitations.append(
                f"{ref['id']}: contextual memory reference; its evidence is not recursively expanded or independent corroboration."
            )
        question(ref["id"] if ref["kind"] == "direction" else target.get("direction_id"), ref)
        for source_id in ids:
            sources[source_id] = None
            question(
                index["source"][source_id]["direction_id"], {"kind": "source", "id": source_id}
            )
    own_question = record.get("direction_id")
    if own_question and any(q != own_question for q in questions):
        limitations.append(
            "Some basis belongs to another question snapshot; transfer to this question is not established by the reference."
        )
    return {
        "source_ids": list(sources),
        "questions": list(questions.values()),
        "limitations": limitations,
        "revisions": revisions,
    }


def health(state, source_health, *, selected_ids=None):
    memories, index = state.get("memories", []), indexes(state)
    descriptions = {item["id"]: basis(item, index) for item in memories}
    shared, incoming = {}, {}
    for item in memories:
        for source_id in descriptions[item["id"]]["source_ids"]:
            pin = index["source"][source_id]["source"]
            tokens = [("path", pin["path"])]
            if pin["expected_sha256"] is not None:
                tokens.append(("sha256", pin["expected_sha256"]))
            for token in tokens:
                shared.setdefault(token, set()).add(item["id"])
        for relation in item["relations"]:
            incoming.setdefault((relation["memory_id"], relation["kind"]), []).append(item["id"])
    result = {}
    for item in memories:
        if selected_ids is not None and item["id"] not in selected_ids:
            continue
        description, related = descriptions[item["id"]], set()
        limitations = [f"Missing basis: {gap}" for gap in item["missing_basis"]]
        limitations.extend(description["limitations"])
        linked_sources = []
        for source_id in description["source_ids"]:
            source = index["source"][source_id]
            current = source_health.get(
                source_id,
                {
                    "state": "unavailable",
                    "limitations": ["Current source health was not inspected."],
                    "receipt": None,
                },
            )
            linked_sources.append({**source, "health": current})
            if current["state"] != "matching" or current["limitations"]:
                limitations.append(
                    f"{source_id}: " + ("; ".join(current["limitations"]) or current["state"])
                )
            pin = source["source"]
            related.update(shared.get(("path", pin["path"]), ()))
            if pin["expected_sha256"] is not None:
                related.update(shared.get(("sha256", pin["expected_sha256"]), ()))
        result[item["id"]] = {
            "state": "limited" if limitations else "linked",
            "limitations": limitations,
            "basis_source_ids": description["source_ids"],
            "basis_sources": linked_sources,
            "basis_questions": description["questions"],
            "basis_revisions": description["revisions"],
            "shared_with": [
                m["id"] for m in memories if m["id"] in related and m["id"] != item["id"]
            ],
            "contradicted_by": incoming.get((item["id"], "contradicts"), []),
            "superseded_by": incoming.get((item["id"], "supersedes"), []),
        }
    return {"memories": memories, "memory_health": result}
