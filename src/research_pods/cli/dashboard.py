#!/usr/bin/env python3
"""Start a local pod dashboard, record work, or wrap a real experiment process."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from importlib.resources import files
from pathlib import Path

from research_pods.pod.registry import (
    Store,
    atomic_json_at,
    identifier,
    managed_directory,
    provider_of,
)

from ..pod.runner import run_process


def report(store, args):
    """Reference existing research outputs and save one meaningful work update."""
    if not args.summary.strip():
        raise ValueError("give a short meaningful update; keep detail in the referenced output")
    data, _ = store.entities()
    if not any(a["id"] == args.agent for a in store.agents(data)):
        raise ValueError("register the actual agent before reporting work")
    if not any(r["id"] == args.run for r in data["run"]):
        raise ValueError("register the run before reporting work")
    records = [
        {
            "kind": "agent",
            "id": args.agent,
            "data": {
                "reported": {"run_id": args.run, "state": args.state, "assignment": args.summary}
            },
        }
    ]
    outputs = []
    for path in dict.fromkeys(args.output):
        artifact_id = "output-" + hashlib.sha256((args.run + "\0" + path).encode()).hexdigest()[:24]
        prior = next(
            (a for a in data["artifact"] if a["run_id"] == args.run and a["path"] == path), None
        )
        if prior:
            artifact_id = prior["id"]
        records.append(
            {
                "kind": "artifact",
                "id": artifact_id,
                "data": {
                    "run_id": args.run,
                    "path": path,
                    "label": Path(path).name,
                    "mutable": args.draft,
                    "published_by": args.agent,
                },
            }
        )
        outputs.append(artifact_id)
    store.record(records)
    return {"recorded": True, "output_ids": outputs}


SESSION_VARIABLES = {"codex": "CODEX_THREAD_ID", "claude": "CLAUDE_CODE_SESSION_ID"}
HOST_NAMES = {"codex": "Codex agent", "claude": "Claude Code session"}


def register(store, args):
    """Register an actual identity; an inherited variable from another host is not one."""
    thread_id = args.thread_id
    if not thread_id:
        present = sorted(name for name in SESSION_VARIABLES.values() if os.environ.get(name))
        if len(present) > 1:
            raise ValueError(
                f"{' and '.join(present)} are both set, so one may be inherited from a parent "
                "host; pass --thread-id with this session's actual identity"
            )
        thread_id = os.environ.get(SESSION_VARIABLES[args.provider])
    if not thread_id:
        raise ValueError(
            f"provide --thread-id or run inside the actual {HOST_NAMES[args.provider]}; "
            "role names are not thread IDs"
        )
    if args.provider == "claude":
        from ..observer.claude import session_uuid

        try:
            session_uuid(thread_id)
        except ValueError:
            raise ValueError("a Claude Code session ID is a canonical lowercase UUID") from None
    checkpoint = f"checkpoints/{identifier(args.id)}.json"
    record = {
        "kind": "agent",
        "id": args.id,
        "data": {
            "name": args.name or args.id,
            "role": args.role,
            "provider": args.provider,
            "host_id": args.host_id,
            "thread_id": thread_id,
            "checkpoint": checkpoint,
        },
    }
    with managed_directory(store.root, "checkpoints") as directory_fd:
        try:
            info = os.stat(args.id + ".json", dir_fd=directory_fd, follow_symlinks=False)
            import stat

            if not stat.S_ISREG(info.st_mode):
                raise ValueError("checkpoint must be a regular file")
        except FileNotFoundError:
            template = json.loads(
                files("research_pods")
                .joinpath("resources", "templates", "CHECKPOINT.json")
                .read_text()
            )
            atomic_json_at(directory_fd, args.id + ".json", template)
    store.record(record)
    return {
        "id": args.id,
        "provider": args.provider,
        "host_id": args.host_id,
        "thread_id": thread_id,
    }


def offline_observation(store):
    """Read saved Claude Code receipts only; Codex threads are polled by a running dashboard."""
    agents = store.agents()
    claude = [agent for agent in agents if provider_of(agent) == "claude"]
    if not claude:
        return {"observations": [], "diagnostics": []}
    from ..observer.claude import ClaudeHookObserver

    value = ClaudeHookObserver(store.root).observe(claude)
    if len(claude) != len(agents):
        value["diagnostics"].append(
            {
                "code": "observer_not_running",
                "message": "Without a running dashboard only saved Claude Code hook receipts are read; other providers stay unknown.",
            }
        )
    return value


def hook(argv):
    """Run the bounded hook collector; never write stdout or return 2 (blocking)."""
    if argv != ["claude"]:
        print("Research Pods hook rejected: unsupported_provider", file=sys.stderr)
        return 1
    from ..observer.claude import collect

    status, code = collect(os.environ)
    if code not in ("recorded", "not_opted_in"):
        outcome = "ignored" if status == 0 else "rejected"
        print(f"Research Pods hook {outcome}: {code}", file=sys.stderr)
    return status


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["hook"] and not {"-h", "--help"} & set(argv):
        return hook(argv[1:])
    command = []
    if "--" in argv:
        boundary = argv.index("--")
        argv, command = argv[:boundary], argv[boundary + 1 :]
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("start", "serve", "stop", "url", "snapshot"):
        item = sub.add_parser(name)
        item.add_argument("pod", type=Path)
        if name in ("start", "serve"):
            item.add_argument("--port", type=int, default=0)
        if name == "start":
            item.add_argument("--open", action="store_true")
    rec = sub.add_parser("record", help="Transactionally save a record or batch from JSON")
    rec.add_argument("pod", type=Path)
    rec.add_argument("--file", type=Path, help="JSON file; otherwise read JSON from stdin")
    for name in ("seal-work", "work-snapshot"):
        item = sub.add_parser(name, help="Capture or inspect a bounded work snapshot")
        item.add_argument("pod", type=Path)
        item.add_argument("--id", required=True)
        if name == "seal-work":
            item.add_argument("--file", type=Path, required=True)
    reg = sub.add_parser(
        "register-agent", help="Register the actual current Codex thread or Claude Code session"
    )
    reg.add_argument("pod", type=Path)
    reg.add_argument("--id", required=True)
    reg.add_argument("--name")
    reg.add_argument("--role", default="")
    reg.add_argument("--provider", choices=sorted(SESSION_VARIABLES), default="codex")
    reg.add_argument("--host-id", default="local")
    reg.add_argument("--thread-id")
    hook_parser = sub.add_parser(
        "hook",
        help="Collect one opted-in Claude Code hook event from stdin (see docs/observer.md)",
    )
    hook_parser.add_argument("provider", choices=["claude"])
    rep = sub.add_parser(
        "report", help="Save one work update and reference existing outputs in one batch"
    )
    rep.add_argument("pod", type=Path)
    rep.add_argument("--agent", required=True)
    rep.add_argument("--run", required=True)
    rep.add_argument(
        "--summary", required=True, help="Short activity or finding; keep detail in the output"
    )
    rep.add_argument("--state", default="working")
    rep.add_argument(
        "--output",
        action="append",
        default=[],
        help="Existing path relative to the pod; repeat for multiple files",
    )
    rep.add_argument(
        "--draft", action="store_true", help="Referenced outputs are still mutable drafts"
    )
    run = sub.add_parser(
        "run", help="Run an authorized experiment and preserve its lifecycle receipt"
    )
    run.add_argument("pod", type=Path)
    run.add_argument("--id", required=True)
    run.add_argument("--title")
    run.add_argument("--goal", help="The question this run is meant to resolve")
    run.add_argument(
        "--owner",
        help="Agent ID reported as owner; omitted keeps a planned run's owner or records none",
    )
    args = parser.parse_args(argv)
    try:
        store = Store(args.pod)
        if args.action in ("start", "serve", "stop", "url", "snapshot"):
            from research_pods.web import server as server

            if args.action == "start":
                print(server.launch(args.pod, port=args.port, open_browser=args.open)["url"])
            elif args.action == "serve":
                server.serve(args.pod, args.port)
            elif args.action == "stop":
                print(json.dumps(server.stop(args.pod)))
            elif args.action == "url":
                info = server.existing(store)
                if not info:
                    raise ValueError("dashboard is not running; use start")
                print(info["url"])
            else:
                info = server.existing(store)
                result = (
                    server.request(info, "/api/snapshot")
                    if info
                    else store.snapshot(offline_observation(store))
                )
                print(json.dumps(result, indent=2))
        elif args.action == "record":
            value = json.loads(
                args.file.read_text() if args.file else sys.stdin.read(256 * 1024 + 1)
            )
            store.record(value)
            print("Recorded")
        elif args.action in ("seal-work", "work-snapshot"):
            from research_pods.pod.closure import MAX_INPUT, _decode, closure_view, seal_work

            if args.action == "seal-work":
                with args.file.open("rb") as stream:
                    raw = stream.read(MAX_INPUT + 1)
                if len(raw) > MAX_INPUT:
                    raise ValueError("snapshot input exceeds 64 KiB")
                result = seal_work(store, args.id, _decode(raw))
            else:
                result = closure_view(store, args.id)
            print(json.dumps(result, indent=2))
        elif args.action == "register-agent":
            print(json.dumps(register(store, args)))
        elif args.action == "report":
            print(json.dumps(report(store, args)))
        else:
            return run_process(store, args, command)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        print(f"Pod dashboard: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
