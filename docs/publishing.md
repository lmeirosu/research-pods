# Publish the package and agent plugins

This guide is for the owner. It puts the release targets in order: the
`research-pods` runtime on PyPI, the plugin installed from GitHub (straight from
the repository or from archives attached to a GitHub release), Anthropic's
plugin directory and OpenAI's plugin directory.

The preparation is in the repository: listing metadata, the icon, these guides,
the archive builder and its checks, and the PyPI release workflow and its guards.
The repository is public and its release gates are enforced (read back on
2026-11-29; see [repository settings](development.md#repository-settings)).
Status on 2026-11-29 (a dated record; see
[current status](development.md#current-status)): 0.2.1 is on TestPyPI and PyPI,
both verified, and the
[v0.2.1 GitHub release](https://github.com/lmeirosu/research-pods/releases/tag/v0.2.1)
carries the plugin archives, the wheel and sdist PyPI serves, and `SHA256SUMS`.
The plugin installs from the GitHub marketplace. The Anthropic and OpenAI directory
submissions have not been made. A draft validation of `plugins/research-pods` in
Anthropic's portal was blocked on 2026-11-29
([what it found](#what-the-portal-found-for-021)); the skills-only
[directory source](#directory-source-skills-only) answers it and has not yet been
validated there. Steps that only the owner can take are marked **Owner**.

**Two orders.** A *reader* installs the plugin first and the runtime second, as in
the [README](../README.md#get-started). The *maintainer* publishes in the opposite
direction: the runtime must be installable before any listing sends people to the
plugin, because the plugin drives the separately installed `research-pods`
command. The order below is the maintainer's.

Nothing is automatic. A public repository lists the plugin nowhere, owning the
PyPI name publishes no plugin, and a listing in one directory does not create one
in the other.

## Targets at a glance

| Target | What users get | Artifact | Who acts | Review |
| --- | --- | --- | --- | --- |
| PyPI | The runtime (`pip install research-pods`) | Wheel and sdist built and checked by `release.yml` | Owner + release workflow | Release gates only |
| GitHub: repository marketplace | Plugin added with `claude plugin` / `codex plugin` from `lmeirosu/research-pods` | The public repository | Nobody | None |
| GitHub: release archives | Plugin archives to download and verify, attached to the `v<VERSION>` release | Marketplace ZIP and directory ZIP from `tools/plugin_bundle.py` | Maintainer | None |
| Anthropic directory | Listing on claude.ai; reaches Claude Code as a synced plugin | Skills-only `plugins/research-pods-claude-directory` folder at a recorded commit | **Owner** in the developer portal | Automated validation and scan, human review of a new listing |
| OpenAI directory | Listing in the ChatGPT/Codex plugin directory, marked Desktop only | Directory upload ZIP | **Owner** in the OpenAI Platform portal | Automated checks and review |

## Order

1. **Done: public repository with enforced gates.** Branch protection, the `v*`
   tag ruleset, the protected `testpypi` and `pypi` environments and the security
   settings were applied and read back on 2026-11-29; both trusted publishers
   are confirmed by their first uploads.
2. **Merge the authorization pull request**, then tag `v<VERSION>` on that `main`
   commit (done for 0.2.1).
3. **Publish the runtime: TestPyPI, check it, then PyPI**, through the gates in
   [package-index release](development.md#package-index-release) (done and
   verified for 0.2.1).
4. **Check the GitHub installs** below on clean host profiles, and attach the
   verified plugin archives to the same GitHub release (both done for 0.2.1).
5. **Submit to Anthropic's directory and to OpenAI's directory.** They are
   independent; either can go first. Not yet done for 0.2.1.

### PyPI summary

All steps and gates are in
[package-index release](development.md#package-index-release). The pending
publisher fields the owner enters on pypi.org (and test.pypi.org) are:

| Field | Value |
| --- | --- |
| PyPI project name | `research-pods` |
| Owner | `lmeirosu` |
| Repository name | `research-pods` |
| Workflow name | `release.yml` |
| Environment name | `pypi` (TestPyPI: `testpypi`) |

Both were registered with these values and confirmed by the first 0.2.1 upload
to each index. Register a publisher for any new index or
environment only after that environment is protected and read back;
[setup order](development.md#setup-order) explains why.

## Install from GitHub

Each host keeps its own login; installing the plugin signs nothing in, and the
runtime needs no API key. Readers install the plugin and then the runtime; the
skill needs that exact executable to print the plugin's version
(`research-pods 0.2.1` for this release).

These commands follow the `--help` of Claude Code 2.1.332 and Codex 0.163.0.
On 2026-11-29 the install and removal commands below ran against the public
repository (`main` at `bb25ca7`) on both hosts in disposable profiles: adding the
marketplace, installing, the reported version 0.2.1, the cached files matching the
repository's bytes, listing and details, uninstalling and removing the
marketplace all passed. No session was started and no model was called.
Installing, listing, updating and removing were also exercised with
`tools/plugin_bundle.py native` from local archives in isolated host homes. The
update commands have not been run against the public repository. Repeat the
install check on a clean profile for each new release before attaching archives
or submitting to a directory.

**Claude Code**

```sh
claude plugin marketplace add lmeirosu/research-pods
claude plugin install research-pods@research-pods
claude plugin list --json        # "version": "0.2.1"
claude plugin details research-pods@research-pods
```

`claude plugin install research-pods --marketplace lmeirosu/research-pods` does
the first two steps at once.

Update: `claude plugin marketplace update research-pods`, then
`claude plugin update research-pods@research-pods` and restart the session. Users
receive a new copy only when `version` in `plugin.json` changes; auto-update is off
until a user turns it on under **Marketplaces** in `/plugin`.

Remove: `claude plugin uninstall research-pods@research-pods`, then
`claude plugin marketplace remove research-pods`.

**Codex**

```sh
codex plugin marketplace add lmeirosu/research-pods
codex plugin add research-pods@research-pods --json   # "version": "0.2.1"
codex plugin list --json
```

Codex copies the plugin to
`~/.codex/plugins/cache/research-pods/research-pods/VERSION/` and keeps that copy
when the source changes. Update: `codex plugin marketplace upgrade research-pods`
to refresh the GitHub snapshot, then `codex plugin add research-pods@research-pods
--json` again; its output names the new version and cache folder, and the old
folder is replaced. Re-adding was checked with a local marketplace; the GitHub
`upgrade` step follows OpenAI's documentation and has not run against the
repository. Remove: `codex plugin remove research-pods@research-pods`, then
`codex plugin marketplace remove research-pods`.

Start a new session after any change; the skill appears as
`research-pods:research-pod`. A marketplace name points at one source, so to move
between the repository and a restored archive, remove and add again (see
[agent plugins](getting-started.md#use-the-agent-plugins)).

## Build the plugin archives

```sh
python tools/plugin_bundle.py build --output NEWDIR              # dual-host marketplace ZIP
python tools/plugin_bundle.py verify NEWDIR/research-pods-agent-plugins-0.2.1.zip
python tools/plugin_bundle.py directory --output NEWDIR2         # OpenAI directory upload
python tools/plugin_bundle.py verify-directory NEWDIR2/research-pods-codex-directory-0.2.1.zip
python tools/plugin_bundle.py native NEWDIR/research-pods-agent-plugins-0.2.1.zip --output NEWDIR3
```

The two archives differ in layout:

- The **marketplace archive** has one top folder holding both catalogs, both
  manifests and the Claude-only hooks. It is a local marketplace for both hosts.
- The **directory upload** puts the plugin root at the top of the ZIP
  (`.codex-plugin/plugin.json`, `skills/`, `assets/icon.png`, `README.md`,
  `LICENSE`) and leaves out `.claude-plugin/` and `hooks/`, because OpenAI's
  directory does not accept lifecycle hooks.

Both builds are deterministic: an unchanged tree gives the same bytes and
SHA-256, recorded in `report.json`, so a release build can be compared with an
earlier candidate. Both refuse a tree that differs from `MANIFEST.json`, an
unreviewed file, a listing field over its limit, a non-HTTPS link or a wrong icon.
`native` also runs Claude's local directory profile
(`claude plugin validate --profile directory --strict`) and installs the directory
upload through a local Codex marketplace in an isolated home. None of this is a
portal validation.

### Attach the archives to the GitHub release

Archives built before the authorization commit is merged and tagged are
candidates only. Build the released ones from the reviewed `v<VERSION>` tag, which
is created only as described in
[releasing a version](development.md#releasing-a-version), after the
authorization pull request. Never create `v0.2.1` earlier.

```sh
git switch --detach "v$VERSION"
OUT="$(mktemp -d)"
python tools/plugin_bundle.py build --output "$OUT/marketplace"
python tools/plugin_bundle.py directory --output "$OUT/directory"
python tools/plugin_bundle.py verify "$OUT"/marketplace/*.zip
python tools/plugin_bundle.py verify-directory "$OUT"/directory/*.zip
python tools/plugin_bundle.py native "$OUT"/marketplace/*.zip --output "$OUT/native"
(cd "$OUT" && shasum -a 256 marketplace/*.zip directory/*.zip > SHA256SUMS)
gh release create "v$VERSION" --repo lmeirosu/research-pods --verify-tag \
  --title "Research Pods $VERSION" --notes "Runtime on PyPI; plugin archives and SHA-256 below." \
  "$OUT"/marketplace/*.zip "$OUT"/directory/*.zip "$OUT/SHA256SUMS"
```

If you also attach the runtime, attach the wheel and sdist that PyPI serves for
that version after their hashes match the release run, not a local rebuild. The
OpenAI upload is the directory ZIP from this same build. Each later version gets
its own tag, release and archives with `VERSION` and both manifests in step.

## Anthropic directory

The **directory** (claude.ai, submitted through the developer portal) is not
Anthropic's official marketplace `claude-plugins-official`. Anthropic's publishing
page says that marketplace takes no submissions through the portal, and partners
ask their Anthropic contact about it; the repository's README now points
third-party submitters to the portal. This guide covers the directory only.

### What the portal found for 0.2.1

On 2026-11-29 the owner validated (did not submit) repository
`lmeirosu/research-pods`, path `plugins/research-pods`, tag `v0.2.1` (commit
`3aa21c9`) in the portal. Five of seven checks passed. Two findings were
**Blocking**: `LOCAL_CODE_HOOK_COMMAND` (`hooks/claude-hooks.json`: command hooks
are accepted only from verified organizations, and this one is not verified) and
`LOCAL_CODE_FILE_TYPE` (`hooks/claude-observe.sh`: scripts likewise). The wrapper
was also marked as one that would be refused (`COMMAND_SCRIPT_NOT_FOLLOWED`), because
it starts an external runtime from environment values and computed paths. The
remaining groups needed no action: `UNKNOWN_KEY` for `documentationUrl`,
`privacyPolicyUrl` and `supportUrl` and `UNKNOWN_KEY_CROSS_TOOL` for `icon` (all
listing fields that Claude Code ignores and the directory uses), a note that the
PNG icon was accepted unread, and a note on the seven `/bin/sh` hook commands.
`claude plugin validate --profile directory --strict` had passed locally: it cannot
see the account's verification status. That report, not the public pre-submission
checklist, is the authority for this account.

The fix is a separate delivery, not a disguise: the directory source carries no
hook, script or other entry point at all, and the full plugin keeps its hooks.

### Directory source (skills only)

`plugins/research-pods-claude-directory` is the same `research-pods` plugin with
seven files. `tools/claude_directory.py --write` derives all but the README from
`plugins/research-pods`, so the full plugin stays the one source of shared text.

| File or capability | Full plugin (GitHub marketplace, archives) | Directory source |
| --- | --- | --- |
| `.claude-plugin/plugin.json` | With `hooks` | Same fields and values without `hooks` |
| `.codex-plugin/plugin.json` | Yes | No (OpenAI uses the directory ZIP) |
| `skills/research-pod/SKILL.md`, `references/runtime.md` | Canonical | Canonical with the reviewed observation differences |
| `references/harness.md`, `LICENSE`, `assets/icon.png` | Canonical | Byte-identical copies |
| `README.md` | Full delivery | Directory delivery |
| Claude Code lifecycle hooks and `/bin/sh` wrapper | Opt-in | None: without hook receipts a registered Claude Code session reads unknown |
| `dashboard run` receipts, `dashboard report`, every runtime command | Yes | Yes |
| Other executable components | The opt-in shell wrapper above; no bundled MCP servers or extra components | None, refused by the check |

Both deliveries are named `research-pods` and carry the same skill, so a user
should enable only one, as the directory README explains. The listing metadata (name,
description, icon, documentation, support and privacy links) is identical.

**Check (CI and local).** The `directory-plugins` check in CI's `quality` job, which
`release-checks` requires, runs

```sh
python tools/claude_directory.py
```

It audits the actual folder: exactly the seven regular files, no symbolic link,
executable bit, unreviewed component, extra directory or manifest key; the manifest
equal to the full one without `hooks`; the copied and derived files equal to what
the full plugin gives; no dynamic `` !`...` `` context, permission-skipping
front matter or hook launch instructions; README length and links; a well-formed
PNG; and `VERSION` in the manifest and runtime reference. It also requires that the
full marketplace plugin and the OpenAI directory upload still build, and prints
their SHA-256. A change to the full plugin's text where the profiles differ fails
as source drift until the reviewed replacements in the tool are updated. Then run
Claude's local profile check:

```sh
claude plugin validate --profile directory --strict plugins/research-pods-claude-directory
```

**What neither check shows.** Organization verification, name collisions,
security scanning, policy review and approval happen only in the portal. A local
pass is not a portal result or a certification; validate in the portal before
submitting.

**Version and source ref.** The directory source declares 0.2.1 and is used with
the published 0.2.1 runtime; it has never been released or submitted, so 0.2.1 is
its first version in the directory. The immutable `v0.2.1` tag predates the folder
and can never contain it, and tags are not moved. Until a later release tag
includes the folder, the source is branch `main` after the pull request that adds
it is merged and its checks pass. Later directory updates change `VERSION` and
every copy as in [release, update and roll back](#release-update-and-roll-back),
and a tag that contains the folder can then be tracked.

### Validate and submit

**Prerequisites (Owner).** A paid claude.ai plan (on Pro, Max or Ultra you submit
from your own account; on Team or Enterprise an Owner submits). Your GitHub account
connected on claude.ai with push access to `lmeirosu/research-pods`. The
repository must be public before the listing goes live.

**Submit (Owner).** In [claude.ai/directory/manage](https://claude.ai/directory/manage):

1. Continue the existing draft, or select **Submit new** → **Plugin bundle** if none exists.
2. **Source:** repository `lmeirosu/research-pods`, plugin path
   `plugins/research-pods-claude-directory`, ref `main`. Turn **auto-publish
   passing versions** off during validation and review, so a later push to `main`
   is not published unreviewed. Select **Validate**, record the exact commit the
   portal reports with its result, and fix every **Blocking** finding in the
   repository; the portal reads only the repository.
3. **Listing details** come from `plugin.json` (name, description, `icon`, links)
   and `plugins/research-pods-claude-directory/README.md`. The icon is taken only
   the first time the plugin is saved.
4. **Data handling and compliance:** answer each question yourself, from what is
   true for your listing. [Privacy](privacy.md) lists the technical facts: local
   records can hold session, thread and prompt IDs, file paths and text that people
   or sessions write; nothing is sent to the maintainer; the host's model provider
   processes conversation context under its own terms. This delivery records no
   Claude Code lifecycle receipts. Enter a contact email you control and review the
   acknowledgements and terms before accepting them.
5. **Review and submit:** choose how new versions arrive, keep auto-publish off
   unless you review each version, then submit.

**After approval:** select **Publish**. People who add the plugin on claude.ai get
it in Claude Code as `research-pods@synced`.

## OpenAI directory

**Prerequisites (Owner).** An OpenAI Platform organization in which you are an
owner or hold **Apps Management Write**; individual or business verification in
the organization settings; a verified **Developer identity**, whose name the
directory shows.

**Desktop only.** The plugin has skills and no MCP server, but its skill runs a
local program, so `.codex-plugin/plugin.json` sets
`"requires_local_executor": true`. OpenAI's desktop-only guide says such plugins
follow the standard submission flow, and that if the portal reports the field as
not allowed, the submitting organization's ID goes to an OpenAI representative to
confirm access. (Its allowlist for local MCP servers does not apply, as there is
no MCP server. Its guide for Claude plugins also suggests contacting OpenAI first
when the core value needs local execution.) If access is refused, the OpenAI
directory is closed to this plugin; the GitHub routes still work for Codex.

**Fix metadata before the first upload.** The portal reads listing metadata from
the ZIP, and corrections mean editing the package and uploading again.
`interface.category` is `Developer Tools`, a title OpenAI's submission page names.
If you prefer another dashboard title, change it in the source, rebuild and verify
the ZIP, then upload; do not upload a package you plan to correct.

**Submit (Owner).** In [platform.openai.com/plugins](https://platform.openai.com/plugins):

1. **Upload new or existing plugin**, choose the Developer identity, then
   **Upload plugin** with the directory ZIP after comparing its SHA-256 with the
   release's `SHA256SUMS`.
2. Wait for the **Metadata & Skills** checks. Fix any finding in the repository,
   rebuild, verify and upload the new ZIP.
3. **Review details:** a skills-only plugin needs no MCP test cases, demo video or
   reviewer account. Give reviewers the reproduction steps below.
4. **Submit for review** and complete the policy attestations yourself. Feedback
   arrives by email; only one review can be active.
5. After approval, select **Publish plugin** on the approved version.

**Reviewer reproduction.** On macOS or Linux with Python 3.10 or later:
`pip install research-pods`, `research-pods --version`, install the plugin, start
a local Codex thread and ask *"Set up a research pod for my question and check the
installed runtime"*. The skill selects the executable, checks its version and
creates a pod with `research-pods pod init POD --name NAME --no-dashboard`. The
30-second [dashboard recording](assets/research-pods-dashboard.mp4) shows the
viewer during one real run; link it from the public repository if a demo helps.

## Release, update and roll back

1. Change `VERSION` and every copy the repository linter checks (both plugin
   manifests, the directory source's manifest and both runtime references) in a
   reviewed pull request; `python tools/claude_directory.py --write` regenerates
   the directory source's derived files.
2. Tag and publish the runtime as in [package-index release](development.md#package-index-release).
3. Build, verify and attach the plugin archives to that release (above).
4. **GitHub marketplace:** nothing to upload. Users update with the commands above;
   Claude Code users get the new copy because `version` changed.
5. **Anthropic directory:** change the tracked ref to the new `v<VERSION>` tag,
   which contains the directory source, in the plugin's **Settings**, let the
   checks pass and select **Publish update**.
6. **OpenAI directory:** upload the new directory ZIP with **Upload plugin to make
   changes**; every upload is checked and reviewed again.

**Roll back.** Published versions are not edited in place. On PyPI, yank the bad
release and publish a fixed higher version. For the plugin, release a higher
version that restores the previous content. In Anthropic's portal you can set the
tracked tag back to the earlier release tag (it is checked and published again as
a new version) or, in an emergency, **Delist plugin**. A user can pin a GitHub
install to a tag with `claude plugin marketplace add lmeirosu/research-pods#v<VERSION>`
or `codex plugin marketplace add lmeirosu/research-pods --ref v<VERSION>`.

## Limitations to state in listings

- The plugin needs the separately installed runtime and a desktop where the host
  can run local commands; it does nothing useful on chat, cloud or mobile
  surfaces.
- Claude Code hooks need an explicit launch opt-in; Codex loads no hooks. The
  Claude directory delivery has no hooks, so Claude Code sessions installed from
  it are not observed.
- Software checks do not show better research. Do not claim that pods improve
  research outcomes.

## Sources

Official pages read on 28 November 2026:

- OpenAI: [Upload and submit your plugin](https://developers.openai.com/plugins/deploy/submission),
  [Submit desktop-only plugins](https://developers.openai.com/plugins/deploy/desktop-only),
  [Build plugins](https://developers.openai.com/plugins/build/plugins),
  [Submit a Claude plugin](https://developers.openai.com/plugins/guides/submit-claude-plugin),
  [Plugin guidelines](https://developers.openai.com/plugins/plugin-guidelines).
- Anthropic: [Publish a plugin](https://code.claude.com/docs/en/plugins/publish),
  [Create a marketplace](https://code.claude.com/docs/en/plugins/create-marketplace),
  [Host and maintain a marketplace](https://code.claude.com/docs/en/plugins/host-marketplace),
  [Plugin manifest reference](https://code.claude.com/docs/en/plugins/manifest-reference),
  [Submit your plugin](https://claude.com/docs/plugins/submit),
  [Plugin pre-submission checklist](https://claude.com/docs/plugins/pre-submission-checklist),
  [Plugin feature support across platforms](https://claude.com/docs/plugins/platform-support),
  [claude-plugins-official](https://github.com/anthropics/claude-plugins-official).
- GitHub: [`gh release create`](https://cli.github.com/manual/gh_release_create).
