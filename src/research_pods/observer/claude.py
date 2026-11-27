"""Collect and read opted-in Claude Code lifecycle hook receipts for one pod.

`collect` is a bounded hook command for a session the pod registered with provider
`claude`. The launching environment opts in: RESEARCH_PODS_POD names the pod and
RESEARCH_PODS_AGENT the registered participant. Only the native event kind, session
and prompt UUIDs, documented source/reason values and local receipt times are kept;
prompts, tool data, messages, paths and titles are never stored or echoed, and no
payload text is executed or interpreted. Stop ends a turn, StopFailure ends it with
an API error and SessionEnd ends the session. Receipts are same-user evidence, not
authentication or scientific acceptance.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import select
import stat
import time
import uuid
from contextlib import contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path

from .._json import reject_constant, unique_object
from ..pod.registry import IDENTIFIER, atomic_json_at, provider_of, read_registered_agent

UTC = timezone.utc
POD_ENV, AGENT_ENV, SESSION_ENV = (
    "RESEARCH_PODS_POD",
    "RESEARCH_PODS_AGENT",
    "CLAUDE_CODE_SESSION_ID",
)
PROVIDER, SOURCE, BASIS = "claude", "claude.hooks", "observed_hook_receipt"
MAX_PAYLOAD = 1024 * 1024
MAX_STATE = 64 * 1024
READ_SECONDS = LOCK_SECONDS = 0.5
ENDED_TURNS = 32
STATE_DIRECTORY = (".pod", "observer", "claude")
START_SOURCES = {"startup", "resume", "clear", "fork"}
END_REASONS = {"clear", "resume", "logout", "prompt_input_exit", "other"}
TURN_END = {"Stop": "idle", "StopFailure": "systemError"}
HEARTBEATS = {"PostToolUse", "PostToolUseFailure"}
OBSERVED = {"SessionStart", "UserPromptSubmit", "SessionEnd", *TURN_END, *HEARTBEATS}
STATES = {"active", "idle", "systemError", "ended"}
EVENT_NAME = re.compile(r"[A-Z][A-Za-z]{0,63}\Z")
IGNORED = {
    "unobserved_event",
    "unobserved_source",
    "subagent_context",
    "no_active_turn",
    "superseded_turn",
    "replayed_turn",
    "session_ended",
    "prior_state_reset",
}
REJECTED = {
    "input_unavailable",
    "input_timeout",
    "oversized_payload",
    "malformed_payload",
    "invalid_event",
    "invalid_session",
    "invalid_prompt",
    "session_environment_mismatch",
    "session_not_registered",
}
STATE_FIELDS = {
    "schema_version",
    "provider",
    "agent_id",
    "session_id",
    "state",
    "turn_id",
    "last_event",
    "detail",
    "observed_at",
    "lifecycle_at",
    "ended_turns",
    "accepted",
    "ignored",
    "rejected",
}
MESSAGES = {
    "unsupported_host": "Claude Code hook receipts are observed only for the local host.",
    "invalid_identity": "Register the actual Claude Code session UUID for this agent.",
    "hook_evidence_missing": "No Claude Code hook receipt exists for this registered session; check the opt-in environment and plugin hooks.",
    "hook_evidence_invalid": "The saved Claude Code hook receipt is unreadable, unsafe or unsupported.",
    "hook_session_mismatch": "The saved Claude Code hook receipt belongs to a different session than the registration.",
    "hook_events_rejected": "Recent Claude Code hook events for this agent were rejected and not recorded.",
}


class _Outcome(Exception):
    def __init__(self, code: str, status: int):
        self.code, self.status = code, status
        super().__init__(code)


def _ignored(code: str) -> _Outcome:
    return _Outcome(code, 0)


def _rejected(code: str) -> _Outcome:
    return _Outcome(code, 1)


def session_uuid(value: object) -> str:
    """Return a canonical lowercase hyphenated UUID or raise ValueError."""
    if not isinstance(value, str) or len(value) != 36 or str(uuid.UUID(value)) != value:
        raise ValueError("expected a canonical UUID")
    return value


def _when(value: object) -> datetime:
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("timestamp is not text")
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("timestamp has no timezone")
    return result


@contextmanager
def _state_directory(root: Path, *, create: bool):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in STATE_DIRECTORY:
            if create:
                with suppress(FileExistsError):
                    os.mkdir(part, 0o700, dir_fd=fd)
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def _locked(directory_fd: int, agent_id: str):
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = os.open(agent_id + ".lock", flags, 0o600, dir_fd=directory_fd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("hook lock must be a regular file")
        deadline = time.monotonic() + LOCK_SECONDS
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise _rejected("lock_timeout") from None
                time.sleep(0.005)
        yield
    finally:
        os.close(fd)


def _read_state(directory_fd: int, agent_id: str) -> dict | None:
    try:
        fd = os.open(
            agent_id + ".json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd
        )
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_STATE:
            raise ValueError("hook receipt must be a small regular file")
        raw = stream.read(MAX_STATE + 1)
    if len(raw) > MAX_STATE:
        raise ValueError("hook receipt is too large")
    return _checked_state(
        json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant), agent_id
    )


def _checked_state(value: object, agent_id: str) -> dict:
    """Validate a saved receipt against the allowlisted schema before any use."""
    try:
        return _checked_fields(value, agent_id)
    except (TypeError, AttributeError, KeyError):
        raise ValueError("invalid hook receipt") from None


def _checked_fields(value: object, agent_id: str) -> dict:
    if not isinstance(value, dict) or set(value) != STATE_FIELDS:
        raise ValueError("unsupported hook receipt fields")
    if (
        value["schema_version"] != 1
        or type(value["schema_version"]) is not int
        or value["provider"] != PROVIDER
        or value["agent_id"] != agent_id
        or value["state"] not in STATES | {None}
        or value["last_event"] not in OBSERVED | {None}
        or value["detail"] not in START_SOURCES | END_REASONS | {None}
        or type(value["accepted"]) is not int
        or value["accepted"] < 0
        or not isinstance(value["ended_turns"], list)
        or len(value["ended_turns"]) > ENDED_TURNS
    ):
        raise ValueError("invalid hook receipt")
    session_uuid(value["session_id"])
    for turn in [value["turn_id"], *value["ended_turns"]]:
        if turn is not None:
            session_uuid(turn)
    for field in ("observed_at", "lifecycle_at"):
        if value[field] is not None:
            _when(value[field])
    for field, codes in (("ignored", IGNORED), ("rejected", REJECTED)):
        counts = value[field]
        if not isinstance(counts, dict) or set(counts) - codes:
            raise ValueError("invalid hook outcome counts")
        for item in counts.values():
            if (
                not isinstance(item, dict)
                or set(item) != {"count", "last_at"}
                or type(item["count"]) is not int
                or item["count"] < 1
            ):
                raise ValueError("invalid hook outcome count")
            _when(item["last_at"])
    return value


def _empty(agent_id: str, session: str) -> dict:
    return {
        "schema_version": 1,
        "provider": PROVIDER,
        "agent_id": agent_id,
        "session_id": session,
        "state": None,
        "turn_id": None,
        "last_event": None,
        "detail": None,
        "observed_at": None,
        "lifecycle_at": None,
        "ended_turns": [],
        "accepted": 0,
        "ignored": {},
        "rejected": {},
    }


def _read_input(fd: int) -> bytes:
    deadline = time.monotonic() + READ_SECONDS
    chunks, size = [], 0
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                raise _rejected("input_timeout")
            chunk = os.read(fd, 65536)
            if not chunk:
                return b"".join(chunks)
            size += len(chunk)
            if size > MAX_PAYLOAD:
                raise _rejected("oversized_payload")
            chunks.append(chunk)
    except (OSError, ValueError):
        raise _rejected("input_unavailable") from None


def _event(raw: bytes, environ, registered: str) -> tuple[str, str | None, str | None]:
    """Reduce an untrusted payload to (event kind, prompt UUID, documented detail)."""
    try:
        payload = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant
        )
    except (UnicodeError, ValueError, RecursionError):
        raise _rejected("malformed_payload") from None
    if not isinstance(payload, dict):
        raise _rejected("malformed_payload")
    name = payload.get("hook_event_name")
    if not isinstance(name, str) or not EVENT_NAME.fullmatch(name):
        raise _rejected("invalid_event")
    try:
        session = session_uuid(payload.get("session_id"))
    except ValueError:
        raise _rejected("invalid_session") from None
    if (environ.get(SESSION_ENV) or None) not in (None, session):
        raise _rejected("session_environment_mismatch")
    if session != registered:
        raise _rejected("session_not_registered")
    if payload.get("agent_id") is not None:
        raise _ignored("subagent_context")
    if name not in OBSERVED:
        raise _ignored("unobserved_event")
    prompt = payload.get("prompt_id")
    if prompt is not None:
        try:
            session_uuid(prompt)
        except ValueError:
            raise _rejected("invalid_prompt") from None
    if name == "SessionStart":
        detail = payload.get("source")
        if not isinstance(detail, str) or detail not in START_SOURCES:
            raise _ignored("unobserved_source")
        return name, prompt, detail
    reason = payload.get("reason")
    if name == "SessionEnd" and isinstance(reason, str) and reason in END_REASONS:
        return name, prompt, reason
    return name, prompt, None


def _apply(state: dict, event: tuple, now: str) -> None:
    """Advance the receipt; raise an ignored outcome when an event must not change it."""
    name, prompt, detail = event
    current, turn = state["state"], state["turn_id"]
    if name != "SessionStart" and current == "ended":
        raise _ignored("session_ended")
    if name not in ("SessionStart", "SessionEnd") and prompt in state["ended_turns"]:
        raise _ignored("replayed_turn")
    if name in HEARTBEATS:
        if current != "active":
            raise _ignored("no_active_turn")
        if prompt and turn and prompt != turn:
            raise _ignored("superseded_turn")
        state.update(observed_at=now, last_event=name)
        return
    ended = []
    if name == "UserPromptSubmit":
        value, next_turn = "active", prompt
        if current == "active" and turn and turn != prompt:
            ended.append(turn)
    elif name in TURN_END:
        if current == "active" and prompt and turn and prompt != turn:
            raise _ignored("superseded_turn")
        value, next_turn = TURN_END[name], prompt or (turn if current == "active" else None)
        if next_turn:
            ended.append(next_turn)
    else:
        value, next_turn = ("idle" if name == "SessionStart" else "ended"), None
        if turn:
            ended.append(turn)
    state["ended_turns"] = [
        *(item for item in state["ended_turns"] if item not in ended),
        *ended,
    ][-ENDED_TURNS:]
    state.update(
        state=value,
        turn_id=next_turn,
        last_event=name,
        detail=detail,
        observed_at=now,
        lifecycle_at=now,
    )


def _count(state: dict, outcome: _Outcome, now: str) -> None:
    field = "rejected" if outcome.status else "ignored"
    prior = state[field].get(outcome.code, {"count": 0})
    state[field][outcome.code] = {"count": prior["count"] + 1, "last_at": now}


def _commit(root: Path, agent_id: str, session: str, event, outcome) -> tuple[int, str]:
    try:
        with _state_directory(root, create=True) as directory_fd, _locked(directory_fd, agent_id):
            now = datetime.now(UTC)
            try:
                state = _read_state(directory_fd, agent_id)
                reset = state is not None and (
                    state["session_id"] != session
                    or any(
                        state[field] and _when(state[field]) > now
                        for field in ("observed_at", "lifecycle_at")
                    )
                )
            except (OSError, ValueError, RecursionError):
                state, reset = None, True
            if state is None or reset:
                state = _empty(agent_id, session)
            stamp = now.isoformat()
            if reset:
                _count(state, _ignored("prior_state_reset"), stamp)
            if outcome is None:
                try:
                    _apply(state, event, stamp)
                    state["accepted"] += 1
                except _Outcome as exc:
                    outcome = exc
            if outcome is not None:
                _count(state, outcome, stamp)
            atomic_json_at(directory_fd, agent_id + ".json", state)
    except _Outcome as exc:
        return exc.status, exc.code
    except (OSError, ValueError):
        return 1, "storage_unavailable"
    return (outcome.status, outcome.code) if outcome else (0, "recorded")


def collect(environ, stdin_fd: int = 0) -> tuple[int, str]:
    """Record one hook receipt and return (exit status, fixed outcome code).

    Status 0 means recorded or deliberately ignored; 1 means rejected or unavailable.
    It never returns 2, which Claude Code treats as blocking, and never reads stdin
    for an environment that has not opted in.
    """
    try:
        pod, agent_id = environ.get(POD_ENV), environ.get(AGENT_ENV)
        if not pod:
            return 0, "not_opted_in"
        if (
            "\x00" in pod
            or not os.path.isabs(pod)
            or not isinstance(agent_id, str)
            or not IDENTIFIER.fullmatch(agent_id)
        ):
            return 1, "invalid_opt_in"
        try:
            root = Path(pod).resolve(strict=True)
            agent = read_registered_agent(root, agent_id)
        except (OSError, ValueError, RuntimeError):
            return 1, "pod_unavailable"
        if agent is None:
            return 1, "agent_not_registered"
        if provider_of(agent) != PROVIDER:
            return 1, "provider_mismatch"
        if agent.get("host_id") != "local":
            return 1, "unsupported_host"
        try:
            registered = session_uuid(agent.get("thread_id"))
        except ValueError:
            return 1, "invalid_registration"
        event = outcome = None
        try:
            event = _event(_read_input(stdin_fd), environ, registered)
        except _Outcome as exc:
            outcome = exc
        return _commit(root, agent_id, registered, event, outcome)
    except Exception:
        return 1, "collector_error"


class ClaudeHookObserver:
    """Read collector receipts for registered Claude Code sessions; never contacts Claude.

    `observed_at` is the local receipt time of the last accepted event. Consumers
    apply their freshness policy, so an interrupted or killed session becomes unknown.
    """

    def __init__(self, root: Path | str):
        self.root = Path(root)

    def _observe(self, agent: dict) -> tuple[dict, list[str]]:
        if agent.get("host_id") != "local":
            raise _rejected("unsupported_host")
        try:
            session = session_uuid(agent.get("thread_id"))
            agent_id = agent.get("id")
            if not isinstance(agent_id, str) or not IDENTIFIER.fullmatch(agent_id):
                raise ValueError("invalid agent ID")
        except ValueError:
            raise _rejected("invalid_identity") from None
        try:
            with _state_directory(self.root, create=False) as directory_fd:
                state = _read_state(directory_fd, agent_id)
        except FileNotFoundError:
            state = None
        except (OSError, ValueError, RecursionError):
            raise _rejected("hook_evidence_invalid") from None
        if state is None:
            raise _rejected("hook_evidence_missing")
        if state["session_id"] != session:
            raise _rejected("hook_session_mismatch")
        latest = max((_when(item["last_at"]) for item in state["rejected"].values()), default=None)
        notes = (
            ["hook_events_rejected"]
            if latest and (not state["observed_at"] or latest > _when(state["observed_at"]))
            else []
        )
        if state["state"] is None:
            raise _rejected(notes[0] if notes else "hook_evidence_missing")
        return {
            "thread_status": state["state"],
            "observed_at": state["observed_at"],
            "lifecycle_at": state["lifecycle_at"],
            "last_event": state["last_event"],
            "turn_id": state["turn_id"],
            "active_flags": [],
            "source": SOURCE,
            "evidence_basis": BASIS,
        }, notes

    def observe(self, agents: list[dict]) -> dict:
        observations, diagnostics = [], []
        for agent in agents:
            identity = {
                "agent_id": agent.get("id"),
                "provider": PROVIDER,
                "host_id": agent.get("host_id"),
                "thread_id": agent.get("thread_id"),
            }
            try:
                observed, notes = self._observe(agent)
            except _Outcome as exc:
                observed, notes = (
                    {
                        "thread_status": "unknown",
                        "observed_at": None,
                        "source": None,
                        "evidence_basis": "unavailable",
                    },
                    [exc.code],
                )
            diagnostics.extend(
                {"agent_id": identity["agent_id"], "code": code, "message": MESSAGES[code]}
                for code in notes
            )
            observations.append({**identity, **observed})
        return {"observations": observations, "diagnostics": diagnostics}
