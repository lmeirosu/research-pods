# Publish the package and agent plugins

This guide is for the owner. It covers the three channels in their required
order: the PyPI package, the plugin installed straight from GitHub, and the two
official plugin directories (Anthropic's and OpenAI's). Nothing here has been done
yet: no repository visibility change, PyPI upload, account set-up, portal upload or
submission. Steps that only the owner can take are marked **Owner**.

Nothing is automatic. Making the repository public does not list the plugin
anywhere, owning the PyPI name does not publish a plugin, and listing in one
directory does not list it in the other.

## Channels at a glance

| Channel | What users get | Artifact | Who acts | Review |
| --- | --- | --- | --- | --- |
| PyPI | The `research-pods` runtime (`pip install research-pods`) | Wheel and sdist built by `release.yml` | Owner + release workflow | None beyond the release gates |
| GitHub marketplace | Plugin installed with `claude plugin` / `codex plugin` from `lmeirosu/research-pods` | The public repository itself | Nobody after it is public | None |
| Anthropic directory | Listing on claude.ai; reaches Claude Code as a synced plugin | `plugins/research-pods` folder at a tracked tag | **Owner** in the developer portal | Automated scan + human review |
| OpenAI directory | Listing in the ChatGPT/Codex plugin directory, marked Desktop only | Upload ZIP from `tools/plugin_bundle.py directory` | **Owner** in the OpenAI Platform portal | Automated checks + review; local-execution eligibility may need OpenAI approval |

## Order

