"""Loopback-only authenticated reader; it never starts or controls research agents."""

from __future__ import annotations

import contextlib
import fcntl
import hmac
import json
import mimetypes
import os
import secrets
import socketserver
import sqlite3
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, unquote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

import research_pods

from ..pod.registry import Store, atomic_private_json, freshness, utcnow

DIST = files("research_pods.web").joinpath("assets")
SERVER_COMMAND = [sys.executable, "-m", "research_pods.cli.dashboard"]
PACKAGE_PARENT = Path(research_pods.__file__).resolve().parent.parent
START_SECONDS = 8
LOOPBACK = build_opener(ProxyHandler({}))


def private_append(path):
    fd = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
    )
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("dashboard control files must be regular files")
    os.fchmod(fd, 0o600)
    return os.fdopen(fd, "ab")


def private_info(path):
    from ..pod.registry import open_confined

    with open_confined(path.parent, path.name) as (stream, info):
        if info.st_size > 65536:
            raise ValueError("dashboard metadata is too large")
        value = json.load(stream)
    if (
        not isinstance(value, dict)
        or type(value.get("port")) is not int
        or not 0 < value["port"] < 65536
    ):
        raise ValueError("invalid dashboard metadata")
    if not isinstance(value.get("token"), str) or not 20 <= len(value["token"]) <= 128:
        raise ValueError("invalid dashboard token metadata")
    return value


def request(info, route="/api/health", method="GET"):
    """Call the pod's loopback dashboard directly; configured HTTP proxies never see its token."""
    req = Request(
        f"http://127.0.0.1:{info['port']}{route}",
        method=method,
        headers={"Authorization": "Bearer " + info["token"]},
    )
    with LOOPBACK.open(req, timeout=2) as response:
        return json.load(response)


def probe(store):
    """Return this pod's responsive dashboard metadata, or None and why it is unconfirmed."""
    errors = (OSError, ValueError, KeyError, URLError)
    try:
        info = private_info(store.directory / "dashboard.json")
    except errors as exc:
        return None, f"metadata unavailable ({type(exc).__name__})"
    if info.get("pod_root") != str(store.root):
        return None, "metadata names another pod root"
    try:
        if request(info).get("instance") == info["instance"]:
            return info, None
    except errors as exc:
        return None, f"health request failed ({type(exc).__name__})"
    return None, "health response came from another dashboard instance"


def existing(store):
    return probe(store)[0]


def launch(pod, *, port=0, open_browser=False):
    store = Store(pod)
    with private_append(store.directory / "launch.lock") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        info = existing(store)
        if not info:
            log_path = store.directory / "dashboard.log"
            with private_append(log_path) as log:
                process = subprocess.Popen(
                    [*SERVER_COMMAND, "serve", str(store.root), "--port", str(port)],
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=log,
                    start_new_session=True,
                    close_fds=True,
                    cwd=PACKAGE_PARENT,
                )
            started = time.monotonic()
            reason = "no readiness check completed"
            while time.monotonic() < started + START_SECONDS:
                info, reason = probe(store)
                if info:
                    break
                if process.poll() is not None:
                    break
                time.sleep(0.1)
            if not info:
                status = process.poll()
                if status is None:
                    process.terminate()
                process.wait(timeout=5)
                outcome = (
                    f"was still running after {START_SECONDS} s and was terminated"
                    if status is None
                    else f"exited with status {status} after {time.monotonic() - started:.1f} s"
                )
                raise ValueError(
                    f"dashboard did not start: child {outcome}; last readiness check: {reason}; "
                    f"raw child output stays private in {log_path}"
                )
            threading.Thread(target=process.wait, name="pod-dashboard-reaper", daemon=True).start()
    if open_browser:
        import webbrowser

        webbrowser.open(info["url"])
    return info


