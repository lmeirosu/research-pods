"""Bounded regular-file snapshots; writes stay anchored to open directories."""

import fcntl
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager, suppress
from pathlib import Path

MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_JSON = 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"nonfinite JSON constant: {value}")

    if len(raw) > MAX_JSON:
        raise ValueError("JSON exceeds 1 MiB")
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError(f"invalid JSON: {exc}") from exc


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise ValueError("ID needs 1–64 letters, numbers, underscores or hyphens")
    return value


def parts(value):
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ValueError("expected a relative file path")
    result = value.split("/")
    forbidden = {
        "credentials",
        "credentials.json",
        "auth.json",
        "secrets.json",
        "id_rsa",
        "id_ed25519",
    }
    if any(
        not p
        or p.startswith(".")
        or p.lower() in forbidden
        or p.lower().endswith((".pem", ".key", ".p12", ".pfx"))
        for p in result
    ):
        raise ValueError("path traversal, hidden paths and credential files are not supported")
    return result


class Tree:
    def __init__(self, root):
        self.root = Path(os.path.abspath(root))
        self.fd = os.open(self.root.anchor, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for name in self.root.parts[1:]:
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
                os.close(self.fd)
                self.fd = child
        except BaseException:
            os.close(self.fd)
            raise

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        os.close(self.fd)

    @contextmanager
    def parent(self, relative, create=False):
        names = parts(relative)
        fd = os.dup(self.fd)
        try:
            for name in names[:-1]:
                if create:
                    with suppress(FileExistsError):
                        os.mkdir(name, 0o700, dir_fd=fd)
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd, names[-1]
        finally:
            os.close(fd)

    def read(self, relative, limit=MAX_FILE):
        with self.parent(relative) as (fd, name):
            opened = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(opened, "rb") as stream:
                before = os.fstat(stream.fileno())
                if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
                    raise ValueError(
                        f"{relative}: expected regular file no larger than {limit} bytes"
                    )
                data = stream.read(limit + 1)
                after = os.fstat(stream.fileno())

                def identity(s):
                    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

                if len(data) > limit or identity(before) != identity(after):
                    raise ValueError(f"{relative}: file changed while reading or exceeds limit")
                return data

    def hash_file(self, relative):
        """Hash a regular environment file in bounded chunks, without snapshotting it."""
        with self.parent(relative) as (fd, name):
            opened = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(opened, "rb") as stream:
                before = os.fstat(stream.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise ValueError(f"{relative}: expected regular file for hashing")
                remaining = before.st_size
                hasher = hashlib.sha256()

                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError(f"{relative}: file changed while hashing")
                    hasher.update(chunk)
                    remaining -= len(chunk)
                extra = stream.read(1)
                after = os.fstat(stream.fileno())
                current = os.stat(name, dir_fd=fd, follow_symlinks=False)

                def identity(s):
                    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

                if (
                    extra
                    or identity(before) != identity(after)
                    or identity(before) != identity(current)
                ):
                    raise ValueError(f"{relative}: file changed while hashing")
                return hasher.hexdigest()

    def write(self, relative, data, mode=0o400):
        with self.parent(relative, create=True) as (fd, name):
            opened = os.open(
                name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=fd
            )
            with os.fdopen(opened, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

    def mkdir(self, relative, exclusive=False):
        with self.parent(relative, create=True) as (fd, name):
            try:
                os.mkdir(name, 0o700, dir_fd=fd)
            except FileExistsError:
                if exclusive:
                    raise ValueError(
                        f"{relative} already exists; preserve it and choose a new ID/revision"
                    ) from None
            check = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(check)

    @contextmanager
    def lock(self):
        try:
            fd = os.open(
                ".harness.lock",
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=self.fd,
            )
        except FileExistsError:
            fd = os.open(".harness.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("harness lock is not a regular file")
            fcntl.flock(fd, fcntl.LOCK_EX)
            a = os.fstat(fd)
            b = os.stat(".harness.lock", dir_fd=self.fd, follow_symlinks=False)
            if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
                raise ValueError("harness lock was replaced")
            yield
        finally:
            os.close(fd)


def pod_tree(root):
    tree = Tree(root)
    try:
        config = parse_json(tree.read("pod.json", MAX_JSON))
        if (
            not isinstance(config, dict)
            or type(config.get("schema_version")) is not int
            or config["schema_version"] != 1
        ):
            raise ValueError("initialize a valid schema_version 1 pod first")
        return tree
    except BaseException:
        os.close(tree.fd)
        raise
