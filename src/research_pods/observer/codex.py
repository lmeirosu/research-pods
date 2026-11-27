"""Read registered Codex threads without starting, resuming or steering them.

The existing app-server control socket is preferred. Desktop releases which expose
only stdio can be observed through their local, version-dependent lifecycle log.
That fallback is explicitly inferred evidence, never an authoritative runtime poll.
No prompt, reasoning, tool argument, message text or account metadata is returned.
"""

from __future__ import annotations

import json
import math
import queue
import re
import sqlite3
import subprocess
import threading
import time
import uuid
from contextlib import closing, suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

UTC = timezone.utc
MAX_FRAME = 2 * 1024 * 1024
INITIAL_TAIL = 8 * 1024 * 1024
INCREMENTAL_READ = 2 * 1024 * 1024
STATES = {"active", "idle", "notLoaded", "systemError"}
LIFECYCLES = {"task_started": "active", "task_complete": "idle", "turn_aborted": "idle"}
ACTIVITY_EVENTS = {"item_completed", "token_count"}
MAX_COMMUNICATIONS = 256
COMMUNICATION_AGE_SECONDS = 900
AGENT_PATH = re.compile(r"/root(?:/[a-z0-9_]+)*\Z")
COMMUNICATION_SOURCE = "codex.local_collaboration"


def _utc() -> datetime:
    return datetime.now(UTC)


def _time(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp is not text")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp has no timezone")
    return result.astimezone(UTC)


