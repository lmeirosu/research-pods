# Task harness specification

A harness pins the executable basis for one task: its scientific contract, local
files, command, checks, environment and authority limits. Keep the specification
and task files in the owning project, beside each other. Paths are relative to the
`--project` directory; hidden, absolute, parent and credential-like paths are
rejected. Give pod, spec and project as canonical absolute paths: a symbolic-link
ancestor is refused (on macOS `/tmp` and `/var` are links into `/private`).

```json
{
  "schema_version": 1,
  "id": "group-difference",
  "title": "Difference in mean outcome between two declared groups",
  "science": {
    "question": "Does group B have a higher mean outcome than group A?",
    "unit": "One participant row; each participant appears once.",
    "estimand": "Mean outcome in B minus mean outcome in A, in outcome units.",
    "outcomes": "Outcome column, finite numeric; result.json reports the difference.",
    "exclusions": "Rows with a missing or nonfinite outcome are counted and reported, never dropped silently.",
    "splits": "Not applicable: no training or evaluation split.",
    "intervention": "Not applicable: observational groups; no assignment is performed.",
    "evaluation": "Known-answer and adverse cases derived by hand before the task code."
  },
  "files": [
    {"id": "task", "path": "task.py", "kind": "code"},
    {"id": "check", "path": "check.py", "kind": "code"},
    {"id": "data", "path": "data.csv", "kind": "data"}
  ],
  "command": {"script": "task", "args": ["{file:data}", "{output}"]},
  "checks": [
    {"id": "known-answer", "script": "check", "args": ["{file:data}", "{output}"],
     "required": true, "scope": "Hand-derived differences, a sign reversal and invalid rows"}
  ],
  "environment": "Python 3.10+ standard library only.",
  "authority": "Runs within the project's existing local execution authorization; this text grants none.",
  "limitations": ["A pass checks the arithmetic contract, not the causal or population claim."]
}
```

Every key above is required and no others are accepted. Each `science` value is
text or `null`. Keep a field `null` while it is unknown: the harness reports it not
assessed and `run` will not execute the task until it is resolved. Write
`Not applicable: reason` only when the field genuinely does not apply, as `splits`
and `intervention` do in this example; never to unblock a run. File `kind` is
`code`, `data`, `environment`, `contract` or `context`; scripts must be pinned `.py`
code files. Arguments may use `{file:ID}` for a pinned file and `{output}` for the
new output directory; nothing runs through a shell.

Each check script writes `check.json` into its `{output}` directory with exactly
`status` (`pass`, `fail` or `not-assessed`), a nonempty `summary` and a
`limitations` list of strings. A nonzero exit is a failure and a missing
`check.json` is not assessed. Derive expected values independently of the task
code and include at least one case that rejects a plausible wrong implementation,
such as reversed group order or a pooled mean.

```sh
research-pods harness create POD --spec /absolute/project/task/spec.json \
  --project /absolute/project/task
research-pods harness check POD --harness group-difference --revision 1 --run-id check-01
research-pods harness run POD --harness group-difference --revision 1 --run-id analysis-01
```

`run` repeats the checks on the current pinned files and executes the task only when
every required check passes. Inspect the receipts it prints. A run ID or output can
never be reused; keep failed and not-assessed attempts. For a changed task, compare
with `harness diff POD --harness ID --revision N --spec SPEC --project DIR`, then
`harness revise` with `--reason` and each `--change` class (`operational`,
`scientific`, `authority`) that applies. Task Python runs with your permissions:
file pinning is not a sandbox, network control or budget limit.
