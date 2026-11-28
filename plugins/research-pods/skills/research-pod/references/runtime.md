# Select the Research Pods runtime

Runtime version: `0.2.1`

This skill and its plugins contain guidance and, for Claude Code only, the opt-in
observation hook [below](#register-and-observe-a-session). Installing a plugin
installs no Python package; without the opt-in the hook exits at once and starts
no runtime. The runtime is a Python 3.10+ virtual
environment on Linux or macOS with `research-pods` installed from the wheel or
source checkout of the version above; plugin and runtime are released together.

## Choose one exact executable

1. Use the absolute executable path recorded in the project's `POD.md`, for
   example `/absolute/workspace/environments/pods/bin/research-pods`. If none is
   recorded, inspect the environment the project documents and
   `command -v research-pods`. Use the candidate that reports the version below;
   ask only when several candidates fit or the project's choice is unclear.
2. Run `/absolute/workspace/environments/pods/bin/research-pods --version`. It
   must print `research-pods 0.2.1`, the release of this skill.
3. Record the checked path in `POD.md` and use it for every command in the pod.
   Shell variables do not persist between agent tool calls, so write the absolute
   path each time. Do not substitute `python -m research_pods`, a checkout's
   `tools/pod_*.py` wrappers or another environment's command.

If no candidate matches, because the command is missing, `--version` is rejected
(an older runtime) or another release answers, install or upgrade Research Pods
when the project's existing authorization covers it: a new virtual environment
from the matching wheel or checkout, as its install guide shows. Otherwise report
the checked paths and what was found. Do not change unrelated packages or
environments. Moving a virtual environment breaks its absolute paths: recreate it
and record the new executable.

An existing pod's `pod.json` records the runtime that created it as
`framework_version`. That is provenance, not a requirement. Continuing the pod
with a newer runtime is an operational upgrade: note the old and new versions in
`POD.md`, never edit `pod.json`, and confirm the pod still reads
(`research show POD --compact`, `dashboard snapshot POD`) before consequential
work. While the major version is 0 a minor-version change may alter commands or
record schemas; on a read failure, stop and report it instead of repairing records.

## Commands

Run `research-pods GROUP SUBCOMMAND --help` for exact arguments. In the examples
`research-pods` stands for the checked absolute path.

| Need | Group | Subcommands |
| --- | --- | --- |
| Create or inspect a pod | `pod` | `init`, `show`, `capture` |
| Viewer, identities and work reports | `dashboard` | `start`, `stop`, `url`, `snapshot`, `register-agent`, `report`, `record` |
| Tracked process with a real receipt | `dashboard` | `run` |
| Copied work snapshots | `dashboard` | `seal-work`, `work-snapshot` |
| Task harness ([reference](harness.md)) | `harness` | `create`, `check`, `run`, `diff`, `revise`, `impact`, `validate` |
| Research records | `research` | `show`, `direction`, `choose`, `source`, `finding`, `audit`, `audit-result`, `memory`, `reading` |
| Optional numerical adapters | `science` | `audit`, `paired`, `predict` |

```sh
research-pods pod init /absolute/project/pod --name my-question --no-dashboard
research-pods dashboard run /absolute/project/pod --id run-01 --owner methods --goal "QUESTION" -- COMMAND ARGS
research-pods research show /absolute/project/pod --compact
```

`dashboard run --owner` names the registered agent ID that reports owning the
run; pass your own (`methods` above). Without it no owner is recorded, or a run
planned earlier keeps its planned owner; nothing is inferred from the host.
Ownership is reported attribution, not observed execution identity.

Research-record writes take `--file JSON --at REVISION` from `research show` and
reject a stale revision instead of overwriting concurrent work. The
`science` adapters need the `science` extra (NumPy, pandas, SciPy, scikit-learn)
in the same environment; core commands need no third-party package.

`pod init` refuses an existing directory and writes `POD.md` (compact note),
`REVIEW.md` (handoff and closure record), `pod.json`, `checkpoints/` and
`observations/`.

## Register and observe a session

Register only a session that actually takes part, under the provider of the host
it runs in; never a role name, a parent host's identity or an unrelated session.
Nothing registers or observes a session automatically. Pass the identity
explicitly from the host you are running in:

```sh
research-pods dashboard register-agent /absolute/project/pod --id methods --provider codex --thread-id "$CODEX_THREAD_ID"
research-pods dashboard register-agent /absolute/project/pod --id methods --provider claude --thread-id "$CLAUDE_CODE_SESSION_ID"
```

Claude Code sets `CLAUDE_CODE_SESSION_ID` to the current session UUID in its Bash
tool and hook processes. Without `--thread-id`, registration reads the selected
provider's variable, which only works inside that actual host, and refuses when
both variables are set: one is then inherited from a parent host. An inherited
`CODEX_THREAD_ID` is never a Claude session ID. Whoever launches a Claude session
can instead register a fresh UUID first and start `claude --session-id UUID`.
`/clear` or a forked session gets a new ID that must be registered again.

Codex threads are observed by a running dashboard. Claude Code sessions are
observed only through the plugin's hooks, and only when the environment that
launches `claude` opts in for that one launch (not a shell profile):

```sh
RESEARCH_PODS_POD=/absolute/project/pod RESEARCH_PODS_AGENT=methods \
RESEARCH_PODS_EXECUTABLE=/absolute/workspace/environments/pods/bin/research-pods claude
```

Hooks inherit the running `claude` process's environment: exporting these
variables in a Bash tool call does not opt the current session in, so start or
resume `claude` with them. Registration alone is not an opt-in.
`RESEARCH_PODS_EXECUTABLE` is the checked absolute path above; when unset the
hook uses `research-pods` from that environment's `PATH`. Without
`RESEARCH_PODS_POD` the hook exits quietly. With it, each event runs
`research-pods dashboard hook claude`, which keeps only the event kind,
session/prompt IDs and local receipt time for the registered session. It stores
no prompts or tool data, adds no context, approves nothing and never blocks work;
a missing runtime or rejected event is a short non-blocking notice.

`Stop` ends a turn (idle), `StopFailure` ends it with an API error and
`SessionEnd` ends the session (ended, never idle). Tool events refresh a running
turn. A receipt older than the pod's `max_age_seconds` (300 s by default) reads
unknown, and so does a session whose hooks never ran: plugin disabled, opt-in
absent, runtime missing or session unregistered. Check with
`research-pods dashboard snapshot /absolute/project/pod`. Receipts are same-user
observations, not consent, review or scientific acceptance.

The longer product guides and editable examples ship only in the source checkout
and source distribution (`docs/`, `examples/`); this skill does not depend on them.
