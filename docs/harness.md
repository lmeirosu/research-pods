# Construct and run a task harness

*Reference. For a guided first harness and a runnable revision, see the
[user guide](user-guide.md#3-your-first-pod-in-ten-minutes).*

A harness records the executable basis for one task: question/unit/estimand,
outcomes, exclusions, splits, intervention/evaluation, local files, command,
checks, environment and authority limits. Select only the necessary inputs. Task
code belongs to the owning project; the harness is not a catalogue of experiments.

## Build the smallest useful task

Start from the editable `templates/harness/` mean example in the matching source
distribution, or supply your own files. Copy the task inputs to a project directory;
the installed runtime does not import the source checkout. The example's four
files are `mean.json`, `mean_task.py`, `mean_check.py` and `sample.json`.

```sh
research-pods harness create /absolute/project/pod \
  --spec /absolute/project/task/mean.json --project /absolute/project/task
research-pods harness check /absolute/project/pod \
  --harness arithmetic --revision 1 --run-id check-01
research-pods harness run /absolute/project/pod \
  --harness arithmetic --revision 1 --run-id analysis-01
```

Initialize the pod first. Inspect the emitted check and harness receipts. A
required check must pass on the current pinned basis; a zero exit without the
required check evidence is not success. Preserve failed and not-assessed outcomes.
An output location or run ID cannot be reused to overwrite a previous attempt.

Files have explicit roles (`code`, `data`, `environment`, `contract`, `context`).
Commands name a pinned Python script and argument array, using `{file:ID}` and
`{output}` placeholders where needed. Input paths must meet the current relative,
regular-file and size policies. Declare missing scientific fields honestly; text
in the manifest cannot grant permissions or establish validity.

## Revise without erasing meaning

Compare the current revision with the proposed specification/project. Record a
new revision and reason, declaring `operational`, `scientific` or `authority`
changes as appropriate. A code-only diff may still change weights or exclusions.
Automatic comparison never establishes comparability.

```sh
research-pods harness diff /absolute/project/pod --harness arithmetic --revision 1 \
  --spec /absolute/project/task/mean.json --project /absolute/project/task
```

For consequential reuse, attach a named impact assessment: unassessed,
preserve-intended-contrast, or new-exploratory-analysis, with affected contracts,
checks and exposure. A retained claim is attributed judgment. Unreviewed exploration
can still run within its authorization; impact is not an automatic approval gate.
Weakened checks retain their original failure. Evaluation access history is not
erased by a new seed, filename or revision.

## Boundaries

Only declared local files and recorded environment identity are checked. Undeclared
imports, external state, network access and budget enforcement are outside this
adapter. File confinement is not OS isolation: task Python runs with user
permissions. Keep actual runner/check/input provenance and partial failures.
Read [science contracts](science.md) before using an adapter, and
[development](development.md) for executable behavior and compatibility checks.
