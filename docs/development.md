# Develop and verify

Work from the product Git root. Keep research attempts, private handovers and local
environments outside the checkout. Read the small agent instructions and only the
contracts affected by the change. Runtime modules must be import-safe: no argument
parsing, storage creation, observer launch or import-path mutation on import.

## Local checks

```sh
python3 -m venv /absolute/workspace/environments/pods-dev
. /absolute/workspace/environments/pods-dev/bin/activate
python -m pip install -e . -r environments/quality/requirements.txt
python tools/verify_features.py
```

The default profile is a bounded core check. `--list` shows features,
`--feature ID` selects a feature's evidence and `--check NAME` runs one named
check (repeatable). Each run writes a new `.verification/` directory, or the
`--output` you give, with logs, a source fingerprint taken before and after, and
`report.json`. A missing tool is `blocked`, an unselected check `not_run`; neither
counts as passed. Install dashboard dependencies with `npm --prefix dashboard ci`
and Chromium with `node dashboard/node_modules/playwright/cli.js install chromium`
for browser checks. The optional science environment is described in
[science.md](science.md).

For changed behavior update `verification/features.json`, then regenerate the
[feature map](feature-map.md) and source inventory:

```sh
python tools/verify_features.py --write-map
python tools/source_manifest.py --write
```

`python tools/verify_features.py --profile release` runs every defined check; CI
runs the same checks split across jobs. Only an unrestricted release profile sets
`release_ready`. Keep outputs in a new `.verification/` descendant or an external
evidence directory.

## Changes and compatibility

Keep scientific meaning separate from packaging or formatting. Preserve persisted
schema meaning, original pins/receipts, invalid-state handling and current public
harness/science interfaces. Add a deterministic reproduction for a concrete defect
before repairing it. A package move must not conceal the failure or silently
broaden a claim. Legacy `tools/pod_*.py` wrappers only delegate to the package.

Use concise Python with useful boundary types and named phases. Keep docstrings that
state public behavior and limitations. At most seven ordinary code comments exist
across maintained Python, at most two in the runtime; shebangs, encodings, tool
directives and legal notices do not count. Do not hide comments in strings or edit
frozen research code to satisfy the count.

## Verification layers

| Layer | Command or check | Establishes within scope |
| --- | --- | --- |
| Core behavior and adverse tests | `python`, `storage-contracts`, `runtime`, `research-runtime`, workflow replays | Schema/ID contracts, rejection/rollback, runner identity, lifecycle, confinement, failure paths |
| Optional science | `science`, `inquiry-workflow` | Unit/split/missingness contracts, independent controls, warnings; core runs without these libraries |
| Browser and bundle | `frontend`, `bundle`, `formal`, `browser`, `integration-browser`, `research-browser` | Viewer interactions, freshness/cancellation, bundle parity and third-party notices |
| Installed artifacts | `distribution`, `package-index` | Wheel and sdist-rebuilt wheel contents, version and real workflows outside the checkout; for the same tested files, index metadata, pinned description links, PyPI rendering and `twine check --strict`, without upload |
| Agent plugins | `python` (`tests/test_agent_plugins.py`, `tests/test_claude_plugin_hooks.py`); maintainer `tools/plugin_bundle.py native` | Skill link containment, manifest/catalog/version agreement, reviewed non-blocking Claude hooks and wrapper behavior, archive identity and restoration; isolated native validation, hook inventories and install |
| Finite protocol models | `tla-verifier`, `tla` | Two TLC models with mutation controls; see [verification/tla](../verification/tla/README.md) |
| Repository contracts | `ruff`, `ruff-format`, `repository`, `workflow-security`, `links`, `manifest` | Python lint/format; Zig-enforced boundaries; workflow audit; links and inventory |
| Secrets and dependencies (CI `security` job) | Gitleaks 8.30.1, pip-audit 2.10.1, `npm audit` | No detected secret in the full Git history; no known advisory for the pinned recipes or the dashboard lockfile at scan time |

