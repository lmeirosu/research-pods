"""Representation-only parameter changed by the formatting probe."""

import json

INDENT = None


def render(result):
    return json.dumps(result, indent=INDENT, sort_keys=True, allow_nan=False) + "\n"
