# Research Pods plugin

Research Pods helps Claude Code sessions work on a consequential research
question together: state the quantity and its strongest rival, define a
known-answer check before the next run, use pinned task harnesses, send findings
to the peer who depends on them, and keep failures, dissent and limits in a
compact pod note. This plugin carries the `research-pod` skill and two short
references. Routine edits need no pod.

This is the Claude plugin directory delivery of Research Pods. It contains only
the skill, its references, this README, the licence and the icon: no hooks,
scripts, servers, commands, agents or settings.

## Requirements and where it works

The skill drives the separately installed `research-pods` command-line runtime on
your own computer. Install it after the plugin and before the skill's first
command (Python 3.10 or later); the skill checks that `research-pods --version`
prints the plugin's version. See
[getting started](https://github.com/lmeirosu/research-pods/blob/main/docs/getting-started.md).
The plugin does not install the runtime, a server or any other program.

- **Claude Code** (terminal, IDE, desktop Code tab): the skill loads, and the
  commands it suggests run through your local runtime.
- **Claude chat, cloud or mobile surfaces** load the skill text, but cannot run
  the local runtime, so pods cannot be created or checked there. Cowork has not
  been tested.

## What it runs, stores and sends

- **Skill.** Instructions only. Commands it suggests (`research-pods ...`) run as
  your own user under Claude Code's configured permissions.
- **No lifecycle observation.** This delivery adds nothing to Claude Code's
  lifecycle. Without hook receipts the pod viewer shows a registered Claude Code
  session as unknown; receipts left in a reused pod by an earlier full-plugin
  installation do not show what the current session is doing. Run
  receipts from `research-pods dashboard run` and reports from
  `research-pods dashboard report` still record what was run and reported. They
  are explicit records, not observation of the session.
- **Storage.** Pod records, run receipts and task logs stay in the pod folder you
  choose, on your computer. Registered outputs are references to files where your
  tasks wrote them.
- **Network.** No hosted service, telemetry or model calls of its own. The
  optional viewer listens only on `127.0.0.1` behind a per-launch credential.
  Claude Code sends your conversation, including this skill's text, to its model
  provider under its terms; task tools you choose to run have their own network
  behaviour.

Full details: [privacy](https://github.com/lmeirosu/research-pods/blob/main/docs/privacy.md)
and [security](https://github.com/lmeirosu/research-pods/blob/main/SECURITY.md).

## Install, update and remove

Add Research Pods from the Claude plugin directory, then install the matching
runtime; start a new session and the skill appears as
`research-pods:research-pod`. Use one delivery at a time: the project's GitHub
marketplace offers the same plugin with the same skill, and enabling both loads
the skill twice. Uninstall one before adding the other, as
[getting started](https://github.com/lmeirosu/research-pods/blob/main/docs/getting-started.md#use-the-agent-plugins)
describes.

## Support and licence

Report problems and ask questions in
[GitHub issues](https://github.com/lmeirosu/research-pods/issues); report
vulnerabilities as [SECURITY.md](https://github.com/lmeirosu/research-pods/blob/main/SECURITY.md)
describes. Released under the MIT License (`LICENSE`). The icon is a square crop
of the project's original bee artwork (`docs/assets/research-pods-poster.png`).
