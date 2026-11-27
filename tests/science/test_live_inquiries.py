"""Independent finite controls, established before the live inquiry runs."""

import copy
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction as F
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/live-inquiries"
if str(EXAMPLE) not in sys.path:
    sys.path.insert(0, str(EXAMPLE))
import checks
import controlled
import public


def controlled_fixture():
    records = []
    for name, history in [("steady", [0, 0, 0]), ("step", [0, 0, 6])]:
        for noise in product([-1, 1], repeat=3):
            records.append(
                dict(
                    case_id=name + "-" + "".join("m" if x < 0 else "p" for x in noise),
                    context=name,
                    **{f"latent_{i + 1}": value for i, value in enumerate(history)},
                    **{f"noise_{i + 1}": value for i, value in enumerate(noise)},
                    weight_num=1,
                    weight_den=8,
                )
            )
    return records


def grouped_fixture():
    return [
        {"species": group, "flipper_length_mm": x, "body_mass_g": y}
        for group, x, y in [("A", 1, 8), ("A", 3, 10), ("B", 5, 1), ("B", 9, 9)]
    ]


def source_fixture():
    return [
        {
            **row,
            "species": "Adelie" if row["species"] == "A" else "Gentoo",
            "sex": "NA",
            "island": "",
            "year": "NA",
            "bill_length_mm": "NA",
            "bill_depth_mm": "NA",
        }
        for row in grouped_fixture()
    ]


