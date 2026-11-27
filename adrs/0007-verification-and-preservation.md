# ADR 007 — Scoped verification and preserved history

Status: **accepted** for 0.2.0-rc.1. The TLC and Zig checks are implemented and
required by CI; whether they pass on a given tree is recorded by that run's
`release-checks` evidence, not by this decision.

**Context.** Checks include finite implementation traces, scientific counterexamples, browser
behavior and actual task executions. Product checks must not depend on private
study extracts or copied conversation notes.

**Decision.** Product CI checks executable contracts and actual distribution use.
Preserve original study packets, failure evidence and archival replay/checks
externally. Replace historical product-test dependencies with explicitly authored
fixtures that exercise the same current behavior. Add narrowly scoped TLA+ models
with implementation correspondence and a bounded contract linter written in Zig.
Neither replaces runtime tests or judges scientific meaning.

**Alternatives.** Keeping all research forever in the product prevents the agreed
boundary. Deleting checks or silently relabeling actual peer notes as synthetic
would lose evidence. Generating a formal specification solely to pass its own
fixtures would not validate the implementation.

**Consequences.** Name changed test scopes and fixture provenance. Keep archive
recovery separate from ordinary product CI, without private sibling dependencies.
Freeze TLC/configuration and report explored bounds/assumptions; distinguish model
checking from simulation. The Zig linter reads only extracted inventory and Python
token/AST facts; every rule has an adverse fixture that must fail before the real
tree is judged. Ordinary-comment accounting must not delete required
licence notices or obscure scientific/API contracts.

**Validation contract.** Byte-restore every selected original, including symlink
payloads/modes. Mutation controls must expose bad modeled transitions and harmful
implementation behavior. Missing tools/checks stay blocked/not-run, not passed.
Check installed and restored artifacts plus notices; keep readable failure
receipts. No package, public-readiness, security or scientific-benefit claim exceeds
the actual evidence. Publishing an artifact or changing repository visibility requires separate authorization.

Basis: `tools/verify_features.py`, `verification/{formal.mjs,storage_contracts.py}`,
`verification/tla/`, `verification/repository.zig`, `tools/verify_repository.py`,
`tests/{test_examples,test_live_pod,test_workflow}.py`, `.github/workflows/verify.yml`,
`dashboard/build.mjs`, `docs/development.md`.

Next: [ADR 008](0008-host-integration.md).
