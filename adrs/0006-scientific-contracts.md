# ADR 006 — Task-owned science and narrow adapters

Status: **accepted**.

**Context.** Correct arithmetic can estimate the wrong quantity. The supported
adapters audit tables, estimate independent paired-unit differences and fit a
prespecified numeric prediction pipeline. None chooses the scientific question,
proves independence or isolates evaluation labels from the caller.

**Decision.** Tasks own the unit/estimand, design, exclusions, target, splits and
result-to-decision argument. Keep science optional and the three contracts narrow.
Select independent known-answer/adverse checks before the next consequential
stage. Retention, a narrower claim or a justified stop can be the right result.
Separate computational correctness, intervention delivery and assay sensitivity.

**Alternatives.** A universal statistical pipeline would force unsuitable inference
onto finite enumeration or descriptive records. A check-count/scientific-quality
score cannot replace the design. Removing all scientific guidance to reduce
Markdown would leave the APIs easier to misuse.

**Consequences.** Preserve design assumptions, missingness/degenerate-result rules,
warnings, source rights and evaluation exposure. Scientific libraries stay outside
core imports. Historical admission results remain historical evidence; refactoring
does not confer a new validated scope.

**Validation contract.** Retain duplicate-unit/replication-invariance, overflow,
degenerate uncertainty, train-only fitting, overlap/target-role and scalar-check
controls. Keep finite MSE-versus-variance and raw-input eligibility counterexamples.
Tiny tutorials need no invented sampling interval, causal claim, peer or forced
pivot. Core use must work without scientific dependencies; optional tests use their
declared environment and preserve failed checks.

Basis: `src/research_pods/science/`, `tests/science/` (including
`test_authored_inquiries.py`), `tools/verify_science.py`,
`verification/repository.zig` (scientific libraries only inside `science`),
`examples/science/contracts.json`, `examples/live-inquiries/MEASUREMENT.md`,
`docs/practice.md`.

Next: [ADR 007](0007-verification-and-preservation.md).
