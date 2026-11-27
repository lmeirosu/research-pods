"""Small shared validation; statistical algorithms remain in scientific libraries."""

import math
from importlib.metadata import version


def provenance(packages=("numpy", "pandas", "scipy", "scikit-learn")):
    return {name: version(name) for name in packages}


def require_columns(frame, columns):
    if not frame.columns.is_unique:
        raise ValueError("Column names must be unique")
    if len(set(columns)) != len(columns):
        raise ValueError("Column roles must be distinct")
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    if frame.empty:
        raise ValueError("Empty data cannot support this analysis")


def require_units(frame, unit):
    if frame[unit].isna().any() or frame[unit].duplicated().any():
        raise ValueError("Independent row identifiers must be present and unique")


def numeric(frame, columns, allow_missing=False):
    import numpy as np
    import pandas as pd

    for col in columns:
        if not pd.api.types.is_numeric_dtype(frame[col]) or pd.api.types.is_bool_dtype(frame[col]):
            raise ValueError(f"{col}: expected a numeric, non-boolean measurement")
    values = frame[columns].to_numpy(dtype=float, na_value=np.nan)
    if np.isinf(values).any() or (not allow_missing and np.isnan(values).any()):
        raise ValueError("Measurements must be finite; missing outcomes are never silently dropped")
    return values


def probability(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not 0 < value < 1
    ):
        raise ValueError("Confidence must be finite and strictly between zero and one")