class ObservationError(Exception):
    """A bounded observation failed; its public message contains no server content."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class _Proxy:
    def __init__(self, binary: str, socket_path: Path | None):
        self.command = [binary, "app-server", "proxy"]
        if socket_path is not None:
            self.command += ["--sock", str(socket_path)]
        self.process = None
        self.messages = None
        self.reader = None
        self.counter = 0

    @staticmethod
    def _read(stream, messages):
        try:
            while True:
                raw = stream.readline(MAX_FRAME + 1)
                if not raw:
                    raise ObservationError("proxy_closed", "The existing Codex connection closed.")
                if len(raw) > MAX_FRAME:
                    raise ObservationError(
                        "oversized_frame", "Codex returned an oversized protocol frame."
                    )
                try:
                    message = json.loads(raw)
                except (ValueError, UnicodeError):
                    raise ObservationError(
                        "invalid_frame", "Codex returned malformed protocol data."
                    ) from None

                if (
                    isinstance(message, dict)
                    and "id" in message
                    and ("result" in message or "error" in message)
                ):
                    messages.put_nowait(message)
        except queue.Full:
            return
        except (OSError, ValueError, ObservationError) as exc:
            with suppress(queue.Full):
                messages.put_nowait(
                    exc
                    if isinstance(exc, ObservationError)
                    else ObservationError("proxy_read_failed", "Cannot read the Codex connection.")
                )

    def _request(self, method: str, params: dict, deadline: float):
        if method not in ("initialize", "thread/read"):
            raise ValueError("observer method is not read-only")
        self.counter += 1
        request_id = self.counter
        try:
            self.process.stdin.write(
                (json.dumps({"id": request_id, "method": method, "params": params}) + "\n").encode()
            )
            self.process.stdin.flush()
        except (OSError, ValueError):
            raise ObservationError(
                "proxy_write_failed", "Cannot send a Codex metadata request."
            ) from None
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ObservationError("proxy_timeout", "Codex metadata observation timed out.")
            try:
                response = self.messages.get(timeout=remaining)
            except queue.Empty:
                raise ObservationError(
                    "proxy_timeout", "Codex metadata observation timed out."
                ) from None
            if isinstance(response, ObservationError):
                raise response
            if response.get("id") != request_id:
                continue
            if "error" in response:
                raise ObservationError(
                    "request_rejected", "Codex rejected the read-only metadata request."
                )
            return response.get("result")

    def connect(self, deadline: float):
        if self.process is not None and self.process.poll() is None:
            return
        self.close()
        try:
            self.process = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )
        except OSError:
            raise ObservationError(
                "proxy_unavailable", "Cannot launch the Codex connection proxy."
            ) from None
        self.messages = queue.Queue(maxsize=32)
        self.reader = threading.Thread(
            target=self._read, args=(self.process.stdout, self.messages), daemon=True
        )
        self.reader.start()
        result = self._request(
            "initialize",
            {
                "clientInfo": {
                    "name": "research_pods_observer",
                    "title": "Research Pods observer",
                    "version": "0.1.0",
                }
            },
            deadline,
        )
        if not isinstance(result, dict):
            raise ObservationError(
                "invalid_response", "Codex returned invalid initialization metadata."
            )
        try:
            self.process.stdin.write(b'{"method":"initialized","params":{}}\n')
            self.process.stdin.flush()
        except (OSError, ValueError):
            raise ObservationError(
                "proxy_write_failed", "Cannot finish the Codex observer handshake."
            ) from None

    def observe(self, thread_id: str, deadline: float) -> dict:
        result = self._request(
            "thread/read", {"threadId": thread_id, "includeTurns": False}, deadline
        )
        thread = result.get("thread") if isinstance(result, dict) else None
        if not isinstance(thread, dict) or thread.get("id") != thread_id:
            raise ObservationError(
                "identity_mismatch", "Codex returned a different or invalid thread identity."
            )
        status = thread.get("status")
        flags = status.get("activeFlags", []) if isinstance(status, dict) else []
        status = status.get("type") if isinstance(status, dict) else status
        if status not in STATES:
            raise ObservationError(
                "unknown_status", "Codex returned an unrecognized runtime state."
            )
        return {
            "thread_status": status,
            "observed_at": _utc().isoformat(),
            "active_flags": [
                x
                for x in flags
                if isinstance(x, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", x)
            ]
            if isinstance(flags, list)
            else [],
            "source": "codex.app-server.thread/read",
            "evidence_basis": "runtime_snapshot",
        }

    def close(self):
        process, self.process = self.process, None
        if process is not None:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=0.5)
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    stream.close()
        if self.reader is not None:
            self.reader.join(timeout=0.2)
        self.reader = None


@dataclass
class _Tail:
    path: Path
    inode: tuple
    created: datetime
    child: bool
    offset: int = 0
    pending: bytes = b""
    discarding: bool = False
    turn_id: str | None = None
    state: str = "unknown"
    observed_at: str | None = None
    lifecycle_at: str | None = None
    last_event: str | None = None
    rejected_events: bool = False
    initial_scan: bool = True
    agent_path: str | None = None
    parent_thread_id: str | None = None
    history_start: int | None = None
    checked_at: str | None = None
    communications: list[dict] = field(default_factory=list)
    communication_rejections: set[str] = field(default_factory=set)


class _LocalLifecycle:
    def __init__(self, home: Path):
        self.home = home.resolve()
        self.tails: dict[str, _Tail] = {}

    def _path(self, thread_id: str) -> Path:
        database = self.home / "state_5.sqlite"
        try:
            with closing(
                sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=0.1)
            ) as connection:
                row = connection.execute(
                    "SELECT rollout_path FROM threads WHERE id = ?", (thread_id,)
                ).fetchone()
        except sqlite3.Error:
            raise ObservationError(
                "local_metadata_unavailable",
                "The local Codex thread index is unavailable or unsupported.",
            ) from None
        if not row or not isinstance(row[0], str):
            raise ObservationError(
                "local_thread_missing",
                "This registered thread is absent from the local Codex index.",
            )
        path = Path(row[0]).resolve()
        if not any(
            path.is_relative_to(self.home / directory)
            for directory in ("sessions", "archived_sessions")
        ):
            raise ObservationError(
                "local_path_rejected",
                "The indexed log is outside the allowed Codex session directories.",
            )
        return path

    def _initialize(self, path: Path, thread_id: str, stat) -> _Tail:
        with path.open("rb") as stream:
            raw = stream.readline(MAX_FRAME + 1)
        if len(raw) > MAX_FRAME or not raw.endswith(b"\n"):
            raise ObservationError(
                "local_identity_invalid",
                "The local session identity record is incomplete or oversized.",
            )
        try:
            first = json.loads(raw)
            meta = first["payload"]
            if first.get("type") != "session_meta" or meta.get("id") != thread_id:
                raise ValueError("identity mismatch")
            created = _time(meta["timestamp"])
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ObservationError(
                "local_identity_mismatch",
                "The local log does not match the registered thread identity.",
            ) from None
        tail = _Tail(
            path,
            (stat.st_dev, stat.st_ino),
            created,
            bool(meta.get("parent_thread_id")),
            offset=max(len(raw), stat.st_size - INITIAL_TAIL),
        )
        tail.discarding = tail.offset > len(raw)
        tail.agent_path = (
            meta.get("agent_path") if isinstance(meta.get("agent_path"), str) else None
        )
        tail.parent_thread_id = (
            meta.get("parent_thread_id") if isinstance(meta.get("parent_thread_id"), str) else None
        )
        ordinal = meta.get("subagent_history_start_ordinal")
        tail.history_start = (
            ordinal
            if isinstance(ordinal, int) and not isinstance(ordinal, bool) and ordinal >= 0
            else None
        )

        if (
            tail.child
            and meta.get("history_mode") == "paginated"
            and "history_base" not in meta
            and "subagent_history_start_ordinal" not in meta
        ):
            tail.history_start = 0
        return tail

    @staticmethod
    def _message(tail: _Tail, record: dict, payload: dict, now: datetime):
        """Keep native receipt metadata only; never inspect content or tool args."""
        try:
            when = _time(record.get("timestamp"))
            event_id = payload.get("id")
            if not isinstance(event_id, str) or not event_id.startswith("amsg_"):
                raise ValueError("unknown message identity")
            message_id = uuid.UUID(event_id[5:])
            if message_id.version != 7:
                raise ValueError("message identity has no creation time")
            created = (message_id.int >> 80) / 1000
            if when > now or created > now.timestamp() or created > when.timestamp() + 0.001:
                raise ValueError("future message")
            if when < tail.created or created < tail.created.timestamp():
                return
            if tail.child:
                ordinal = record.get("ordinal")
                if (
                    tail.history_start is None
                    or not isinstance(ordinal, int)
                    or isinstance(ordinal, bool)
                    or ordinal < tail.history_start
                ):
                    return
            author, recipient = payload.get("author"), payload.get("recipient")
            if not all(
                isinstance(value, str) and AGENT_PATH.fullmatch(value)
                for value in (author, recipient)
            ):
                raise ValueError("unrecognized agent identity")
            if (now - when).total_seconds() > COMMUNICATION_AGE_SECONDS:
                return
            tail.communications.append(
                {
                    "id": "amsg_" + str(message_id),
                    "at": when.isoformat(),
                    "author": author,
                    "recipient": recipient,
                    "created": created,
                }
            )
            tail.communications = tail.communications[-MAX_COMMUNICATIONS:]
        except (ValueError, TypeError, AttributeError):
            tail.communication_rejections.add("invalid_message_metadata")

    @staticmethod
    def _belongs(tail: _Tail, payload: dict) -> bool:
        if not tail.child:
            return True

        turn_id = payload.get("turn_id")
        try:
            identifier = uuid.UUID(turn_id)
            if identifier.version == 7:
                return (identifier.int >> 80) / 1000 >= tail.created.timestamp()
        except (ValueError, TypeError, AttributeError):
            pass
        started = payload.get("started_at")
        return (
            isinstance(started, (int, float))
            and not isinstance(started, bool)
            and math.isfinite(started)
            and started > math.floor(tail.created.timestamp())
        )

    def _event(self, tail: _Tail, raw: bytes, now: datetime):
        try:
            record = json.loads(raw)
        except (ValueError, UnicodeError):
            tail.state, tail.observed_at = "unknown", None
            tail.rejected_events = True
            return
        if not isinstance(record, dict):
            return
        payload = record.get("payload")
        if not isinstance(payload, dict):
            return
        if record.get("type") == "response_item" and payload.get("type") == "agent_message":
            self._message(tail, record, payload, now)
            return
        if record.get("type") != "event_msg":
            return
        event = payload.get("type")
        if event not in LIFECYCLES and event not in ACTIVITY_EVENTS:
            return
        try:
            when = _time(record.get("timestamp"))
        except ValueError:
            return
        if when > now or tail.observed_at and when < _time(tail.observed_at):
            return
        if event in LIFECYCLES:
            if not self._belongs(tail, payload):
                return
            turn_id = payload.get("turn_id")
            if not isinstance(turn_id, str) or not turn_id or len(turn_id) > 256:
                return
            if event != "task_started" and tail.turn_id and tail.turn_id != turn_id:
                return
            tail.turn_id, tail.state = turn_id, LIFECYCLES[event]
            tail.lifecycle_at = when.isoformat()
            tail.observed_at, tail.last_event = when.isoformat(), event
        elif tail.state == "active" and tail.turn_id:
            if payload.get("turn_id") not in (None, tail.turn_id):
                return
            tail.observed_at, tail.last_event = when.isoformat(), event

    def observe(self, thread_id: str, now: datetime) -> dict:
        try:
            path = self._path(thread_id)
            stat = path.stat()
            tail = self.tails.get(thread_id)
            if (
                tail is None
                or tail.path != path
                or tail.inode != (stat.st_dev, stat.st_ino)
                or stat.st_size < tail.offset
            ):
                self.tails.pop(thread_id, None)
                tail = self._initialize(path, thread_id, stat)
                self.tails[thread_id] = tail
            tail.checked_at = None
            maximum = INITIAL_TAIL if tail.initial_scan else INCREMENTAL_READ
            tail.initial_scan = False
            with path.open("rb") as stream:
                stream.seek(tail.offset)
                block = stream.read(maximum)
            tail.offset += len(block)
            pending = tail.pending + block
            lines = pending.split(b"\n")
            tail.pending = lines.pop()
            if tail.discarding:
                if lines:
                    lines.pop(0)
                    tail.discarding = False
                else:
                    tail.pending = b""
            for raw in lines:
                if len(raw) <= MAX_FRAME:
                    self._event(tail, raw, now)
                else:
                    tail.state, tail.observed_at = "unknown", None
            if len(tail.pending) > MAX_FRAME:
                tail.pending, tail.discarding, tail.state, tail.observed_at = (
                    b"",
                    True,
                    "unknown",
                    None,
                )
            if tail.offset < stat.st_size:
                raise ObservationError(
                    "local_catching_up",
                    "The observer is catching up with the bounded lifecycle log.",
                )
            tail.checked_at = now.isoformat()
            if not tail.observed_at:
                raise ObservationError(
                    "local_lifecycle_missing",
                    "No attributable recent lifecycle was found in the bounded log window.",
                )
            return {
                "thread_status": tail.state,
                "observed_at": tail.observed_at,
                "turn_id": tail.turn_id,
                "lifecycle_at": tail.lifecycle_at,
                "last_event": tail.last_event,
                "active_flags": [],
                "source": "codex.local_lifecycle",
                "evidence_basis": "inferred_local_lifecycle",
            }
        except ObservationError:
            raise
        except (OSError, ValueError, sqlite3.Error):
            self.tails.pop(thread_id, None)
            raise ObservationError(
                "local_read_failed", "Cannot read the registered local lifecycle log."
            ) from None

    def communications(self, identities: list[dict], now: datetime) -> tuple[list[dict], dict]:
        """Resolve aliases only from the exact registered threads' session metadata."""
        diagnostics, usable, aliases = [], {}, {}
        duplicate_threads = {
            identity["thread_id"]
            for identity in identities
            if sum(item["thread_id"] == identity["thread_id"] for item in identities) > 1
        }
        for identity in identities:
            thread_id = identity["thread_id"]
            tail = self.tails.get(thread_id)
            if (
                thread_id in duplicate_threads
                or tail is None
                or tail.checked_at != now.isoformat()
                or tail.child
                and (tail.history_start is None or not tail.agent_path)
            ):
                diagnostics.append(
                    {
                        "agent_id": identity["agent_id"],
                        "code": "communication_metadata_unavailable",
                        "message": "No current, attributable local communication metadata is available for this registered thread.",
                    }
                )
                continue
            usable[thread_id] = (identity, tail)
            if tail.agent_path and AGENT_PATH.fullmatch(tail.agent_path):
                aliases.setdefault(tail.agent_path, set()).add(thread_id)

        for _, tail in usable.values():
            if (
                tail.agent_path
                and AGENT_PATH.fullmatch(tail.agent_path)
                and tail.parent_thread_id in usable
            ):
                aliases.setdefault(tail.agent_path.rsplit("/", 1)[0], set()).add(
                    tail.parent_thread_id
                )
        resolved = {name: next(iter(ids)) for name, ids in aliases.items() if len(ids) == 1}
        events, conflicts = {}, set()
        for thread_id, (identity, tail) in usable.items():
            tail.communications = [
                event
                for event in tail.communications
                if 0 <= (now - _time(event["at"])).total_seconds() <= COMMUNICATION_AGE_SECONDS
            ]
            rejected = set(tail.communication_rejections)
            for event in tail.communications:
                sender, recipient = resolved.get(event["author"]), resolved.get(event["recipient"])
                if not sender or recipient != thread_id or sender == recipient:
                    rejected.add("unresolved_communication_identity")
                    continue
                if any(
                    event["created"] < usable[endpoint][1].created.timestamp()
                    for endpoint in (sender, recipient)
                ):
                    rejected.add("message_predates_registered_identity")
                    continue
                value = {
                    "id": event["id"],
                    "at": event["at"],
                    "from_agent_id": usable[sender][0]["agent_id"],
                    "to_agent_id": identity["agent_id"],
                    "kind": "message",
                    "source": COMMUNICATION_SOURCE,
                    "evidence_basis": "observed_local_message",
                }
                prior = events.get(value["id"])
                if prior and prior != value:
                    conflicts.add(value["id"])
                    rejected.add("conflicting_message_identity")
                else:
                    events[value["id"]] = value
            diagnostics.extend(
                {
                    "agent_id": identity["agent_id"],
                    "code": code,
                    "message": "Some local communication metadata could not be attributed safely and was omitted.",
                }
                for code in sorted(rejected)
            )
        for event_id in conflicts:
            events.pop(event_id, None)
        state = (
            "available"
            if usable and len(usable) == len(identities)
            else "partial"
            if usable
            else "unavailable"
        )
        return sorted(events.values(), key=lambda item: (item["at"], item["id"]))[
            -MAX_COMMUNICATIONS:
        ], {
            "state": state,
            "source": COMMUNICATION_SOURCE,
            "observed_at": now.isoformat() if usable else None,
            "diagnostics": diagnostics,
        }


