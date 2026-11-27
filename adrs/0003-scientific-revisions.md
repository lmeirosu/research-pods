# ADR 003 — Explicit scientific revisions and reuse

Status: **accepted**.

**Context.** A code-only change can change unit weighting while leaving the declared
estimand untouched. A weaker acceptance check can pass the same bad output.
Question lineage and harness revisions currently preserve these distinctions.

**Decision.** Retain immutable question snapshots and harness revisions, exact
source/check pins and a named contributor's scoped impact/exposure assessment.
Automatic differences identify changed fields/files, not semantic equivalence.
Reuse defaults to unassessed; preserve-intended-contrast remains an attributed
judgment. New exploratory analyses preserve prior failures and exposure history.
Filesystem/record time does not establish preregistration or protected evaluation.

**Alternatives.** Automatic semantic approval from matching schema/estimand text
misses changed computation. A mandatory approval for every exploratory run adds
an authority boundary the existing contract does not require. Rewriting the prior
run to reflect the new recipe destroys the comparison.

**Consequences.** Keep source changes, missing evidence, selected assessment and
cross-question reuse visible. Preserve existing wire IDs, schema versions and
unlinked legacy records; do not turn a module rename into a scientific revision.

**Validation contract.** Retain the formatting, equal-unit-to-row weighting,
weakened-check and evaluation-exposure probes with their original failure paths.
Old records remain readable; child questions inherit neither a choice nor an
unearned evidence scope. Unknown reuse does not become a run gate or a verified
badge. Evaluation protection reports what was actually enforced versus reported.

Basis: `src/research_pods/harness/{core,impact}.py`,
`src/research_pods/research/lineage.py`, `tests/test_harness_impact*.py`,
`tests/test_lineage_adversarial.py`.

Next: [ADR 004](0004-persistence-and-publication.md).
