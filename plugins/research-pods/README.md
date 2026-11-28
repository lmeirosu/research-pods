# Research Pods plugin

Research Pods helps Claude Code and Codex sessions work on a consequential research
question together: state the quantity and its strongest rival, define a
known-answer check before the next run, use pinned task harnesses, send findings
to the peer who depends on them, and keep failures, dissent and limits in a
compact pod note. This plugin carries the `research-pod` skill and two short
references. Routine edits need no pod.

## Requirements and where it works

The skill drives the separately installed `research-pods` command-line runtime on
your own computer. Install that first (Python 3.10 or later) and check that
`research-pods --version` prints the plugin's version; see
[getting started](https://github.com/lmeirosu/research-pods/blob/main/docs/getting-started.md).
The plugin does not install the runtime, a server or any other program.

- **Claude Code** (terminal, IDE, desktop Code tab): the skill and the optional
  hooks below load.
- **Codex** (CLI and desktop app on a local thread): the skill loads; Codex loads
  no hooks from this plugin. It is a desktop-only plugin.
- **Claude chat, cloud or mobile surfaces** load the skill text, but cannot run
  the local runtime, so pods cannot be created or checked there. Cowork has not
  been tested.

## What it runs, stores and sends

- **Skill.** Instructions only. Commands it suggests (`research-pods ...`) run as
  your own user under the host's configured permissions.
- **Claude Code hooks.** Seven lifecycle hooks run the bundled
  `hooks/claude-observe.sh` through `/bin/sh`. Without `RESEARCH_PODS_POD` in the
  environment that launched Claude Code, it exits at once and does nothing. With
  that opt-in it passes the event to `research-pods dashboard hook claude`, which
  appends a receipt to that pod: event kind, session and prompt IDs, documented
  reason values and the local time. Prompts, tool data, messages, paths and titles
  are not stored. Hooks are time-limited (5 seconds, 1 second at session end, tool
  events in the background) and report errors without denying the action.
- **Storage.** Pod records, run receipts and task logs stay in the pod folder you
  choose, on your computer. Registered outputs are references to files where your
  tasks wrote them.
- **Network.** No hosted service, telemetry or model calls of its own. The
  optional viewer listens only on `127.0.0.1` behind a per-launch credential, and
  observing a registered Codex thread talks to the local Codex app-server. Claude
  Code and Codex send your conversation, including this skill's text, to their
  model provider under that host's terms; task tools you choose to run have their
  own network behaviour.

Full details: [privacy](https://github.com/lmeirosu/research-pods/blob/main/docs/privacy.md)
and [security](https://github.com/lmeirosu/research-pods/blob/main/SECURITY.md).

## Install, update and remove

Install the runtime first, then add the plugin from GitHub:

```sh
claude plugin install research-pods --marketplace lmeirosu/research-pods
codex plugin marketplace add lmeirosu/research-pods
codex plugin add research-pods@research-pods
```

Start a new session; the skill appears as `research-pods:research-pod`. Updating
and removing on both hosts are covered in
[getting started](https://github.com/lmeirosu/research-pods/blob/main/docs/getting-started.md#use-the-agent-plugins)
and [publishing](https://github.com/lmeirosu/research-pods/blob/main/docs/publishing.md#install-from-github).

## Support and licence

Report problems and ask questions in
[GitHub issues](https://github.com/lmeirosu/research-pods/issues); report
vulnerabilities as [SECURITY.md](https://github.com/lmeirosu/research-pods/blob/main/SECURITY.md)
describes. Released under the MIT License (`LICENSE`). The icon is a square crop
of the project's original bee artwork (`docs/assets/research-pods-poster.png`).
