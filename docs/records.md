# Connect questions, evidence and decisions

*Reference. For when a record is worth adding, see the
[user guide](user-guide.md#7-customise-a-pod).*

Research records are optional. A small pod can use its ordinary note; add records
when ancestry, evidence health or a consequential handoff would otherwise be lost.
Recording a choice launches no experiment or agent.

## Work against an exact revision

```sh
research-pods research show /absolute/project/pod --compact
research-pods research direction /absolute/project/pod --file direction.json --at 0
research-pods research show /absolute/project/pod
```

Replace `0` with the revision actually read. Writes reject stale revisions rather
than overwrite concurrent work. Compact output is an index; it does not inspect
source health or validate interpretations. Use command help and the [executable example](../examples/research-workflow/README.md)
for payloads. The validators in `research_pods.research` define accepted fields.

| Record | Preserve |
| --- | --- |
| Question snapshot and choice | Question, alternatives, rival, separating observation, reason/dissent; explicit ancestry and stable key where used |
| Source and finding | Exact file/artifact/run reference, expected pin, measurement/observation role; claim, rival, limits and missing basis |
| Audit and result | One finding/check, named sources, bound/exclusions; actual inspection, partial coverage, conclusion, method and report |
| Memory | Scientific position or observed operational capability, applicability, basis, contradiction and what would revise it |
| Reading | Source/version/locator, actual access, source claim versus interpretation, prior position and change/retain/unresolved consequence |

Question IDs identify immutable snapshots. A child inherits neither a parent choice
nor an automatic claim to its evidence. Associations recorded after a run are not
preregistration. A changed or unavailable source remains visible. Corrections and
supersession preserve older records; a historical capability is not live status.

`audit-brief --request ID` produces a bounded assignment for an existing contributor;
it does not dispatch an agent. `memory-query` returns scoped whole records and
omission/conflict information. An unsupported gap stays unresolved; counts and
retrieval alone do not establish understanding.

## Capture selected work

Register the source, result, interpretation/review and actual peer response artifacts
that belong in the snapshot. Supply their expected hashes and received/pending
contributions, then create and inspect a new snapshot:

```sh
research-pods dashboard seal-work /absolute/project/pod --id review-01 --file snapshot.json
research-pods dashboard work-snapshot /absolute/project/pod --id review-01
```

Publication requires registered, pinned copies; an incomplete candidate file is
not a published seal. A received contribution must reference selected evidence.
Absent responses stay pending. Completion concerns the declared set, not every
possible reviewer, author identity or scientific coherence.

Late contributions create an amendment with a new identity and a link to the
earlier snapshot. Preserve the earlier incomplete state. Peers assess whether
amended data, computation and interpretation agree; the software checks identity
and copy integrity. The [authored handoff example](../examples/consequential-handoff/README.md) executes
this sequence without inventing a response from another contributor.
