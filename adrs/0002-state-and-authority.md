# ADR 002 — Distinct state, observation and authority

Status: **accepted**.

**Context.** The store tracks assignments and runs, the Codex adapter observes
activity, and research records attribute choices/findings. An idle chat can have
unfinished work; a completed process can produce an unresolved scientific result.

**Decision.** Preserve separate runtime observations with source/freshness, reported
work state, execution outcome and attributed scientific interpretation. The viewer
observes; it does not control agents. A direction choice, check pass or snapshot
completion does not grant acquisition, execution, spending or publication authority.
Observed local communication and reported handoffs keep distinct evidence labels.

**Alternatives.** One overall approved/complete state would be simpler to display
but erase meaningful uncertainty. Inferring agreement from message delivery or a
new role label would invent evidence. A new authority engine is outside this work.

**Consequences.** Unknown/stale information remains explicit. UI and API field names
must retain their scope; migration cannot normalize every state to a shared enum.
Ordinary authorized work needs no added review gate or mandatory peer role.

**Validation contract.** Keep stale/future/missing observation and late-response
tests; hidden/disconnected views cannot revive old activity evidence. Preserve
reported-versus-observed communications and terminal-run behavior. A successful
run must not automatically publish a scientific verdict or execute a ledger choice.
Check these implications through current API/browser paths, not only DTO shapes.

Basis: `src/research_pods/{observer/codex,pod/registry,research/ledger}.py`,
`dashboard/src/{model,polling}.js`, `tests/test_codex_runtime.py`,
`tests/test_research_dependencies.py`,
`verification/formal.mjs`.

Next: [ADR 003](0003-scientific-revisions.md).
