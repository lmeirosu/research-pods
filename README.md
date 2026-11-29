# Research Pods

**Small research teams that build, question and examine scientific computations.**

<p align="center">
  <a href="docs/assets/research-pods-collaboration.mp4">
    <img src="docs/assets/research-pods-collaboration.gif" width="640" alt="Research collaborators work on separate questions, exchange findings and preserve shared evidence.">
  </a>
</p>

*The hive is your project and a cluster of cells is one pod. The bees are your
sessions: each works on its own part, helps a peer when asked, and saves what it
found where the others can use it.*

A **pod** gathers your Codex and Claude Code sessions around one research question
and a shared local workspace. In it they read sources, decide what to measure,
write the task's code and the checks that could prove it wrong, run it, challenge
the interpretation and choose the next step. Each step leaves evidence that a
later session, or a colleague, can inspect and continue.

You bring the question, data access and budget. Your agents work in their own
hosts. Research Pods supplies a short skill that guides their practice, a local
runtime for task harnesses and tracked runs, optional research records and a
read-only viewer.

[Why a pod](#why-a-pod) · [How research happens](#how-research-happens) ·
[What you can do](#what-you-can-do-with-a-pod) · [Get started](#get-started) ·
[Working as peers](#working-as-peers) · [Harnesses and science](#task-harnesses-and-science-tools) ·
[Small or large](#small-pods-and-larger-ones) · [Keep it going](#customise-update-and-recover) ·
[Boundaries](#boundaries) · [Documentation](#documentation)

## Why a pod

An analysis can run correctly and still fail to answer your question. The
measurement can count the wrong unit, a control can quietly stop working, a code
change can alter what is being estimated, or the result can have another
explanation. In a continuing inquiry, the assumptions behind those choices can be
lost as the work is carried forward through successive summaries.

A pod gives the work a way to catch them:

- **Make the question testable.** Name the unit, the quantity and the strongest
  rival, and say what each possible result would change, before the run that
  matters.
- **Check the method separately.** Write known answers and adverse cases that a
  wrong implementation would fail, ideally derived by someone other than the
  author of the code.
- **Keep the evidence.** Inputs, exact code, receipts, failed checks and
  objections stay where they happened, so the work can be inspected or resumed.
- **Let evidence decide the next step.** Continue, revise, narrow the claim, hold
  or stop. A plan kept after a real challenge, or a justified stop, is a result.

Use a pod when a result will inform a decision: choosing between explanations,
building a measurement you need to trust, checking a model for leakage, handing
analysis between sessions or hosts, or work that must survive a pause. Small,
routine edits need no pod.

## How research happens

**Question → measurement and checks → harness run → evidence → next decision.**

<p align="center">
  <img src="docs/assets/research-pods-question-to-plan.png" width="560" alt="Four bees join complementary halves of a research plan around a shared question.">
</p>

*Design together: a measurement and a separately prepared check are joined into
one plan before anything consequential runs.*

1. **You set the question and the limits:** sources, data the agents may read or
   send to their provider, time, compute and what the result should decide.
2. **Sessions shape the plan.** One drafts the measurement; another can first
   derive the quantity and a rival from the sources alone, so a disagreement shows
   up before code exists. Either can challenge the question itself.
3. **The task gets its own tooling.** A session writes the computation and a
   separate check, then freezes both as a numbered **harness** revision that pins
   the exact files, command and environment.
4. **The runtime runs it.** It runs the checks fresh, refuses to start the task if
   a required check fails, and saves receipts, logs and outputs.
5. **Peers read the evidence, not summaries of it**, and the pod's `POD.md` records
   the decision, the surviving rival and the next step.

A passed check confirms the conditions it tests. Whether the result answers your
question is the judgment you and your collaborators make; the pod keeps the
record of how you made it.

### Watch a pod at work

The bees above are an illustration. This is the real read-only viewer during one
research run with six Claude Code sessions:

- four sessions join one at a time, and two more join later;
- cards are dragged outward, and the pod grows around them;
- sessions exchange findings, and a session's history and the shared outputs and
  results are opened;
- a saved decision is marked New and opened to see who agreed and on what
  evidence.

https://github.com/user-attachments/assets/7d87dfef-a28f-43d9-999d-7a5173697544

*Play the 30-second recording above (no sound). It shows three parts of the run in
order, sped up about five times. The pointer was drawn for the recording and
follows the real mouse.*

## What you can do with a pod

| You want to… | What happens in the pod | See it in |
| --- | --- | --- |
| Investigate a question from complementary angles | Sessions derive the quantity separately, compare, and keep the first contributions | [Scientific framing](examples/scientific-framing/README.md): correct arithmetic for the wrong quantity, and a sound plan that rejects a bad challenge |
| Build scientific tooling for this task | Task code, a check with known answers and the environment are frozen together; later revisions say whether they change tooling or meaning | [First pod tutorial](docs/user-guide.md#3-your-first-pod-in-ten-minutes) · [Harness impact](examples/harness-impact/README.md) |
| Run computations and check them | Checks run fresh before the task; a failed required check blocks it; receipts pin what ran | [Research workflow](examples/research-workflow/README.md): a criterion that fails and is kept as the result |
| Respond to evidence | A surprise is kept, compared with alternatives, and leads to a revision, a narrower claim or a stop | [Numerical inquiries](examples/live-inquiries/README.md): error versus variance, pooled versus per-species |
| Exchange findings that matter | An objection goes to the contributor whose work depends on it; the reply changes an artifact, keeps it with a reason or narrows the claim | [Consequential handoff](examples/consequential-handoff/README.md): a seeded wrong quantity, its correction and a rejected challenge |
| Avoid leakage and wrong units in prediction | Optional adapters audit grouped splits and fit a training-only baseline | [Scientific tasks](examples/science/README.md) |
| Continue across sessions and hosts | A new session reads the note, checks pinned sources and actual jobs, and picks up the next dependency | [Resume a pod](docs/user-guide.md#8-read-resume-share-and-back-up) · [Team memory](docs/team-memory.md) |

The examples are authored teaching fixtures with their answers exposed. They show
the practice; they are not benchmarks.

## Get started

You need macOS or Linux, Python 3.10+, Git and Claude Code or OpenAI Codex. The
repository is public; no account or access request is needed.

**1. Install the plugin in your host.** The `research-pods` plugin brings the
`research-pod` skill to Claude Code and to Codex. It is installed from this
project's public GitHub marketplace: add the marketplace once, then install the
plugin from it. It has not yet been submitted to Anthropic's or OpenAI's official
plugin directories, so searching a host's built-in catalog will not find it.

In **Claude Code**:

```sh
claude plugin marketplace add lmeirosu/research-pods
claude plugin install research-pods@research-pods
```

In **OpenAI Codex**:

```sh
codex plugin marketplace add lmeirosu/research-pods
codex plugin add research-pods@research-pods
```

Then start a **new** session; the skill appears as `research-pods:research-pod`.
Details, offline archives and removal:
[agent plugins](docs/getting-started.md#use-the-agent-plugins). Host
documentation: [Claude Code plugins](https://code.claude.com/docs/en/discover-plugins) ·
[Codex plugins](https://developers.openai.com/codex/plugins).

**2. Install the runtime.** The plugin adds the skill and host integration; it
installs no Python package. The skill runs the separately installed `research-pods` command,
[research-pods 0.2.1 on PyPI](https://pypi.org/project/research-pods/0.2.1/).
Install it into its own environment:

```sh
PODS_WORK="$HOME/research-pods-work"
PODS_VERSION="0.2.1"
PODS_ENV="$PODS_WORK/environments/pods-$PODS_VERSION"
PODS="$PODS_ENV/bin/research-pods"
mkdir -p "$PODS_WORK/environments"
python3 -m venv "$PODS_ENV"
"$PODS_ENV/bin/python" -m pip install "research-pods==$PODS_VERSION"
"$PODS" --version
```

Expect `research-pods 0.2.1`, the plugin's version. `echo "$PODS"` prints the exact
executable to give a session in step 4. A session installs or upgrades the
runtime only if you have authorized that.

**3. Try the ten-minute tutorial (optional).** It copies editable task files from
the tagged source, so in the same terminal fetch those first (Git needed):

```sh
PODS_SRC="$PODS_WORK/src/research-pods-$PODS_VERSION"
mkdir -p "$PODS_WORK/src"
git clone --branch "v$PODS_VERSION" https://github.com/lmeirosu/research-pods.git "$PODS_SRC"
```

Then follow [your first pod](docs/user-guide.md#3-your-first-pod-in-ten-minutes):
it creates a pod, runs a small checked task, shows every file the runtime writes
and opens the viewer.

**4. Start on your own question.** Print the runtime path with `echo "$PODS"`, open
your research project in Codex or Claude Code, and say what you want in plain
words, for example:

```text
Use the research-pods:research-pod skill. The Research Pods runtime is
<the path printed by echo "$PODS">.
I want to know whether the drop in sensor error after the March firmware
update holds per device, or only because a few devices report far more often.
The readings are in data/readings.csv; read them, but do not copy or upload
them anywhere else. Create a pod under pods/ in this project, write
down the unit, the quantity and the strongest rival in POD.md, and build a
check with a hand-made known answer before running the real analysis. Stay
within an hour of work and install nothing without asking.
Finish with what the evidence supports, what rival survives, the evidence
paths and the next step you would take.
```

The [user guide](docs/user-guide.md#4-start-a-real-inquiry) gives a fill-in
version of this brief and shows how to bring in a second session.

## Working as peers

<p align="center">
  <img src="docs/assets/research-pods-evidence-to-decision.png" width="560" alt="Bees inspect an unexpected mismatch, record it and revise the test together.">
</p>

*Let evidence lead: a mismatch is inspected, kept in the notebook and used to
revise the next test.*

A pod's work branches and loops back as the sessions learn. A finding can send one
peer back to the sources, another to revise a check, and another to test a rival.
Roles can be flat or rotate per task; no leader, worker or auditor hierarchy is
required. Cooperation means keeping a few habits:

- **Work in parallel where it helps.** Exploring sources, proposing methods and
  preparing checks can happen at once. Work that needs a result waits for it.
- **Send findings to the people who need them:** what changed, why it matters,
  the exact file or revision, and the response needed. Progress updates,
  heartbeats and copied summaries are noise.
- **Answer with a change.** A consequential objection is resolved by a changed
  artifact, a reasoned retention, a narrower claim or an explicit hold. An
  absent reply stays pending.
- **Keep how the team works.** Over a longer inquiry, who worked out which part,
  what depends on it and which requests are open becomes the team's working
  memory. It lives in the contributions themselves, the links between them, the
  sessions' own histories and how the peers actually interact; the pod gives it
  inspectable carriers, such as artifacts published under their author,
  `depends-on` links, direct requests and replies, and arrangements recorded with
  what would revise them. A shared folder of notes alone is not that.
  [Team memory](docs/team-memory.md) shows a practical way to keep and rebuild it
  with existing commands.

Register only sessions that actually take part. A running viewer observes Codex
threads; a registered Claude Code session is observed when it was launched with
the pod's opt-in variables ([observer](docs/observer.md#observe-a-claude-code-session)). A pod can
mix both hosts. Model choice, login, permissions and costs stay with each host.

## Task harnesses and science tools

There is no fixed experiment catalogue. Each task gets the smallest harness its
question needs: inputs, a command and checks written for that question. A revision
that changes data, weighting or exclusions is recorded as *scientific*; a stronger
check or a new environment as *operational*. `harness diff` reports the changes it
can detect, and `revise` refuses a label that omits one. Earlier revisions and
their receipts stay untouched ([harness](docs/harness.md)).

Three optional science adapters cover narrow, well-tested operations: a pandas
table audit for missing, duplicated or cross-split units, a SciPy paired estimate,
and a scikit-learn Ridge baseline fitted on training data only. Other methods use
established tools chosen for the task, in their own environment, with their own
known-answer and negative checks ([science](docs/science.md)).

## Small pods and larger ones

**A small pod** is one session, its `POD.md` and perhaps one harness: enough to
state the question, run a checked computation and leave a clear next step. Many
questions need nothing more.

**A larger pod** adds peers on one or both hosts, several harnesses, and the
optional [research records](docs/records.md): questions and their ancestry,
findings with their rivals, bounded audits, scoped memories, readings that changed
a decision, and sealed snapshots of selected work with pending contributions kept
visible. Add a record when something would otherwise be lost, not to fill the
viewer.

## Customise, update and recover

- **Make it yours.** Edit `POD.md` freely, label roles as you like, bring
  task-specific tools in their own environments, and put project guidance in your
  project's agent instructions rather than the installed skill
  ([customise](docs/user-guide.md#7-customise-a-pod)).
- **Resume.** A new session reads `POD.md`, then confirms the current state with
  `research show --compact` and `dashboard snapshot` and checks actual jobs before
  acting; never restart data collection from a stale summary
  ([resume](docs/user-guide.md#8-read-resume-share-and-back-up)).
- **Update or roll back.** Install a new version side by side, reinstall the
  plugin and note the change in each pod you continue; the old environment is
  your rollback ([update](docs/user-guide.md#9-update-and-roll-back)).
- **Fix a problem.** [Troubleshooting](docs/troubleshooting.md) lists symptoms,
  checks and safe next steps.

## Boundaries

- The runtime launches no agents, calls no model and needs no API key. Codex and
  Claude Code use their own login and costs, and may send what they read to their
  providers.
- The harness runs task code with your user permissions. Pinning files is not a
  sandbox; keep a true holdout out of an agent's reach.
- Receipts, seals and passed checks record what ran and what was declared. They do
  not certify scientific acceptance, authorship, consent or a peer's understanding.
- Nothing here shows that a team of sessions outperforms an equally resourced
  single session.

## Documentation

- [User guide](docs/user-guide.md): installation, first pod, real inquiries,
  adaptation, customisation, resuming and updates
- [Team memory](docs/team-memory.md): who worked out what, what depends on it, and
  how a new session joins work already under way
- [Troubleshooting](docs/troubleshooting.md) · [Documentation map](docs/index.md)
- [Publishing](docs/publishing.md): the owner's steps for PyPI, GitHub plugin
  installs and the Anthropic and OpenAI plugin directories
- References: [scientific practice](docs/practice.md) · [harness](docs/harness.md) ·
  [records](docs/records.md) · [observer](docs/observer.md) ·
  [science](docs/science.md) · [architecture](docs/architecture.md)

## Contributing, security and licence

Research Pods 0.2.1 is beta software, developed in a public repository. Read
[CONTRIBUTING.md](CONTRIBUTING.md) and [development](docs/development.md) before a
change, and [SECURITY.md](SECURITY.md) to report a vulnerability. Keep launch
links, private logs and research data out of issues. The bee artwork is original
to this project and described in [docs/assets](docs/assets/README.md).

[Source and issues](https://github.com/lmeirosu/research-pods) · [MIT licence](LICENSE)