1. **Owner: make the repository public**, after the review in the
   [public-launch checklist](development.md#public-launch-checklist).
2. **Maintainer: protect the public repository** (branch protection, `v*` tag
   ruleset, release environments, security settings) as that checklist describes.
3. **Publish the runtime to PyPI first.** The plugin is guidance that drives the
   separately installed `research-pods` command, so a listing published before
   the package would send users to a runtime they cannot install. See
   [package-index release](development.md#package-index-release) for every gate.
4. **GitHub marketplace installs** work as soon as the repository is public.
   Check them with the commands below on a clean host profile.
5. **Submit to Anthropic's directory**, then **to OpenAI's directory**. They are
   independent; either can go first.

### PyPI summary

Full steps, gates and the setup order are in
[package-index release](development.md#package-index-release). The trusted
publisher fields that the owner enters on pypi.org (and test.pypi.org) are:

| Field | Value |
| --- | --- |
| PyPI project name | `research-pods` |
| Owner | `lmeirosu` |
| Repository name | `research-pods` |
| Workflow name | `release.yml` |
| Environment name | `pypi` (TestPyPI: `testpypi`) |

Register a publisher only after the protected environments exist and have been
read back; that guide explains why the order matters.

## Install from GitHub

Each host keeps its own login; neither plugin install signs anything in, and the
runtime needs no API key. Install the runtime first and check that the exact
executable prints the plugin's version (`research-pods 0.2.1` for this release).
These commands were checked against the `--help` of Claude Code 2.1.332 and Codex
0.163.0, and the isolated install and removal ran through
`tools/plugin_bundle.py native`.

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
folder is replaced. (Re-adding was checked with a local marketplace; the GitHub
`upgrade` step follows OpenAI's documentation and was not run while the repository
is private.) Remove: `codex plugin remove
research-pods@research-pods`, then `codex plugin marketplace remove research-pods`.

Start a new session after any change; the skill appears as
`research-pods:research-pod`. A marketplace name points at one source, so to move
between the repository and a restored archive, remove and add again (see
[agent plugins](getting-started.md#use-the-agent-plugins)).

## Build the artifacts

```sh
python tools/plugin_bundle.py build --output NEWDIR              # dual-host marketplace ZIP
python tools/plugin_bundle.py verify NEWDIR/research-pods-agent-plugins-0.2.1.zip
python tools/plugin_bundle.py directory --output NEWDIR2         # OpenAI directory upload
python tools/plugin_bundle.py verify-directory NEWDIR2/research-pods-codex-directory-0.2.1.zip
python tools/plugin_bundle.py native NEWDIR/research-pods-agent-plugins-0.2.1.zip --output NEWDIR3
```

Both archives are deterministic: the same tree always gives the same SHA-256,
which `report.json` records. The **marketplace archive** keeps both catalogs, both
manifests and the Claude-only hooks. The **directory upload** puts the plugin root
at the top of the ZIP (`.codex-plugin/plugin.json`, `skills/`, `assets/icon.png`,
`README.md`, `LICENSE`) and leaves out `.claude-plugin/` and `hooks/`, because the
OpenAI directory refuses lifecycle hooks. Both refuse a tree that differs from
`MANIFEST.json`, an unreviewed file, a listing field over its limit, a non-HTTPS
link or a wrong icon. `native` also runs Claude's local directory profile
(`claude plugin validate --profile directory --strict`) and installs the directory
upload through a local Codex marketplace in an isolated home. None of these checks
is a portal validation.

## Anthropic directory

**Prerequisites (Owner).** A paid claude.ai plan (Pro, Max or Ultra submits from
your own account; on Team or Enterprise an Owner submits). Your GitHub account
connected on claude.ai with push access to `lmeirosu/research-pods`. The
repository must be public before the listing can go live; a private repository
can be validated only after installing the Claude GitHub App and agreeing to the
source upload.

**Local pre-check.**

```sh
claude plugin validate --profile directory --strict plugins/research-pods
```

**Submit (Owner).** In [claude.ai/directory/manage](https://claude.ai/directory/manage):

1. **Submit new** → **Plugin bundle**.
2. **Source:** repository `lmeirosu/research-pods`, plugin path
   `plugins/research-pods`, branch or tag `v0.2.1` (the reviewed release tag; the
   `v*` ruleset keeps it fixed). Select **Validate** and fix every **Blocking**
   finding.
3. **Listing details** are read from `plugin.json` (name, description, `icon`,
   links) and `plugins/research-pods/README.md`. The icon is taken only the first
   time the plugin is saved.
4. **Data handling:** answer from [privacy](privacy.md). Suggested answers: the
   plugin itself reads or stores no personal data beyond what users write into
   their own local pod; it sends data to no service; the runtime keeps data on the
   user's computer until they delete it; not intended for people under 18.
5. **Compliance:** use a contact email you control (not stored in this
   repository) and accept the four acknowledgements.
6. **Review and submit:** keep the GitHub push webhook if you want, leave
   auto-publish off for the first release, and submit.

**Expect a reviewer hold.** The hook wrapper reads environment variables other
than `${CLAUDE_PLUGIN_ROOT}` and calls the `research-pods` program, which the
pre-submission checklist lists as *Scripts the validator couldn't follow*. That is
a hold for human review, not a rejection. The README discloses exactly what the
hooks run and record. Chat and Cowork users would get the skill without a local
runtime, so the README says pods work only where the runtime is installed.

**After approval:** select **Publish**. Users who add the plugin on claude.ai get
it in Claude Code as `research-pods@synced`.

## OpenAI directory

**Prerequisites (Owner).** An OpenAI Platform organization in which you are an
owner or hold **Apps Management Write**; individual or business verification in
organization settings; a verified **Developer identity**, whose name the
directory shows.

**Eligibility.** The plugin is skills-only, but its skill runs a local program, so
it is marked **Desktop only** with `"requires_local_executor": true` in
`.codex-plugin/plugin.json`. OpenAI's desktop-only guide says that if the portal
reports this field as not allowed, the submitting organization's ID must go to an
OpenAI representative to confirm access, and its Claude-plugin guide asks plugins
whose core value needs local execution to contact OpenAI first. If access is
refused, the OpenAI directory route is blocked; the GitHub marketplace route above
still works for Codex.

**Submit (Owner).** In [platform.openai.com/plugins](https://platform.openai.com/plugins):

1. **Upload new or existing plugin**, choose the Developer identity, then
   **Upload plugin** with `research-pods-codex-directory-0.2.1.zip`. Compare its
   SHA-256 with the build report first.
2. Wait for **Metadata & Skills** checks; fix findings by rebuilding the ZIP with a
   corrected tree and uploading again.
3. Check the **category**. The manifest says `Research`; if the dashboard has no
   such title, pick the closest one there (for example Productivity) and change
   `interface.category` in a later version.
4. **Review details:** a skills-only plugin needs no MCP test cases, demo video or
   reviewer account. Give reviewers the reproduction steps below.
5. **Submit for review** and complete the policy attestations. Feedback arrives by
   email; only one review can be active.
6. After approval, select **Publish plugin** on the approved version.

**Reviewer reproduction.** On a desktop with Python 3.10 or later:
`pip install research-pods`, `research-pods --version`, install the plugin, start
a local Codex thread and ask *"Set up a research pod for my question and check the
installed runtime"*. The skill selects the executable, checks its version and runs
`research-pods pod init POD --name NAME --no-dashboard`. The 30-second
[dashboard recording](assets/research-pods-dashboard.mp4) shows the viewer during a
real run; link it from the public repository when a demo is useful.

## Release, update and roll back

1. Change `VERSION` and every copy the repository linter checks (both plugin
   manifests and the skill's runtime reference), merge, and tag `v<VERSION>`.
2. Publish the runtime to PyPI as in [package-index release](development.md#package-index-release).
3. **GitHub marketplace:** nothing to upload. Users update with the commands above;
   Claude Code users receive the new copy only because `version` changed.
4. **Anthropic directory:** change the tracked tag to the new `v<VERSION>` in the
   plugin's **Settings**, let the scan pass and select **Publish update**.
5. **OpenAI directory:** build and verify a new directory ZIP and use **Upload
   plugin to make changes**; each upload is checked and reviewed again.

**Roll back.** Published versions are not edited in place. On PyPI, yank the bad
release and publish a fixed higher version. For the plugin, release a higher
version that restores the previous content. In Anthropic's portal you can set the
tracked tag back to the earlier release tag (it is scanned and published again as a
new version) or, in an emergency, **Delist plugin**. A user can pin a GitHub install to a tag with
`claude plugin marketplace add lmeirosu/research-pods#v0.2.1` or
`codex plugin marketplace add lmeirosu/research-pods --ref v0.2.1`.

## Limitations to state in listings

- The plugin needs the separately installed runtime and a desktop where the host
  can run local commands; it does nothing useful on chat, cloud or mobile
  surfaces.
- Claude Code hooks need an explicit launch opt-in; Codex loads no hooks.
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
  [claude-plugins-official](https://github.com/anthropics/claude-plugins-official)
  (third-party submissions go through the portal, not pull requests).
