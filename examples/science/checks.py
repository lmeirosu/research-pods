"""Small arithmetic/property checks, distinct from the research outputs."""

import math

import numpy as np
import pandas as pd
from common import assert_close, expect_rejection

from research_pods.science import audit_table, paired_effect, predictive_baseline


def run():
    results = {}
    fixture = pd.DataFrame(
        {
            "row": [0, 1, 1, 3, 4, 5],
            "group": ["a", "b", "b", "c", "d", "a"],
            "split": ["train", "train", "test", "train", "test", "test"],
            "value": [1, np.nan, 3, np.inf, 5, 6],
        }
    )
    preserved = fixture.copy(deep=True)
    audited = audit_table(fixture, unit="row", group="group", split="split")
    index = {c["id"]: c for c in audited["checks"]}
    assert index["row_identity"]["observed"]["rows_in_duplicate_ids"] == 2
    assert index["split_overlap"]["observed"]["entities_in_multiple_roles"] == 2
    assert index["missingness_policy"]["observed"]["value"] == 1
    assert index["infinite_numeric_values"]["observed"]["value"] == 1
    pd.testing.assert_frame_equal(fixture, preserved)
    results["audit_known_counts_and_nonmutation"] = "passed"

    pairs = pd.DataFrame({"unit": range(4), "before": [10.0] * 4, "after": [9.0, 11.0, 13.0, 15.0]})
    paired = paired_effect(pairs, unit="unit", before="before", after="after")
    se = math.sqrt(5 / 3)
    half = 3.182446305284263 * se
    assert_close(paired["mean_difference"], 2.0, 1e-12)
    assert_close(paired["standard_error"], se, 1e-12)
    for actual, expected in zip(paired["interval"], [2 - half, 2 + half], strict=True):
        assert_close(actual, expected, 1e-9)
    shuffled = paired_effect(
        pairs.sample(frac=1, random_state=99), unit="unit", before="before", after="after"
    )
    assert_close(shuffled["mean_difference"], paired["mean_difference"])
    reversed_pair = paired_effect(pairs, unit="unit", before="after", after="before")
    assert_close(reversed_pair["mean_difference"], -2.0)
    assert_close(reversed_pair["interval"][0], -paired["interval"][1])
    assert_close(reversed_pair["interval"][1], -paired["interval"][0])
    repeated = pairs.loc[pairs.index.repeat([1, 2, 3, 9])]
    collapsed = repeated.groupby("unit", as_index=False)[["before", "after"]].mean()
    collapsed_result = paired_effect(collapsed, unit="unit", before="before", after="after")
    assert_close(collapsed_result["standard_error"], se)
    results["paired_hand_arithmetic_order_sign_replication"] = "passed"
    results["duplicate_unit_rejection"] = expect_rejection(
        lambda: paired_effect(repeated, unit="unit", before="before", after="after")
    )
    degenerate = pairs.assign(after=12.0)
    d = paired_effect(degenerate, unit="unit", before="before", after="after")
    assert d["uncertainty_status"] == "not_assessed" and d["interval"] is None
    results["degenerate_uncertainty"] = "passed"

    train = pd.DataFrame({"id": [0, 1, 2], "x": [0.0, 2.0, np.nan], "y": [7.0, 7.0, 7.0]})
    test = pd.DataFrame({"id": [3, 4], "x": [10000.0, np.nan], "y": [7.0, 7.0]})
    model = predictive_baseline(train, test, features=["x"], target="y", unit="id")
    assert model["predictions"] == [7.0, 7.0]
    assert model["model_metrics"]["rmse"] == 0
    assert model["model_metrics"]["r_squared"] is None
    assert model["fit"]["imputation_medians"] == [1.0]
    assert model["fit"]["scaling_means"] == [1.0]
    poisoned = predictive_baseline(
        train, test.assign(y=[123.0, -456.0]), features=["x"], target="y", unit="id"
    )
    assert poisoned["predictions"] == model["predictions"] and poisoned["fit"] == model["fit"]
    results["constant_target_train_only_fit_label_perturbation"] = "passed"
    results["target_as_feature_rejection"] = expect_rejection(
        lambda: predictive_baseline(train, test, features=["x", "y"], target="y", unit="id")
    )
    return {
        "status": "passed",
        "scope": "Known arithmetic and adapter properties, not research efficacy or independent human review",
        "checks": results,
    }
