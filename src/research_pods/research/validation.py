"""Primitive research field checks shared by the ledger and its record kinds."""

import re
from datetime import datetime


def text(value, name, limit=12000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} must be nonempty text of at most {limit} characters")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ValueError(f"{name} must be valid UTF-8 text") from None
    return value.strip()


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value):
        raise ValueError("IDs must use letters, numbers, hyphens or underscores")
    return value


def fields(value, required, optional=()):
    if (
        not isinstance(value, dict)
        or set(value) - set(required) - set(optional)
        or set(required) - set(value)
    ):
        raise ValueError(
            "Expected fields: " + ", ".join(required) + "; optional: " + ", ".join(optional)
        )


def timestamp(value):
    text(value, "timestamp", 64)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("timestamp must be ISO text with a timezone") from None
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed


def digest(value, *, nullable=False):
    if nullable and value is None:
        return
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 digest")