When `runtime` fails with `--output` (as under `verify_features.py`),
`tools/verify_runtime.py` keeps failed command stderr and the viewer log in an
owner-only `<report-stem>-private/` directory beside the report. If copying fails,
the original workspace is retained and its recovery path is reported. Startup
errors omit raw logs and credential metadata; launch metadata is not copied.
The preserved logs are unredacted diagnostic evidence, not a root-cause finding.
They stay on the machine that ran the check: CI artifact uploads exclude every
`*-private/` directory (see [CI artifacts](#ci-artifacts)).

Use real subprocesses and inspect their saved outputs where that is the contract;
do not replace a working pipeline test with a canned success record. Keep
known-invalid controls as well as positive examples. Passing a smaller chosen
profile is not a full release result.

### Repository linter

`python tools/verify_repository.py` needs Zig 0.17.1 (`ZIG` or `--zig`). It
checks formatting and unit tests of `verification/repository.zig`, compiles it,
proves every adverse fixture in `verification/test_repository_lint.py` is
rejected, then lints the real tree. `tools/repository_facts.py` only extracts facts:
the Git file inventory, Python `tokenize` comments, `ast` imports and import-time
`sys.path` use, host-specific absolute paths and version strings. The Zig program
owns the rules: no retired or private surfaces in the product, exactly the
maintained guides, reviewed brand assets and ADRs, only the reviewed plugin
catalogs, manifests, skill files and the Claude hook file and wrapper (no other hooks, MCP servers, executables
or project host settings without a reviewed rule change), runtime dependency direction (`research`, `harness`
and `observer` depend only on `pod`; `pod` and `science` on nothing else; scientific
libraries only in `science`), version agreement and the comment budget. Ruff is the
Python parser and style checker; neither tool assesses scientific validity.

### Documentation and artwork

Human guides start at [docs/index.md](index.md): the
[user guide](user-guide.md) and [troubleshooting](troubleshooting.md) are for
people using Research Pods, while the other guides are focused references. Their
statements must follow the commands, templates and contracts they describe. The
linter admits exactly these guides; a new guide needs a reviewed rule change.

[docs/assets](assets/README.md) holds the original bee artwork, one real
dashboard recording and their record of meaning, alt text, provenance and SHA-256
hashes. The artwork is illustrative branding, not a screenshot, telemetry or
research evidence; the recording shows the actual viewer, not evidence that
research improved. The linter admits exactly these files; any other image,
renderer or file there is rejected. Do not edit the bytes: a replacement is a new reviewed asset,
recorded with its own hash and source-inventory entry.

### Agent plugins

`plugins/research-pods` is the one plugin root for Claude Code and Codex; the
repository root holds both host catalogs, and `.agents/skills/research-pod` links
the same skill for Codex sessions in this checkout. Every skill link must stay
inside the skill directory. The Claude manifest names its own hook file,
`hooks/claude-hooks.json`; there is no `hooks/hooks.json`, which both hosts load by
default, and the Codex manifest declares no hooks. Bundle checks accept only the
reviewed plugin files and require each hook to run the bundled wrapper through
`/bin/sh` with a short timeout, no matcher, `async` only for tool events and no
`onFailure` or other unreviewed field. `python tools/plugin_bundle.py build --output NEWDIR`
writes a deterministic archive of the catalogs and plugin root, byte-identical to
`MANIFEST.json`, with its hashes. `verify ARCHIVE` refuses any other bytes before
extracting them, then restores and checks the copy. `native ARCHIVE --output NEWDIR`
applies the same identity check before running either host: strict
`claude plugin validate` on the checkout and restored copy, then install, listing,
Claude's skill and hook inventory, Codex `hooks/list` (no hook from this plugin),
Codex skill discovery and removal in isolated Claude and Codex homes. It runs no
hook and no session. It exits 2
when either CLI is missing, makes no model call and is not part of CI.

### Protocol models

`verification/tla/verify.py` runs two finite TLC models with the pinned
`tla2tools.jar` (set `TLA2TOOLS_JAR` and `TLC_JAVA`); `--check tla` reports unset
tool locations as blocked. A wrong jar hash, incomplete search or missing expected
counterexample fails. The models do not
prove Python, filesystem or liveness behavior; their README maps each obligation
to implementation tests.

## Versions, build and release

`VERSION` is the single version source. Packaging reads it, and the repository
linter requires the same string in `src/research_pods/resources/VERSION`,
`dashboard/package.json`, `dashboard/package-lock.json`, both plugin manifests and
the skill's runtime reference; the distribution check requires the normalized
Python version (for example `0.2.0-rc.1` as `0.2.0rc1`) in wheel metadata and from
the installed `research-pods --version`. Change all copies together.

Versions follow semantic versioning. While the major version is 0, an
incompatible change to a supported command, record schema or API increments the
minor version and a compatible fix increments the patch; a later stable major
version signals incompatible changes. A prerelease such as `0.2.0-rc.1` is a
validation candidate, not a stable release. Tag only a reviewed commit whose
checks passed, keep the hashes of the artifacts actually tested, and never move or
replace an existing tag or artifact. Nothing publishes automatically; publication
needs an explicit owner decision.

The wheel contains only `research_pods` code and resources; the sdist adds tests,
docs, examples and verification sources listed in `MANIFEST.in`, which names each
brand media file exactly so the README and guides render from an unpacked sdist. Run
`python tools/verify_distribution.py --sdist --output NEWDIR` (add
`--no-isolation` offline when setuptools is installed). It rejects untracked,
cached or private files in either artifact and the brand artwork in the wheel,
requires every brand asset in the sdist with the bytes its `MANIFEST.json` lists,
installs into a fresh environment, runs `verification/installed_probe.py` from an
unrelated directory, then repeats with a wheel rebuilt from the sdist and records
each artifact's hash.

CI in `.github/workflows/verify.yml` is read-only and uses SHA-pinned GitHub actions
and checksum-verified Zig, TLC and Gitleaks. The `release-checks` aggregate fails on
any failed, cancelled, skipped or missing job. It is the intended required status
check, but branch protection is unavailable for this private repository on its
current GitHub plan, so GitHub does not enforce it; reviewers must confirm it
passed. [repository-settings.json](../verification/repository-settings.json)
separates settings read back from the remote (`observed`, with the date) from
desired ones and from those reserved for a public launch.

The `security` job scans every commit with Gitleaks (redacted report, no
allowlist), audits `environments/science` and `environments/quality` with
`pip-audit --no-deps` (direct pins only for the quality tools) and runs
`npm audit` on `dashboard/package-lock.json`. Reports are kept as artifacts. A
finding must be reviewed and fixed or explicitly decided, never silently ignored.
Preparing an artifact does not authorize package publication or a visibility
change; the separate, manual [release workflow](#package-index-release) refuses to
publish while the repository is private. Historical evidence keeps its own restoration obligations
outside product CI. Engineering checks do not establish better science, complete
security or valid interpretations.

### CI artifacts

Every job uploads its verification output with `if: always()`, so a failed run
keeps its evidence. Artifacts are kept for 14 days. Anyone who can read the
repository can download them; for a public repository that means everyone. A
downloaded archive does not keep the runner's file permissions.

The uploads contain each check's `report.json` and log, browser screenshots, the
copied research workflow evidence (`*-evidence/`), the redacted Gitleaks report,
the dependency audit reports, and, from `distribution`, the tested wheel and sdist.
Every upload path ends with `!.verification/**/*-private/**`, so the unredacted
`<report-stem>-private/` diagnostics described above are never uploaded; reproduce
a failure locally to read them. The exclusion matches by path: a symlink to such a
directory under another name, or a file whose own name ends in `-private`, is
treated differently, and no check creates either. Check logs are kept as
evidence. Rarely, a failure message can include a viewer launch token, which only
works against a loopback viewer on the discarded runner. Review an artifact before
passing it on.

## Public-launch checklist

The repository is private and no visibility change is authorized
(`visibility_change_authorized: false` in
[repository-settings.json](../verification/repository-settings.json)). Use this
list only after the owner explicitly decides to make it public. Publishing a
package is a separate decision; see [package-index release](#package-index-release).

Before changing visibility:

1. Confirm that `release-checks` passed on the `main` commit to be exposed, and that
   the full-history Gitleaks scan in that run found nothing.
2. Review retained artifacts and workflow logs from before the diagnostic exclusion.
   Remove sensitive or unreviewed private material before publication; keep reviewed,
   nonsensitive evidence and record the review's scope and findings. Making the
   repository public also exposes existing issues, pull requests and their history;
   review those for private material too.
3. Check that tracked files contain no handovers, research data, credentials or
   session material. The `repository` check enforces the product boundary but does
   not replace this review.

After changing visibility, apply and then read back each setting:

1. Protect `main` as in `desired.main_protection`, requiring the `release-checks`
   status check.
2. Add the tag ruleset in `desired.release_tag_ruleset`, so published `v*` tags
   cannot be moved or deleted.
3. Apply everything in `after_owner_authorizes_public`: approval for workflow runs
   from all external contributors' forks, secret scanning with push protection,
   private vulnerability reporting, and CodeQL default setup for Python and
   JavaScript/TypeScript.
4. Update [SECURITY.md](../SECURITY.md) so that it names private vulnerability
   reporting as the active route, and check that the form appears.
5. Re-read every setting through the GitHub API and update `observed`, with the
   date. Mark an entry `applied: true` only when the readback shows it enforced.

## Package-index release

Nothing has been published, no publisher is registered, and no release may run
while the repository is private. A free name on PyPI is not a reservation: a
pending publisher reserves nothing until its first successful upload, and someone
else can register the name first.

**What is published.** The package description is [PYPI.md](../PYPI.md), not the
README: a short summary whose links and image are absolute and pinned to the
`v<VERSION>` tag, because relative README links break on the index. The
`package-index` check (in the CI `distribution` job) reads only the wheel and sdist
that the `distribution` check built and exercised. It requires their recorded
SHA-256, the expected core metadata and pinned links that name existing files and
headings, then renders the description with PyPI's renderer and runs
`twine check --strict`. Its tools are hash-locked in
`environments/release/requirements.txt`. Locally:

```sh
python -m pip install --require-hashes -r environments/release/requirements.txt
python tools/verify_features.py --output NEWDIR --check package-index
```

**How a release runs.** `.github/workflows/release.yml` starts only by manual
dispatch, with the exact version and `testpypi` or `pypi`. It calls the complete
verification workflow, including `release-checks`. `tools/release_preflight.py`
then refuses another repository, a fork, a private or non-public repository,
committed settings without `"private": false` and
`"package_publication_authorized": true`, a ref other than `refs/tags/v<VERSION>`,
a tag commit outside `main`, a typed version other than `VERSION`, and failed,
missing, dirty or other-commit evidence. It also refuses extra, renamed or altered
artifacts. Only the publishing job for the chosen index gets `id-token: write`,
inside the `testpypi` or `pypi` environment. That job has no checkout and no build:
it downloads the same tested artifact, checks both files against the preflight's
SHA-256 and uploads them with the SHA-pinned `pypa/gh-action-pypi-publish`, which
also creates attestations. Existing files are never skipped or replaced: a rerun
after a partial upload fails on the file already present and needs a deliberate
owner decision. A published version can never be uploaded again.

**Owner prerequisites, in order.** Each is a separate, explicit decision; nothing
here has been applied.

1. Decide on publication after the [public launch](#public-launch-checklist).
   Commit `"package_publication_authorized": true` and `"private": false` in
   `repository-settings.json` through a reviewed pull request, together with the
   version change.
2. Allow exactly the publisher action listed in
   `desired.selected_actions.patterns_allowed`, and change that entry and the
   workflow pin together.
3. Create the `testpypi` and `pypi` environments as in
   `desired.release_environments`: custom deployment tags `v*`, the owner as
   required reviewer, no secrets. Environment protection is unavailable for
   private repositories on the current plan.
4. Apply the `v*` tag ruleset, so release tags cannot be moved.
5. On test.pypi.org and pypi.org, with separate accounts and 2FA, add a pending
   GitHub publisher for each index:

   | Field | TestPyPI | PyPI |
   | --- | --- | --- |
   | PyPI project name | `research-pods` | `research-pods` |
   | Owner | `lmeirosu` | `lmeirosu` |
   | Repository name | `research-pods` | `research-pods` |
   | Workflow name | `release.yml` | `release.yml` |
   | Environment name | `testpypi` | `pypi` |

6. Tag the reviewed `main` commit `v<VERSION>`, dispatch with `testpypi`, and
   inspect the TestPyPI page and an install from it. Then dispatch with `pypi`
   and approve the environment.
7. Read the settings back and record them in `observed`. Update the install
   instructions, which still say there is no package-index release.
