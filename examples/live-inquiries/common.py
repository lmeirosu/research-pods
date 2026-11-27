"""Small task-owned evidence helpers; no execution authority or new framework API."""

import csv
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, allow_nan=False) + "\n")


def write_csv(path, records, fieldnames=None):
    if not records and fieldnames is None:
        raise ValueError("Cannot infer columns from an empty result")
    with Path(path).open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames or list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def copy_new(source, destination):
    source, destination = Path(source), Path(destination)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 1024 * 1024:
        raise ValueError("Task inputs must be regular files of at most 1 MiB")
    raw = source.read_bytes()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(raw)
    return sha(destination)
