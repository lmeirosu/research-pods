# ADR 004 — Local persistence and stable work publication

Status: **accepted**.

**Context.** Pod entities use transactional local storage; research records use
revision checks and append-only updates. Work snapshots copy selected artifacts
and record received or pending contributions. A candidate manifest is not a seal.

**Decision.** Preserve these existing persistence boundaries and atomic rejection
behavior. Publish a work snapshot only through its create-only registered manifest
pin and verified selected copies. Completion covers declared contributions only.
Pending work can remain open while unrelated work proceeds. Later evidence or
responses create a new amendment identity; they never rewrite the prior snapshot.

**Alternatives.** Consolidating all storage into a new event framework is not needed
for the observed problems. Reusing a snapshot ID or treating acknowledgment as
resolution would hide the state at closure. A generic coherence oracle cannot
establish that a result scientifically follows from an amended source.

**Consequences.** Keep ledger CAS, locking, transaction rollback, immutable copies
and explicit publication state. Cross-file scientific coherence remains an
attributed review responsibility. Refactoring must not merge the stores simply
because they both contain records.

**Validation contract.** Stale concurrent writers cannot lose an accepted append;
rejected writes leave records/revision unchanged. A crash/partial copy is not
published; a changed source cannot satisfy the old pin; pending contributions
cannot yield complete. A late amendment preserves the original. Retain meaningful
implementation race/adverse tests alongside a finite TLA+ model; model assumptions
do not prove filesystem implementation or genuine peer understanding.

Basis: `src/research_pods/{pod/registry,research/ledger,pod/closure}.py`,
`tests/test_closure*.py`, `tests/test_research_adversarial.py`,
`verification/storage_contracts.py`, `verification/tla/SnapshotPublication.tla`,
`tests/test_registry_read.py`, `tests/test_authored_handoff.py`.

Next: [ADR 005](0005-files-and-processes.md).
