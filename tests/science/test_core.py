"""Independent expected contrasts and leakage counterexamples for scientific adapters."""

import sys
import unittest
from pathlib import Path

if str(Path(__file__).resolve().parents[2] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import numpy as np
import pandas as pd

from research_pods.science import audit_table, paired_effect, predictive_baseline


class DataAuditTests(unittest.TestCase):
    def test_group_reuse_is_flagged_without_modifying_data(self):
        f = pd.DataFrame(
            {
                "id": [1, 2, 3],
                "person": ["a", "a", "b"],
                "split": ["train", "test", "test"],
                "value": [1.0, np.nan, 3.0],
            }
        )
        before = f.copy(deep=True)
        r = audit_table(f, unit="id", group="person", split="split")
        self.assertEqual(r["status"], "failed")
        overlap = next(c for c in r["checks"] if c["id"] == "split_overlap")
        self.assertEqual(overlap["observed"]["entities_in_multiple_roles"], 1)
        pd.testing.assert_frame_equal(f, before)

    def test_missing_role_stays_unknown(self):
        r = audit_table(pd.DataFrame({"id": [1, 2], "x": [1, 2]}), unit="id")
        self.assertEqual(
            next(c["status"] for c in r["checks"] if c["id"] == "split_overlap"), "not_assessed"
        )

    def test_duplicate_identity_fails(self):
        self.assertEqual(audit_table(pd.DataFrame({"id": [1, 1]}), unit="id")["status"], "failed")


class PairedTests(unittest.TestCase):
    def frame(self):
        return pd.DataFrame(
            {
                "id": [1, 2, 3, 4],
                "before": [10.0, 11.0, 9.0, 12.0],
                "after": [11.0, 13.0, 12.0, 16.0],
            }
        )

    def test_hand_calculated_effect_and_uncertainty(self):
        r = paired_effect(self.frame(), unit="id", before="before", after="after")
        self.assertEqual(r["mean_difference"], 2.5)
        self.assertAlmostEqual(r["standard_error"], (5 / 12) ** 0.5, 12)
        self.assertAlmostEqual(r["t_statistic"], 3.872983346207417, 12)
        self.assertEqual(r["df"], 3)
        self.assertAlmostEqual(r["interval"][0], 0.445739743239121, 8)

    def test_row_order_and_condition_sign(self):
        f = self.frame()
        a = paired_effect(f, unit="id", before="before", after="after")
        b = paired_effect(f.iloc[::-1], unit="id", before="after", after="before")
        self.assertEqual(a["mean_difference"], -b["mean_difference"])
        self.assertAlmostEqual(a["interval"][0], -b["interval"][1])
        self.assertEqual(a["p_value"], b["p_value"])

    def test_invalid_pairs_cannot_be_silently_cleaned(self):
        for column, value in [("id", 1), ("after", np.nan), ("before", np.inf)]:
            f = self.frame()
            f.loc[1, column] = value
            with self.assertRaises(ValueError):
                paired_effect(f, unit="id", before="before", after="after")

    def test_degenerate_uncertainty_is_not_certified(self):
        f = self.frame()
        f["after"] = f["before"] + 2
        r = paired_effect(f, unit="id", before="before", after="after")
        self.assertEqual(r["mean_difference"], 2)
        self.assertEqual(r["uncertainty_status"], "not_assessed")
        self.assertIsNone(r["interval"])


class PredictionTests(unittest.TestCase):
    def data(self):
        train = pd.DataFrame(
            {
                "id": range(6),
                "group": range(6),
                "x": [0.0, 1.0, 2.0, 3.0, 4.0, np.nan],
                "y": [0.0, 2.0, 4.0, 6.0, 8.0, 4.0],
            }
        )
        test = pd.DataFrame(
            {
                "id": [10, 11, 12],
                "group": [10, 11, 12],
                "x": [2.0, np.nan, 1000.0],
                "y": [4.0, 4.0, 2000.0],
            }
        )
        return train, test

    def run_model(self, a, b, **kwargs):
        return predictive_baseline(
            a, b, features=["x"], target="y", unit="id", group="group", **kwargs
        )

    def test_test_data_never_fit_preprocessing(self):
        a, b = self.data()
        r = self.run_model(a, b)
        self.assertEqual(r["fit"]["imputation_medians"], [2.0])
        self.assertEqual(r["fit"]["scaling_means"], [2.0])
        b["y"] = -b["y"]
        s = self.run_model(a, b)
        self.assertEqual(r["fit"], s["fit"])
        self.assertEqual(r["predictions"], s["predictions"])
        self.assertNotEqual(r["model_metrics"], s["model_metrics"])

    def test_group_overlap_rejected_even_with_distinct_rows(self):
        a, b = self.data()
        b.loc[0, "group"] = 0
        with self.assertRaises(ValueError):
            self.run_model(a, b)

    def test_target_in_features_rejected(self):
        a, b = self.data()
        with self.assertRaises(ValueError):
            predictive_baseline(a, b, features=["x", "y"], target="y", unit="id")

    def test_no_automatic_removal_of_all_missing_training_feature(self):
        a, b = self.data()
        a["x"] = np.nan
        with self.assertRaises(ValueError):
            self.run_model(a, b)


if __name__ == "__main__":
    unittest.main()
