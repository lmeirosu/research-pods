# Privacy

This page describes what Research Pods (the `research-pods` runtime and the
`research-pods` agent plugin for Claude Code and Codex) does with data. It is the
privacy information linked from the plugin listings. Research Pods is open-source
software that runs on your own computer. The maintainer operates no hosted service
for it, and nothing you do with it is sent to or kept by the maintainer.

## Summary

- No hosted service, account, analytics or telemetry. The maintainer receives no
  data through the software.
- The runtime makes no model calls and no requests to external services of its
  own. Its local traffic is described below.
- What it writes stays on your computer until you delete it.
- Claude Code, Codex and any task tools you run handle data under their own terms;
  this page does not change that.

## What is stored, where and why

The runtime writes these files, as your own user, when you or a session run a
`research-pods` command, or when an opted-in Claude Code session triggers a hook.

| Data | When | Where | Purpose |
| --- | --- | --- | --- |
| Pod note, review record, research records, reports and decisions, including the text a person or session writes into them | `research-pods` commands | The pod folder you choose | The shared research record |
| Run receipts (start and end times, exit status, executable name and argument count; arguments are omitted) and task logs (`runs/ID/runner.log`) | `research-pods dashboard run` or `harness run` | The pod folder | Show what ran and its real output |
| Registered outputs: a reference to a file (its path, label and hash) | A command registers an output | The pod's private `.pod/` folder; the file itself stays where your task wrote it unless a command copies it, as work snapshots do | Let peers find and check the exact output |
| Registered sessions: provider, host ID, thread or session ID, chosen agent ID | You register a session | `.pod/` | Attribute work to the session that did it |
| Claude Code lifecycle receipts: event kind, session and prompt IDs, documented reason values, local receipt time | Only for a Claude Code session launched with `RESEARCH_PODS_POD` set, through the plugin's hooks | `.pod/` | Show whether a registered session is working, idle or ended |
| Viewer launch credential | You start the viewer | `.pod/dashboard.json` | Restrict the local viewer to you |

Research records, run receipts and lifecycle receipts are appended, not rewritten;
the pod note is an ordinary file you edit. Hashes identify files; they do not
remove their content.

**Not stored by the hooks.** The Claude Code hook collector does not store or echo
prompts, tool inputs or outputs, messages, file paths or titles. For registered
Codex threads the runtime reads lifecycle and activity status from the local Codex
app-server or Codex's local state and session files, and keeps no prompt,
reasoning, tool argument, message text or account data.

**Content you add.** Task logs contain whatever your task code prints, and records
and reports contain what you or a session write, including file paths. Research
data, personal or participant data, and secrets can end up there if they are put
there. Configure tasks not to print secrets, and review a pod before sharing any
part of it.

## Network and who receives data

- **The maintainer: nothing.** There is no hosted service to receive it.
- **Local traffic only, from the runtime.** The optional viewer listens on
  `127.0.0.1` behind a per-launch credential that rotates on every restart. To
  observe a registered Codex thread, the runtime talks to the Codex app-server on
  the same computer. The runtime makes no model calls and contacts no external
  service of its own.
- **Your agent host.** Claude Code and Codex send your conversation, including the
  skill text and any command output they read, to their model provider under your
  account with that provider.
- **Your task tools.** Commands and task harnesses you authorize run with your
  permissions and may use the network or third-party APIs you configure.
- **People you share with.** Anything you copy out of a pod, such as a work
  snapshot, goes wherever you send it.

## Retention and deletion

Local data stays until you delete it; any backups are yours to manage. Delete a
pod folder to delete its records, logs, receipts and output references; files that
outputs point to elsewhere are not deleted with it. Uninstalling the plugin
(`claude plugin uninstall` or `codex plugin remove`) removes the plugin files and
its hooks but does not delete pods, and neither does removing the runtime
environment.

## Your controls

- Claude Code hooks do nothing unless you launch the session with
  `RESEARCH_PODS_POD` set; without it the hook exits before reading its input.
  When opted in, each hook is time-limited (5 seconds, 1 second at session end,
  tool events in the background) and its errors are reported without denying the
  action. It can still add a short delay.
- Codex loads no hooks from this plugin.
- Commands the skill suggests run under your agent host's configured permissions;
  if your host auto-approves commands, they run without a prompt.
- Viewer access requires its launch URL; treat the URL and `.pod/` as private.

## Changes and contact

Changes to this page are made in the repository, and its history shows each
revision. Ask questions or report a privacy problem through
[GitHub issues](https://github.com/lmeirosu/research-pods/issues) without
including sensitive data; report vulnerabilities as [SECURITY.md](../SECURITY.md)
describes. See also [observer access and privacy](observer.md#local-access-and-sharing).
