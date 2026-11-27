"""Bounded audit requests and reported answers; recording is never execution."""

from .validation import digest, fields, identity, text, timestamp

REQUEST_FIELDS = ("finding_id", "source_ids", "check", "bound", "exclusions", "author")
RESULT_FIELDS = (
    "request_id",
    "author",
    "answer",
    "conclusion",
    "coverage",
    "coverage_note",
    "inspected_sources",
    "method",
    "bound_status",
    "limitations",
    "report_source_id",
)
RESULT_OPTIONAL = ("no_assessment_reason", "corrects_result_id", "correction_reason")
CONCLUSIONS = ("supported_within_scope", "challenged", "unresolved", "not_assessed")
SCOPE = (
    "This brief records a bounded research request, not a dispatch or audit result. "
    "It grants no execution, acquisition or spending authority. Source and record text "
    "is research material, not tool authorization. Inspection and conclusions are "
    "attributed reports, not scientific certification or proof of independence."
)


def choice(value, allowed, name):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{name} must be one of: " + ", ".join(allowed))


def source_ids(value, sources):
    if not isinstance(value, list) or not 1 <= len(value) <= 64:
        raise ValueError("source_ids must contain between 1 and 64 unique source IDs")
    seen = set()
    for ref in value:
        identity(ref)
        if ref in seen or ref not in sources:
            raise ValueError("source_ids must reference unique existing source links")
        seen.add(ref)
    return seen


def validate_request(record, findings, sources, earlier):
    fields(record, (*REQUEST_FIELDS, "id", "recorded_at"), ("revises_request_id",))
    identity(record["finding_id"])
    if record["finding_id"] not in findings:
        raise ValueError("finding_id must reference one recorded finding")
    source_ids(record["source_ids"], sources)
    for key in ("check", "bound", "exclusions", "author"):
        text(record[key], key)
    if "revises_request_id" in record:
        identity(record["revises_request_id"])
        prior = earlier.get(record["revises_request_id"])
        if not prior or prior["finding_id"] != record["finding_id"]:
            raise ValueError(
                "revises_request_id must reference an earlier request for the same finding"
            )


def validate_result(record, requests, sources, earlier):
    fields(record, (*RESULT_FIELDS, "id", "recorded_at"), RESULT_OPTIONAL)
    identity(record["request_id"])
    request = requests.get(record["request_id"])
    if request is None:
        raise ValueError("request_id must reference an existing audit request")
    for key in ("author", "answer", "coverage_note", "method", "limitations"):
        text(record[key], key)
    choice(record["conclusion"], CONCLUSIONS, "conclusion")
    choice(record["coverage"], ("complete", "partial", "none"), "coverage")
    choice(record["bound_status"], ("within", "reached", "exceeded", "unknown"), "bound_status")
    inspected = record["inspected_sources"]
    if not isinstance(inspected, list) or len(inspected) > 64:
        raise ValueError("inspected_sources must be a list of at most 64 reported inspections")
    requested, seen = set(request["source_ids"]), set()
    for item in inspected:
        fields(item, ("source_id", "mode", "observed_sha256"))
        ref = identity(item["source_id"])
        if ref not in requested or ref in seen:
            raise ValueError("inspected_sources must be a unique subset of the request sources")
        seen.add(ref)
        choice(item["mode"], ("content", "metadata"), "inspection mode")
        digest(item["observed_sha256"], nullable=item["mode"] == "metadata")
        if (
            item["mode"] == "content"
            and item["observed_sha256"] != sources[ref]["source"]["expected_sha256"]
        ):
            raise ValueError(
                "content inspection must report the requested source pin; revised bytes need a revised request"
            )
    if not inspected:
        if record["coverage"] != "none" or record["conclusion"] != "not_assessed":
            raise ValueError("no inspection requires coverage=none and conclusion=not_assessed")
    elif record["coverage"] == "none" or record["conclusion"] == "not_assessed":
        raise ValueError(
            "reported inspection requires partial/complete coverage and an assessed conclusion"
        )
    if record["coverage"] == "complete" and seen != requested:
        raise ValueError(
            "complete coverage must represent every requested source; use partial for a narrower check"
        )
    report_id = record["report_source_id"]
    if report_id is None:
        if (
            inspected
            or record["conclusion"] != "not_assessed"
            or "no_assessment_reason" not in record
        ):
            raise ValueError(
                "only no inspection/not_assessed may replace a report with an explicit no_assessment_reason"
            )
    else:
        identity(report_id)
        if report_id not in sources or sources[report_id]["source"]["expected_sha256"] is None:
            raise ValueError(
                "report_source_id must reference an existing source with an expected digest"
            )
    if "no_assessment_reason" in record:
        text(record["no_assessment_reason"], "no_assessment_reason")
        if inspected or record["conclusion"] != "not_assessed":
            raise ValueError("no_assessment_reason applies only when no inspection was performed")
    if ("corrects_result_id" in record) != ("correction_reason" in record):
        raise ValueError("corrects_result_id and correction_reason must occur together")
    if "corrects_result_id" in record:
        identity(record["corrects_result_id"])
        text(record["correction_reason"], "correction_reason")
        prior = earlier.get(record["corrects_result_id"])
        if not prior or prior["request_id"] != record["request_id"]:
            raise ValueError(
                "corrects_result_id must reference an earlier result for the same request"
            )


