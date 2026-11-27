# Select the Research Pods runtime

Runtime version: `0.2.0-rc.1`

This skill and its plugins contain guidance only. Installing a plugin installs no
Python package and starts no process. The runtime is a Python 3.10+ virtual
environment on Linux or macOS with `research-pods` installed from the wheel or
source checkout of the version above; plugin and runtime are released together.

## Choose one exact executable

1. Use the absolute executable path recorded in the project's `POD.md`, for
   example `/absolute/workspace/environments/pods/bin/research-pods`. If none is
   recorded, inspect the environment the project documents and
   `command -v research-pods`. Use the candidate that reports the version below;
   ask only when several candidates fit or the project's choice is unclear.
2. Run `/absolute/workspace/environments/pods/bin/research-pods --version`. It
   must print `research-pods 0.2.0-rc.1`, the release of this skill.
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
research-pods dashboard run /absolute/project/pod --id run-01 --goal "QUESTION" -- COMMAND ARGS
research-pods research show /absolute/project/pod --compact
```

Research-record writes take `--file JSON --at REVISION` from `research show` and
reject a stale revision instead of overwriting concurrent work. The
`science` adapters need the `science` extra (NumPy, pandas, SciPy, scikit-learn)
in the same environment; core commands need no third-party package.

`pod init` refuses an existing directory and writes `POD.md` (compact note),
`REVIEW.md` (handoff and closure record), `pod.json`, `checkpoints/` and
`observations/`. Register each actual host and thread identity; runtime
observation currently reads Codex thread evidence only, so other hosts' activity
stays unknown rather than inferred.

The longer product guides and editable examples ship only in the source checkout
and source distribution (`docs/`, `examples/`); this skill does not depend on them.
