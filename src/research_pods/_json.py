"""Strict JSON decoding hooks: duplicate fields and non-finite numbers are rejected."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key[:80]!r}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"non-finite JSON number {value} is not allowed")
