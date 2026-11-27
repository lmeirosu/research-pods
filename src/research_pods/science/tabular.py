"""Nonmutating structural audit using pandas; semantic validity stays explicit."""

from .common import provenance, require_columns


def audit_table(frame, *, unit, split=None, group=None):
    import numpy as np

    roles = [c for c in (unit, split, group) if c is not None]
    require_columns(frame, roles)
    checks = []

    def check(name, failed, observed):
        checks.append(
            {"id": name, "status": "failed" if failed else "passed", "observed": observed}
        )

    missing_unit = int(frame[unit].isna().sum())
    duplicate_unit = int(frame[unit].duplicated(keep=False).sum())
    check(
        "row_identity",
        bool(missing_unit or duplicate_unit),
        {"missing": missing_unit, "rows_in_duplicate_ids": duplicate_unit},
    )
    missing = {str(c): int(frame[c].isna().sum()) for c in frame.columns}
    nonfinite = {}
    for c in frame.select_dtypes(include="number").columns:
        nonfinite[str(c)] = int(np.isinf(frame[c].to_numpy(dtype=float, na_value=np.nan)).sum())
    check("infinite_numeric_values", any(nonfinite.values()), nonfinite)
    checks.append(
        {
            "id": "missingness_policy",
            "status": "not_assessed",
            "observed": missing,
            "reason": "The study must define acceptable missingness and any handling policy",
        }
    )
    if group is not None:
        check(
            "group_identity",
            bool(frame[group].isna().any()),
            {"missing": int(frame[group].isna().sum())},
        )
    if split is None:
        checks.append(
            {
                "id": "split_overlap",
                "status": "not_assessed",
                "reason": "No split role column was declared",
            }
        )
    else:
        check(
            "split_roles_present",
            bool(frame[split].isna().any()),
            {
                "missing": int(frame[split].isna().sum()),
                "roles": sorted(map(str, frame[split].dropna().unique())),
            },
        )
        entity = group if group is not None else unit
        counts = frame.groupby(entity, dropna=False)[split].nunique(dropna=False)
        overlap = int((counts > 1).sum())
        check(
            "split_overlap", overlap > 0, {"entity": entity, "entities_in_multiple_roles": overlap}
        )
    return {
        "tool": "table-audit",
        "status": "failed" if any(c["status"] == "failed" for c in checks) else "completed",
        "rows": len(frame),
        "columns": list(map(str, frame.columns)),
        "checks": checks,
        "versions": provenance(("numpy", "pandas")),
        "limitations": [
            "Structural inspection does not establish scientific readiness or independence",
            "Feature availability, target derivation, selection and split meanings require study-specific checks",
            "No values or rows were changed",
        ],
    }
