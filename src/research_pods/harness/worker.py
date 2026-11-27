"""Pinned Python entrypoint adapter; lifecycle belongs to pod_dashboard.

This file is copied into each run and runs with Python -I -B. It intentionally
depends only on the standard library, not an editable import of the harness.
"""

import hashlib
import json
import os
import stat
import sys
from pathlib import Path


def read(path):
    path = Path(path)
    parent = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("expected regular snapshot file")
            data = stream.read(16 * 1024 * 1024 + 1)
            if len(data) > 16 * 1024 * 1024:
                raise ValueError("snapshot exceeds adapter limit")
            return data
    finally:
        os.close(parent)


def main():
    raw = read(sys.argv[1])
    if hashlib.sha256(raw).hexdigest() != sys.argv[2]:
        raise ValueError("execution plan changed")
    plan = json.loads(raw)
    code = None
    for item in plan["files"]:
        content = read(item["path"])
        if hashlib.sha256(content).hexdigest() != item["sha256"]:
            raise ValueError("snapshot changed before execution: " + item["path"])
        if item["path"] == plan["script"]:
            code = content
    if code is None:
        raise ValueError("entrypoint was not pinned")
    os.chdir(plan["work"])
    sys.path.insert(0, plan["work"])
    script = plan["script"]
    sys.path.insert(0, str(Path(script).parent))
    sys.argv = [script] + plan["args"]
    namespace = {
        "__name__": "__main__",
        "__file__": script,
        "__package__": None,
        "__cached__": None,
        "__spec__": None,
    }
    exec(compile(code, script, "exec"), namespace, namespace)


if __name__ == "__main__":
    main()
