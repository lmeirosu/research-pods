"""Route registered identities to the observer of their declared runtime provider.

Each observation carries its provider so equal thread or session IDs on different
hosts cannot be matched to each other. Unknown providers stay unknown.
"""

from __future__ import annotations

from pathlib import Path

from ..pod.registry import provider_of
from .claude import ClaudeHookObserver
from .codex import COMMUNICATION_SOURCE, CodexRuntimeObserver


class RuntimeObserver:
    """Codex agents use the existing Codex adapter; Claude agents use hook receipts."""

    def __init__(self, root: Path | str, codex: CodexRuntimeObserver | None = None):
        self.codex = codex or CodexRuntimeObserver()
        self.claude = ClaudeHookObserver(root)

    def observe(self, agents: list[dict]) -> dict:
        groups = {"codex": [], "claude": []}
        observations, diagnostics = [], []
        for agent in agents:
            provider = provider_of(agent)
            if provider in groups:
                groups[provider].append(agent)
                continue
            diagnostics.append(
                {
                    "agent_id": agent.get("id"),
                    "code": "unsupported_provider",
                    "message": "This runtime provider has no local observer; its activity stays unknown.",
                }
            )
            observations.append(
                {
                    "agent_id": agent.get("id"),
                    "provider": provider,
                    "host_id": agent.get("host_id"),
                    "thread_id": agent.get("thread_id"),
                    "thread_status": "unknown",
                    "observed_at": None,
                    "source": None,
                    "evidence_basis": "unavailable",
                }
            )
        codex = self.codex.observe(groups["codex"])
        claude = self.claude.observe(groups["claude"]) if groups["claude"] else None
        observations += [{**item, "provider": "codex"} for item in codex["observations"]]
        diagnostics = codex["diagnostics"] + diagnostics
        communication = codex["communication_observer"]
        if claude:
            observations += claude["observations"]
            diagnostics += claude["diagnostics"]
        if len(groups["codex"]) != len(agents):
            if communication["state"] == "available":
                communication["state"] = "partial"
            communication.setdefault("diagnostics", []).append(
                {
                    "code": "provider_without_communication_observation",
                    "message": "Only registered Codex threads have automatic communication observation; reported handoffs remain available.",
                }
            )
        communication.setdefault("source", COMMUNICATION_SOURCE)
        return {
            "observations": observations,
            "diagnostics": diagnostics,
            "communications": codex["communications"],
            "communication_observer": communication,
        }

    def close(self):
        self.codex.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
