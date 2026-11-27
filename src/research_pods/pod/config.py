"""Validate pod configuration without repairing or rewriting it."""

import math


def validate(value):
    if (
        not isinstance(value, dict)
        or type(value.get("schema_version")) is not int
        or value["schema_version"] != 1
    ):
        raise ValueError("pod.json schema_version must be the integer 1")
    for field in ("pod_id", "name"):
        if field in value and (not isinstance(value[field], str) or not value[field].strip()):
            raise ValueError(f"pod.json {field} must be nonempty text")
    agents = value.get("agents", [])
    if not isinstance(agents, list):
        raise ValueError("pod.json agents must be a list")
    seen = set()
    for agent in agents:
        if (
            not isinstance(agent, dict)
            or not isinstance(agent.get("id"), str)
            or not agent["id"].strip()
        ):
            raise ValueError("Each pod.json agent needs a nonempty text id")
        if agent["id"] in seen:
            raise ValueError("pod.json agent IDs must be unique")
        seen.add(agent["id"])
        for field in ("provider", "host_id", "thread_id", "responsibility", "checkpoint"):
            if agent.get(field) is not None and not isinstance(agent[field], str):
                raise ValueError(f"pod.json agent {field} must be text or null")
    age = value.get("max_age_seconds", 300)
    if (
        isinstance(age, bool)
        or not isinstance(age, (int, float))
        or not math.isfinite(age)
        or age < 0
    ):
        raise ValueError("pod.json max_age_seconds must be a finite nonnegative number")
    return value
