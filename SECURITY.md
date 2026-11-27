# Security

The repository is private. If GitHub shows a private vulnerability report form at
[security advisories](https://github.com/lmeirosu/research-pods/security/advisories/new),
use it; it may not be available for this repository. Otherwise contact the
maintainer through an existing private channel. Do not put exploit details or
sensitive data in an issue. Include
the version/commit, minimal reproduction and observed impact. No response-time
guarantee is offered. Fixes target the current development version; no historical
backport policy is promised.

The viewer binds to loopback and requires a launch credential. It is a read-only
observer, not remote agent control. Treat its URL and private runtime directory as
credentials; do not expose them through a public tunnel or shared interface.
Registered outputs and task logs may contain sensitive research content.

The tracked runner executes authorized code with your user permissions. File
confinement is not an OS sandbox. Review commands and third-party code; neither a
skill nor a manifest grants data-access, execution or spending authority.

Share only reviewed selected artifacts. See [observer access and privacy](docs/observer.md).
CI scans the full Git history with Gitleaks and audits the pinned Python recipes
and dashboard lockfile for known vulnerabilities. These scans, boundary tests and
bounded formal checks cover named cases, not complete security, and do not
replace a manual privacy review before sharing.