def stop(pod):
    store = Store(pod)
    info = existing(store)
    if not info:
        return {"stopped": False, "message": "No responsive dashboard for this pod"}
    request(info, "/api/shutdown", "POST")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and existing(store):
        time.sleep(0.1)
    if existing(store):
        return {
            "stopped": False,
            "message": "Dashboard did not stop before the timeout; research processes were not signalled",
        }
    return {
        "stopped": True,
        "message": "Dashboard stopped; agents and experiment processes are unchanged",
    }


class Observer:
    def __init__(self, store, interval=2):
        self.store, self.interval = store, interval
        self.lock, self.closed = threading.Lock(), threading.Event()
        self.wake = threading.Event()
        self.snapshot_lock = threading.Lock()
        self.last_view = self.last_poll = float("-inf")
        self.generation = 0
        self.cached = None
        self.saved_observations = None
        self.value = {"observations": [], "diagnostics": [], "polled_at": None}
        self.thread = threading.Thread(target=self.watch, name="pod-runtime-observer", daemon=True)

    def poll_interval(self, value):
        watching = time.monotonic() - self.last_view < 10
        active = any(
            o.get("thread_status") == "active" and freshness(o.get("observed_at")) == "fresh"
            for o in value.get("observations", [])
        )
        return (
            self.interval
            if watching or active or self.store.has_live_runner()
            else max(10, self.interval)
        )

    def save_observations(self, value):
        saved = {"schema_version": 1, "observations": value.get("observations", [])}
        if saved != self.saved_observations:
            atomic_private_json(self.store.directory / "observations.json", saved)
            self.saved_observations = saved

    def watch(self):
        from ..observer.hosts import RuntimeObserver

        adapter = RuntimeObserver(self.store.root)
        try:
            while not self.closed.is_set():
                self.wake.clear()
                try:
                    value = adapter.observe(self.store.agents())
                except Exception as exc:
                    value = {
                        "observations": [],
                        "diagnostics": [{"code": "observer_error", "message": str(exc)}],
                    }
                value["polled_at"] = utcnow()
                try:
                    self.save_observations(value)
                except OSError as exc:
                    value.setdefault("diagnostics", []).append(
                        {"code": "cache_write_failed", "message": str(exc)}
                    )
                with self.lock:
                    self.value = value
                    self.generation += 1
                    self.last_poll = time.monotonic()
                self.wake.wait(self.poll_interval(value))
        finally:
            adapter.close()

    def snapshot(self):
        with self.lock:
            observations = dict(self.value)
            generation = self.generation
            self.last_view = time.monotonic()
            if self.last_view - self.last_poll >= self.interval:
                self.wake.set()
            observations["observer_fresh"] = self.last_view - self.last_poll <= max(
                5, self.interval * 2
            )
        with self.snapshot_lock:
            key = (
                self.store.revision(),
                generation,
                observations["observer_fresh"],
                self.store.fingerprint(self.store.manifest.stat()),
            )
            now = time.monotonic()
            if self.cached and self.cached[0] == key and now - self.cached[1] < 1:
                return self.cached[2]
            result = self.store.snapshot(observations)
            self.cached = (key, time.monotonic(), result)
            return result


class LoopbackHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server for a numeric loopback address, without a reverse-name lookup."""

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(BaseHTTPRequestHandler):
    server_version = "ResearchPods/1"

    def log_message(self, format, *args):

        pass

    def allowed_origin(self):
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if self.headers.get("Host") not in allowed:
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in {"http://" + host for host in allowed}

    def authenticated(self):
        authorization = self.headers.get("Authorization", "")
        return authorization.isascii() and hmac.compare_digest(
            authorization, "Bearer " + self.server.token
        )

    def send(self, status, content, media="application/json; charset=utf-8", extra=None):
        raw = (
            content if isinstance(content, bytes) else json.dumps(content, allow_nan=False).encode()
        )
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'",
        )
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(raw)

    def do_GET(self):
        if not self.allowed_origin():
            return self.send(403, {"error": "Only the local dashboard origin is allowed"})
        path = unquote(urlsplit(self.path).path)
        if path.startswith("/api/") and not self.authenticated():
            return self.send(401, {"error": "Open the launch URL printed by pod setup"})
        try:
            if path == "/api/health":
                return self.send(200, {"instance": self.server.instance, "pid": os.getpid()})
            if path == "/api/research":
                from ..research.ledger import view

                return self.send(200, view(self.server.store.root))
            if path == "/api/snapshot":
                return self.send(200, self.server.observer.snapshot())
            if path == "/api/events":
                query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                if set(query) - {"agent_id", "before", "limit"} or any(
                    len(v) != 1 for v in query.values()
                ):
                    raise ValueError("unsupported history query")
                return self.send(
                    200,
                    self.server.store.history(
                        agent_id=query.get("agent_id", [None])[0],
                        before=int(query["before"][0]) if "before" in query else None,
                        limit=int(query.get("limit", ["50"])[0]),
                    ),
                )
            if path.startswith("/api/artifacts/"):
                parts = path[len("/api/artifacts/") :].split("/")
                if len(parts) == 1:
                    return self.send(200, self.server.store.artifact(parts[0]))
                if len(parts) == 2 and parts[1] == "download":
                    artifact, raw = self.server.store.artifact(parts[0], download=True)
                    name = Path(artifact["path"]).name
                    return self.send(
                        200,
                        raw,
                        "application/octet-stream",
                        {"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)},
                    )
                raise KeyError("unknown artifact route")
            if path.startswith("/api/"):
                raise KeyError("unknown API route")
            relative = "index.html" if path == "/" else path.lstrip("/")
            parts = relative.split("/")
            if any(part in ("", ".", "..") or "\\" in part for part in parts):
                raise KeyError("asset not found")
            asset = DIST.joinpath(*parts)
            if not asset.is_file() or (
                isinstance(asset, Path) and not asset.resolve().is_relative_to(DIST.resolve())
            ):
                raise KeyError("asset not found")
            media = mimetypes.guess_type(asset.name)[0] or "application/octet-stream"
            return self.send(200, asset.read_bytes(), media)
        except (FileNotFoundError, KeyError) as exc:
            return self.send(404, {"error": str(exc)})
        except sqlite3.Error:
            return self.send(
                503,
                {"error": "Pod registry is unavailable; inspect its local state before retrying"},
            )
        except (OSError, ValueError, TypeError) as exc:
            return self.send(400, {"error": str(exc)})

    def do_POST(self):
        if not self.allowed_origin() or not self.authenticated():
            return self.send(403, {"error": "Access denied"})

        if urlsplit(self.path).path != "/api/shutdown":
            return self.send(404, {"error": "No mutation endpoint"})
        self.send(200, {"stopping": True})
        threading.Thread(target=self.server.shutdown, daemon=True).start()


def serve(pod, port=0):
    if not (DIST / "index.html").is_file():
        raise ValueError("dashboard bundle is missing; run npm ci && npm run build in dashboard/")
    store = Store(pod)
    with private_append(store.directory / "server.lock") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("a dashboard already owns this pod") from None
        server = LoopbackHTTPServer(("127.0.0.1", port), Handler)
        server.daemon_threads = True
        server.store = store
        server.token = secrets.token_urlsafe(32)
        server.instance = secrets.token_hex(16)
        server.observer = Observer(store)
        info = {
            "pid": os.getpid(),
            "port": server.server_port,
            "token": server.token,
            "instance": server.instance,
            "pod_root": str(store.root),
            "started_at": utcnow(),
            "url": f"http://127.0.0.1:{server.server_port}/#token={server.token}",
        }
        atomic_private_json(store.directory / "dashboard.json", info)
        server.observer.thread.start()
        try:
            server.serve_forever(poll_interval=0.2)
        finally:
            server.observer.closed.set()
            getattr(server.observer, "wake", server.observer.closed).set()
            server.observer.thread.join(timeout=8)
            server.server_close()
            try:
                current = json.loads((store.directory / "dashboard.json").read_text())
                if current.get("instance") == server.instance:
                    (store.directory / "dashboard.json").unlink()
            except (OSError, ValueError):
                pass
