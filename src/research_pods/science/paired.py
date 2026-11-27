"""Paired mean differences and uncertainty supplied by SciPy."""

from .common import numeric, probability, provenance, require_columns, require_units


def paired_effect(frame, *, unit, before, after, confidence=0.95):
    import numpy as np
    from scipy import stats

    require_columns(frame, [unit, before, after])
    require_units(frame, unit)
    probability(confidence)
    values = numeric(frame, [before, after])
    if len(values) < 2:
        raise ValueError("At least two independent paired units are required")
    delta = values[:, 1] - values[:, 0]
    if not np.isfinite(delta).all():
        raise ValueError("Paired subtraction overflowed")
    with np.errstate(over="ignore", invalid="ignore"):
        mean_difference = float(np.mean(delta))
    if not np.isfinite(mean_difference):
        raise ValueError("Mean difference overflowed; rescale before inference")
    result = {
        "tool": "paired-effect",
        "status": "completed",
        "n_pairs": len(delta),
        "contrast": f"{after} - {before}",
        "mean_difference": mean_difference,
        "confidence": confidence,
        "df": len(delta) - 1,
        "versions": provenance(("numpy", "pandas", "scipy")),
        "limitations": [
            "Independent paired units and suitable sampling of differences must be justified",
            "A difference alone does not establish causation; no automatic multiplicity correction",
        ],
    }
    se = float(stats.sem(delta))
    if se == 0 or not np.isfinite(se):
        result.update(
            uncertainty_status="not_assessed",
            standard_error=None,
            interval=None,
            p_value=None,
            t_statistic=None,
            reason="Degenerate or nonfinite difference variance; only the descriptive contrast is available",
        )
        return result
    test = stats.ttest_rel(values[:, 1], values[:, 0], nan_policy="raise")
    ci = test.confidence_interval(confidence_level=confidence)
    if not all(np.isfinite(v) for v in [test.statistic, test.pvalue, ci.low, ci.high]):
        raise ValueError("Nonfinite inferential result; inspect scale and data")
    result.update(
        uncertainty_status="assessed_under_assumptions",
        standard_error=se,
        interval=[float(ci.low), float(ci.high)],
        p_value=float(test.pvalue),
        t_statistic=float(test.statistic),
    )
    return result
