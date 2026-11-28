# Research Pods

**Small research teams that build, question and examine scientific computations.**

[![Bees collaborating across the hexagonal cells of one research pod.](https://raw.githubusercontent.com/lmeirosu/research-pods/v0.2.1/docs/assets/research-pods-poster.png)](https://github.com/lmeirosu/research-pods/blob/v0.2.1/README.md)

A **pod** gathers your Codex and Claude Code sessions around one research question
and a shared local workspace. The sessions read sources, decide what to measure,
write the task's code and the checks that could prove it wrong, run it, challenge
the interpretation and choose the next step. Each step leaves evidence that a
later session, or a colleague, can inspect and continue.

This package is the local runtime: the `research-pods` command for task harnesses
and tracked runs, optional research records and a read-only viewer. The
`research-pod` skill for Codex and Claude Code is installed separately as a host
plugin. The runtime has no required dependencies. The optional `science` extra pins
the libraries used by the scientific adapters.

```sh
python3 -m venv "$HOME/research-pods-env"
"$HOME/research-pods-env/bin/python" -m pip install research-pods
"$HOME/research-pods-env/bin/research-pods" --version
```

Requires macOS or Linux and Python 3.10 or newer. Start with the
[README](https://github.com/lmeirosu/research-pods/blob/v0.2.1/README.md) and the
[user guide](https://github.com/lmeirosu/research-pods/blob/v0.2.1/docs/user-guide.md),
which cover adding the plugin to your host, a first pod and resuming work.

## Status and limits

Research Pods is beta software. Before version 1.0 a minor release may change
commands or records; see
[versions and releases](https://github.com/lmeirosu/research-pods/blob/v0.2.1/docs/development.md#versions-build-and-release).

- Receipts, seals and passed checks record what ran and what was declared. They do
  not certify scientific acceptance, authorship, consent or a peer's understanding.
- Nothing here shows that a team of sessions outperforms an equally resourced
  single session. The examples are authored teaching fixtures, not benchmarks.

[Documentation](https://github.com/lmeirosu/research-pods/blob/v0.2.1/docs/index.md) ·
[Scientific practice](https://github.com/lmeirosu/research-pods/blob/v0.2.1/docs/practice.md) ·
[Security](https://github.com/lmeirosu/research-pods/blob/v0.2.1/SECURITY.md) ·
[Source and issues](https://github.com/lmeirosu/research-pods) ·
[MIT licence](https://github.com/lmeirosu/research-pods/blob/v0.2.1/LICENSE)
