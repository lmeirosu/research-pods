# Observe work and recover context

*Reference. For a walkthrough of registering Codex and Claude Code sessions, see
the [user guide](user-guide.md#register-the-sessions).*

The local viewer shows reported assignments, run receipts, registered outputs,
available Codex activity/communication evidence and opted-in Claude Code lifecycle
receipts. It is a read-only observer, not an agent-control panel. Python starts the
bundled UI; normal viewing requires no Node build or CDN. The viewer assets are
included in the installed package.

```sh
research-pods dashboard start /absolute/project/pod
research-pods dashboard register-agent /absolute/project/pod \
  --id methods --provider codex --host-id local --thread-id ACTUAL_CHAT_ID
research-pods dashboard snapshot /absolute/project/pod
research-pods dashboard stop /absolute/project/pod
```

Register actual existing identities. A role label, reported handoff or animation
does not prove delivery, readback or agreement. Setup and registration create no
agent. Keep routine work quiet: report consequential changes once and reference
existing outputs rather than copying narratives or sending heartbeats.

`--provider` is `codex` (the default, and the meaning of older records without
one) or `claude`. Runtime identity is provider + host + thread, so equal IDs on
two hosts never share evidence; other providers and remote hosts stay unknown.
Without `--thread-id`, registration reads `CODEX_THREAD_ID` or
`CLAUDE_CODE_SESSION_ID` for the chosen provider, and refuses when both are set
because one may be inherited from a parent host. A Claude Code session ID is a
canonical UUID (`${CLAUDE_SESSION_ID}` in a skill). `/clear` and
`--fork-session` start a new session that must be registered again.

## Observe a Claude Code session

Claude Code evidence comes only from hook events of a session that opted in.
The skills-only Claude directory delivery has no hooks, so without hook receipts
its sessions read unknown. Install the full `research-pods` plugin ([agent plugins](getting-started.md#use-the-agent-plugins))
and start the session with the pod, registered agent and checked runtime in its
environment, for that launch only; hooks inherit it:

```sh
RESEARCH_PODS_POD=/absolute/project/pod RESEARCH_PODS_AGENT=methods \
  RESEARCH_PODS_EXECUTABLE=/absolute/workspace/environments/pods/bin/research-pods claude
research-pods dashboard register-agent /absolute/project/pod \
  --id methods --provider claude --thread-id "$CLAUDE_CODE_SESSION_ID"
```

The second command runs inside that session's Bash tool, where Claude Code sets
`CLAUDE_CODE_SESSION_ID`; or register a fresh UUID before launch and start
`claude --session-id UUID`. Hooks inherit the environment of the running `claude`
process, so exporting these variables inside a Bash tool call does not opt that
session in: start or resume `claude` with them. Registration alone is not an
opt-in, and a registered session without receipts stays unknown. The plugin's
Claude-only hook file runs
`/bin/sh hooks/claude-observe.sh` in exec form, so no executable bit or shell
parsing of paths is involved. Without `RESEARCH_PODS_POD` it exits 0 at once and
starts no Python. Otherwise it runs the absolute, executable
`RESEARCH_PODS_EXECUTABLE` (or `research-pods` from `PATH`) as
`dashboard hook claude` with the hook JSON on stdin, discards its stdout and
turns any failure into exit 1 with a fixed message such as
`runtime_not_executable`. The collector accepts `SessionStart`,
`UserPromptSubmit`, `Stop`, `StopFailure` and `SessionEnd`, and `PostToolUse`/
`PostToolUseFailure` (run `async`) as observed tool activity of the current turn.
Codex does not load this hook file.

| Native event | Runtime state |
| --- | --- |
| `SessionStart` (startup, resume, clear, fork) | idle: session loaded, no turn yet |
| `UserPromptSubmit` | active turn, identified by `prompt_id` |
| tool heartbeat of the current turn | active, refreshes the receipt time |
| `Stop` / `StopFailure` | turn ended: idle / error, not scientific success |
| `SessionEnd` | ended: the session terminated |

Receipt times are local; payload times are ignored. Like other runtime evidence a
receipt older than `max_age_seconds` is unknown, so an interrupted, killed or long
tool-bound turn does not stay live. A late event of an ended or superseded turn,
a replayed prompt, compaction, subagent and other events do not change the
state. Only the event kind, session/prompt UUIDs, documented source/reason values,
local times and outcome counts are kept in `.pod/observer/claude/AGENT.json`;
prompts, tool data, messages, transcript paths and titles are never stored,
echoed or executed. Payloads over 1 MiB, malformed JSON, wrong or unregistered
sessions, a `CLAUDE_CODE_SESSION_ID` that disagrees with the payload, symlinked
state and lock timeouts are rejected.

The collector never writes stdout and never exits 2, which Claude Code treats as
blocking. It exits 0 when it records or deliberately ignores an event, or when the
environment has not opted in (then it does not read stdin), and 1 with one fixed
code on stderr when it rejects input or the pod is unavailable. Do not configure
the hook to block on failure. Observation failure therefore leaves work running
and the agent's runtime unknown. Limits: when another `Stop` hook continues a
turn, it shows idle until the next prompt; subagent work is not observed;
receipts are same-user evidence, not authentication or consent.
`dashboard snapshot` without a running dashboard reads these saved receipts but
polls no Codex thread.

## Read the state correctly

| View | Meaning |
| --- | --- |
| Runtime observation | Dated source evidence of active/idle/error (or a Claude Code session end) where available; stale, missing, future or unsupported observations stay unknown |
| Reported assignment | Owner's working/waiting/blocked/done account and next dependency; independent of runtime activity |
| Run receipt | Process lifecycle, exit and captured evidence; completion is not scientific acceptance |
| Artifact health | Whether registered bytes and pins are available/current; a match does not verify their argument |

The observer has bounded refresh/cache behavior. Disconnects, errors or hidden
pages must not revive an old response as current. Polling intervals are targets,
not real-time guarantees. A saved snapshot is a dated view.

## Record work and read the local interface

Agents write through the CLI; the browser has no mutation endpoint. A record is
`{"kind": KIND, "id": ID, "data": {...}}` with one of these kinds:

| Kind | Writable fields |
| --- | --- |
| `agent` | `name`, `role`, `provider`, `host_id`, `thread_id`, `checkpoint`, `reported` |
| `run` | `title`, `goal`, `state`, `owner`, `summary`, `decision`, `progress`, `started_at`, `finished_at` |
| `activity` | `run_id`, `title`, `kind`, `state`, `owner`, `summary`, `progress` |
| `artifact` | `run_id`, `activity_id`, `path`, `label`, `mutable`, `state`, `published_by` |
| `link`, `event` | `run_id`, `source`, `target`, `kind`, `label`; `run_id`, `agent_id`, `summary` |
| `decision`, `communication` | `run_id`, `title`, `summary`, `agreed_by`, `evidence_ids`; `from_agent_id`, `to_agent_id`, `kind`, `run_id`, `summary` |

```sh
research-pods dashboard record /absolute/project/pod --file records.json
research-pods dashboard report /absolute/project/pod --agent methods --run r1 \
  --summary "Measurement defined" --output runs/r1/measurement.md
```

IDs have 1–128 letters, digits, dots, underscores or hyphens. A batch holds 1–100
records and at most 256 KiB; it commits atomically or not at all. Runtime state,
hashes, sizes and timestamps are outputs, not inputs, and only the runner writes
`runner`. A terminal run cannot reopen; retry under a new ID. Register a missing
expected file as `planned`, then again to pin its hash. Sealed artifacts keep
their path and hash; revised evidence needs a new ID. Decisions are reported
agreements among registered agents about registered evidence of the same run; the
server checks references, not consent or validity.

`dashboard run` writes `runs/ID/runner.log`, `runner-status.json` and a terminal
`runner-receipt.json`; receipts omit argument values. Logs are the program's real
output, so configure tasks not to print secrets. `--owner AGENT` reports which
agent ID owns the run, and the viewer shows a live tracked run on that agent's
card. Without it no owner is recorded, or a planned run keeps its owner; none is
invented or inferred from host session variables. Ownership is reported
attribution, not observed execution identity.

The authenticated read API serves `GET /api/snapshot`, `/api/research`,
`/api/events?agent_id=&before=&limit=` (1–100 newest-first, with a `next_before`
cursor), `/api/artifacts/ID` (text preview up to 128 KiB) and
`/api/artifacts/ID/download` (registered file up to 16 MiB). Requests need the
launch token as `Authorization: Bearer` and the local origin; the only POST is
`/api/shutdown`. Larger or changed files stay visible with an unverified or
changed state instead of a silent hash.

## Recover before consequential work

Read the owning project's current note/checkpoint, relevant source revision and
actual job state. Do not repeat acquisition because a summary is stale or a chat
is idle. Preserve old attempts and resolve the next dependency. Reported status
is not a process-liveness proof; inspect the actual runner when that distinction
matters. Stop only jobs within the existing authorization.

## Local access and sharing

The viewer binds to loopback and requires its launch credential. Treat its URL
and the pod's private runtime directory as private. Use the installed CLI for
normal access; HTTP integrations must follow the authenticated current API and
its read-only boundary. Registered files can be previewed/downloaded by someone
with that credential. Logs may contain any content printed by task code; hashes
do not remove sensitive content.

Share reviewed selected artifacts, not an entire working pod. The product's
ignore rules do not configure another research repository. Keep credentials,
unreviewed logs and private session material out of shared outputs. The observer
adds no model calls; Codex, Claude Code and chosen task tools have their own
network behavior.
