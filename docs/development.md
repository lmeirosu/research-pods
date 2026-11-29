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
| Agent plugins | `python` (`tests/test_agent_plugins.py`, `tests/test_claude_plugin_hooks.py`, `tests/test_claude_directory.py`), `directory-plugins`; maintainer `tools/plugin_bundle.py native` | Skill link containment, manifest/catalog/version agreement, reviewed non-blocking Claude hooks and wrapper behavior, archive identity and restoration; the skills-only Claude directory source; isolated native validation, hook inventories and install |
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

`plugins/research-pods-claude-directory` is the skills-only source for Anthropic's
directory ([publishing](publishing.md#directory-source-skills-only)). It is in
neither archive nor catalog. `python tools/claude_directory.py --write`
regenerates its manifest, copies and profile guidance from `plugins/research-pods`;
its README is authored. The `directory-plugins` check audits the seven files and
that both preserved deliveries still build; `tests/test_claude_directory.py` holds
its adverse fixtures.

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
`dashboard/package.json`, `dashboard/package-lock.json`, both plugin manifests, the
Claude directory manifest and both runtime references; the distribution check requires the normalized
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
any failed, cancelled, skipped or missing job. Branch protection on `main`
requires it, up to date with `main`, for every pull request, including the
administrator's. [repository-settings.json](../verification/repository-settings.json)
separates settings read back from the remote (`observed`, with the date) from the
specification to apply (`desired`); see [repository settings](#repository-settings).

The `security` job scans every commit with Gitleaks (redacted report, no
allowlist), audits `environments/science` and `environments/quality` with
`pip-audit --no-deps` (direct pins only for the quality tools) and runs
`npm audit` on `dashboard/package-lock.json`. Reports are kept as artifacts. A
finding must be reviewed and fixed or explicitly decided, never silently ignored.
Building an artifact publishes nothing; only the separate, manual
[release workflow](#package-index-release) uploads, and only through its guards. Historical evidence keeps its own restoration obligations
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

## Repository settings

The repository is public. `desired` in
[repository-settings.json](../verification/repository-settings.json) is the
specification and `observed` the dated GitHub API readback. As read back on
2026-11-29, all of these are enforced:

- `main` protection: a pull request and an up-to-date `release-checks` status are
  required, administrators included; zero approvals, because the owner is the only
  maintainer; linear history, resolved conversations, no force pushes or deletion.
- The `v*` tag ruleset: a pushed version tag cannot be moved or deleted, with no
  bypass.
- The `testpypi` and `pypi` environments, as in [how a release works](#how-a-release-works).
- Workflow runs from every external contributor's fork wait for approval; Actions
  allow only GitHub-owned actions and the pinned PyPA publisher, pinned by SHA, with
  read-only default workflow permissions.
- Secret scanning with push protection, Dependabot alerts and security updates,
  private vulnerability reporting, and weekly CodeQL default setup for Python and
  JavaScript/TypeScript. Its first analyses found six alerts, all in test code.
  In the readback after the release pull request merged, alerts 1, 2 and 6 are
  fixed by that change and alerts 3, 4 and 5 are dismissed as false positives (a
  made-up canary string written by privacy tests), leaving none open. The six
  alerts remain as historical records.

To change or recreate a setting, edit `desired` in a reviewed pull request, apply
it, read it back through the API and update `observed` with the date. Mark an entry
`applied: true` only when the readback shows it enforced. Before exposing anything
new, review artifacts, logs, issues and pull requests for private material; the
`repository` check enforces the product boundary but does not replace that review.

## Package-index release

Publication of 0.2.1 is authorized: the committed settings record a public
repository and `"package_publication_authorized": true`. It is staged, TestPyPI
first, then PyPI after the TestPyPI files are checked. On 2026-11-29 both steps
completed and were verified, so `pip install "research-pods==0.2.1"` works.
[`tools/release_preflight.py`](../tools/release_preflight.py) still refuses a fork,
a private repository, settings without that authorization, a ref other than the
version tag, and failed or changed evidence.

### Current status

This table is a dated record, updated when a release step is checked; it is not
live state. Ask the index and the run for the current state.

| Item | State |
| --- | --- |
| Release workflow, preflight guard and `package-index` check | In the repository, tested in CI. Exercised for real by the TestPyPI and PyPI runs below |
| `testpypi` and `pypi` environments | Read back on 2026-11-29: required reviewer `lmeirosu` (self-review allowed), admin bypass off, deployment only from tags `v*` |
| `main` protection and the `v*` tag ruleset | Enforced, read back on 2026-11-29. `v0.2.1` points at `3aa21c97270f2599486b247fce078567b08b5f51` |
| Trusted publishers | Both (environments `testpypi` and `pypi`) confirmed by their successful uploads. The owner's index account settings were not inspected |
| TestPyPI `research-pods` 0.2.1 | Uploaded on 2026-11-29 by [run 46212512657](https://github.com/lmeirosu/research-pods/actions/runs/46212512657) after the owner approved the deployment. Checked the same day: the served wheel and sdist match the run's tested files by SHA-256; a fresh TestPyPI-only install ran `--version`, `--help` and one recorded local computation; both files' attestations verified as below. The first attestation check failed only because the earlier instructions here used `--staging` and so looked up provenance on pypi.org; the corrected procedure passed on the same files, which were not changed or uploaded again. The TestPyPI project page was not observed |
| PyPI `research-pods` 0.2.1 | Uploaded on 2026-11-29 by [run 46213225792](https://github.com/lmeirosu/research-pods/actions/runs/46213225792), from the same tag and commit, dispatched after the TestPyPI verification and approved separately by the owner. Checked the same way: served files match that run's tested files by SHA-256 (its own build, so not byte-identical to TestPyPI's), fresh PyPI-only install, `--version`, `--help`, one recorded computation and both attestations. The public [project page](https://pypi.org/project/research-pods/0.2.1/) shows maintainer `lmeirosu`, both README images and provenance for both files |
| GitHub release `v0.2.1` | [Created](https://github.com/lmeirosu/research-pods/releases/tag/v0.2.1) with the marketplace ZIP, the OpenAI directory ZIP, the wheel and sdist PyPI serves and `SHA256SUMS`; the downloaded assets match the verified hashes |
| Anthropic and OpenAI directories | Not submitted |
| GitHub plugin install | Passed on 2026-11-29 from the public repository on both hosts in disposable profiles: add, install, version and source bytes, listing and removal; see [publishing](publishing.md#install-from-github) |

**Keep the environments protected.** PyPI trusts a run because it comes from this
repository's `release.yml` and names the environment; it does not check which
branch or tag ran it. The environments' reviewer and `v*` tag rule are what stop an
edited workflow on another branch from publishing. A run that references a missing
environment creates it without any protection, so if either environment is ever
deleted, remove its publisher until both are recreated as in
`desired.release_environments` and read back.

### How a release works

`.github/workflows/release.yml` runs only when dispatched by hand, from the tag
`v<VERSION>`, with the typed version and an index (`testpypi` or `pypi`):

1. `verify` runs the complete verification workflow, including `release-checks`.
   Its `distribution` job builds the wheel and sdist, installs and exercises them,
   and runs the `package-index` check on those same files: core metadata, the
   [PYPI.md](../PYPI.md) description with absolute `v<VERSION>` links, PyPI's
   renderer and `twine check --strict`.
2. `preflight` refuses:
   - another repository, a fork, a private repository, or committed settings
     without `"private": false` and `"package_publication_authorized": true`;
   - a ref other than `refs/tags/v<VERSION>`, a tag commit outside `main`, or a
     typed version other than `VERSION`;
   - missing, failed, dirty or other-commit reports, and extra, renamed or altered
     files.
3. The publishing job for the chosen index waits in its environment. Only that
   job can request an OIDC token. It has no checkout and builds nothing: it
   re-downloads the run's tested files, checks their SHA-256 against the preflight
   and uploads them with the pinned PyPA action, which also creates attestations.

Each run verifies and uploads its own build. A TestPyPI run and a later PyPI
run upload files with the same names, but byte identity between the two runs is
not guaranteed. Nothing skips or replaces an existing file, and there is no API
token, password or `.pypirc`. To repeat the index checks locally:

```sh
python -m pip install --require-hashes -r environments/release/requirements.txt
python tools/verify_features.py --output NEWDIR --check package-index
```

### Setup order

For a new index, account or environment, keep this order; each step needs the
previous one:

1. **Protected environments (maintainer).** Create `testpypi` and `pypi` as in
   `desired.release_environments`: required reviewer `lmeirosu` with
   `prevent_self_review: false`, `can_admins_bypass: false`, deployment only from
   tags `v*` (`POST /repos/{owner}/{repo}/environments/{env}/deployment-branch-policies`
   with `{"name": "v*", "type": "tag"}`) and no secrets. Read both back into
   `observed`.
2. **Pending publishers (account owner).** Only after that readback, follow
   [the account steps](#pypi-account-and-pending-publishers).
3. **Authorization.** A reviewed pull request keeps `"private": false` and
   `"package_publication_authorized": true` with the version to release.
4. **Release.** Tag that reviewed `main` commit, then run TestPyPI first and PyPI
   after it, as in [releasing a version](#releasing-a-version).

For 0.2.1, all four steps are done (see [current status](#current-status)).

### PyPI account and pending publishers

The PyPI account is the owner's personal account `lmeirosu`; no PyPI
organization is needed. TestPyPI is a separate site with its own account, and its
username may differ (`lmeirosu` may not be available there). The account that
publishes becomes the project owner on that index; that is separate from any
author fields in the package metadata.

Each account needs a verified primary email address and
[two-factor authentication](https://docs.pypi.org/your-account/two-factor-authentication/),
with the recovery codes kept private. Never send a password, token, recovery code
or one-time code to a maintainer, an agent or an issue: no step here needs one.

After step 1 of the [setup order](#setup-order), add one **pending publisher** on each site,
under GitHub:
[pypi.org/manage/account/publishing](https://pypi.org/manage/account/publishing/)
and [test.pypi.org/manage/account/publishing](https://test.pypi.org/manage/account/publishing/).
The **Owner** field is the GitHub account that owns the repository, so it is
`lmeirosu` on both sites, whatever the TestPyPI username is.

| Field | PyPI | TestPyPI |
| --- | --- | --- |
| PyPI Project Name | `research-pods` | `research-pods` |
| Owner (GitHub) | `lmeirosu` | `lmeirosu` |
| Repository name | `research-pods` | `research-pods` |
| Workflow name | `release.yml` (file name only) | `release.yml` |
| Environment name | `pypi` | `testpypi` |

A pending publisher creates the project on its first successful upload and then
becomes a normal publisher. Until then it reserves nothing: if someone else
registers `research-pods` first, it stops working. If the project already exists
under this account, add the publisher on the project's own **Publishing** page
instead.

### Releasing a version

From an up-to-date checkout of the reviewed `main` commit whose `release-checks`
passed:

```sh
REPO=lmeirosu/research-pods
VERSION="$(cat VERSION)"   # for example 0.2.1
COMMIT="$(git rev-parse HEAD)"
git tag -a "v$VERSION" -m "Research Pods $VERSION" "$COMMIT"
git push origin "v$VERSION"   # never move or reuse a pushed tag
gh workflow run release.yml --repo "$REPO" --ref "v$VERSION" \
  -f version="$VERSION" -f target=testpypi
gh run watch --repo "$REPO" "$(gh run list --repo "$REPO" --workflow release.yml \
  --limit 1 --json databaseId --jq '.[0].databaseId')"
```

Approve the `testpypi` deployment in the run's **Review deployments** dialog once
`verify` and `preflight` have passed. Then check what TestPyPI serves, in a fresh
environment, from TestPyPI only and without dependencies (the core runtime has
none):

```sh
PY_VERSION="$VERSION"      # Python form of a prerelease: 0.2.1-rc.1 is 0.2.1rc1
CHECK="$(mktemp -d)/env"
uv venv --python 3.12 "$CHECK"
uv pip install --python "$CHECK/bin/python" --no-config --no-deps \
  --default-index https://test.pypi.org/simple/ "research-pods==$PY_VERSION"
"$CHECK/bin/research-pods" --version    # research-pods <VERSION>
"$CHECK/bin/research-pods" --help
```

Never add PyPI as a second index for this check; mixing indexes invites
dependency confusion. When the TestPyPI result is right, dispatch the same tag
with `-f target=pypi` and approve the `pypi` deployment. That run builds and
verifies its own files.

After each upload, verify what the index you just uploaded to serves, and only that
index. The block below runs as one subshell with `set -euo pipefail`, so the first
failed download, hash, publisher or signature check stops it; it prints
`all files verified` only when every file passed. Run it whole, and set the first
two variables to `https://pypi.org` and `pypi` after the PyPI upload:

```sh
PODS_INDEX=https://test.pypi.org
PODS_RELEASE_ENVIRONMENT=testpypi
PODS_DOWNLOAD_DIR="$(mktemp -d)"
(
  set -euo pipefail
  cd "$PODS_DOWNLOAD_DIR"
  curl -fsS "$PODS_INDEX/pypi/research-pods/$PY_VERSION/json" -o release.json
  python3 - release.json > files.txt <<'PY'
import json, sys
files = json.load(open(sys.argv[1]))["urls"]
assert sorted(f["packagetype"] for f in files) == ["bdist_wheel", "sdist"], files
for f in files:
    print(f["url"], f["filename"], f["digests"]["sha256"])
PY
  cat files.txt
  while read -r url name sha; do
    curl -fsS "$url" -o "$name"
    echo "$sha  $name" | shasum -a 256 -c -
    curl -fsS "$PODS_INDEX/integrity/research-pods/$PY_VERSION/$name/provenance" \
      -o "$name.provenance.json"
    python3 - "$name.provenance.json" "$PODS_RELEASE_ENVIRONMENT" <<'PY'
import json, sys
bundles = json.load(open(sys.argv[1]))["attestation_bundles"]
expected = {"kind": "GitHub", "repository": "lmeirosu/research-pods",
            "workflow": "release.yml", "environment": sys.argv[2]}
publishers = [b["publisher"] for b in bundles]
assert publishers and all(p == expected for p in publishers), publishers
PY
    uvx --from pypi-attestations==0.0.30 pypi-attestations verify pypi \
      --repository https://github.com/lmeirosu/research-pods \
      --provenance-file "$name.provenance.json" "$name" < /dev/null
  done < files.txt
  echo "all files verified"
)
```

Compare the two hashes it lists with the `wheel_sha256` and `sdist_sha256` the
run's `preflight` printed.

What each step checks:

- `shasum` ties each downloaded file to the hash the index lists.
- The Python assertion requires every attestation's publisher, as recorded by the
  index, to be exactly this repository, `release.yml` and the expected environment.
- `pypi-attestations verify pypi` first requires the publisher's repository to be
  the `--repository` given. It then checks each signature with production Sigstore
  trust against the local file's bytes and a policy built from that publisher: a
  GitHub Actions certificate from that repository whose workflow file is
  `release.yml`. The environment is not part of that signature policy; it rests on
  the index's publisher record checked by the assertion.

Use the same block for both indexes and never add `--staging`. In
`pypi-attestations` 0.0.30, `--staging` does not mean TestPyPI: it switches to
Sigstore's staging trust root, while TestPyPI attestations are signed with the
production one. Without `--provenance-file`, the tool always downloads provenance
from pypi.org, so before the PyPI upload a TestPyPI file fails with
`Provenance for file "…" was not found` even though TestPyPI serves it. A pass
says where and how these exact bytes were built and uploaded; it does not say that
the code was reviewed or that any result is scientifically sound.

Then:

- In a browser, you can also check that the project page lists the owner's account
  (`lmeirosu` on PyPI) and that the publisher on the project's **Publishing** page
  is now a normal one. Automated requests may get a browser challenge there; the
  block above does not depend on the page.
- Record the run, the hashes and the readbacks with the release, and update
  [current status](#current-status). The README and user guide install the runtime
  from PyPI after the plugin; change their version only together with `VERSION`.

### When a release fails

| Symptom | Cause and fix |
| --- | --- |
| `Release refused: …` in `preflight` | A publication condition does not hold: fork or private repository, settings not authorized, wrong ref, typed version, tag outside `main`, or failed or changed evidence. Fix the cause; never edit the guard |
| `invalid-publisher` from the index | No matching publisher. Owner, repository, `release.yml` and the environment name must match the table exactly, on the index being targeted |
| Token exchange names another environment | The publisher's environment differs from the job's (`pypi` or `testpypi`) |
| Action is not allowed, or must be pinned | The allowlist must contain the exact SHA used in `release.yml`; update both together |
| No approval prompt appears | The environment is missing or unprotected; a run that references a missing environment creates one without rules. Stop, apply the reviewer and tag rule, and remove any publisher registered too early until then |
| `Provenance for file "…" was not found` when verifying a TestPyPI file | The tool looked on pypi.org, its fixed default. Fetch the provenance from TestPyPI's Integrity API and pass `--provenance-file`, as in [releasing a version](#releasing-a-version); `--staging` does not fix it |
| `File already exists` or `400` on upload | That version, or one of its files, is already on the index. A file name can never be reused, even after deletion, and nothing here skips existing files. After a partial upload, do not rerun: it would build different bytes. Decide deliberately, normally by releasing a new patch version |

References: [PyPI trusted publishers](https://docs.pypi.org/trusted-publishers/) ·
[creating a project with a pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) ·
[security model](https://docs.pypi.org/trusted-publishers/security-model/) ·
[troubleshooting](https://docs.pypi.org/trusted-publishers/troubleshooting/) ·
[consuming attestations](https://docs.pypi.org/attestations/consuming-attestations/) ·
[GitHub environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) ·
[PyPA publishing guide](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/)
