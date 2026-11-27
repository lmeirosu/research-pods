# Research Pods

**Small research teams that build, question and examine scientific computations.**

<p align="center">
  <a href="docs/assets/research-pods-collaboration.mp4">
    <img src="docs/assets/research-pods-collaboration.gif" width="640" alt="Research collaborators work on separate questions, exchange findings and preserve shared evidence.">
  </a>
  <br>
  <sub><a href="docs/assets/research-pods-collaboration.mp4">Full-resolution video</a> · <a href="docs/assets/research-pods-poster.png">Still image</a></sub>
</p>

A pod gathers your Codex and Claude Code sessions around one research question and
a shared local workspace. Collaborators read sources, propose a measurement, write
task code and the checks that could prove it wrong, run it, challenge the
interpretation and decide what to do next. Each step leaves evidence that a later
session, or a colleague, can inspect.

You supply the question, data access and budget. Your agents do the work in their
own hosts. Research Pods supplies the durable workspace: a short skill, task
harnesses, optional research records and a read-only local viewer.

## What a pod helps you do

1. **Ask the right question.** Name the unit, the quantity and the strongest rival
   before the consequential run. A peer can derive the quantity from the sources
   first, so you see where interpretations differ.
2. **Build the task's own experiment.** Write the computation and a separate check
   with known answers and adverse cases. The harness pins the exact files and
   environment each revision used.
3. **Adapt without losing meaning.** Each revision says whether it changes tooling,
   scientific meaning or authority. Failed attempts stay where they are.
4. **Resolve the disagreement that matters.** A consequential objection goes to the
   person whose work depends on it, and the response changes an artifact, keeps it
   with a reason, or narrows the claim.
5. **Leave work another session can use.** The note, receipts and optional sealed
   snapshots let you resume without rereading every chat.

Good fits: choosing between competing explanations, building a measurement you
need to trust, checking a model for leakage or the wrong unit of analysis,
handing analysis between sessions or hosts, and work that must survive a pause.
Small, routine edits need no pod.

## Quick start

On macOS or Linux with Python 3.10+, and access to this private repository:

```sh
PODS_WORK="$HOME/research-pods-work"
PODS_VERSION="0.2.0"
PODS_SRC="$PODS_WORK/src/research-pods-$PODS_VERSION"
PODS_ENV="$PODS_WORK/environments/pods-$PODS_VERSION"
PODS="$PODS_ENV/bin/research-pods"
mkdir -p "$PODS_WORK/src" "$PODS_WORK/environments"
git clone --branch "v$PODS_VERSION" https://github.com/lmeirosu/research-pods.git "$PODS_SRC"
python3 -m venv "$PODS_ENV"
"$PODS_ENV/bin/python" -m pip install "$PODS_SRC"
"$PODS" --version
```

Expect `research-pods 0.2.0`. A supplied wheel installs the same way; there is no
package-index release. In the same terminal, continue with
[your first pod in ten minutes](docs/user-guide.md#3-your-first-pod-in-ten-minutes):
it uses these variables to create a pod, run a small checked task and open the viewer.

## How research happens

**Question → measurement and checks → harness run → evidence → next decision.**

You write a short brief: question, sources, unit and quantity, rival, checks,
budget and the decision the result should inform. A session records it in the
pod's `POD.md`, builds task code and checks in your project, and runs them through
the runtime, which saves receipts, logs and outputs. Peers read the evidence, not
summaries of it. The next decision can be to continue, revise, narrow the claim,
hold or stop; a retained plan or a justified stop is a real result.

Read the receipt to see what ran; a passed check confirms the conditions it
tests. Whether the result answers your question is the scientific judgment you
and your collaborators make.

## What is in the framework

| Part | What it does |
| --- | --- |
| `research-pod` skill | Guides a session through measurement-first, peer-aware inquiry; ships as the `research-pods` plugin |
| `research-pods` runtime | Local command for pods, tracked runs, harnesses, records and the viewer; standard library only |
| Task harness | Frozen revisions of the task's files, command, checks and environment, with fresh checks before each run |
| Viewer | Read-only browser view of sessions, reported work, runs and artifacts |
| Research records | Optional questions, findings, audits, memories, readings and sealed work snapshots |
| Science adapters | Optional pandas table audit, SciPy paired estimate and scikit-learn Ridge baseline |

The runtime launches no agents, calls no model and needs no API key. It runs task
code with your permissions; it is not a sandbox.

## Codex and Claude Code

One plugin carries the same skill to both hosts; the runtime is installed
separately. Install it with each host's plugin commands
([agent plugins](docs/getting-started.md#use-the-agent-plugins)) and start a new
session. Register only sessions that actually take part. Codex threads are observed
by a running viewer. Claude Code sessions are observed only when launched with the
pod's opt-in variables ([observer](docs/observer.md#observe-a-claude-code-session)).
Model choice, login, permissions and costs stay with each host.

## Task harnesses and science

There is no fixed experiment catalogue. Each task gets the smallest harness its
question needs: the inputs, a command and checks written for that question. A
revision that changes data or weighting is recorded as a scientific change; a
stronger check or new environment as an operational one. The three science
adapters cover narrow, well-tested operations. Other methods use established
tools chosen for the task and get their own checks
([harness](docs/harness.md) · [science](docs/science.md)).

## Examples

Authored teaching fixtures in [examples/](examples/README.md) show correct
arithmetic for the wrong quantity, code changes that silently change meaning, a
preserved correction and handoff, and two small numerical inquiries. Each exposes
its answers and limits. They illustrate practice; they are not benchmarks, and
nothing here shows that teams outperform an equally resourced single session.

## Make it yours

Edit `POD.md` freely, choose flat or rotating roles, bring task-specific tools in
their own environments, and write the checks your question needs. Put project
guidance in your project's agent instructions rather than editing the installed
skill. See [customise a pod](docs/user-guide.md#7-customise-a-pod).

## Documentation

- [User guide](docs/user-guide.md): installation, first pod, real inquiries,
  adaptation, updates
- [Troubleshooting](docs/troubleshooting.md): symptoms, checks and safe next steps
- [Documentation map](docs/index.md): every guide and reference by task
- [Scientific practice](docs/practice.md) · [Harness](docs/harness.md) ·
  [Records](docs/records.md) · [Observer](docs/observer.md) ·
  [Architecture](docs/architecture.md)

## Contributing and licence

Research Pods 0.2.0 is a private beta; repository access is required. Read
[CONTRIBUTING.md](CONTRIBUTING.md) and [development](docs/development.md) before a
change, and [SECURITY.md](SECURITY.md) for vulnerabilities. Keep launch links,
private logs and research data out of issues. The bee artwork is described in
[docs/assets](docs/assets/README.md).

[Source and issues](https://github.com/lmeirosu/research-pods) · [MIT licence](LICENSE)
