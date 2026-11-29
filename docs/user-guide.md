# Research Pods user guide

This handbook takes you from installation to a real inquiry. It explains what a
pod is, walks through a first run you can copy line by line, then shows how to
brief collaborators, adapt a task, customise a pod and keep the evidence usable.
Exact field-level behavior lives in the focused references linked at each step.

1. [How a pod fits your research](#1-how-a-pod-fits-your-research)
2. [Install](#2-install)
3. [Your first pod in ten minutes](#3-your-first-pod-in-ten-minutes)
4. [Start a real inquiry](#4-start-a-real-inquiry)
5. [Adapt without losing meaning](#5-adapt-without-losing-meaning)
6. [Examples by question](#6-examples-by-question)
7. [Customise a pod](#7-customise-a-pod)
8. [Read, resume, share and back up](#8-read-resume-share-and-back-up)
9. [Update and roll back](#9-update-and-roll-back)
10. [Boundaries and help](#10-boundaries-and-help)

Working with several sessions over a longer inquiry? [Team memory](team-memory.md)
is a short companion on who worked out what and how a newcomer joins.

## 1. How a pod fits your research

| Idea | What it means in practice |
| --- | --- |
| Research project | Your repository or folder. It owns the data, code, budget and decisions. |
| Pod | One question inside that project, with its note (`POD.md`), review record (`REVIEW.md`) and saved evidence. Start a new pod for a new question. |
| Sessions | Real Codex or Claude Code chats that you open. They read, build, run and interpret through their own host tools. |
| Task harness | The executable basis for one task: question, unit, quantity, files, command and checks, frozen as numbered revisions. |
| Evidence | Run receipts, logs, outputs and check results written by the runtime. They show what happened, not whether it was good science. |
| Next decision | What the result changes: continue, revise, narrow the claim, hold or stop. |

**You configure:** the question, sources and data access, budget, which sessions take
part, the measurement and its checks. **The host keeps:** model choice, login,
permissions, tool approval and costs. **Research Pods supplies:** a local runtime
(`research-pods`), task harnesses, optional records and a read-only browser
viewer. It does not launch agents, call a model, provide an API key, control your
host or certify scientific acceptance.

**What the skill changes.** The `research-pod` skill asks a session to state the
unit, quantity and strongest rival before a consequential run, to write a check that
could fail, to preserve failed attempts, and to send findings to whoever depends on
them. Routine edits need no pod ceremony.

**Small or larger.** A small pod is one session, `POD.md` and perhaps one harness;
many questions need nothing more. A larger pod adds peers on one or both hosts,
several harnesses and the optional records of [section 7](#7-customise-a-pod). When
several sessions work on one question for a while, who worked out what and what
depends on it becomes part of the work itself; [team memory](team-memory.md) shows
how to keep that visible with existing commands.

## 2. Install

You need macOS or Linux, Python 3.10 or newer, and Claude Code and/or Codex. Node
is not needed. There are two parts: the **plugin**, which teaches your host the
`research-pod` skill, and the **runtime**, the `research-pods` command the skill
runs. Install the plugin first, then the runtime. Git is needed for the repository
marketplace and the optional tutorial files.

### Add the agent plugin

Add this project's public GitHub marketplace to your host, then install the
plugin from it. The plugin has not yet been submitted to Anthropic's or OpenAI's
official plugin directories, so a host's built-in catalog does not list it.

In Claude Code:

```sh
claude plugin marketplace add lmeirosu/research-pods
claude plugin install research-pods@research-pods
```

In OpenAI Codex:

```sh
codex plugin marketplace add lmeirosu/research-pods
codex plugin add research-pods@research-pods
```

Then start a **new** session so the host discovers the skill itself; a chat that
was already open may not pick up the change. The skill appears as
`research-pods:research-pod`. A session that merely reads `SKILL.md` as a file has
not loaded the plugin. Host login is separate and unchanged. Offline archives,
updates and removal are in [agent plugins](getting-started.md#use-the-agent-plugins).

### Choose a workspace

These variables keep every path consistent. They last only for the current
terminal; paste the block again in a new terminal. Change `PODS_WORK` if you
prefer another location, but do not reassign `HOME`.

```sh
PODS_WORK="$HOME/research-pods-work"
PODS_VERSION="0.2.1"
PODS_SRC="$PODS_WORK/src/research-pods-$PODS_VERSION"
PODS_ENV="$PODS_WORK/environments/pods-$PODS_VERSION"
PODS="$PODS_ENV/bin/research-pods"
```

The runtime environment (`PODS_ENV`), the optional tutorial source (`PODS_SRC`)
and your research projects stay in separate directories. The installed runtime
never needs the source.

### Install the runtime

The plugin installs no Python package. Install the runtime from
[PyPI](https://pypi.org/project/research-pods/0.2.1/) into its own environment:

```sh
mkdir -p "$PODS_WORK/environments"
python3 -m venv "$PODS_ENV"
"$PODS_ENV/bin/python" -m pip install "research-pods==$PODS_VERSION"
"$PODS" --version
```

Expected: `research-pods 0.2.1`, the plugin's version. `"$PODS"` is the exact
executable the skill uses; give its absolute path (`echo "$PODS"`) to a session. A
session installs or upgrades the runtime only when you have authorized it. With a
supplied wheel instead, install its file path, for example
`"$PODS_ENV/bin/python" -m pip install "$PODS_WORK/downloads/research_pods-0.2.1-py3-none-any.whl"`.

### Get the tutorial files

The tutorial below and the editable examples copy files from the tagged source,
which the wheel does not include. Fetch it once:

```sh
mkdir -p "$PODS_WORK/src"
git clone --branch "v$PODS_VERSION" https://github.com/lmeirosu/research-pods.git "$PODS_SRC"
```

Git prints a "detached HEAD" note for the tag; that is normal. Skip this step if
you go straight to [your own question](#4-start-a-real-inquiry).

## 3. Your first pod in ten minutes

This tutorial uses the bundled arithmetic fixture: the mean of `[2, 4, 6]`. It is
deliberately tiny so you can see every file the runtime writes.

### Set up the paths

```sh
PROJECT="$PODS_WORK/projects/first-steps"
TASK="$PROJECT/tasks/mean"
POD="$PROJECT/pods/first-mean"
mkdir -p "$TASK" "$PROJECT/pods"
cp "$PODS_SRC/templates/harness/mean.json" "$PODS_SRC/templates/harness/mean_task.py" \
  "$PODS_SRC/templates/harness/mean_check.py" "$PODS_SRC/templates/harness/sample.json" "$TASK/"
```

### Read the check before anything runs

```sh
cat "$TASK/mean.json" "$TASK/mean_check.py"
```

`mean.json` states the question, unit, quantity and the expected outcome (mean 4).
`mean_check.py` is what makes that meaningful: it requires the right answer for
`[2, 4, 6]`, a sign reversal, a zero mean and a single value, and it requires
rejection of an empty list, a boolean, `NaN` and a string. A sum, a sign error or
silent acceptance of bad input would fail. Ask the same of any real check: which
wrong implementation would it catch?

### Create the pod and the harness

```sh
"$PODS" pod init "$POD" --name first-mean --no-dashboard
"$PODS" harness create "$POD" --spec "$TASK/mean.json" --project "$TASK"
```

`pod init` prints the new `pod.json` path and refuses an existing directory.
`harness create` prints JSON with `"harness_id": "arithmetic"`, `"revision": 1` and
`"authority_granted": false`: the manifest describes authority, it never grants it.

### Check, then run

```sh
"$PODS" harness check "$POD" --harness arithmetic --revision 1 --run-id check-01
"$PODS" harness run "$POD" --harness arithmetic --revision 1 --run-id analysis-01
```

Each prints a long receipt. Read its top-level `"status"` and `"execution"`:
`pass`/`checks-only` for the check, then `pass`/`complete` for the run. The nested
`validation` block shows `check:arithmetic` as `not-assessed`; that is the
readiness view before the fresh check ran, and the `checks` list holds its result.

### Look at the evidence

```sh
cat "$POD/runs/analysis-01/outputs/result.json"
cat "$POD/runs/analysis-01/checks/arithmetic/check.json"
ls "$POD/runs/analysis-01"
```

Expected result: `{"mean": 4.0, "count": 3, "units": "fixture units", ...}`, and a
check with `"status": "pass"`. The run folder also holds `harness-receipt.json`
(the full receipt), `runner-receipt.json` (process state `complete`, return code 0),
`runner.log` (what the task printed) and `work/` (the exact copied inputs). Check
processes get their own folders, such as `runs/analysis-01-check-1/`.

### Open and stop the viewer

```sh
"$PODS" dashboard start "$POD"
```

It prints a local link like `http://127.0.0.1:PORT/#TOKEN`. Open it to see the
runs and artifacts. The token is a credential: do not paste it into issues or
chats. `"$PODS" dashboard url "$POD"` prints it again. When finished:

```sh
"$PODS" dashboard stop "$POD"
```

The reply says the dashboard stopped and that agents and experiment processes are
unchanged. The viewer only reads; stopping it never stops a computation.

This first pod has no sessions yet. Once sessions are registered
([Working with peers](#working-with-peers)), the same viewer shows them as cards
around the pod's shared work, with lines for recorded messages and badges for new
decisions, results and outputs. In this recording of a real run, six sessions join
one by one, two cards are dragged outward and the pod grows, and a saved decision
is opened:

https://github.com/user-attachments/assets/7d87dfef-a28f-43d9-999d-7a5173697544

*Play the 30-second recording above (no sound; three parts in order, sped up about
five times; the pointer was drawn for the recording). Offline or in a local copy,
open [the MP4](assets/research-pods-dashboard.mp4) or
[the player page](assets/research-pods-dashboard.html), which plays it with
controls.*

### What this did and did not establish

The process completed, the inputs matched their pins, and the check's separately
specified expected values passed. The check imports the task's `mean` function, so
it tests that implementation on the listed cases; it is not peer review. It
says nothing about whether a mean is the right quantity for any real question;
there is no sample, population or uncertainty here. In real work, that judgment is
the part you and your collaborators still have to make.

### Trying again

Run IDs and pods are never overwritten. Repeating `--run-id analysis-01` fails with
"use a new run ID"; use `analysis-02`. To start over, choose a new pod path such
as `"$PROJECT/pods/first-mean-02"` and keep the first one as a record.

## 4. Start a real inquiry

<img src="assets/research-pods-question-to-plan.png" width="560" alt="Four bees join complementary halves of a research plan around a shared question.">

Create a pod for your actual question, then print the absolute paths your
sessions will need, because agents do not see your shell variables:

```sh
POD="$PROJECT/pods/my-question"
"$PODS" pod init "$POD" --name my-question --no-dashboard
printf 'Runtime: %s\nPod: %s\n' "$PODS" "$POD"
```

### A reusable starter brief

Paste this into a new Codex or Claude Code session, filled in:

```text
Use the research-pods:research-pod skill.
Runtime: <printed runtime path>. Pod: <printed pod path>.
Question: <what we want to know and why it matters>
Sources and data: <paths, licences, what may be read or sent to the model provider>
Unit and quantity: <who or what is counted, and the exact quantity>
Strongest rival: <another explanation that could produce the same result>
Checks before the consequential run: <known answer, adverse case, invalid input>
Budget and authority: <time, compute, money, installs or downloads allowed>
Next decision: <what a favourable, adverse or ambiguous result would change>
Report: supported conclusion, surviving rival, evidence paths, next step.
```

The session records the runtime path and question in `POD.md`, builds task code
and checks in your project, and runs them through the harness or `dashboard run`.
Plain sentences work as well as the form; the [README](../README.md#get-started)
shows a brief written that way.

### What to ask during the work

Short, specific requests keep the practice working after the first brief:

| When | Ask |
| --- | --- |
| Before code exists | "Write down the unit, the quantity and the strongest rival in POD.md, and say what each result would change." |
| Before the consequential run | "Show me the check. Which wrong implementation would it catch? Add a hand-made known answer if there is none." |
| After a surprise | "Keep the failed run. Compare continuing, one alternative and stopping, and say which evidence decides." |
| When a peer objects | "Answer peer-b's objection with a changed file, a reason to keep it, or a narrower claim, and record which." |
| Before stopping for the day | "Update POD.md with the next dependency and exact revisions so a new session can resume." |
| When resuming | "Read POD.md, check the pinned sources and running jobs, then tell me the next unfinished step before acting." |

### A realistic scenario: informative repeated measurements

Suppose a sensor log has one row per reading, with an `error` column, and you want
the typical calibration error of the *devices*. Some devices report twenty times,
others twice. A per-row mean weights frequent reporters heavily; the question
concerns devices. Brief it as:

- **Unit and quantity:** device; mean over devices of each device's mean error.
- **Rival:** the per-row figure mostly describes the devices that report often,
  which may differ from the rest.
- **Check first:** a hand-made fixture where device A has four readings of 0 and
  device B one reading of 10. The per-row mean is 2; the per-device mean is 5. A
  correct implementation must return 5.

This settles the weighting only. A claim that something *changed* the error would
also need a justified design for assignment and for missing readings.

If the same log later feeds a predictive model, the leakage version of this
problem is one device appearing in both training and evaluation. Declare the
device as the group so the optional table audit can flag cross-split reuse
([science](science.md#audit-a-table)).

### Working with peers

Use a second session when perspectives genuinely differ, for example:
"Before reading peer-a's plan, derive the unit, quantity and one rival from these
sources." Keep that first contribution, then reconcile. Roles can be flat or rotate
per task; no leader, worker or auditor hierarchy is required.

What matters is consequential readback. A useful message names the finding, its
implication, the exact file or revision and the response needed. A useful reply
changes an artifact, keeps it with a reason, narrows the claim or holds it
explicitly. Progress updates, heartbeats and summaries copied between chats are
noise. [Scientific practice](practice.md) explains this in more depth, and
[team memory](team-memory.md) shows how requests, replies, published outputs and
`depends-on` links let a newcomer find whom to ask.

### Register the sessions

Registration lets the viewer show a session; it does not create or message one.

**Codex:** ask the session to register itself with its absolute paths, for example
`<runtime> dashboard register-agent <pod> --id peer-b --provider codex --thread-id "$CODEX_THREAD_ID"`.
A running dashboard then observes that thread.

**Claude Code:** observation needs both registration and a launch opt-in. In your
own terminal (not inside Claude), register a fresh lowercase UUID and launch with it:

```sh
SESSION_ID="$(python3 -c 'import uuid; print(uuid.uuid4())')"
"$PODS" dashboard register-agent "$POD" --id peer-a --provider claude --thread-id "$SESSION_ID"
RESEARCH_PODS_POD="$POD" RESEARCH_PODS_AGENT=peer-a RESEARCH_PODS_EXECUTABLE="$PODS" \
  claude --session-id "$SESSION_ID"
```

Alternatively, launch `claude` with the three variables and ask the session to
register `"$CLAUDE_CODE_SESSION_ID"` from its Bash tool. Exporting the variables
inside a running session does not opt it in. `/clear` or a fork starts a new
session that must be registered again. Details: [observer](observer.md#observe-a-claude-code-session).
The skills-only Claude directory delivery has no hooks: without hook receipts its
sessions read unknown however they are launched, and their work shows only through explicit records such
as `dashboard run` receipts and `dashboard report`.

## 5. Adapt without losing meaning

<img src="assets/research-pods-evidence-to-decision.png" width="560" alt="Bees inspect an unexpected mismatch, record it and revise the test together.">

Every harness revision names its kind of change:

| Change | Example | Consequence |
| --- | --- | --- |
| `operational` | A recorded implementation or environment change: a stronger check, a new runtime environment, a moved task folder | Review whether the intended contrast is preserved; the label alone does not make results comparable |
| `scientific` | A change to the quantity, design, data or data policy: unit, weighting, exclusions, outcome, inputs | Earlier evidence keeps its original scope; compare across the change only with a stated reason |
| `authority` | Changed limits on what the task may do | Record who decided and why |

`harness diff` reports the changes it can detect, and `revise` refuses a label
that omits one. Detection is not judgment: a code edit marked operational can
still change a weighting, so read the diff.

### A short runnable revision

Continuing the tutorial pod (`POD="$PROJECT/pods/first-mean"`), add a non-integer
known answer to the check, compare, revise and rerun:

```sh
POD="$PROJECT/pods/first-mean"
python3 - "$TASK/mean_check.py" <<'EOF'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
text = path.read_text()
for old, new in [
    ("([7], 7)]", "([7], 7), ([1, 2], 1.5)]"),
    ('"Four known means', '"Five known means'),
]:
    assert text.count(old) == 1, f"expected exactly one {old!r} in {path}"
    text = text.replace(old, new, 1)
path.write_text(text)
print("Added the known answer [1, 2] -> 1.5")
EOF
"$PODS" harness diff "$POD" --harness arithmetic --revision 1 --spec "$TASK/mean.json" --project "$TASK"
"$PODS" harness revise "$POD" --harness arithmetic --revision 1 --spec "$TASK/mean.json" --project "$TASK" \
  --change operational --reason "Add a non-integer known answer; task, data and estimand unchanged"
"$PODS" harness check "$POD" --harness arithmetic --revision 2 --run-id check-r2-01
"$PODS" harness run "$POD" --harness arithmetic --revision 2 --run-id analysis-r2-01
```

The edit stops with an `AssertionError` instead of silently doing nothing if the
file is not the one expected (for example, if you already ran it). `diff` reports
`"class": "operational", "field": "file:check"`. `revise` creates revision 2 under
`harnesses/arithmetic/v000002/`. The new check summary reads "Five known means,
four invalid inputs and current data checked"; the run again gives mean 4.0, and
revision 1 with its receipts is untouched. If you had edited `sample.json`
instead, `diff` would report a `scientific` change to `file:sample`, and marking it
`operational` would be refused.

For consequential reuse of earlier results, attach a named impact assessment; see
[harness revisions](harness.md#revise-without-erasing-meaning) and the
[harness-impact example](../examples/harness-impact/README.md).

### Progress is not always a pivot

A failed check that stops a flawed analysis, a claim narrowed to what the data
support, or a plan retained after a challenge are all results worth recording in
`POD.md` or `REVIEW.md`. Keep the failed attempt; do not weaken a criterion just to
pass it.

## 6. Examples by question

All examples are authored teaching fixtures with exposed answers, run from the
checkout. They are not benchmarks or evidence that pods improve research.

| If you are asking… | Read or run |
| --- | --- |
| Am I computing the quantity the question needs? | [Scientific framing](../examples/scientific-framing/README.md) (hand arithmetic) |
| What does a full workflow with records look like? | [Research workflow](../examples/research-workflow/README.md): `python3 examples/replay.py workflow` reports `"criterion_met": false` and a passing arithmetic check |
| Does this code change preserve the meaning? | [Harness impact](../examples/harness-impact/README.md) |
| How is a correction handed off and preserved? | [Consequential handoff](../examples/consequential-handoff/README.md) |
| Lower variance or lower error? Pooled or per-group? | [Numerical inquiries](../examples/live-inquiries/README.md) (science environment) |
| Training-only prediction; repeated units | [Scientific tasks](../examples/science/README.md) (science environment) |

The science adapters (pandas table audit, SciPy paired estimate, scikit-learn Ridge
baseline) are optional and narrow. They are not a training suite; most analyses
use tools chosen for the task ([science](science.md)).

## 7. Customise a pod

**The note.** `POD.md` is yours: keep only the sections that matter now. Record the
checked runtime path there.

**Peers.** Register only sessions that take part. `--role` is a free-text label you
can change; `--name` is a display name.

**Task-local tools.** Two routes:

- `dashboard run` records any command, so a task can use its own environment:
  `"$PODS" dashboard run "$POD" --id fit-01 --goal "Fit the agreed model" -- "$TASK_ENV/bin/python" fit.py`.
  Here `TASK_ENV` stands for an environment you created for the task.
- Harness tasks run under the Python of the runtime that executes `harness run`,
  and its identity is pinned. For libraries, install Research Pods into the task's
  environment (as [science](science.md#set-up-the-tested-environment) shows) and use
  that environment's `research-pods` for that pod. Installing packages later changes
  the identity: the check is blocked until an `operational` revision records it.

**Checks.** Write them before the task: a known answer derived separately, an
adverse case the wrong method would fail, and invalid inputs. Mark essential checks
`"required": true`. See [harness](harness.md).

**Skills.** Do not edit the installed shared skill. Put project-specific guidance
in your project's own agent instructions or a project-level skill.

**Models and resources.** Choose models, effort and compute in the host or project.

**Records.** Optional. Add them when something would otherwise be lost: a *finding*
for a claim with its rival and limits, an *audit* for a bounded inspection, a
*memory* for a position later sessions should reuse, a *reading* when a source
changed a decision. Schemas: [records](records.md). For outputs published under
their author, dependency links and direct requests between sessions, see
[team memory](team-memory.md#the-carriers-you-already-have).

## 8. Read, resume, share and back up

**Where things are.** `POD.md` and `REVIEW.md` at the pod root; `harnesses/ID/v00000N/`
for frozen revisions; `runs/RUN-ID/` for receipts, logs and outputs; `.pod/` for
private runtime state. `"$PODS" dashboard snapshot "$POD"` prints a dated JSON view
of the pod. Without a running dashboard it reads saved evidence and does not poll
Codex threads for fresh activity.

**Ending a session.** Stop the viewer if you like. Closing a chat or the viewer does
not stop a process started elsewhere; check the actual job before restarting it.

**Resuming.** Read `POD.md` and the session's checkpoint, then confirm current state:

```sh
"$PODS" research show "$POD" --compact
"$PODS" dashboard snapshot "$POD"
```

Verify source revisions and running jobs before acting; never restart data
collection from a stale summary. A session joining a team already at work also
reads who owns what and which requests are open
([join work already under way](team-memory.md#join-work-already-under-way)).

**Reviewing and reproducing.** Rerun a check on a revision with a new ID, for
example `--revision 2 --run-id check-r2-repeat` in the tutorial pod. A check
re-reads the task folder, so `harness validate` first shows whether its files and
environment still match. After the section 5 edit, revision 1 reports
`source:check` as `fail`. That is the pin working; its earlier receipts still stand.

**Sharing.** Share selected, reviewed artifacts, not the whole pod, the launch link
or `.pod/`. For a stable copy with declared contributions, use `seal-work`
([records](records.md#capture-selected-work)).

**Backing up and moving.** A pod preserves only the files a harness declared and
pinned, plus evidence you registered; it is not a copy of every input. A backup
therefore needs the project's raw inputs, task code and environment recipe as well
as the whole pod directory (`cp -Rp`, while nothing is running). Never edit receipts
or manifests.

Harness revisions record the task folder's absolute path. A copied pod reads fine
but still points at that original folder, so before resuming from a copy, run
`harness validate`: its `project` check fails when the original path is unavailable,
and `source:ID` fails when a file there has changed. Then record an `operational`
revision with the intended `--project` (`diff` reports `project location`). A moved
virtual environment breaks; recreate it instead.

## 9. Update and roll back

There are three layers: the **runtime** environment, the host **plugin**, and each
pod's recorded `framework_version`. There is no self-update command.

1. **Runtime.** Install the new version side by side: set `PODS_VERSION` to it,
   rerun the workspace block and [install](#install-the-runtime). The old environment
   stays intact as your rollback.
2. **Plugin.** Remove the old Research Pods plugin and marketplace, then add the new
   source ([commands](getting-started.md#use-the-agent-plugins)). Only Research Pods
   entries change. Start new sessions afterwards.
3. **Each pod you continue.** Note the old and new versions in `POD.md`; leave
   `pod.json` and its `framework_version` unchanged as provenance. Confirm the pod
   still reads with `research show --compact` and `dashboard snapshot`. Existing
   harness revisions pin the old environment, so `harness check` under the new
   runtime is blocked: either continue that harness with the old runtime or record an
   `operational` revision (`diff` reports `runtime environment`). While the major
   version is 0, a minor release may change commands or records; if a read fails,
   stop and report it rather than repairing files.

**Rolling back:** use the old executable path again and reinstall the plugin from a
checkout or archive of that version. Records written by a newer runtime are not
promised to be readable by an older one, so keep a copy of a pod taken before the
upgrade if rollback matters.

## 10. Boundaries and help

The runtime makes no model-provider calls, and its viewer listens only on loopback.
Codex, Claude Code and your task tools may send context and data they read to their
providers under their own terms; use only data you are permitted to share. The harness runs code with your user
permissions: file pinning is not a sandbox, and an agent with filesystem access can
read evaluation labels, so keep a true holdout outside its reach. Receipts,
seals and recorded agreements show what ran and what was declared; the runtime
checks that referenced IDs exist, not who wrote a record, whether a peer
understood or whether consent was given.

### When something goes wrong

| Symptom | First check |
| --- | --- |
| Wrong version, or `research-pods` not found | `"$PODS" --version`; agents must use the absolute path recorded in `POD.md` ([fix](troubleshooting.md#installation-and-runtime)) |
| The skill is missing in a session | Plugin installed *and* a new session started ([fix](troubleshooting.md#plugins-and-sessions)) |
| A Claude Code session shows `unknown` | `claude` itself was launched with the three opt-in variables and the registered ID matches ([fix](troubleshooting.md#plugins-and-sessions)) |
| `harness check` reports `"execution": "blocked"` | The failing `source:ID`, `project` or `environment` entry in the receipt ([fix](troubleshooting.md#runs-and-harnesses)) |
| "use a new run ID" | Run IDs are permanent; choose the next one, such as `analysis-02` |

- [Troubleshooting](troubleshooting.md) for these and other problems
- [Scientific practice](practice.md), [harness](harness.md), [records](records.md),
  [observer](observer.md) and [science](science.md) for exact behavior
- [Documentation map](index.md) for everything else
