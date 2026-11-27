# ADR 001 — Product and installed distribution

Status: **accepted**.

**Context.** A local application must work without the maintainer's checkout,
private research packets or adjacent supporting directories. Duplicated narrative
surfaces and stored session transcripts are not runtime dependencies.

**Decision.** Make the nested repository the product boundary. Package maintained
runtime code and required UI/templates/resources; keep necessary developer docs,
scientific contracts, licences and compact examples. Store research, archived
originals, session handovers and installed environments in sibling directories
within the parent workspace. Keep one maintained documentation surface. Use the approved `pod`,
`research`, `harness`, `science`, `observer` and `web` package layout, a grouped
`research-pods` CLI and legacy source wrappers. Installed behavior is tested from outside the source checkout.

**Alternatives.** Retaining checkout-only execution is simpler but misses the
requested installed-product goal. Looking up sibling tools/data after installation
would make the product depend on a maintainer's layout. Replacing the packaging
stack or adding a plugin platform is unnecessary.

**Consequences.** Runtime imports and resource discovery need an explicit package
boundary; thin compatibility shims may preserve existing commands during migration.
A fresh product repository contains only audited product files; preserved originals
and the previous repository remain separate. Copying files grants no publication authority.
Environment recipes remain product inputs even though local installations move out.

**Validation contract.** From outside the checkout, install the built artifact into
a fresh environment and exercise documented CLI, server/resources, harness and
optional science boundaries. Core use must succeed without science libraries or
the workspace parent. Check included notices and resources, source-distribution
restoration and baseline byte preservation. Only those receipts establish the new
distribution claim.

Basis: `pyproject.toml`, `MANIFEST.in`, `src/research_pods/harness/execution.py`,
`src/research_pods/pod/`, `dashboard/build.mjs`, `tools/source_manifest.py`.
Executable contracts: `tools/verify_distribution.py` with
`verification/installed_probe.py` (installed wheel and sdist-rebuilt wheel outside
the checkout); `verification/repository.zig` (retired/private surfaces, runtime
dependency direction and version agreement).

Next: [ADR 002](0002-state-and-authority.md).
