# First use

Install the tested wheel using the [README](../README.md). The installed runtime
must not need the source checkout or adjacent research/archive directories. A
source distribution additionally supplies editable examples and development tests.
Use a new canonical output path without symlink ancestors; preserve prior attempts.

## Record a small computation

```sh
research-pods pod init /absolute/project/mean-pod --name finite-mean --no-dashboard
research-pods dashboard run /absolute/project/mean-pod --id mean-01 \
  --goal "Calculate the arithmetic mean of 2, 4 and 6" \
  -- python -c "print((2 + 4 + 6) / 3)"
research-pods dashboard snapshot /absolute/project/mean-pod
```

This is an authored arithmetic example. Its answer is 4 in the supplied units;
there is no sampled population or uncertainty interval. Inspect the run log and
terminal receipt under `runs/mean-01/`. They establish what the process recorded,
not that an independently checked scientific measurement was performed.

Start or stop the local viewer explicitly when needed:

```sh
research-pods dashboard start /absolute/project/mean-pod
research-pods dashboard stop /absolute/project/mean-pod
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
it. Install the runtime first, then check the exact executable; it must print the
plugin's version:

```sh
/absolute/workspace/environments/pods/bin/research-pods --version
```

Add the repository as a marketplace (needs access to the private repository):

```sh
claude plugin marketplace add lmeirosu/research-pods
claude plugin install research-pods@research-pods
codex plugin marketplace add lmeirosu/research-pods
codex plugin add research-pods@research-pods
```

Or restore a reviewed plugin archive into a new directory you keep, after
comparing its SHA-256 with the one recorded for that release. A matching checkout
can rebuild and compare it with `python tools/plugin_bundle.py verify ARCHIVE`.

```sh
mkdir /absolute/workspace/agent-plugins
unzip -q /absolute/downloads/research-pods-agent-plugins-VERSION.zip -d /absolute/workspace/agent-plugins
claude plugin marketplace add /absolute/workspace/agent-plugins/research-pods-agent-plugins-VERSION
claude plugin install research-pods@research-pods
codex plugin marketplace add /absolute/workspace/agent-plugins/research-pods-agent-plugins-VERSION
codex plugin add research-pods@research-pods
```

Start a new session; the skill appears as `research-pods:research-pod`. Claude
loads a local marketplace's plugin from that directory, while Codex copies it into
its plugin cache. The skill links nothing outside its own directory, so a copied
skill directory also works on its own, without the hooks; Claude Code activity
then stays unknown. The hook wrapper runs through `/bin/sh`, so a restored copy
needs no executable permission.

To upgrade or relocate, install the matching runtime into a new virtual
environment and record its executable; a moved environment breaks its absolute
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
