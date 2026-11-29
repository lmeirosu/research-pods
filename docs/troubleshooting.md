# Troubleshooting

Each entry gives the symptom, a check, and a safe next step. Commands use the
variables from the [user guide](user-guide.md#choose-a-workspace) (`PODS`, `POD`,
`TASK`). None of the steps below deletes evidence. If a fix would require editing
a receipt, manifest or `pod.json`, stop and ask instead.

## Installation and runtime

**`research-pods: command not found`, or the wrong version answers.**
Check: `"$PODS" --version` and `command -v research-pods`. Expected:
`research-pods 0.2.1`.
Next: always call the absolute executable you installed, and record it in
`POD.md`. An agent may find a different `research-pods` on its `PATH`, or a
rejected `--version` from an older release. If the path is missing, the
environment was never created or has moved: [reinstall](user-guide.md#install-the-runtime)
into a new environment.

**`git clone` (tutorial files) or a plugin marketplace add says "Repository not found", asks for a password or cannot find the tag.**
Check: `git ls-remote https://github.com/lmeirosu/research-pods.git "v$PODS_VERSION"`.
The repository is public, so this needs no login; an error points to the URL, the
network or a Git credential helper answering for the wrong account.
Next: check the URL and network access, and that the tag is listed. The plugin
marketplace commands use the same address.

**`pip install` fails.**
Check: the message names a network or index error, or, when installing from a
checkout, `setuptools`. `pip install "research-pods==0.2.1"` downloads the
prebuilt wheel from PyPI; building from a checkout also fetches the build tool.
Next: retry with network access, or install a supplied wheel file. Do not install
into the system Python; use a fresh virtual environment.

**"No module named 'pandas'" (or NumPy, SciPy, scikit-learn) from `research-pods science`.**
The core runtime has no scientific dependencies.
Next: create a separate science environment as in [science](science.md#set-up-the-tested-environment).
`tools/verify_science.py` refuses to run when installed versions differ from the
tested recipe. Library warnings are recorded with the result; inspect them before
relying on the numbers.

**Native Windows.**
Only macOS and Linux are supported and tested. Native Windows is not supported;
other environments such as WSL have not been verified.

## Plugins and sessions

**The skill does not appear in Claude Code or Codex.**
Check: you installed the plugin *and* started a new session after installing; a
chat that was already open may not pick up the change. A session that reads
`SKILL.md` as a file has not loaded the plugin.
Next: follow [agent plugins](getting-started.md#use-the-agent-plugins). If a
marketplace was added from an old source, remove the plugin, then the marketplace,
and add them again; a marketplace name cannot point at two sources. Host login
problems are separate from Research Pods.

**A Claude Code session shows `unknown` in the viewer.**
Check: `"$PODS" dashboard snapshot "$POD"`. The message "No Claude Code hook receipt
exists for this registered session" means the hooks never reported.
Next: confirm that `claude` itself was launched with `RESEARCH_PODS_POD`,
`RESEARCH_PODS_AGENT` and `RESEARCH_PODS_EXECUTABLE` set; exporting them inside the
session does not work. Confirm the registered ID equals the running session's ID
(`/clear` and forks create new ones). Receipts older than `max_age_seconds`
(300 s by default) read `unknown` too. See [observer](observer.md#observe-a-claude-code-session).

**Registration refuses: "both are set, so one may be inherited".**
Both `CLAUDE_CODE_SESSION_ID` and `CODEX_THREAD_ID` are present, typically because
one host was started from inside the other.
Next: pass the actual session's ID explicitly with `--thread-id`. Never register a
parent host's ID or a role name.

**Registration refuses: "a Claude Code session ID is a canonical lowercase UUID".**
macOS `uuidgen` prints uppercase.
Next: generate with `python3 -c 'import uuid; print(uuid.uuid4())'`.

## Viewer

**The dashboard link does not load, or `dashboard url` says it is not running.**
Next: `"$PODS" dashboard start "$POD"`, which starts it or reprints the link of the
running one. Open the full link including the part after `#`; it is the access
token. Keep it private.

**The viewer looks stale.**
Check: compare with `"$PODS" dashboard snapshot "$POD"`. Runtime evidence older than
its freshness window is shown as unknown rather than as live.
Next: restart with `dashboard stop` and `dashboard start`. The viewer never changes
records, and stopping it never stops agents or experiments.

## Runs and harnesses

**"use a new run ID" or "run is already terminal".**
Run IDs are permanent so earlier evidence cannot be overwritten.
Next: choose a new ID, such as `analysis-02`. For a clean restart, create a new pod
directory; `pod init` refuses an existing one.

**`harness check` exits 1 with `"execution": "blocked"`.**
Check: in the printed receipt, find entries under `validation.checks` whose status
is `fail`:

| Failing entry | Meaning | Safe next step |
| --- | --- | --- |
| `source:ID` | A task file changed since the revision was created | Run `harness diff`; record a revision of the right kind, or restore the original file |
| `project` | The recorded task folder path is unavailable (moved or removed) | Restore it, or revise with the new `--project` (`diff` reports `project location`) |
| `environment` | Python or installed packages differ from the pinned environment | Use the original runtime, or record an `operational` revision from the new one |

**`revise` refuses: "record every detected change class".**
The edit includes a change of a different kind than declared, for example new data
labelled `operational`.
Next: read the diff. If the meaning changed, declare `scientific` with a reason.

**A check fails, or a run has no result file.**
Check: `runs/RUN-ID/checks/CHECK-ID/check.json` for the check's summary, and
`runner.log` and `runner-receipt.json` (state and return code) in the run and
check folders.
Next: fix the task and run again under a new ID, keeping the failed attempt. Do
not loosen the check only to pass it; if the criterion itself was wrong, say so in
the revision reason.

## Moving and backing up

**A moved virtual environment stops working.**
Environments contain absolute paths. Create a new one and update the path in
`POD.md`; keep the old one until no pod needs it.

**A moved or copied pod.**
A complete copy made while nothing was running remains readable, but its harness
revisions still point at the original absolute task folder. Before resuming from a
copy, run `harness validate` and see the `project` and `source:ID` rows above. A pod
holds only declared pinned files and registered evidence, so back up the project's
raw inputs, task code and environment recipe too.

## Getting help

Search or open an issue at the [repository](https://github.com/lmeirosu/research-pods/issues)
with the version, operating system, the exact command and its error message.
Do not include launch links, tokens, `.pod/` contents, private logs, research data or
chat transcripts. Report vulnerabilities through [SECURITY.md](../SECURITY.md).
Developer diagnostics are in [development](development.md).
