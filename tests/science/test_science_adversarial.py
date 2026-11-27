"""Independent arithmetic and negative controls; no live research data or acquisition."""

import json
import math
import sys
import unittest
import warnings
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
try:
    import numpy as np
    import pandas as pd
except ImportError:
    np = pd = None

from research_pods.science.paired import paired_effect
from research_pods.science.prediction import predictive_baseline
from research_pods.science.tabular import audit_table


@unittest.skipIf(pd is None, "Optional scientific environment required")
class ScienceAdversarialTests(unittest.TestCase):
    def checks(self, result):
        return {c["id"]: c for c in result["checks"]}

    def paired_frame(self):
        return pd.DataFrame(
            {
                "id": ["a", "b", "c", "d", "e"],
                "before": [10.0, 100.0, -3.0, 7.0, 0.0],
                "after": [9.0, 100.0, -2.0, 9.0, 3.0],
            }
        )

    def effect(self, frame, **extra):
        return paired_effect(frame, unit="id", before="before", after="after", **extra)

    def prediction_frames(self):
        train = pd.DataFrame({"id": [1, 2, 3], "x": [-1.0, 0.0, 1.0], "y": [-2.0, 0.0, 2.0]})
        test = pd.DataFrame({"id": [4, 5], "x": [-2.0, 2.0], "y": [-4.0, 4.0]})
        return train, test

    def predict(self, train, test, **extra):
        return predictive_baseline(train, test, features=["x"], target="y", unit="id", **extra)

    def test_audit_counts_are_hand_counted_and_input_is_unchanged(self):
        frame = pd.DataFrame(
            {
                "id": [1.0, 2.0, 2.0, np.nan],
                "entity": ["a", "b", "a", "c"],
                "role": ["train", "train", "test", "test"],
                "x": [1.0, np.nan, np.inf, 4.0],
            }
        )
        original = frame.copy(deep=True)
        result = audit_table(frame, unit="id", split="role", group="entity")
        checks = self.checks(result)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["rows"], 4)
        self.assertEqual(
            checks["row_identity"]["observed"], {"missing": 1, "rows_in_duplicate_ids": 2}
        )
        self.assertEqual(checks["missingness_policy"]["observed"]["x"], 1)
        self.assertEqual(checks["infinite_numeric_values"]["observed"]["x"], 1)
        self.assertEqual(checks["split_overlap"]["observed"]["entities_in_multiple_roles"], 1)
        pd.testing.assert_frame_equal(frame, original)

    def test_unknown_split_and_unobservable_future_feature_are_not_clean_bill(self):
        frame = pd.DataFrame(
            {
                "id": [1, 2, 3, 4],
                "role": ["train", "train", "test", "test"],
                "outcome": [0.0, 1.0, 0.0, 1.0],
                "future_copy": [0.0, 1.0, 0.0, 1.0],
            }
        )
        unknown = audit_table(frame, unit="id")
        self.assertEqual(self.checks(unknown)["split_overlap"]["status"], "not_assessed")
        structural = audit_table(frame, unit="id", split="role")
        self.assertEqual(self.checks(structural)["split_overlap"]["status"], "passed")
        self.assertTrue(
            any(
                "target derivation" in s or "Feature availability" in s
                for s in structural["limitations"]
            )
        )
        self.assertNotEqual(structural["status"], "scientifically_valid")

    def test_explicit_zero_named_group_cannot_be_silently_ignored_by_audit(self):
        frame = pd.DataFrame(
            {
                "id": [1, 2, 3, 4],
                0: ["a", "b", "a", "c"],
                "role": ["train", "train", "test", "test"],
            }
        )
        result = audit_table(frame, unit="id", split="role", group=0)
        self.assertEqual(self.checks(result)["split_overlap"]["status"], "failed")
        self.assertEqual(
            self.checks(result)["split_overlap"]["observed"]["entities_in_multiple_roles"], 1
        )

    def test_paired_known_answer_and_exact_null_are_independently_derived(self):
        frame = self.paired_frame()
        result = self.effect(frame)
        self.assertEqual(result["n_pairs"], 5)
        self.assertEqual(result["df"], 4)
        self.assertAlmostEqual(result["mean_difference"], 1.0)
        self.assertAlmostEqual(result["standard_error"], math.sqrt(0.5))
        self.assertAlmostEqual(result["t_statistic"], math.sqrt(2.0))
        null = frame.copy()
        null["after"] -= 1.0
        zero = self.effect(null)
        self.assertAlmostEqual(zero["mean_difference"], 0.0)
        self.assertAlmostEqual(zero["p_value"], 1.0)
        self.assertAlmostEqual(zero["interval"][0], -zero["interval"][1])

    def test_pair_permutation_common_offset_and_sign_preserve_the_estimand(self):
        frame = self.paired_frame()
        original = frame.copy(deep=True)
        baseline = self.effect(frame)
        permuted = self.effect(frame.iloc[[4, 1, 3, 0, 2]])
        shifted = frame.copy()
        shifted[["before", "after"]] += 10000.0
        shifted_result = self.effect(shifted)
        reversed_result = paired_effect(frame, unit="id", before="after", after="before")
        for item in (permuted, shifted_result):
            for key in ("mean_difference", "standard_error", "t_statistic", "p_value"):
                self.assertAlmostEqual(item[key], baseline[key])
        self.assertAlmostEqual(reversed_result["mean_difference"], -baseline["mean_difference"])
        self.assertAlmostEqual(reversed_result["interval"][0], -baseline["interval"][1])
        self.assertAlmostEqual(reversed_result["interval"][1], -baseline["interval"][0])
        pd.testing.assert_frame_equal(frame, original)

    def test_invalid_pairs_are_not_silently_dropped_or_counted_as_replication(self):
        frame = self.paired_frame()
        duplicate = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
        missing = frame.copy()
        missing.loc[0, "after"] = np.nan
        infinite = frame.copy()
        infinite.loc[0, "before"] = np.inf
        no_unit = frame.copy()
        no_unit.loc[0, "id"] = None
        for bad in (duplicate, missing, infinite, no_unit, frame.iloc[:1]):
            with self.subTest(rows=len(bad)), self.assertRaises(ValueError):
                self.effect(bad)

    def test_degenerate_difference_has_descriptive_value_and_unassessed_uncertainty(self):
        frame = self.paired_frame()
        frame["after"] = frame["before"] + 2.0
        result = self.effect(frame)
        self.assertEqual(result["mean_difference"], 2.0)
        self.assertEqual(result["uncertainty_status"], "not_assessed")
        for field in ("interval", "p_value", "standard_error", "t_statistic"):
            self.assertIsNone(result[field])
        json.dumps(result, allow_nan=False)

    def test_finite_large_pairs_cannot_complete_with_infinite_descriptive_effect(self):
        frame = pd.DataFrame(
            {"id": [1, 2, 3], "before": [0.0, 0.0, 0.0], "after": [1e308, 1e308, 1e308]}
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            try:
                result = self.effect(frame)
            except ValueError:
                return
        self.assertTrue(
            math.isfinite(result["mean_difference"]),
            "Completed result contains an infinite effect for finite constant differences",
        )
        self.assertEqual(result["mean_difference"], 1e308)
        json.dumps(result, allow_nan=False)

    def test_ridge_positive_and_orthogonal_negative_control_have_exact_metrics(self):
        train, test = self.prediction_frames()
        result = self.predict(train, test)
        np.testing.assert_allclose(
            result["predictions"],
            [-3.0, 3.0],
            atol=1e-12,
            err_msg="Training mean 0, variance 2/3, standardized sum of squares 3; "
            "Ridge alpha 1 gives predictions 1.5*x, hence [-3, 3]",
        )
        self.assertAlmostEqual(result["model_metrics"]["mae"], 1.0)
        self.assertAlmostEqual(result["model_metrics"]["rmse"], 1.0)
        self.assertAlmostEqual(result["model_metrics"]["r_squared"], 0.9375)
        self.assertAlmostEqual(result["baseline_metrics"]["mae"], 4.0)
        self.assertAlmostEqual(result["baseline_metrics"]["rmse"], 4.0)
        null_train = train.copy()
        null_train["y"] = [2.0, -4.0, 2.0]
        negative = self.predict(null_train, test)
        np.testing.assert_allclose(negative["predictions"], [0.0, 0.0], atol=1e-12)
        self.assertEqual(negative["model_metrics"], negative["baseline_metrics"])

    def test_holdout_labels_and_features_do_not_fit_training_transforms(self):
        train, test = self.prediction_frames()
        train.loc[1, "x"] = np.nan
        original_train, original_test = train.copy(deep=True), test.copy(deep=True)
        first = self.predict(train, test)
        changed_labels = test.copy()
        changed_labels["y"] = [40.0, -40.0]
        second = self.predict(train, changed_labels)
        self.assertEqual(first["fit"], second["fit"])
        self.assertEqual(first["predictions"], second["predictions"])
        self.assertNotEqual(first["model_metrics"], second["model_metrics"])
        changed_features = test.copy()
        changed_features["x"] = [1000.0, 2000.0]
        third = self.predict(train, changed_features)
        self.assertEqual(first["fit"], third["fit"])
        self.assertEqual(first["fit"]["imputation_medians"], [0.0])
        self.assertEqual(first["fit"]["scaling_means"], [0.0])
        self.assertAlmostEqual(first["fit"]["scaling_scales"][0], math.sqrt(2 / 3))
        pd.testing.assert_frame_equal(train, original_train)
        pd.testing.assert_frame_equal(test, original_test)

    def test_fit_and_prediction_warnings_are_preserved_without_changing_known_answer(self):
        from sklearn.linear_model import Ridge

        train, test = self.prediction_frames()
        original_fit, original_predict = Ridge.fit, Ridge.predict

        def warned_fit(model, *args, **kwargs):
            warnings.warn("validator fit diagnostic", RuntimeWarning, stacklevel=2)
            return original_fit(model, *args, **kwargs)

        def warned_predict(model, *args, **kwargs):
            warnings.warn("validator prediction diagnostic", UserWarning, stacklevel=2)
            return original_predict(model, *args, **kwargs)

        with (
            mock.patch.object(Ridge, "fit", warned_fit),
            mock.patch.object(Ridge, "predict", warned_predict),
        ):
            result = self.predict(train, test)
        self.assertIn(
            {"category": "RuntimeWarning", "message": "validator fit diagnostic"},
            result["warnings"],
        )
        self.assertIn(
            {"category": "UserWarning", "message": "validator prediction diagnostic"},
            result["warnings"],
        )
        np.testing.assert_allclose(result["predictions"], [-3.0, 3.0], atol=1e-12)
        self.assertAlmostEqual(result["model_metrics"]["rmse"], 1.0)
        # Retaining warnings must not admit nonfinite predictions as completed.
        with (
            mock.patch.object(Ridge, "predict", return_value=np.array([np.inf, np.inf])),
            self.assertRaises(ValueError),
        ):
            self.predict(train, test)

    def test_overlapping_independent_units_or_groups_reject(self):
        train, test = self.prediction_frames()
        overlap = test.copy()
        overlap.loc[0, "id"] = 1
        with self.assertRaises(ValueError):
            self.predict(train, overlap)
        train["person"] = ["a", "b", "c"]
        test["person"] = ["a", "d"]
        with self.assertRaises(ValueError):
            self.predict(train, test, group="person")
        test["person"] = ["d", "e"]
        self.predict(train, test, group="person")

    def test_explicit_zero_named_group_cannot_be_silently_ignored_by_prediction(self):
        train, test = self.prediction_frames()
        train[0] = ["a", "b", "c"]
        test[0] = ["a", "d"]
        with self.assertRaises(ValueError):
            self.predict(train, test, group=0)

    def test_invalid_prediction_roles_values_and_all_missing_features_reject(self):
        train, test = self.prediction_frames()
        for features in (["y"], ["id"], ["x", "x"]):
            with self.subTest(features=features), self.assertRaises(ValueError):
                predictive_baseline(train, test, features=features, target="y", unit="id")
        for field, value in (("x", np.inf), ("y", np.nan)):
            bad = test.copy()
            bad.loc[0, field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.predict(train, bad)
        train["x"] = np.nan
        with self.assertRaises(ValueError):
            self.predict(train, test)

    def test_constant_evaluation_target_has_no_r_squared_or_isolation_claim(self):
        train, test = self.prediction_frames()
        test["y"] = 1.0
        result = self.predict(train, test)
        self.assertIsNone(result["model_metrics"]["r_squared"])
        self.assertIsNone(result["baseline_metrics"]["r_squared"])
        self.assertEqual(result["evaluation_access"], "caller_supplied_not_isolated")
        self.assertTrue(any("not isolated" in s for s in result["limitations"]))
        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
