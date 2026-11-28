# Team memory in a pod

A team that keeps working on a question learns more than facts. It learns who
worked out which part, which analyses rest on whose contributions, how its members
check each other and which requests are still open. That working organization is
the team's memory. It is what lets a newcomer send a question to the right
contributor and update everything that depends on the answer.

This memory lives in the contributions themselves, the links between them, each
session's own host history and the way the peers actually interact. A pod does not
add a memory subsystem; it gives these things inspectable carriers that already
exist in 0.2.0. A shared folder of notes is not team memory on its own: it becomes
part of it when the team uses it to direct, answer and revise its work. This page
shows one practical way to keep and rebuild that organization. It is a working
habit, not a proven advantage.

- [Start with a few lines in POD.md](#start-with-a-few-lines-in-podmd)
- [The carriers you already have](#the-carriers-you-already-have)
- [A worked sequence](#a-worked-sequence)
- [Join work already under way](#join-work-already-under-way)
- [Keep it light](#keep-it-light)

## Start with a few lines in POD.md

For most pods the whole practice is the **Work and dependencies** section of
`POD.md`, kept current by the people it describes:

```markdown
## Work and dependencies

**Contributions:** peer-a worked out the site-exclusion rule (site-exclusions-v1).
peer-b built the trend estimate (trend-v1).
**Depends on:** trend-v1 uses site-exclusions-v1 (link trend-v1-uses-sites-v1).
**Working arrangement:** protocol questions go to peer-a first; peer-b reruns the
trend after any exclusion change.
**Open requests:** none.
**Revisit when:** a new protocol sheet arrives, or peer-a stops working on the pod.
```

Write it from what actually happened, with IDs that point to evidence. Each
contributor updates their own lines; anyone can flag a line that looks wrong, and
an arrangement nobody has accepted stays marked as proposed. The view records how
the team works. It is not a ranking and grants no authority.

## The carriers you already have

| To keep… | Use | Recorded with |
| --- | --- | --- |
| Who produced an output | An artifact with `published_by` | `dashboard report --agent`, or an `artifact` record |
| What an analysis rests on | A `link` with a free-text `kind` such as `depends-on` or `revises` | `dashboard record` |
| A consequential question and its answer | A `communication` from one registered session to another, `kind` `request` or `response` | `dashboard record`, by the session that sends it |
| An agreed decision | A `decision` with `agreed_by` and `evidence_ids` | `dashboard record` |
| An arrangement later sessions should reuse | An operational memory with `revise_when`, superseded rather than edited | `research memory`, read with `research memory-query` |
| The exact inputs a result used | Harness pins; changing a pinned input is a `scientific` revision | [Harness](harness.md) |

Field lists are in [observer](observer.md#record-work-and-read-the-local-interface)
and [records](records.md). The runtime checks that referenced IDs exist, that a
communication joins two different registered sessions and that a recorded
message is never edited. It does not check who wrote a record, whether a recipient
understood or whether an agreement was real.

## A worked sequence

> **Authored example.** The survey, files and outputs are invented to show the
> commands; each `python3 -c` line stands in for a real analysis. The commands
> are the 0.2.0 commands as tested.

Three registered sessions estimate a ten-year bird-survey trend; sites that changed
protocol must be excluded for that period. Each block runs in the session it names,
using the absolute runtime and pod paths (shown here with the user guide's
variables). `dashboard run` works in the pod directory, so `outputs/` is inside the
pod.

```sh
PROJECT="$PODS_WORK/projects/survey-trend"
POD="$PROJECT/pods/trend"
mkdir -p "$PROJECT/records" "$PROJECT/pods"
"$PODS" pod init "$POD" --name survey-trend --no-dashboard
```

Then register `peer-a`, `peer-b` and later `peer-c` as the actual sessions taking
part ([register the sessions](user-guide.md#register-the-sessions)).

**1. peer-a works out the exclusions and publishes them under its name.**

```sh
"$PODS" dashboard run "$POD" --id sites-01 --owner peer-a \
  --goal "Which site-periods changed protocol and must be excluded?" \
  -- python3 -c 'import json, pathlib; pathlib.Path("outputs").mkdir(exist_ok=True); pathlib.Path("outputs/site-exclusions-v1.json").write_text(json.dumps({"exclude": ["site-07:2019"]}))'
cat > "$PROJECT/records/sites-v1.json" <<'EOF'
[{"kind": "artifact", "id": "site-exclusions-v1",
  "data": {"run_id": "sites-01", "path": "outputs/site-exclusions-v1.json",
           "label": "Site exclusions v1", "published_by": "peer-a"}}]
EOF
"$PODS" dashboard record "$POD" --file "$PROJECT/records/sites-v1.json"
```

**2. peer-b builds on it and says so.**

```sh
"$PODS" dashboard run "$POD" --id trend-01 --owner peer-b \
  --goal "Mean annual change across stable-protocol sites" \
  -- python3 -c 'import json, pathlib; pathlib.Path("outputs/trend-v1.json").write_text(json.dumps({"annual_change": -0.8}))'
cat > "$PROJECT/records/trend-v1.json" <<'EOF'
[{"kind": "artifact", "id": "trend-v1",
  "data": {"run_id": "trend-01", "path": "outputs/trend-v1.json",
           "label": "Trend estimate v1", "published_by": "peer-b"}},
 {"kind": "link", "id": "trend-v1-uses-sites-v1",
  "data": {"run_id": "trend-01", "source": "artifact:trend-v1",
           "target": "artifact:site-exclusions-v1", "kind": "depends-on",
           "label": "Trend v1 uses the v1 site exclusions"}}]
EOF
"$PODS" dashboard record "$POD" --file "$PROJECT/records/trend-v1.json"
```

They write the arrangement into `POD.md`, as above.

**3. peer-c joins, sees whose rule it is, and asks that contributor.** A new
protocol sheet shows transect changes at four sites. Instead of re-deriving the
rule, `peer-c` asks `peer-a` and names what depends on the answer:

```sh
cat > "$PROJECT/records/request-sites-2024.json" <<'EOF'
[{"kind": "communication", "id": "req-sites-2024",
  "data": {"from_agent_id": "peer-c", "to_agent_id": "peer-a", "kind": "request", "run_id": "sites-01",
           "summary": "The 2024 protocol sheet shows transect changes at four sites. Does site-exclusions-v1 still hold? trend-v1 depends on it. Please answer with a revised file or a reason to keep v1."}}]
EOF
"$PODS" dashboard record "$POD" --file "$PROJECT/records/request-sites-2024.json"
```

**4. peer-a answers in its own session with a changed artifact**, and asks the
owner of the dependent work to respond:

```sh
"$PODS" dashboard run "$POD" --id sites-02 --owner peer-a \
  --goal "Revise site exclusions for the 2024 protocol sheet" \
  -- python3 -c 'import json, pathlib; pathlib.Path("outputs/site-exclusions-v2.json").write_text(json.dumps({"exclude": ["site-07:2019", "site-12:2024", "site-15:2024"]}))'
cat > "$PROJECT/records/sites-v2.json" <<'EOF'
[{"kind": "artifact", "id": "site-exclusions-v2",
  "data": {"run_id": "sites-02", "path": "outputs/site-exclusions-v2.json",
           "label": "Site exclusions v2", "published_by": "peer-a"}},
 {"kind": "link", "id": "sites-v2-revises-v1",
  "data": {"run_id": "sites-02", "source": "artifact:site-exclusions-v2",
           "target": "artifact:site-exclusions-v1", "kind": "revises",
           "label": "Adds two 2024 transect changes"}},
 {"kind": "communication", "id": "resp-sites-2024",
  "data": {"from_agent_id": "peer-a", "to_agent_id": "peer-c", "kind": "response", "run_id": "sites-02",
           "summary": "Two of the four sites changed transect length. Revised file: site-exclusions-v2."}},
 {"kind": "communication", "id": "req-trend-rerun",
  "data": {"from_agent_id": "peer-a", "to_agent_id": "peer-b", "kind": "request", "run_id": "sites-02",
           "summary": "site-exclusions-v2 replaces v1. trend-v1 depends on v1; please rerun or say why v1 still holds."}}]
EOF
"$PODS" dashboard record "$POD" --file "$PROJECT/records/sites-v2.json"
```

**5. peer-b finds what rests on the old version**, reruns and replies:

```sh
"$PODS" dashboard snapshot "$POD" | python3 -c '
import json, sys
for link in json.load(sys.stdin)["links"]:
    if link["target"] == "artifact:site-exclusions-v1":
        print(link["source"], link["kind"], link["id"])'
```

This prints `artifact:trend-v1 depends-on trend-v1-uses-sites-v1` and the
`revises` link from v2. `peer-b` then runs `trend-02` on v2 and records
`trend-v2`, a `depends-on` link to `site-exclusions-v2` and a `response` to
`peer-a`, in the same way as steps 2 and 4. `trend-v1` stays as the record.

**6. Record the arrangement if later sessions should reuse it.** An operational
memory needs no recorded question. When the pod has no `research source` records
to cite, name the basis as an explicit gap rather than leaving it out. Use the
revision that `research show --compact` reports for `--at`:

```sh
"$PODS" research show "$POD" --compact
cat > "$PROJECT/records/arrangement-v1.json" <<'EOF'
{"kind": "operational",
 "statement": "peer-a maintains the site-exclusion rule; peer-b's trend depends on it and is rerun after any exclusion change; peer-c reads new protocol sheets and asks peer-a.",
 "context": "survey-trend pod, survey years 2015-2024.",
 "basis_refs": [],
 "missing_basis": ["Rests on dashboard records site-exclusions-v2, trend-v2-uses-sites-v2 and resp-sites-2024, not on a research source record."],
 "uncertainty": "Used for one protocol update.",
 "revise_when": "A review misses a protocol change, or a member stops working on the pod.",
 "author": "peer-a",
 "relations": []}
EOF
"$PODS" research memory "$POD" --file "$PROJECT/records/arrangement-v1.json" --at 0
"$PODS" research memory-query "$POD" --kind operational
```

When the arrangement changes, record a new memory with a `supersedes` relation
and a reason; the old one stays readable and `memory-query` shows the link. One
failed request shows that an arrangement did not work in that case, not that a
contributor lacks competence.

What made this team memory rather than a file store: `peer-c` knew whom to ask
and what depended on the answer before running anything; the answer came from
the contributor who did that work and changed an artifact; and the dependent work
was found from recorded links and rerun by its owner. If `peer-c` could have
re-derived the rule faster alone, that would also have been a legitimate choice.

## Join work already under way

A new session, or one resuming after `/clear` or compaction, rebuilds the picture
before acting:

1. **Register** as an actual participant.
2. **Read** the Work and dependencies section of `POD.md`.
3. **Recall** recorded arrangements: `"$PODS" research memory-query "$POD" --kind operational`.
4. **Check the evidence.** `"$PODS" dashboard snapshot "$POD"` lists artifacts with
   `published_by`, `links`, `communications` and `decisions`. A communication has
   no reply-to field, so read requests and responses together to see which are
   still open.
5. **Confirm before relying on it.** When a consequential step depends on
   someone's part, ask them; they may correct the picture. Until then treat it as
   a working hypothesis, and mark what you inferred rather than observed.

If the view is missing or stale, rebuild it from the same evidence and the
sessions' own histories in their hosts.

## Keep it light

- Write a record when a later contributor would otherwise have to guess: a
  consequential dependency, a request that needs an answer, an arrangement worth
  reusing, a reason to revise it. Routine progress needs none.
- Each session records its own requests, replies and agreement. Do not write a
  response, an `agreed_by` entry or a contribution on another session's behalf;
  the runtime would accept it, which is exactly why it must not be done.
- No trust scores, rankings or fixed leader, worker and auditor roles. Who does
  what changes with the work.
- Records cite files inside their own pod. To carry an arrangement into a new pod,
  copy and pin the evidence there.
