"""Authored accounts linking pinned reading to already recorded consequences."""

from .audits import source_limitations
from .validation import fields, identity, text, timestamp

READING_FIELDS = (
    "direction_id",
    "source_id",
    "citation",
    "version",
    "locator",
    "access",
    "premise",
    "prior_position",
    "source_claim",
    "interpretation",
    "limits",
    "outcome",
    "consequence_ref",
    "reason",
    "author",
)
OPTIONAL_FIELDS = ("prior_ref", "supersedes")
ACCESS = ("metadata", "abstract", "selected_sections", "full_text", "unavailable")
REF_COLLECTIONS = {"direction": "directions", "choice": "choices", "source": "sources"}
AUTHORSHIP = (
    "Reading-to-decision causality is the author's account, not mechanically established. "
    "Access is reported; matching pins do not prove reading, comprehension or independent evidence."
)
NO_PRIOR = "Change is the author's account; no recorded prior reference supplied."


def indexes(state):
    return {
        kind: {item["id"]: item for item in state.get(collection, [])}
        for kind, collection in REF_COLLECTIONS.items()
    }


def pinned_source(ref, index):
    identity(ref)
    source = index["source"].get(ref)
    if source is None or source["source"]["expected_sha256"] is None:
        raise ValueError(
            "source reference must identify an existing link with a preserved expected digest"
        )
    return source


def belongs_to(direction_id, target, directions):

    for _ in range(len(directions) + 1):
        if direction_id == target:
            return True
        if direction_id is None:
            return False
        direction_id = directions[direction_id].get("parent_direction_id")
    return False


def resolve_reference(ref, target, index):
    fields(ref, ("kind", "id"))
    if not isinstance(ref["kind"], str) or ref["kind"] not in REF_COLLECTIONS:
        raise ValueError("reference kind must be direction, choice or source")
    identity(ref["id"])
    record = index[ref["kind"]].get(ref["id"])
    if record is None:
        raise ValueError("consequence/prior reference must identify an existing recorded item")
    if ref["kind"] == "source":
        pinned_source(ref["id"], index)
        if record["role"] not in ("measurement", "protocol"):
            raise ValueError(
                "a source consequence/prior reference must be a pinned measurement or protocol"
            )
    direction_id = record["id"] if ref["kind"] == "direction" else record["direction_id"]
    if not belongs_to(direction_id, target, index["direction"]):
        raise ValueError(
            "consequence/prior reference must belong to the exact target or its explicitly linked descendant"
        )
    return {**ref, "direction_id": direction_id}


def validate_record(record, index, earlier):
    fields(record, (*READING_FIELDS, "id", "recorded_at"), OPTIONAL_FIELDS)
    identity(record["direction_id"])
    if record["direction_id"] not in index["direction"]:
        raise ValueError("direction_id must identify an exact recorded question snapshot")
    for key in (
        "citation",
        "version",
        "premise",
        "prior_position",
        "interpretation",
        "limits",
        "reason",
        "author",
    ):
        text(record[key], key)
    if record["access"] not in ACCESS:
        raise ValueError(
            "access must be metadata, abstract, selected_sections, full_text or unavailable"
        )
    if record["outcome"] not in ("change", "retain", "unresolved"):
        raise ValueError("outcome must be change, retain or unresolved")
    if record["source_id"] is not None:
        pinned_source(record["source_id"], index)
    if record["access"] == "unavailable":
        if (
            record["locator"] is not None
            or record["source_claim"] is not None
            or record["outcome"] != "unresolved"
            or record["consequence_ref"] is not None
        ):
            raise ValueError(
                "unavailable access requires null locator/source_claim, unresolved outcome and no consequence"
            )
    else:
        if record["source_id"] is None:
            raise ValueError("reported reading requires an existing pinned source")
        text(record["locator"], "locator")
        text(record["source_claim"], "source_claim")
    consequence = record["consequence_ref"]
    if record["outcome"] == "unresolved":
        if consequence is not None:
            raise ValueError("unresolved reading cannot claim an adopted consequence")
    else:
        resolve_reference(consequence, record["direction_id"], index)
        if record["outcome"] == "change" and consequence == {
            "kind": "direction",
            "id": record["direction_id"],
        }:
            raise ValueError("change cannot point to the unchanged target direction")
    prior = record.get("prior_ref")
    if prior is not None:
        resolve_reference(prior, record["direction_id"], index)
        if record["outcome"] == "change" and prior == consequence:
            raise ValueError("change must not reuse the identical prior_ref as its consequence")
        if record["outcome"] == "change" and prior["kind"] == consequence["kind"] == "choice":
            order = {ref: position for position, ref in enumerate(index["choice"])}
            if order[consequence["id"]] <= order[prior["id"]]:
                raise ValueError(
                    "a changed choice must be recorded after its supplied prior choice; record an adopted return as a new choice"
                )
    if "supersedes" in record:
        identity(record["supersedes"])
        previous = earlier.get(record["supersedes"])
        if previous is None or previous["direction_id"] != record["direction_id"]:
            raise ValueError(
                "supersedes must reference an earlier reading for the exact same target"
            )


def validate_records(state):
    index, earlier = indexes(state), {}
    for number, record in enumerate(state.get("readings", []), 1):
        try:
            if not isinstance(record, dict) or record.get("id") != f"rd{number}":
                raise ValueError(f"id must be rd{number}")
            timestamp(record.get("recorded_at"))
            validate_record(record, index, earlier)
            earlier[record["id"]] = record
        except ValueError as exc:
            raise ValueError(f"readings[{number - 1}]: {exc}") from None


def reading(payload, state, root):
    fields(payload, READING_FIELDS, OPTIONAL_FIELDS)
    record = dict(payload, id=f"rd{len(state.get('readings', [])) + 1}")
    state.setdefault("readings", []).append(record)
    return record


def health(state, source_health):
    readings, index = state.get("readings", []), indexes(state)
    result = {}
    for record in readings:
        refs = [record["source_id"]] if record["source_id"] is not None else []
        for key in ("consequence_ref", "prior_ref"):
            ref = record.get(key)
            if ref is not None and ref["kind"] == "source":
                refs.append(ref["id"])
        limitations = source_limitations(refs, source_health)
        if record["access"] == "unavailable":
            limitations.append(
                "Source unavailable: this is not completed reading or negative evidence. "
                "Any linked retrieval note does not pin the unread material."
            )
        elif record["access"] != "full_text":
            limitations.append(
                f"Reported access is {record['access'].replace('_', ' ')}; "
                "this does not establish full-text or primary-methods inspection."
            )
        if record["outcome"] == "unresolved":
            limitations.append("The target remains unresolved; no adopted consequence is claimed.")
        if record["outcome"] == "change" and record.get("prior_ref") is None:
            limitations.append(NO_PRIOR)
        superseded = [r["id"] for r in readings if r.get("supersedes") == record["id"]]
        if superseded:
            limitations.append(
                "Later reading accounts ("
                + ", ".join(superseded)
                + ") revise this record; the historical source and consequence remain preserved."
            )
        result[record["id"]] = {
            "state": "limited" if limitations else "linked",
            "limitations": [*limitations, AUTHORSHIP],
            "superseded_by": superseded,
            "consequence": (
                resolve_reference(record["consequence_ref"], record["direction_id"], index)
                if record["consequence_ref"] is not None
                else None
            ),
        }
    return {"readings": readings, "reading_health": result}
