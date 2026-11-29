# Security

Research Pods is a local tool: an installed runtime, a read-only loopback viewer, a
tracked command runner and agent plugins for Codex and Claude Code. This page says
which version is supported, how to report a vulnerability, what a report should and
should not contain, and where the product's security boundaries are.

**Status.** The repository is public. On 29 November 2026 version 0.2.1 was
published through the guarded
[package-index release](docs/development.md#package-index-release), TestPyPI first
and PyPI after it, and both uploads were verified; the dated
[release status](docs/development.md#current-status) is the current record.
Releases are dispatched by hand from a protected `v*` tag and need the owner's
approval in a protected environment.

## Supported versions

| Version | Supported |
| --- | --- |
| `main` and the current development version (`VERSION`, now 0.2.1) | Yes. Fixes are made on `main`. |
| Earlier versions and prereleases | No. Upgrade to the current version; no backports are promised. |

Check your installed version with `research-pods --version`.

## Report a vulnerability

Do not open a public issue, pull request or discussion with exploit details,
credentials or sensitive data.

Use GitHub's private vulnerability reporting, which is enabled for this repository:
**Security → Report a vulnerability**
([new security advisory](https://github.com/lmeirosu/research-pods/security/advisories/new)).
The report is visible only to you and the repository maintainers. If the form does not appear for
you, open a short issue asking for a private contact and leave out every detail.
There is no security mailing address.

No response time, fix date or disclosure timeline is guaranteed; reports are handled
on a best-effort basis.

### What to include

- the version (`research-pods --version`) or commit, your operating system, Python
  version and, if relevant, the Codex or Claude Code version;
- a minimal reproduction using synthetic or public data;
- what happened, what you expected, and the impact you observed (for example,
  which file, credential or process was exposed or reached).

### What to leave out

Remove or replace the following before you send a report, even a private one:

- a viewer URL, launch token or the pod's private runtime files (`.pod/`, including
  `dashboard.json`);
- unreviewed task logs, the raw diagnostics that local verification keeps in
  `*-private/` directories, and dashboard logs;
- API keys, host login tokens, SSH keys and `.env` files;
- unpublished research data, personal or participant data, and model session
  transcripts.

If the impact can only be shown with sensitive content, describe it and wait for a
private channel to be agreed.

## Security boundaries

**Viewer.** The viewer binds to `127.0.0.1` and requires a per-launch credential,
which rotates on every restart. It is a read-only observer of registered records and
outputs. It cannot start, stop or instruct agents; its only state-changing request
(`POST /api/shutdown`) shuts the viewer down. The launch URL (from
`research-pods dashboard url`) carries the credential, and the pod's `.pod/`
directory stores it in `dashboard.json`. Anyone holding either can read the pod's
records, event history and registered outputs through the viewer API while it runs.
Treat both as credentials, and do not expose the viewer through a tunnel, a reverse
proxy or a shared machine account.

**Runner.** `research-pods dashboard run` and `research-pods harness run` execute
the command or task you authorize with your own user permissions. A run's
`runs/ID/runner.log` is the program's real output, so configure tasks not to print
secrets. Harness file confinement checks only declared local files; it is not an
operating-system sandbox. Review commands and third-party code before running
them. Neither a skill, a harness nor a manifest grants authority to access data,
execute code or spend money.

**Agent plugins.** The plugins add a skill to both hosts and, for Claude Code only,
non-blocking hooks that run the bundled wrapper. The wrapper exits immediately unless
the session was started with `RESEARCH_PODS_POD`. Codex loads no hook from this
plugin. Hosts keep their own permissions, logins, network access and costs. The
Research Pods runtime makes no model calls and needs no API key.

**Data.** Records, registered outputs and task logs stay in the pod directory you
chose, and may contain sensitive research content. Hashes record identity; they do
not remove content. Share only reviewed, selected artifacts, not a whole pod. See
[observer access and privacy](docs/observer.md#local-access-and-sharing).

**Verification output.** Local checks write to `.verification/`, which Git ignores.
When the `runtime` or `integration-browser` check fails under
`tools/verify_features.py`, it keeps raw stderr and the viewer log in an owner-only
`<report-stem>-private/` directory. These files are unredacted, and file
permissions do not protect them once copied. CI uploads verification reports and
logs as workflow artifacts but excludes every `*-private/` directory; see
[development](docs/development.md#ci-artifacts).

## What the checks cover

CI scans the full Git history with Gitleaks, audits the pinned Python recipes and the
dashboard lockfile for known advisories, and audits the workflow with zizmor.
On GitHub, secret scanning with push protection, Dependabot alerts and CodeQL default
setup are enabled. Boundary tests and bounded formal models cover named cases. None of
this establishes complete security, and none of it replaces a manual privacy review
before sharing. The repository settings read back from GitHub, with their date, are
recorded in [repository-settings.json](verification/repository-settings.json).
