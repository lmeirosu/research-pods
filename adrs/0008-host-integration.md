# ADR 008 — Native host integration and opt-in observation

Status: **accepted** for 0.2.0.

**Context.** Codex and Claude Code both install plugins and run agent sessions
against the same pods. They expose different identities and lifecycle evidence:
Codex threads can be read by the dashboard, while Claude Code reports lifecycle
only through hooks that run inside the session. Both hosts discover some plugin
files by default, and Claude Code treats hook stdout on some events as context
and exit 2 as blocking.

**Decision.** Keep one runtime and one portable skill, with a native manifest per
host. Runtime identity is provider + host + session, so equal IDs on two hosts
never share evidence, and registration takes only the selected provider's own
identity. Claude Code observation is an explicit per-launch opt-in for one
registered session. The Claude manifest names its own hook file, and nothing sits
at a default hook location, so Codex loads no Claude hooks. Each hook runs a small
POSIX wrapper through `/bin/sh` that exits at once without the opt-in, starts only
one absolute executable without evaluating text, discards its stdout and maps any
failure to a non-blocking status. The collector keeps only allowlisted lifecycle
metadata with local receipt times.

**Alternatives.** A runtime copy per host would split evidence semantics. Default
`hooks/hooks.json` discovery would run Claude-only events under Codex. Inferring
activity from transcript stores reads unrelated private sessions. Automatic
registration would enrol sessions nobody chose. Periodic heartbeats or blocking
hooks would turn observation into control of the agent.

**Consequences.** When the plugin or opt-in is absent, the runtime is unavailable,
or the session is unregistered, activity stays unknown rather than idle and agent
work continues. `Stop` ends a turn and `SessionEnd` ends a session; freshness expiry
makes an unterminated turn unknown. Receipts are same-user observations, not
authentication, consent, review or scientific acceptance. Subagent work is not
observed, and a cleared or forked session must be registered again.

**Validation contract.** Keep provider-keyed identity, refusal of inherited
identities, late/replayed/subagent event controls and sentinel checks that no
prompt or tool text is stored or echoed. Run the wrapper as the hook file declares
it: quiet without opt-in, exact executables containing spaces, fixed errors for a
missing runtime and no exit 2. Bundle checks accept only the reviewed plugin files
and manifest fields and reject blocking, matched or unreviewed hook fields. Live
host payload claims need actual host sessions, not fixtures.

Basis: `src/research_pods/observer/{claude,hosts}.py`,
`src/research_pods/cli/dashboard.py`, `plugins/research-pods/hooks/`,
`tools/plugin_bundle.py`, `tests/{test_claude_hooks,test_claude_plugin_hooks}.py`,
`tests/{test_host_integration_adversarial,test_native_plugin_adversarial}.py`,
`docs/observer.md`.