class CodexRuntimeObserver:
    """Poll metadata for registered local identities, with no agent-control methods.

    `observed_at` on local evidence is the source event time, not the poll time.
    Consumers must apply their freshness policy and treat notLoaded as unknown.
    The batch deadline is checked between byte-bounded local log reads; it does
    not interrupt a filesystem read already in progress.
    A custom socket is a trusted application option; never accept command strings
    from pod files or the dashboard HTTP API.
    """

    def __init__(
        self,
        host_id: str = "local",
        socket_path: Path | str | None = None,
        timeout_seconds: float = 3,
        codex_binary: str = "codex",
        codex_home: Path | str | None = None,
        allow_local_fallback: bool = True,
    ):
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive and finite")
        self.host_id, self.timeout = host_id, timeout_seconds
        self.proxy = _Proxy(codex_binary, Path(socket_path) if socket_path else None)
        self.local = _LocalLifecycle(Path(codex_home) if codex_home else Path.home() / ".codex")
        self.allow_local_fallback = allow_local_fallback
        self.retry_at = 0.0
        self.lock = threading.Lock()

    def observe(self, agents: list[dict]) -> dict:
        with self.lock:
            observations, diagnostics, eligible = [], [], []
            for agent in agents:
                identity = {key: agent.get(key) for key in ("host_id", "thread_id")}
                identity["agent_id"] = agent.get("id")
                if not all(
                    isinstance(identity[k], str) and identity[k].strip() and len(identity[k]) <= 256
                    for k in ("host_id", "thread_id")
                ):
                    diagnostics.append(
                        {
                            "agent_id": identity["agent_id"],
                            "code": "missing_identity",
                            "message": "Register the actual host and thread identity.",
                        }
                    )
                elif identity["host_id"] != self.host_id:
                    diagnostics.append(
                        {
                            "agent_id": identity["agent_id"],
                            "code": "unsupported_host",
                            "message": "This observer is connected only to its configured local host.",
                        }
                    )
                else:
                    eligible.append(identity)
                    continue
                observations.append(
                    {
                        **identity,
                        "thread_status": "unknown",
                        "observed_at": None,
                        "source": None,
                        "evidence_basis": "unavailable",
                    }
                )
            if not eligible:
                return {
                    "observations": observations,
                    "diagnostics": diagnostics,
                    "communications": [],
                    "communication_observer": {
                        "state": "unavailable",
                        "source": COMMUNICATION_SOURCE,
                        "observed_at": None,
                        "diagnostics": list(diagnostics),
                    },
                }
            deadline = time.monotonic() + self.timeout
            connected = False
            if time.monotonic() >= self.retry_at:
                try:
                    self.proxy.connect(deadline)
                    connected = True
                except ObservationError as exc:
                    self.proxy.close()
                    self.retry_at = time.monotonic() + 30
                    diagnostics.append({"code": exc.code, "message": str(exc)})
            now = _utc()
            for identity in eligible:
                observed = None
                if time.monotonic() >= deadline:
                    diagnostics.append(
                        {
                            "agent_id": identity["agent_id"],
                            "code": "observation_budget_exhausted",
                            "message": "The observation batch deadline elapsed before this registered thread was read.",
                        }
                    )
                    observations.append(
                        {
                            **identity,
                            "thread_status": "unknown",
                            "observed_at": None,
                            "source": None,
                            "evidence_basis": "unavailable",
                        }
                    )
                    continue
                if connected:
                    try:
                        observed = self.proxy.observe(identity["thread_id"], deadline)
                    except ObservationError as exc:
                        diagnostics.append(
                            {
                                "agent_id": identity["agent_id"],
                                "code": exc.code,
                                "message": str(exc),
                            }
                        )
                        if exc.code != "request_rejected":
                            self.proxy.close()
                            connected = False
                            self.retry_at = time.monotonic() + 30
                if self.allow_local_fallback:
                    if time.monotonic() >= deadline:
                        diagnostics.append(
                            {
                                "agent_id": identity["agent_id"],
                                "code": "observation_budget_exhausted",
                                "message": "The observation batch deadline elapsed before local lifecycle fallback.",
                            }
                        )
                    else:
                        try:
                            local_observed = self.local.observe(identity["thread_id"], now)
                            if observed is None:
                                observed = local_observed
                        except ObservationError as exc:
                            if observed is None:
                                diagnostics.append(
                                    {
                                        "agent_id": identity["agent_id"],
                                        "code": exc.code,
                                        "message": str(exc),
                                    }
                                )
                if observed is None:
                    observed = {
                        "thread_status": "unknown",
                        "observed_at": None,
                        "source": None,
                        "evidence_basis": "unavailable",
                    }
                observations.append({**identity, **observed})
            registered = {item["thread_id"] for item in eligible}
            self.local.tails = {
                key: tail for key, tail in self.local.tails.items() if key in registered
            }
            communications, communication_observer = self.local.communications(eligible, now)
            if len(eligible) != len(agents):
                if communication_observer["state"] == "available":
                    communication_observer["state"] = "partial"
                communication_observer["diagnostics"].append(
                    {
                        "code": "unregistered_or_remote_identity",
                        "message": "Missing or remote agent identities are not observed by the local communication adapter.",
                    }
                )
            return {
                "observations": observations,
                "diagnostics": diagnostics,
                "communications": communications,
                "communication_observer": communication_observer,
            }

    def close(self):
        with self.lock:
            self.proxy.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
