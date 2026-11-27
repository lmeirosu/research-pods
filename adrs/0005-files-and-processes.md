# ADR 005 — Declared files and tracked execution

Status: **accepted**.

**Context.** Harnesses pin declared regular files, verify checks and dispatch
through one tracked process runner. Descriptor-based confinement protects selected
paths. It does not restrict arbitrary Python to those files or enforce a budget.

**Decision.** Keep one tracked execution path and preserve exact input/check/runner
identity, fresh verification, bounded artifact handling and failures. Package
relocation changes discovery, not these protections. State the supported POSIX
boundary. Manifest authority is descriptive; user-authorized task code still
executes with user privileges and may import or access undeclared resources.

**Alternatives.** A second package-only runner would duplicate lifecycle semantics.
Dropping no-follow/descriptor checks to appear portable weakens an existing
contract. A real OS isolation layer would be new scope, not a consequence of the
term “harness” or Python isolated mode.

**Consequences.** Package tests must not depend on checkout paths. Keep partial
outputs and launch/check failures for inspection. Preserve diagnostics distinguishing
fail, missing evidence and not-assessed; a zero exit alone is insufficient. The
environment identity remains limited to what the adapter actually records.

**Validation contract.** Keep symlink/traversal/race controls, input mutation checks,
fresh-run binding, false-pass/absent check results, blocked task execution and
partial-output retention. Verify installed runner/resource identity and operation
from an unrelated working directory. Native Windows or stronger isolation claims
require separate implementation and evidence.

Basis: `src/research_pods/harness/{storage,execution,worker}.py`,
`src/research_pods/pod/runner.py`, `tests/test_harness_adversarial.py`,
`tests/test_runner_preflight.py`, `tests/test_output_auth_adversarial.py`,
`tests/test_dashboard_http.py`, `verification/tla/RunAdmission.tla`.

Next: [ADR 006](0006-scientific-contracts.md).
