# Observe work and recover context

The local viewer shows reported assignments, run receipts, registered outputs and
available Codex activity/communication evidence. It is a read-only observer, not
an agent-control panel. Python starts the bundled UI; normal viewing requires no
Node build or CDN. The viewer assets are included in the installed package.

```sh
research-pods dashboard start /absolute/project/pod
research-pods dashboard register-agent /absolute/project/pod \
  --id methods --host-id local --thread-id ACTUAL_CHAT_ID
research-pods dashboard snapshot /absolute/project/pod
research-pods dashboard stop /absolute/project/pod
```

Register actual existing identities. A role label, reported handoff or animation
does not prove delivery, readback or agreement. Setup and registration create no
agent. Keep routine work quiet: report consequential changes once and reference
existing outputs rather than copying narratives or sending heartbeats.

## Read the state correctly

| View | Meaning |
| --- | --- |
| Runtime observation | Dated source evidence of active/idle/error where available; stale, missing, future or unsupported observations stay unknown |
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
| `agent` | `name`, `role`, `host_id`, `thread_id`, `checkpoint`, `reported` |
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
output, so configure tasks not to print secrets.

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
adds no model calls; Codex and chosen task tools have their own network behavior.
