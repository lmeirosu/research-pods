"""Retrospective prediction with a planned, non-isolated outer evaluation."""

import numpy as np
import pandas as pd
from common import (
    assert_close,
    contract,
    expect_rejection,
    fingerprint,
    mean_squared_error,
    write_json,
)
from sklearn.datasets import load_diabetes
from sklearn.model_selection import KFold, train_test_split

from research_pods.science import audit_table, paired_effect, predictive_baseline


def run(output):
    output.mkdir()
    cfg = contract()["diabetes"]
    bundle = load_diabetes(as_frame=True, scaled=False)
    frame = bundle.frame.copy()
    frame.insert(0, "patient_id", np.arange(len(frame)))
    assert len(frame) == cfg["rows"] and bundle.feature_names == cfg["expanded_features"]
    if frame.isna().any().any() or not np.isfinite(frame.to_numpy()).all():
        raise ValueError("Unexpected missing/nonfinite bundled data; no automatic cleaning")
    frame.to_csv(output / "raw.csv", index=False)
    (output / "dataset-description.txt").write_text(bundle.DESCR)
    train, test = train_test_split(
        frame, test_size=cfg["test_size"], random_state=cfg["split_seed"]
    )
    audit_frame = pd.concat([train.assign(split="development"), test.assign(split="evaluation")])
    audit = audit_table(audit_frame, unit="patient_id", split="split")
    if audit["status"] != "completed":
        raise ValueError("Input/split audit failed")
    write_json(output / "audit.json", audit)
    split = {
        "seed": cfg["split_seed"],
        "development_ids": train.patient_id.tolist(),
        "evaluation_ids": test.patient_id.tolist(),
        "access_boundary": "Planned workflow only; evaluation labels are not access-isolated",
        "data_sha256": fingerprint(output / "raw.csv"),
    }
    write_json(output / "split.json", split)
    kfold = KFold(n_splits=cfg["development_folds"], shuffle=True, random_state=cfg["fold_seed"])
    folds = list(kfold.split(train))
    write_json(
        output / "folds.json",
        [
            {
                "train_ids": train.iloc[a].patient_id.tolist(),
                "validation_ids": train.iloc[b].patient_id.tolist(),
            }
            for a, b in folds
        ],
    )
    development = []
    oof = pd.DataFrame(
        {"patient_id": train.patient_id.to_numpy(), "target": train.target.to_numpy()}
    )
    for label, features in [("bmi", cfg["initial_features"]), ("all10", cfg["expanded_features"])]:
        predictions = np.empty(len(train))
        for number, (ftrain, fval) in enumerate(folds):
            result = predictive_baseline(
                train.iloc[ftrain],
                train.iloc[fval],
                features=features,
                target="target",
                unit="patient_id",
                alpha=cfg["ridge_alpha"],
            )
            predictions[fval] = result["predictions"]
            development.append(
                {
                    "feature_set": label,
                    "fold": number,
                    "mse": mean_squared_error(train.iloc[fval].target, result["predictions"]),
                    "n": len(fval),
                }
            )
        oof[label] = predictions
    oof.to_csv(output / "development-predictions.csv", index=False)
    development_mse = {
        label: mean_squared_error(oof.target, oof[label]) for label in ["bmi", "all10"]
    }
    reduction = 1 - development_mse["all10"] / development_mse["bmi"]
    selected = "all10" if reduction >= cfg["adopt_expansion_relative_mse_reduction"] else "bmi"
    decision = {
        "selected": selected,
        "rule": cfg["adopt_expansion_relative_mse_reduction"],
        "development_relative_mse_reduction": reduction,
        "development_mse": development_mse,
        "fold_results": development,
        "status": "frozen_before_outer_evaluation",
        "interpretation": "A predeclared feature expansion, not an unbounded search or discovered causal mechanism",
    }
    write_json(output / "development-decision.json", decision)
    bad = expect_rejection(
        lambda: predictive_baseline(
            train,
            test,
            features=[*cfg["expanded_features"], "target"],
            target="target",
            unit="patient_id",
        )
    )
    write_json(
        output / "harmful-adaptation.json",
        {
            **bad,
            "variant": "target-as-predictor",
            "reason_scientific": "The progression target is unavailable at baseline prediction time",
            "scope": "Role collision detected; arbitrary target-derived aliases are not guaranteed detectable",
        },
    )

    evaluation = pd.DataFrame(
        {"patient_id": test.patient_id.to_numpy(), "target": test.target.to_numpy()}
    )
    models = {}
    for label, features in [("bmi", cfg["initial_features"]), ("all10", cfg["expanded_features"])]:
        models[label] = predictive_baseline(
            train,
            test,
            features=features,
            target="target",
            unit="patient_id",
            alpha=cfg["ridge_alpha"],
        )
        evaluation[label] = models[label]["predictions"]
        mse = mean_squared_error(evaluation.target, evaluation[label])
        assert_close(mse, models[label]["model_metrics"]["rmse"] ** 2, 1e-8)
    evaluation["dummy"] = float(train.target.mean())
    for label in ["bmi", "all10", "dummy"]:
        evaluation[label + "_loss"] = (evaluation.target - evaluation[label]) ** 2
    effect = paired_effect(
        evaluation,
        unit="patient_id",
        before="all10_loss",
        after="bmi_loss",
        confidence=cfg["confidence"],
    )
    evaluation.to_csv(output / "evaluation-predictions.csv", index=False)
    ci = effect["interval"]
    answer = (
        "incremental_prediction_supported_in_this_split"
        if ci and ci[0] > 0
        else "deterioration_supported_in_this_split"
        if ci and ci[1] < 0
        else "incremental_direction_uncertain"
    )
    mse = {label: float(evaluation[label + "_loss"].mean()) for label in ["bmi", "all10", "dummy"]}
    result = {
        "question": cfg["question"],
        "status": "completed",
        "scope": contract()["scope"],
        "selected_before_evaluation": selected,
        "development_mse": development_mse,
        "evaluation_mse": mse,
        "evaluation_relative_mse_reduction": 1 - mse["all10"] / mse["bmi"],
        "models": models,
        "paired_loss_reduction": effect,
        "answer": answer,
        "limitations": [
            "Retrospective convenience dataset; no clinical deployment or causal conclusion",
            "No site/time metadata to validate transport",
            "Interval assumes independent patients and approximates loss-difference mean uncertainty",
            "Training/selection variability is not included in this conditional interval",
            "After this planned evaluation these patients cannot be reused as a fresh holdout",
        ],
    }
    write_json(output / "results.json", result)
    write_json(
        output / "adaptations.json",
        [
            {
                "revision": "A0",
                "capability": "Audit raw baseline measurements and BMI-only prediction",
                "data": "development",
            },
            {
                "revision": "A1",
                "capability": "Add predeclared all10 feature view",
                "reason": "Test whether additional baseline measurements improve training-fold error",
                "development_relative_mse_reduction": reduction,
                "selected": selected,
            },
            {
                "revision": "A-bad",
                "capability": "Target as predictor",
                "decision": "rejected",
                "receipt": "harmful-adaptation.json",
            },
            {
                "revision": "A2",
                "capability": "Frozen outer evaluation",
                "decision": answer,
                "scientific_revision_boundary": "Any subsequent tuning is exploratory on reused evaluation data",
            },
        ],
    )
    (output / "FINDINGS.md").write_text(
        f"# Baseline measurements and progression prediction\n\nExploratory retrospective analysis with a planned, non-isolated evaluation set.\n\nDevelopment selected **{selected}** under the fixed 5% rule. On {len(test)} held-out patients, MSE was {mse['bmi']:.2f} for BMI, {mse['all10']:.2f} for all ten features, and {mse['dummy']:.2f} for the train-mean baseline.\n\nPaired mean squared-loss reduction: {effect['mean_difference']:.2f}; approximate 95% interval {ci}. Outcome: **{answer}**. This answers the fixed predictive comparison, not whether these measurements cause progression or generalize to clinical deployment.\n\nThe target-as-feature adaptation was rejected before fitting. Both legitimate feature models and their outputs remain visible; evaluation results did not select the adopted feature set.\n"
    )
    return {"answer": answer, "evaluation_mse": mse, "selected": selected}
