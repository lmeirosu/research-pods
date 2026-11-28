# Privacy

This page describes what Research Pods (the `research-pods` runtime and the
`research-pods` agent plugin for Claude Code and Codex) does with data. It is the
privacy policy linked from the plugin listings. Research Pods is open-source
software that you run on your own computer; the maintainer operates no service
for it and receives nothing from it.

## Summary

- Research Pods has no account, server, analytics or telemetry. The maintainer
  collects no personal data from you through the software.
- What the runtime writes stays in folders you choose on your computer.
- Claude Code, Codex and any task tools you run have their own data handling,
  which this page does not change.

## What is stored, where and why

Everything below is written by the runtime, as your own user, only when you run a
`research-pods` command or opt a Claude Code session in.

| Data | When | Where | Purpose |
| --- | --- | --- | --- |
| Pod note, review record, research records and decisions | You or a session run `research-pods` commands | The pod folder you choose | The shared research record |
| Run receipts and task logs (`runs/ID/runner.log`) | You run `research-pods dashboard run` or `harness run` | The pod folder | Show what ran, its exit status and its real output |
| Registered session entries (provider, host ID, thread or session ID, chosen agent ID) | You register a session | The pod's private `.pod/` folder | Attribute work to the session that did it |
| Claude Code lifecycle receipts: event kind, session and prompt IDs, documented reason values, local receipt time | Only for a Claude Code session launched with `RESEARCH_PODS_POD` set, through the plugin's hooks | The pod's private `.pod/` folder | Show whether a registered session is working, idle or ended |
| Viewer launch credential | You start the viewer | `.pod/dashboard.json` | Restrict the loopback viewer to you |

Research records, run receipts and lifecycle receipts are appended, not rewritten;
the pod note is an ordinary file you edit. Hashes identify files; they do not
remove their content.

**Not stored.** The Claude Code hooks never store or echo prompts, tool inputs or
outputs, messages, file paths or titles. For registered Codex threads the runtime
reads lifecycle status from the local Codex app-server or its local state and
session files; it returns no prompt, reasoning, tool argument, message text or
account data.

**Content you add.** Task logs contain whatever your task code prints, and records
contain what you or a session write. Research data, personal or participant data,
and secrets can end up there if you put them there. Configure tasks not to print
secrets, and review a pod before sharing any part of it.

## Who receives data

- **No one, from Research Pods.** The runtime makes no model calls and no outbound
  network connections of its own. The optional viewer listens only on `127.0.0.1`,
  behind a per-launch credential that rotates on every restart.
- **Your agent host.** Claude Code and Codex send your conversation, including the
  skill text and any command output they read, to their model provider. That is
  governed by your account with Anthropic or OpenAI, not by Research Pods.
- **Your task tools.** Commands and task harnesses you authorize run with your
  permissions and may use the network or third-party APIs you configure.
- **People you share with.** Anything you copy out of a pod, such as a shared
  snapshot, goes wherever you send it.

## Retention and deletion

Research Pods keeps no copy of anything. Data stays until you delete it: remove a
pod folder to delete its records, logs and receipts. Uninstalling the plugin
(`claude plugin uninstall` or `codex plugin remove`) removes the plugin files and
stops the hooks; it does not delete pods. Removing the runtime environment does
not delete pods either.

## Your controls

- Claude Code hooks do nothing unless you launch the session with
  `RESEARCH_PODS_POD` set; without it the hook exits before reading its input.
- Codex loads no hooks from this plugin.
- Every runtime command runs through your agent host's normal permission prompts.
- Viewer access requires its launch URL; treat the URL and `.pod/` as private.

## Children

Research Pods is a research tool for adults and is not directed at children.

## Changes and contact

Changes to this page are made in the public repository, and its history shows
each revision. Ask questions or report a privacy problem through
[GitHub issues](https://github.com/lmeirosu/research-pods/issues) without
including sensitive data; report vulnerabilities as [SECURITY.md](../SECURITY.md)
describes. See also [observer access and privacy](observer.md#local-access-and-sharing).