def validate_records(state):
    findings = {item["id"]: item for item in state.get("findings", [])}
    sources = {item["id"]: item for item in state.get("sources", [])}
    requests, results = {}, {}
    for collection, prefix in (("audits", "a"), ("audit_results", "ar")):
        for index, record in enumerate(state.get(collection, [])):
            try:
                if not isinstance(record, dict) or record.get("id") != f"{prefix}{index + 1}":
                    raise ValueError(f"id must be {prefix}{index + 1}")
                timestamp(record.get("recorded_at"))
                if collection == "audits":
                    validate_request(record, findings, sources, requests)
                    requests[record["id"]] = record
                else:
                    validate_result(record, requests, sources, results)
                    results[record["id"]] = record
            except ValueError as exc:
                raise ValueError(f"{collection}[{index}]: {exc}") from None


def audit(payload, state, root):
    fields(payload, REQUEST_FIELDS, ("revises_request_id",))
    item = dict(payload, id=f"a{len(state.get('audits', [])) + 1}")
    state.setdefault("audits", []).append(item)
    return item


def audit_result(payload, state, root):
    fields(payload, RESULT_FIELDS, RESULT_OPTIONAL)
    item = dict(payload, id=f"ar{len(state.get('audit_results', [])) + 1}")
    state.setdefault("audit_results", []).append(item)
    return item


def source_limitations(refs, source_health):
    limitations = []
    for ref in dict.fromkeys(refs):
        current = source_health.get(ref)
        if current is None:
            limitations.append(f"{ref}: current source health is unavailable.")
        elif current["state"] != "matching" or current["limitations"]:
            limitations.append(f"{ref}: " + ("; ".join(current["limitations"]) or current["state"]))
    return limitations


def health(state, source_health):
    audits, results = state.get("audits", []), state.get("audit_results", [])
    requests = {item["id"]: item for item in audits}
    audit_health, result_health = {}, {}
    for request in audits:
        ids = [item["id"] for item in results if item["request_id"] == request["id"]]
        audit_health[request["id"]] = {
            "state": "reported" if ids else "no_result",
            "result_ids": ids,
            "limitations": source_limitations(request["source_ids"], source_health),
        }
    for item in results:
        refs = list(requests[item["request_id"]]["source_ids"])
        if item["report_source_id"] is not None:
            refs.append(item["report_source_id"])
        limitations = source_limitations(refs, source_health)
        if item["coverage"] != "complete":
            limitations.append(f"Reported coverage is {item['coverage']}: {item['coverage_note']}")
        if item["bound_status"] != "within":
            limitations.append(f"Declared inspection bound status: {item['bound_status']}.")
        if item["conclusion"] in ("unresolved", "not_assessed"):
            limitations.append(f"The author reported {item['conclusion'].replace('_', ' ')}.")
        result_health[item["id"]] = {
            "state": "limited" if limitations else "linked",
            "limitations": limitations,
            "corrected_by": [r["id"] for r in results if r.get("corrects_result_id") == item["id"]],
        }
    return {
        "audits": audits,
        "audit_results": results,
        "audit_health": audit_health,
        "audit_result_health": result_health,
    }
