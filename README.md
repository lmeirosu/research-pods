# Research Pods

Research Pods helps collaborators connect a research question to measurements,
task code, checks, evidence and a decision. It supplies a local observer, versioned
task harnesses and optional research records. Your research project owns its data,
execution authority and interpretation.

## Start a pod

Install into a Python virtual environment on Linux or macOS (Python 3.10+) from a
clone of the repository you have access to, or from a wheel you were given:

```sh
git clone https://github.com/lmeirosu/research-pods.git /absolute/workspace/research-pods
python3 -m venv /absolute/workspace/environments/pods
. /absolute/workspace/environments/pods/bin/activate
python -m pip install /absolute/workspace/research-pods
research-pods pod init /absolute/project/my-pod --name my-question
```

For a supplied wheel, install its file path instead of the clone. No package index
release exists. The runtime needs no dependencies; editable examples and tests
live only in the source checkout. Open the local launch link printed by setup.
It starts no agents or research jobs. Use
`--no-dashboard` for headless setup. Keep pod outputs outside the product checkout.

[First run](docs/getting-started.md) · [Scientific practice](docs/practice.md) ·
[Task harnesses](docs/harness.md) · [Research records](docs/records.md) ·
[Observer and recovery](docs/observer.md) · [Optional scientific tools](docs/science.md)

For agent work, use the short [research-pod skill](plugins/research-pods/skills/research-pod/SKILL.md)
and your project's current note. Claude Code and Codex can install it as the
`research-pods` plugin; the runtime above remains a separate installation
([agent plugins](docs/getting-started.md#use-the-agent-plugins)). Its Claude Code
hooks observe only a registered session launched with the pod opt-in
([observer](docs/observer.md#observe-a-claude-code-session)).
Define the intended quantity and a useful check before the next consequential run.
A sound response can be a changed experiment, retained plan, narrower claim or stop.

The observer distinguishes reported work from observed activity. A check pass,
successful process or complete snapshot does not establish scientific acceptance.
The harness executes authorized code with your permissions; it is not a sandbox.

[Architecture and vocabulary](docs/architecture.md) ·
[Development and verification](docs/development.md)

The examples are scoped teaching material. They do not establish better research
than an equally resourced single session.

[Source and issues](https://github.com/lmeirosu/research-pods) ·
[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT licence](LICENSE)
