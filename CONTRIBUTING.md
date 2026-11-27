# Contribute to Research Pods

Start with [architecture](docs/architecture.md), [development](docs/development.md)
and the [feature map](docs/feature-map.md). Use Python 3.10+ on Linux or macOS;
Node is needed for dashboard development and browser checks, not normal runtime.

Clone [lmeirosu/research-pods](https://github.com/lmeirosu/research-pods), create a
branch, and reproduce the problem with a small meaningful case. Explain the changed
behavior, preserve public contracts and failed attempts, and run affected checks.
Keep source and generated files consistent. Do not weaken acceptance to obtain a
pass or replace a real workflow with a canned result. Read [AGENTS.md](AGENTS.md)
when working with an agent.

A pull request should state the problem, resulting behavior, verification and
remaining limitations. Keep unrelated refactors separate. New research data belongs
in its owning project. Do not commit credentials, launch URLs, runtime state,
private chat transcripts, model weights or unreviewed logs. Authored fixtures must
say so; they cannot impersonate actual contributors or evidence.

Use Issues for ordinary bugs and the [private security route](SECURITY.md) for
vulnerabilities. Contributions use the repository's [MIT licence](LICENSE).
