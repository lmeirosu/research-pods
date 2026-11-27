# Architecture and vocabulary

| Owner | Responsibility |
| --- | --- |
| `research_pods.pod.registry` | Transactional coordination records, run lifecycle, registered artifacts and history |
| `pod.closure`, `pod.runner`, `pod.recovery` | Stable selected-work publication, tracked process execution, initialization and recovery |
| `research.{ledger,lineage,audits,memory,reading,validation}` | Attributed questions/judgments and their evidence dependencies; no job launch |
| `harness` | Immutable specifications, pinned inputs, fresh checks, impact assessment and run binding |
| `science` | Three optional numerical adapters; task design remains external |
| `observer.codex`, `observer.claude`, `observer.hosts`, `web.server` | Codex observation, opted-in Claude Code hook receipts, provider routing and local HTTP/UI adapters |
| `cli` and package resources | Grouped commands, minimal templates/version and built viewer resources |
| `plugins/research-pods` | Claude Code and Codex manifests, the portable research-pod skill and a Claude-only opt-in hook wrapper that calls the installed runtime; no runtime code |

Harness execution calls the pod runner, not CLI or web code. Research reads
registered evidence through the pod's bounded read API. The local entity store and
append-only research ledger retain distinct concurrency contracts. No message bus,
repository interface per record, dependency-injection container or second runtime
is required. Keep the copied harness worker self-contained where its checked-byte
execution contract requires it.

## Dependency direction

`pod` and `science` import no other product domain. `research`, `harness` and
`observer` may depend on `pod` only; `web` may use any domain except `cli` and
`science`; `cli` composes them all. NumPy, pandas, SciPy and scikit-learn are
imported only inside `science` and its CLI adapter, so core use needs none of them.
No runtime module imports checkout `tools/` or changes `sys.path` at import time.
`tools/verify_repository.py` enforces these rules from real import facts.

Within `research`, only `ledger` composes the feature modules (`lineage`,
`audits`, `memory`, `reading`); they share pure validators from
`research.validation` and never import `ledger`. The two read orchestrations,
`ledger.audit_brief` and `ledger.memory_query`, open the pod directory once. Read
access to registered evidence goes through `pod.registry.read_evidence_records`,
which never creates the database or writes records (SQLite may add its own WAL
sidecars). Strict JSON hooks live in `research_pods._json`.
`tests/test_research_dependencies.py` and `tests/test_registry_read.py` pin these
boundaries; research and registry identifier policies remain deliberately distinct.

## Shared vocabulary

A **pod** is the owning project's work boundary. A **question snapshot** is an
immutable direction record; a **choice** is an attributed selection, not authority
to execute. A **harness revision** fixes declared executable inputs/checks; a
**run** is one process attempt. An **artifact** is a registered file; a **source
link** associates a pinned basis with a question. A **finding** records claim,
rival and limits. An **audit** inspects a bounded claim; a **work snapshot** copies
selected artifacts and declared contributions. A **runtime observation** reports
activity with source and freshness.

These meanings are not interchangeable. Operational completion, sealed bytes,
check passage and scientific acceptance are different states. Hashes identify
bytes; they do not establish comprehension, independence or preregistration.
Keep supported schema-v1 meanings, ID bounds and existing public harness/science
interfaces through module refactoring. Internal helper imports are not a promise
to maintain a duplicate legacy implementation.

## Product boundary

The installed application discovers its resources through the package. Research
projects own tasks, datasets, measurements and output attempts. In the maintainer
workspace the nested Git repository sits beside archive, supporting docs, handovers
and installed environments; ordinary product use must not read those siblings.
Versioned dependency recipes and essential example source/licence files remain
part of the product. Legacy source commands delegate to the packaged runtime.

The runtime retains POSIX descriptor/process protections. List Linux/macOS and
Python support only as verified; a platform-neutral wheel tag alone does not
establish native Windows operation. No OS sandbox or autonomous research authority
is provided.

## Architecture decisions

The eight ADRs record alternatives, consequences and validation contracts:

1. [Product boundary](../adrs/0001-product-boundary.md)
2. [State and authority](../adrs/0002-state-and-authority.md)
3. [Scientific revisions](../adrs/0003-scientific-revisions.md)
4. [Persistence and publication](../adrs/0004-persistence-and-publication.md)
5. [Files and processes](../adrs/0005-files-and-processes.md)
6. [Scientific contracts](../adrs/0006-scientific-contracts.md)
7. [Verification and preservation](../adrs/0007-verification-and-preservation.md)
8. [Host integration](../adrs/0008-host-integration.md)

ADRs 1–7 were accepted for 0.2.0-rc.1 and ADR 8 for 0.2.0; a later change supersedes a decision rather than rewriting it.

See [developer verification](development.md) for distribution and protocol checks,
[records](records.md) for ledger/publication behavior, and
[observer](observer.md) for Codex, Claude Code and local access boundaries.
