# First use

The step-by-step tutorial is [your first pod in ten minutes](user-guide.md#3-your-first-pod-in-ten-minutes)
in the user guide, after [installation](user-guide.md#2-install). This page keeps
the shortest direct run and the agent plugin commands. Commands use the guide's
workspace variables (`PODS`, `PODS_WORK`, `PROJECT`).

The installed runtime must not need the source checkout or adjacent
research/archive directories. A source distribution additionally supplies
editable examples and development tests. Use a new canonical output path without
symlink ancestors; preserve prior attempts.

## Record a small computation

```sh
"$PODS" pod init "$PROJECT/pods/mean-direct" --name finite-mean --no-dashboard
"$PODS" dashboard run "$PROJECT/pods/mean-direct" --id mean-01 \
  --goal "Calculate the arithmetic mean of 2, 4 and 6" \
  -- python3 -c "print((2 + 4 + 6) / 3)"
"$PODS" dashboard snapshot "$PROJECT/pods/mean-direct"
```

This is an authored arithmetic example. Its answer is 4 in the supplied units;
there is no sampled population or uncertainty interval. Inspect the run log and
terminal receipt under `runs/mean-01/`. They establish what the process recorded,
not that an independently checked scientific measurement was performed.

Start or stop the local viewer explicitly when needed:

```sh
"$PODS" dashboard start "$PROJECT/pods/mean-direct"
"$PODS" dashboard stop "$PROJECT/pods/mean-direct"
```

Treat the launch URL as a local credential. Do not share it or the pod's private
runtime directory. Runner output can contain anything the task prints.

## Add a measurement and checks

For a consequential calculation, use a [task harness](harness.md). The small mean
example supplies task code, a measurement in its specification, known answers and
invalid inputs. Read the check before running: it distinguishes a correct mean
from a sum, sign error, empty list or nonfinite input. It does not establish an
empirical sampling design.

Run a new attempt after a failure. Preserve the failed receipt and state whether
the next change alters tooling, scientific meaning or authority. Do not overwrite
the first attempt or weaken its criterion merely to obtain a pass.

## Continue your own question

Write the aim, unit, intended quantity, strongest rival and next separating
observation in the pod note. Use only the sources and tools the question needs.
Register actual existing collaborators when useful; setup creates no chat or peer.
Give a consequential objection to its dependent contributor and record a substantive
response. Small synchronous work can use a note alone.

Read [scientific practice](practice.md), [records](records.md) and
[observer recovery](observer.md) when those dependencies arise. New inquiries own
their task code and measurements; a worked example driver does not accept arbitrary
research questions.

## Use the agent plugins

The `research-pods` plugin for Claude Code and Codex carries the
[research-pod skill](../plugins/research-pods/skills/research-pod/SKILL.md) and two
short references. It installs no Python package or servers and grants no
permission. In Claude Code it also adds lifecycle hooks that exit at once unless
you launch a registered session with the pod opt-in described in
[observer](observer.md#observe-a-claude-code-session); Codex loads no hooks from
it. The plugin is installed from this project's public GitHub marketplace; it is
not yet submitted to Anthropic's or OpenAI's official plugin directories. Add the
marketplace, then install the plugin, using the lines for your host:

```sh
claude plugin marketplace add lmeirosu/research-pods
claude plugin install research-pods@research-pods
codex plugin marketplace add lmeirosu/research-pods
codex plugin add research-pods@research-pods
```

Or restore a reviewed plugin archive into a new directory you keep, after
comparing its SHA-256 with the `SHA256SUMS` attached to the same GitHub release
(for 0.2.1, the [v0.2.1 release](https://github.com/lmeirosu/research-pods/releases/tag/v0.2.1)). A matching checkout
can rebuild and compare it with `python tools/plugin_bundle.py verify ARCHIVE`.

```sh
PLUGINS_DIR="$PODS_WORK/agent-plugins"
mkdir "$PLUGINS_DIR"
unzip -q "$PODS_WORK/downloads/research-pods-agent-plugins-0.2.1.zip" -d "$PLUGINS_DIR"
claude plugin marketplace add "$PLUGINS_DIR/research-pods-agent-plugins-0.2.1"
claude plugin install research-pods@research-pods
codex plugin marketplace add "$PLUGINS_DIR/research-pods-agent-plugins-0.2.1"
codex plugin add research-pods@research-pods
```

A skills-only Claude delivery of the same plugin,
[`plugins/research-pods-claude-directory`](../plugins/research-pods-claude-directory/README.md),
is prepared for Anthropic's plugin directory. It has no hooks, so Claude Code
lifecycle observation is unavailable there: without hook receipts a registered
session reads unknown, while `dashboard run` receipts and `dashboard report` still record what was run
and reported. Both deliveries carry the same skill under the same name; enable only
one, and uninstall the other first.

Start a new session; the skill appears as `research-pods:research-pod`. The skill
needs the separately installed runtime ([install the runtime](user-guide.md#install-the-runtime)):
its exact executable must print the plugin's version.

```sh
"$PODS" --version
```

Claude
loads a local marketplace's plugin from that directory, while Codex copies it into
its plugin cache. The skill links nothing outside its own directory, so a copied
skill directory also works on its own, without the hooks; Claude Code activity
then stays unknown. The hook wrapper runs through `/bin/sh`, so a restored copy
needs no executable permission.

To upgrade or relocate, install the matching runtime into a new virtual
environment and record its executable (the user guide walks through
[update and roll back](user-guide.md#9-update-and-roll-back)); a moved environment breaks its absolute
paths. Existing pods keep their creation `framework_version` as provenance, so
note the runtime change in the pod note rather than editing `pod.json`. Then
uninstall the old plugin and marketplace as below and add the new source or new
directory again; a marketplace name cannot point at two sources at once.

```sh
claude plugin uninstall research-pods@research-pods
claude plugin marketplace remove research-pods
codex plugin remove research-pods@research-pods
codex plugin marketplace remove research-pods
```

Remove the plugin before its marketplace. If the Codex marketplace went first,
`codex plugin remove research-pods@research-pods` still clears the leftover
enabled entry and cached copy. These commands change only the Research Pods
entries; pods, outputs and the runtime environment stay untouched. Delete the
runtime environment separately once no pod still needs it.
