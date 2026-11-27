"""Executed authored inquiries: harness runs, raw-row checks and an honest pending peer."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/live-inquiries"
PEER = "Peer slot in authored fixture"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def stage(example, *arguments):
    return subprocess.run(
        [sys.executable, "-B", str(example / "run.py"), *map(str, arguments)],
        capture_output=True,
        text=True,
        timeout=120,
    )


def keys(value):
    if isinstance(value, dict):
        return set(value).union(*(keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(keys(item) for item in value))
    return set()


def slope(pairs):
    mean_x = sum(x for x, _ in pairs) / len(pairs)
    mean_y = sum(y for _, y in pairs) / len(pairs)
    return (
        sum((x - mean_x) * (y - mean_y) for x, y in pairs)
        / sum((x - mean_x) ** 2 for x, _ in pairs),
        mean_x,
        mean_y,
    )


class AuthoredInquiryReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="authored-inquiries-")
        cls.output = Path(cls.temp.name).resolve() / "replay"
        cls.completed = subprocess.run(
            [sys.executable, "-B", str(EXAMPLE / "replay.py"), "--output", str(cls.output)],
            capture_output=True,
            text=True,
            timeout=300,
        )

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.assertEqual(
            self.completed.returncode, 0, self.completed.stdout + self.completed.stderr
        )

    def result(self, task):
        evidence = load(self.output / task / "evidence.json")
        self.assertEqual(digest(Path(evidence["result_path"])), evidence["result_sha256"])
        return load(Path(evidence["result_path"]))

    def test_controlled_current_target_risk_matches_exhaustive_enumeration(self):
        result = self.result("controlled")
        for context, history in (("steady", (0, 0, 0)), ("step", (0, 0, 6))):
            latest, trailing = [], []
            for noise in product((-1, 1), repeat=3):
                observed = [
                    Fraction(level + error) for level, error in zip(history, noise, strict=True)
                ]
                latest.append(observed[-1] - history[-1])
                trailing.append(sum(observed) / 3 - history[-1])
            expected = {}
            for name, errors in (("latest", latest), ("trailing", trailing)):
                bias = sum(errors) / 8
                mse = sum(error**2 for error in errors) / 8
                expected[name] = {"bias": bias, "variance": mse - bias**2, "mse": mse}
                for key, value in expected[name].items():
                    self.assertEqual(
                        Fraction(result["contexts"][context][name][key]),
                        value,
                        (context, name, key),
                    )
            contrast = Fraction(result["contexts"][context]["mse_difference_trailing_minus_latest"])
            self.assertEqual(contrast, expected["trailing"]["mse"] - expected["latest"]["mse"])
            self.assertEqual(expected["trailing"]["variance"], Fraction(1, 3))
        self.assertEqual(
            Fraction(result["contexts"]["step"]["mse_difference_trailing_minus_latest"]),
            Fraction(46, 3),
        )
        self.assertEqual(
            Fraction(result["contexts"]["steady"]["mse_difference_trailing_minus_latest"]),
            Fraction(-2, 3),
        )
        self.assertEqual(result["overall"]["status"], "not-assessed")
        self.assertEqual(len(result["cases"]), 16)
        self.assertEqual(set(result["contexts"]), {"steady", "step"})
        self.assertFalse(
            {
                key
                for key in keys(result)
                if any(
                    word in key for word in ("interval", "confidence", "p_value", "standard_error")
                )
            }
        )

    def test_public_eligibility_and_projections_rebuilt_from_every_raw_row(self):
        with (EXAMPLE / "data/penguins.csv").open(newline="", encoding="utf-8") as stream:
            raw = list(csv.DictReader(stream))
        eligible = [
            (index, row)
            for index, row in enumerate(raw, 1)
            if row["species"] in ("Adelie", "Chinstrap", "Gentoo")
            and row["flipper_length_mm"] not in ("", "NA")
            and row["body_mass_g"] not in ("", "NA")
        ]
        result = self.result("public")
        self.assertEqual((result["input_rows"], len(raw)), (344, 344))
        self.assertEqual(
            [row["source_row"] for row in result["eligible_rows"]], [index for index, _ in eligible]
        )
        self.assertEqual([row["source_row"] for row in result["excluded_rows"]], [4, 272])
        self.assertEqual(sum(row["species"] == "Adelie" for _, row in eligible), 151)
        self.assertNotIn("Adélie", {row["species"] for row in raw})
        missing_sex = [index for index, row in eligible if row["sex"] in ("", "NA")]
        self.assertTrue(missing_sex)
        self.assertTrue(set(missing_sex) <= {row["source_row"] for row in result["eligible_rows"]})
        pairs = [
            (row["species"], Fraction(row["flipper_length_mm"]), Fraction(row["body_mass_g"]))
            for _, row in eligible
        ]
        pooled, _, _ = slope([(x, y) for _, x, y in pairs])
        groups = {
            name: [(x, y) for group, x, y in pairs if group == name]
            for name in ("Adelie", "Chinstrap", "Gentoo")
        }
        within_numerator = within_denominator = 0
        projections = result["projections"]
        for name, group in groups.items():
            group_slope, mean_x, mean_y = slope(group)
            within_numerator += sum((x - mean_x) * (y - mean_y) for x, y in group)
            within_denominator += sum((x - mean_x) ** 2 for x, _ in group)
            self.assertAlmostEqual(
                projections["groups"][name]["slope"], float(group_slope), delta=1e-9
            )
            self.assertEqual(projections["groups"][name]["n"], len(group))
        self.assertAlmostEqual(projections["pooled"]["slope"], float(pooled), delta=1e-9)
        self.assertAlmostEqual(
            projections["within"]["slope"], float(within_numerator / within_denominator), delta=1e-9
        )
        self.assertNotAlmostEqual(
            projections["pooled"]["slope"], projections["within"]["slope"], delta=1
        )
        self.assertLess(projections["groups"]["Chinstrap"]["pooled_residual_mean"], 0)

    def test_snapshots_stay_incomplete_without_a_supplied_peer_response(self):
        summary = load(self.output / "summary.json")
        for task in ("controlled", "public"):
            with self.subTest(task=task):
                snapshot = load(self.output / task / "snapshot.json")
                self.assertEqual(
                    (snapshot["state"], snapshot["completion"]), ("sealed", "incomplete")
                )
                contributions = load(self.output / task / "closure-request.json")["contributions"]
                states = {
                    item["owner"]: (item["state"], item["artifact_ids"]) for item in contributions
                }
                self.assertEqual(states[PEER], ("pending", []))
                self.assertEqual(
                    {owner for owner, (state, _) in states.items() if state == "received"},
                    {"Authored demonstration", "Authored explanation"},
                )
                self.assertEqual(summary["tasks"][task]["peer_response"], "pending")

    def test_executed_inputs_are_pinned_without_historical_notes(self):
        provenance = load(EXAMPLE / "data/PROVENANCE.json")
        self.assertEqual(
            digest(EXAMPLE / "data/penguins.csv"), provenance["files"]["penguins.csv"]["sha256"]
        )
        self.assertEqual(
            digest(EXAMPLE / "data/LICENSE-palmerpenguins.md"),
            provenance["files"]["LICENSE-palmerpenguins.md"]["sha256"],
        )
        self.assertIn(
            provenance["files"]["penguins.csv"]["sha256"], (EXAMPLE / "SOURCES.md").read_text()
        )
        public = load(self.output / "public/prepared.json")["project_pins"]
        self.assertEqual(public["input.csv"], digest(EXAMPLE / "data/penguins.csv"))
        self.assertEqual(public["data/PROVENANCE.json"], digest(EXAMPLE / "data/PROVENANCE.json"))
        for task in ("controlled", "public"):
            pins = load(self.output / task / "prepared.json")["project_pins"]
            for name in ("checks.py", "common.py", "run.py", task + ".py", "MEASUREMENT.md"):
                self.assertEqual(pins[name], digest(EXAMPLE / name), name)
            self.assertFalse([name for name in pins if "recorded" in name])
        self.assertFalse((EXAMPLE / "recorded").exists())
        for name in ("run.py", "replay.py"):
            self.assertNotIn("recorded/", (EXAMPLE / name).read_text())


class SuppliedContributionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="inquiry-stages-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()

    def computed(self, name, example=EXAMPLE, task="controlled"):
        target = self.base / name
        prepared = stage(
            example,
            "prepare",
            "--task",
            task,
            "--output",
            target,
            "--measurement",
            example / "MEASUREMENT.md",
        )
        self.assertEqual(prepared.returncode, 0, prepared.stdout + prepared.stderr)
        return target, stage(example, "run", "--output", target)

    def test_readback_needs_an_author_and_is_attributed_not_verified(self):
        readback = self.base / "readback.md"
        readback.write_text("Test fixture readback: supplied by this test, not by a peer.\n")
        target, ran = self.computed("missing-author")
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        refused = stage(
            EXAMPLE,
            "finalize",
            "--output",
            target,
            "--review",
            EXAMPLE / "CONTROLLED-EXPLANATION.md",
            "--author",
            "Authored demonstration",
            "--review-author",
            "Authored explanation",
            "--readback",
            readback,
        )
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn(
            "both a real readback file and its author",
            load(target / "finalize-failure.json")["message"],
        )
        self.assertFalse((target / "snapshot.json").exists())
        target, ran = self.computed("supplied")
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        accepted = stage(
            EXAMPLE,
            "finalize",
            "--output",
            target,
            "--review",
            EXAMPLE / "CONTROLLED-EXPLANATION.md",
            "--author",
            "Authored demonstration",
            "--review-author",
            "Authored explanation",
            "--readback",
            readback,
            "--readback-author",
            "Test fixture reader",
        )
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        request = load(target / "closure-request.json")
        supplied = [
            item for item in request["contributions"] if item["owner"] == "Test fixture reader"
        ]
        self.assertEqual(
            [(item["state"], item["artifact_ids"]) for item in supplied],
            [("received", ["controlled-01-readback"])],
        )
        self.assertIn("not verified by software", supplied[0]["note"])
        self.assertEqual(load(target / "snapshot.json")["completion"], "complete")
        pod = Path(load(target / "prepared.json")["pod"])
        self.assertEqual(
            (pod / "review/controlled-01-readback.md").read_bytes(), readback.read_bytes()
        )

    def test_accented_label_allowlist_fails_the_required_harness_check(self):
        copy = self.base / "checkout"
        shutil.copytree(
            EXAMPLE, copy / "examples/live-inquiries", ignore=shutil.ignore_patterns("__pycache__")
        )
        shutil.copytree(ROOT / "src", copy / "src", ignore=shutil.ignore_patterns("__pycache__"))
        candidate = copy / "examples/live-inquiries/public.py"
        text = candidate.read_text()
        self.assertEqual(text.count('SPECIES = ("Adelie", "Chinstrap", "Gentoo")'), 1)
        candidate.write_text(text.replace('SPECIES = ("Adelie",', 'SPECIES = ("Adélie",'))
        target, ran = self.computed("accented", copy / "examples/live-inquiries", "public")
        self.assertNotEqual(ran.returncode, 0, ran.stdout)
        self.assertIn(
            "Harness/check did not complete successfully",
            load(target / "run-failure.json")["message"],
        )
        pod = Path(load(target / "prepared.json")["pod"])
        check = load(pod / "runs/public-01/checks/independent/check.json")
        self.assertEqual(check["status"], "fail")
        self.assertIn(
            "Eligible source rows differ",
            load(pod / "runs/public-01/checks/independent/observations.json")["error"],
        )
        self.assertFalse((target / "evidence.json").exists())
        self.assertEqual(
            digest(copy / "examples/live-inquiries/data/penguins.csv"),
            digest(EXAMPLE / "data/penguins.csv"),
        )


if __name__ == "__main__":
    unittest.main()
