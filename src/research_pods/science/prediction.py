"""Prespecified numeric regression, with train-only transforms and explicit split."""

from .common import numeric, provenance, require_columns, require_units


def predictive_baseline(train, test, *, features, target, unit, group=None, alpha=1.0):
    import math
    import warnings

    import numpy as np
    from sklearn.dummy import DummyRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import Ridge
    from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if not isinstance(features, (list, tuple)) or not features:
        raise ValueError("Declare a nonempty feature list")
    if (
        isinstance(alpha, bool)
        or not isinstance(alpha, (float, int))
        or not math.isfinite(alpha)
        or alpha <= 0
    ):
        raise ValueError("Ridge alpha must be finite and positive")
    roles = [*features, target, unit] + ([group] if group is not None else [])
    for frame in (train, test):
        require_columns(frame, roles)
        require_units(frame, unit)
        if len(frame) < 2:
            raise ValueError("At least two rows are needed in each declared split")
    if set(train[unit]) & set(test[unit]):
        raise ValueError("Train/evaluation row identifiers overlap")
    if group is not None:
        if train[group].isna().any() or test[group].isna().any():
            raise ValueError("Group identifiers cannot be missing")
        if set(train[group]) & set(test[group]):
            raise ValueError("Independent groups overlap across train/evaluation")
    xtrain, xtest = (numeric(f, list(features), allow_missing=True) for f in (train, test))
    ytrain, ytest = (numeric(f, [target]).ravel() for f in (train, test))
    if np.isnan(xtrain).all(axis=0).any():
        raise ValueError(
            "A training feature is entirely missing; define a scientific policy before removing it"
        )
    model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=alpha))
    with warnings.catch_warnings(record=True) as observed:
        warnings.simplefilter("always")
        model.fit(xtrain, ytrain)
        predicted = model.predict(xtest)
        dummy = DummyRegressor(strategy="mean").fit(xtrain, ytrain).predict(xtest)

    def metrics(pred):
        values = {
            "mae": float(mean_absolute_error(ytest, pred)),
            "rmse": float(root_mean_squared_error(ytest, pred)),
            "r_squared": float(r2_score(ytest, pred, force_finite=False))
            if np.var(ytest) > 0
            else None,
        }
        if any(v is not None and not np.isfinite(v) for v in values.values()):
            raise ValueError("Nonfinite prediction metrics")
        return values

    return {
        "tool": "predictive-baseline",
        "status": "completed",
        "train_n": len(train),
        "evaluation_n": len(test),
        "model": f"Ridge(alpha={alpha})",
        "features": list(features),
        "target": target,
        "model_metrics": metrics(predicted),
        "baseline_metrics": metrics(dummy),
        "predictions": predicted.tolist(),
        "warnings": [
            {"category": w.category.__name__, "message": str(w.message)} for w in observed
        ],
        "fit": {
            "imputation_medians": model[0].statistics_.tolist(),
            "scaling_means": model[1].mean_.tolist(),
            "scaling_scales": model[1].scale_.tolist(),
        },
        "versions": provenance(("numpy", "pandas", "scikit-learn")),
        "evaluation_access": "caller_supplied_not_isolated",
        "limitations": [
            "Prespecified split and features supplied by caller; no automatic tuning or scientific split selection",
            "Metrics are descriptive; uncertainty, sampling shift and multiplicity require task-specific analysis",
            "Evaluation labels are not isolated from agents with filesystem access",
            "Distinct IDs do not rule out temporal, proxy or target-derived leakage",
        ],
    }
