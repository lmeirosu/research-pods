#!/usr/bin/env python3
"""Start a local pod dashboard, record work, or wrap a real experiment process."""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from .registry import TERMINAL, atomic_json_at, identifier, managed_directory, utcnow
from .registry import Store as Store

HEARTBEAT_SECONDS = 5


def run_process(store, args, command):
    if not command:
        raise ValueError("supply the experiment command after --")
    run_id = identifier(args.id)
    for suffix in ("log", "status", "receipt"):
        identifier(run_id + "-" + suffix)
    if getattr(args, "owner", None) is not None:
        identifier(args.owner)
    if threading.current_thread() is not threading.main_thread():
        raise ValueError("The tracked runner must run in the main thread")
    records, _ = store.entities()
    prior = next((r for r in records["run"] if r["id"] == run_id), None)
    if prior and prior.get("state") in TERMINAL:
        raise ValueError("run is already terminal; use a new run ID to preserve its evidence")
    folder = store.root / "runs" / run_id
    with managed_directory(store.root, "runs/" + run_id) as directory_fd:
        return tracked_process(store, args, command, run_id, folder, directory_fd)


def tracked_process(store, args, command, run_id, folder, directory_fd):
    names = ("runner.log", "runner-status.json", "runner-receipt.json")
    if any((folder / name).exists() or (folder / name).is_symlink() for name in names):
        raise ValueError("runner records already exist; use a distinct run ID")
    started = utcnow()
    reservation = [
        {
            "kind": "run",
            "id": run_id,
            "data": {
                "title": args.title or run_id,
                **({"goal": args.goal} if getattr(args, "goal", None) else {}),
                **({"owner": args.owner} if getattr(args, "owner", None) is not None else {}),
                "state": "planned",
                "started_at": started,
            },
        }
    ]
    reservation.extend(
        {
            "kind": "artifact",
            "id": run_id + "-" + suffix,
            "data": {
                "run_id": run_id,
                "path": f"runs/{run_id}/runner-{suffix}.json"
                if suffix != "log"
                else f"runs/{run_id}/runner.log",
                "label": label,
                "state": "planned",
                "mutable": suffix != "receipt",
            },
        }
        for suffix, label in (
            ("log", "Runner output"),
            ("status", "Runner progress"),
            ("receipt", "Terminal receipt"),
        )
    )
    store.record(reservation, new_ids={("artifact", item["id"]) for item in reservation[1:]})
    process, interrupted = None, False
    stop_deadline = None
    old_handlers = {}

    def interrupt(signum, frame):
        nonlocal interrupted, stop_deadline
        interrupted = True
        stop_deadline = stop_deadline or time.monotonic() + 5
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)

    for signum in (signal.SIGINT, signal.SIGTERM):
        old_handlers[signum] = signal.signal(signum, interrupt)
    try:
        with os.fdopen(
            os.open(
                "runner.log",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=directory_fd,
            ),
            "wb",
        ) as log:
            try:
                process = subprocess.Popen(
                    command,
                    cwd=store.root,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError as exc:
                receipt = {
                    "run_id": run_id,
                    "state": "failed",
                    "started_at": started,
                    "finished_at": utcnow(),
                    "error": str(exc),
                    "returncode": None,
                }
                atomic_json_at(directory_fd, "runner-receipt.json", receipt)
                store.record(
                    {
                        "kind": "run",
                        "id": run_id,
                        "data": {
                            "state": "failed",
                            "summary": str(exc),
                            "finished_at": receipt["finished_at"],
                        },
                    },
                    runner=True,
                )
                store.record(
                    [
                        {
                            "kind": "artifact",
                            "id": run_id + "-receipt",
                            "data": {
                                "run_id": run_id,
                                "path": f"runs/{run_id}/runner-receipt.json",
                                "label": "Launch failure receipt",
                            },
                        },
                        {
                            "kind": "artifact",
                            "id": run_id + "-log",
                            "data": {
                                "run_id": run_id,
                                "path": f"runs/{run_id}/runner.log",
                                "label": "Runner output",
                            },
                        },
                    ]
                )
                raise
            first = True
            while True:
                code = process.poll()
                stamp = utcnow()
                state = (
                    "cancelled"
                    if interrupted and code is not None
                    else "running"
                    if code is None
                    else "complete"
                    if code == 0
                    else "failed"
                )
                status = {
                    "run_id": run_id,
                    "state": state,
                    "updated_at": stamp,
                    "pid": process.pid,
                    "returncode": code,
                }
                atomic_json_at(directory_fd, "runner-status.json", status)
                store.record(
                    {
                        "kind": "run",
                        "id": run_id,
                        "data": {
                            "state": state,
                            "runner": {
                                "source": "pod.run-wrapper",
                                "observed_at": stamp,
                                "pid": process.pid,
                                "wrapper_pid": os.getpid(),
                                "returncode": code,
                            },
                            **({"finished_at": stamp} if code is not None else {}),
                        },
                    },
                    journal=first or code is not None,
                    runner=True,
                )
                if first:
                    store.record(
                        [
                            {
                                "kind": "artifact",
                                "id": run_id + "-log",
                                "data": {
                                    "run_id": run_id,
                                    "path": str((folder / "runner.log").relative_to(store.root)),
                                    "label": "Runner output",
                                    "mutable": True,
                                },
                            },
                            {
                                "kind": "artifact",
                                "id": run_id + "-status",
                                "data": {
                                    "run_id": run_id,
                                    "path": str(
                                        (folder / "runner-status.json").relative_to(store.root)
                                    ),
                                    "label": "Runner progress",
                                    "mutable": True,
                                },
                            },
                        ]
                    )
                    first = False
                if code is not None:
                    break
                if interrupted:
                    stop_deadline = stop_deadline or time.monotonic() + 5
                    if time.monotonic() > stop_deadline:
                        os.killpg(process.pid, signal.SIGKILL)
                try:
                    timeout = (
                        min(HEARTBEAT_SECONDS, max(0.01, stop_deadline - time.monotonic()))
                        if stop_deadline
                        else HEARTBEAT_SECONDS
                    )
                    process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    pass
            receipt = {
                **status,
                "started_at": started,
                "finished_at": stamp,
                "cwd": ".",
                "command": {
                    "executable": Path(command[0]).name,
                    "argument_count": len(command) - 1,
                    "arguments": "omitted; keep a sanitized command in the experiment protocol",
                },
            }
            atomic_json_at(directory_fd, "runner-receipt.json", receipt)
            store.record(
                [
                    {
                        "kind": "artifact",
                        "id": run_id + "-receipt",
                        "data": {
                            "run_id": run_id,
                            "path": str((folder / "runner-receipt.json").relative_to(store.root)),
                            "label": "Terminal receipt",
                        },
                    },
                    {"kind": "artifact", "id": run_id + "-log", "data": {"mutable": False}},
                    {"kind": "artifact", "id": run_id + "-status", "data": {"mutable": False}},
                ]
            )
            return 130 if interrupted else code
    finally:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        for signum, handler in old_handlers.items():
            signal.signal(signum, handler)