class ControlledChecks(unittest.TestCase):
    def setUp(self):
        self.inputs = controlled_fixture()
        self.result = controlled.analyze(self.inputs)

    def test_candidate_matches_the_prospective_finite_law(self):
        self.assertEqual(checks.verify_controlled(self.result, self.inputs)["support_cases"], 16)
        self.assertEqual(self.result["contexts"]["step"]["trailing"]["mse"], "49/3")
        self.assertEqual(self.result["contexts"]["step"]["trailing"]["variance"], "1/3")
        self.assertEqual(self.result["contexts"]["step"]["trailing"]["bias"], "-4")

    def test_missing_or_duplicate_support_is_rejected_despite_fresh_row_ids(self):
        for missing in (False, True):
            result = copy.deepcopy(self.result)
            if missing:
                result["cases"].pop()
            else:
                result["cases"][1] = dict(result["cases"][0], case_id="new-unique-label")
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                checks.verify_controlled(result)

    def test_wrong_weight_cannot_be_hidden_by_correct_summary(self):
        result = copy.deepcopy(self.result)
        result["cases"][0]["weight_den"] = 7
        with self.assertRaisesRegex(ValueError, "1/8"):
            checks.verify_controlled(result)

    def test_current_target_cannot_be_replaced_with_window_mean(self):
        result = copy.deepcopy(self.result)
        row = next(row for row in result["cases"] if row["context"] == "step")
        row["current_target"] = "2"
        row["trailing_error"] = str(F(row["trailing_estimate"]) - 2)
        with self.assertRaisesRegex(ValueError, "current_target"):
            checks.verify_controlled(result)

    def test_variance_is_not_current_target_mse(self):
        result = copy.deepcopy(self.result)
        result["contexts"]["step"]["trailing"]["mse"] = "1/3"
        with self.assertRaisesRegex(ValueError, "trailing.mse"):
            checks.verify_controlled(result)

    def test_sample_variance_correction_is_not_the_weighted_finite_moment(self):
        result = copy.deepcopy(self.result)
        result["contexts"]["steady"]["trailing"]["variance"] = "8/21"
        with self.assertRaisesRegex(ValueError, "variance"):
            checks.verify_controlled(result)

    def test_invented_sampling_interval_and_unspecified_pool_are_rejected(self):
        for changed in ("interval", "overall"):
            result = copy.deepcopy(self.result)
            if changed == "interval":
                result["contexts"]["step"]["trailing"]["confidence_interval"] = [15, 17]
            else:
                result["overall"] = {"status": "computed", "mse": "25/3"}
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                checks.verify_controlled(result)

    def test_noiseless_indexing_and_nonfinite_outputs_are_checked(self):
        result = copy.deepcopy(self.result)
        result["noiseless"]["step"]["trailing"] = "6"
        with self.assertRaisesRegex(ValueError, "noiseless"):
            checks.verify_controlled(result)
        result = copy.deepcopy(self.result)
        result["cases"][0]["latest_estimate"] = float("nan")
        with self.assertRaises(ValueError):
            checks.verify_controlled(result)

    def test_row_order_does_not_change_conditional_quantities(self):
        reordered = controlled.analyze(list(reversed(self.inputs)))
        checks.verify_controlled(reordered, self.inputs)
        self.assertEqual(self.result["contexts"], reordered["contexts"])

    def test_actual_saved_result_cli_has_a_meaningful_negative_control(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, saved = base / "input.csv", base / "result.json"
            with source.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=checks.INPUT_FIELDS)
                writer.writeheader()
                writer.writerows(self.inputs)
            saved.write_text(json.dumps(self.result))
            command = [sys.executable, str(EXAMPLE / "checks.py"), "controlled", str(source)]
            passed = subprocess.run(
                command + [str(base / "pass"), "--result", str(saved)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(passed.returncode, 0, passed.stderr)
            self.assertEqual(json.loads((base / "pass/check.json").read_text())["status"], "pass")
            wrong = copy.deepcopy(self.result)
            wrong["contexts"]["step"]["trailing"]["mse"] = "1/3"
            saved.write_text(json.dumps(wrong))
            failed = subprocess.run(
                command + [str(base / "fail"), "--result", str(saved)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(failed.returncode, 1, failed.stderr)
            report = json.loads((base / "fail/check.json").read_text())
            self.assertEqual(set(report), {"status", "summary", "limitations"})
            self.assertEqual(report["status"], "fail")


class PublicReferenceChecks(unittest.TestCase):
    def test_literal_source_species_is_eligible_despite_missing_sex(self):
        row = {"species": "Adelie", "flipper_length_mm": 1, "body_mass_g": 8, "sex": "NA"}
        eligible, excluded = public.select_rows([row])
        self.assertEqual(excluded, [])
        self.assertEqual([r["source_row"] for r in eligible], [1])

    def test_hand_derived_grouped_fixture_and_residual_quantities(self):
        r = checks.reference_projections(grouped_fixture())
        self.assertEqual(r["total"]["sxx"], 35)
        self.assertEqual(r["total"]["sxy"], -2)
        self.assertEqual(
            r["pooled"], {"slope": F(-2, 35), "intercept": F(254, 35), "sse": F(1746, 35)}
        )
        self.assertEqual(r["within"], {"slope": F(9, 5), "sxx": 10, "sxy": 18, "sse": F(8, 5)})
        self.assertEqual(r["groups"]["A"]["slope"], 1)
        self.assertEqual(r["groups"]["B"]["slope"], 2)
        self.assertEqual(r["groups"]["A"]["intercept"], 7)
        self.assertEqual(r["groups"]["B"]["intercept"], -9)
        self.assertEqual(r["groups"]["A"]["within_intercept"], F(27, 5))
        self.assertEqual(r["groups"]["B"]["within_intercept"], F(-38, 5))
        self.assertEqual(r["groups"]["A"]["pooled_residual_mean"], F(13, 7))
        self.assertEqual(r["groups"]["B"]["pooled_residual_mean"], F(-13, 7))
        self.assertEqual(r["groups"]["A"]["pooled_residual_mse"], F(5594, 1225))
        self.assertEqual(r["groups"]["B"]["pooled_residual_mse"], F(24961, 1225))
        self.assertEqual(r["species_specific_sse"], 0)

    def test_permutation_duplication_and_units_preserve_the_expected_projection(self):
        rows = grouped_fixture()
        original = checks.reference_projections(rows)
        self.assertEqual(checks.reference_projections(rows[::-1]), original)
        duplicate = checks.reference_projections(rows + rows)
        self.assertEqual(duplicate["within"]["slope"], original["within"]["slope"])
        self.assertEqual(duplicate["pooled"]["slope"], original["pooled"]["slope"])
        self.assertEqual(duplicate["pooled"]["sse"], 2 * original["pooled"]["sse"])
        scaled = checks.reference_projections(
            [{**r, "flipper_length_mm": r["flipper_length_mm"] * 10} for r in rows]
        )
        self.assertEqual(scaled["pooled"]["slope"], original["pooled"]["slope"] / 10)
        self.assertEqual(scaled["within"]["slope"], original["within"]["slope"] / 10)
        self.assertEqual(scaled["pooled"]["sse"], original["pooled"]["sse"])

    def test_between_group_variation_does_not_identify_a_within_group_slope(self):
        rows = [
            {"species": g, "flipper_length_mm": x, "body_mass_g": y}
            for g, x, y in [("A", 1, 2), ("A", 1, 4), ("B", 3, 8), ("B", 3, 10)]
        ]
        r = checks.reference_projections(rows)
        self.assertEqual(r["pooled"]["slope"], 3)
        self.assertIsNone(r["within"]["slope"])
        self.assertTrue(all(g["slope"] is None for g in r["groups"].values()))
        self.assertEqual(r["within"]["sse"], 4)


class PublicCandidateChecks(unittest.TestCase):
    def test_candidate_three_projections_match_hand_derived_fixture(self):
        rows = grouped_fixture()
        checks.verify_projections(public.projections(rows), rows)
        checks.verify_projections(public.projections(rows[::-1]), rows)

    def test_same_eligible_rows_missing_context_and_duplicate_values_are_preserved(self):
        rows = source_fixture()
        rows += [
            {"species": "Chinstrap", "flipper_length_mm": "NA", "body_mass_g": -1},
            {"species": "Unknown", "flipper_length_mm": 2, "body_mass_g": "Infinity"},
            {"species": "", "flipper_length_mm": "bad", "body_mass_g": "NA"},
            dict(rows[0]),
        ]
        result = public.analyze(rows)
        self.assertEqual([r["source_row"] for r in result["eligible_rows"]], [1, 2, 3, 4, 8])
        self.assertEqual(len(result["excluded_rows"]), 3)
        self.assertEqual(checks.verify_public(result, rows)["eligible_rows"], 5)
        self.assertEqual(result["coverage"]["Chinstrap"]["state"], "absent")

    def test_checker_needs_raw_rows_to_detect_an_unjustified_exclusion(self):
        rows = source_fixture()
        result = public.analyze(rows)
        with self.assertRaisesRegex(ValueError, "Raw input"):
            checks.verify_public(result)
        result["eligible_rows"].pop()
        with self.assertRaisesRegex(ValueError, "Eligible source rows"):
            checks.verify_public(result, rows)

    def test_equal_group_slope_average_is_not_the_common_within_slope(self):
        rows = source_fixture()
        result = public.analyze(rows)
        result["projections"]["within"]["slope"] = 1.5
        with self.assertRaisesRegex(ValueError, "within.slope"):
            checks.verify_public(result, rows)

    def test_wrong_individual_residual_cannot_hide_behind_correct_coefficients(self):
        rows = source_fixture()
        result = public.analyze(rows)
        result["predictions"][0]["pooled_residual"] = 0
        with self.assertRaisesRegex(ValueError, "pooled.residual"):
            checks.verify_public(result, rows)

    def test_undefined_species_line_does_not_drop_its_rows_from_other_fits(self):
        rows = source_fixture()
        rows[1]["flipper_length_mm"] = rows[0]["flipper_length_mm"]
        result = public.analyze(rows)
        checks.verify_public(result, rows)
        self.assertEqual(len(result["eligible_rows"]), 4)
        self.assertIsNone(result["projections"]["groups"]["Adelie"]["slope"])
        self.assertIsNotNone(result["projections"]["within"]["slope"])
        self.assertIsNone(result["projections"]["species_specific_sse"])
        self.assertIsNone(result["predictions"][0]["species_prediction"])
        self.assertIsNotNone(result["predictions"][0]["within_prediction"])

    def test_pooled_fit_can_exist_when_all_within_slopes_are_undefined(self):
        rows = source_fixture()
        rows[1]["flipper_length_mm"] = rows[0]["flipper_length_mm"]
        rows[3]["flipper_length_mm"] = rows[2]["flipper_length_mm"]
        result = public.analyze(rows)
        checks.verify_public(result, rows)
        self.assertIsNotNone(result["projections"]["pooled"]["slope"])
        self.assertIsNone(result["projections"]["within"]["slope"])
        result["projections"]["within"]["slope"] = 0
        with self.assertRaisesRegex(ValueError, "undefined quantity"):
            checks.verify_public(result, rows)

    def test_no_eligible_rows_produce_no_projection(self):
        rows = [{"species": "Adelie", "flipper_length_mm": "NA", "body_mass_g": "NA"}]
        result = public.analyze(rows)
        checks.verify_public(result, rows)
        self.assertIsNone(result["projections"])
        self.assertEqual(result["status"], "not-assessed")

    def test_public_cli_checks_saved_results_and_keeps_failure_evidence(self):
        rows = source_fixture()
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, saved = base / "table.csv", base / "result.json"
            with source.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=checks.PUBLIC_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            with source.open(newline="") as stream:
                raw = list(csv.DictReader(stream))
            saved.write_text(json.dumps(public.analyze(raw)))
            command = [sys.executable, str(EXAMPLE / "checks.py"), "public", str(source)]
            result = subprocess.run(
                command + [str(base / "checked"), "--result", str(saved)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                result.stderr + (base / "checked/observations.json").read_text(),
            )
            bad = json.loads(saved.read_text())
            bad["projections"]["pooled"]["slope"] = 0
            saved.write_text(json.dumps(bad))
            result = subprocess.run(
                command + [str(base / "failed"), "--result", str(saved)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads((base / "failed/check.json").read_text())["status"], "fail")


if __name__ == "__main__":
    unittest.main()
