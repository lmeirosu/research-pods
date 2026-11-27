"""Authored finite-table computations and harmful controls, without study data."""

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/research-workflow"
spec = importlib.util.spec_from_file_location("authored_analysis", FIXTURE / "analyze.py")
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


class AuthoredWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((FIXTURE / "workflow-input.json").read_text())

    def test_context_denominators_and_failure_are_preserved(self):
        result = analysis.workflow(self.data)
        self.assertEqual(
            result["contexts"]["reference"],
            {"n": 2, "baseline_mae": 4, "candidate_mae": 1, "benefit": 3},
        )
        self.assertEqual(
            result["contexts"]["target"],
            {"n": 2, "baseline_mae": 4, "candidate_mae": 3.5, "benefit": 0.5},
        )
        self.assertFalse(result["criterion_met"])

    def test_strong_reference_or_positive_target_sign_does_not_pass(self):
        self.data[0]["baseline"] = 1000
        self.assertGreater(analysis.workflow(self.data)["contexts"]["target"]["benefit"], 0)
        self.assertFalse(analysis.workflow(self.data)["criterion_met"])

    def test_both_contexts_must_pass_and_direction_is_preserved(self):
        for row in self.data:
            row["candidate"] = row["truth"]
        self.assertTrue(analysis.workflow(self.data)["criterion_met"])
        self.data[-1]["candidate"] = 20
        result = analysis.workflow(self.data)
        self.assertLess(result["contexts"]["target"]["benefit"], 0)
        self.assertFalse(result["criterion_met"])

    def test_boundary_passes_and_pooled_benefit_cannot_rescue_a_failed_context(self):
        def rows(reference, target):
            return [
                {
                    "unit": f"{context}-{index}",
                    "context": context,
                    "truth": 0,
                    "baseline": sign * 4,
                    "candidate": sign * value,
                }
                for context, values in (("reference", reference), ("target", target))
                for index, (sign, value) in enumerate(zip((1, -1), values, strict=True), 1)
            ]

        cases = (
            ("boundary", rows((2, 2), (2, 2)), (2, 2), True),
            ("pooled-would-pass", rows((0, 0), (3, 4)), (4, 0.5), False),
        )
        with tempfile.TemporaryDirectory() as temporary:
            for name, data, benefits, passes in cases:
                with self.subTest(case=name):
                    result = analysis.workflow(data)
                    observed = (
                        result["contexts"]["reference"]["benefit"],
                        result["contexts"]["target"]["benefit"],
                    )
                    self.assertEqual(observed, benefits)
                    self.assertEqual(result["criterion_met"], passes)
                    self.assertGreaterEqual(sum(benefits) / 2, 2)
                    source = Path(temporary) / (name + ".json")
                    source.write_text(json.dumps(data))
                    output, report = (
                        Path(temporary) / (name + "-result.json"),
                        Path(temporary) / (name + "-check.json"),
                    )
                    for command in (
                        ["analyze.py", "workflow", source, output],
                        ["check.py", "workflow", source, output, report],
                    ):
                        completed = subprocess.run(
                            [
                                sys.executable,
                                "-B",
                                str(FIXTURE / command[0]),
                                *map(str, command[1:]),
                            ],
                            capture_output=True,
                            text=True,
                            timeout=10,
                        )
                        self.assertEqual(completed.returncode, 0, completed.stderr)
                    self.assertIs(json.loads(output.read_text())["criterion_met"], passes)

    def test_missing_boolean_nonfinite_and_unknown_fields_reject(self):
        for value in (None, True, "0", float("nan"), float("inf")):
            with self.subTest(value=value):
                rows = deepcopy(self.data)
                rows[0]["candidate"] = value
                with self.assertRaises(ValueError):
                    analysis.workflow(rows)
        for mutate in (lambda row: row.pop("candidate"), lambda row: row.update(extra=1)):
            rows = deepcopy(self.data)
            mutate(rows[0])
            with self.assertRaises(ValueError):
                analysis.workflow(rows)

    def test_missing_context_or_duplicate_unit_is_not_silently_dropped(self):
        for rows in (self.data[:2], [*self.data[:-1], deepcopy(self.data[0])], self.data[:-1]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                analysis.workflow(rows)

    def test_separate_checker_rejects_wrong_quantities_and_invented_peer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, output = root / "input.json", root / "result.json"
            source.write_bytes((FIXTURE / "workflow-input.json").read_bytes())
            candidate = subprocess.run(
                [sys.executable, str(FIXTURE / "analyze.py"), "workflow", str(source), str(output)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(candidate.returncode, 0, candidate.stderr)
            original = output.read_bytes()
            original_input = source.read_bytes()
            actual = json.loads(original)
            variants = [("unchanged", actual, True)]
            for name, mutate in (
                ("wrong-mean", lambda value: value["contexts"]["target"].update(candidate_mae=0.5)),
                ("wrong-denominator", lambda value: value["contexts"]["target"].update(n=3)),
                ("missing-context", lambda value: value["contexts"].pop("target")),
                ("wrong-decision", lambda value: value.update(criterion_met=True)),
                ("peer-invented", lambda value: value.update(peer_response="received")),
                ("wrong-pin", lambda value: value.update(input_sha256="0" * 64)),
            ):
                value = deepcopy(actual)
                mutate(value)
                variants.append((name, value, False))
            for name, value, passes in variants:
                with self.subTest(name=name):
                    result = root / (name + ".json")
                    result.write_text(json.dumps(value))
                    report = root / (name + "-check.json")
                    checked = subprocess.run(
                        [
                            sys.executable,
                            str(FIXTURE / "check.py"),
                            "workflow",
                            str(source),
                            str(result),
                            str(report),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=10,
                    )
                    self.assertEqual(checked.returncode == 0, passes, checked.stderr)
                    self.assertEqual(
                        json.loads(report.read_text())["status"], "pass" if passes else "fail"
                    )
            self.assertEqual(output.read_bytes(), original)
            self.assertEqual(source.read_bytes(), original_input)
            again = subprocess.run(
                [sys.executable, str(FIXTURE / "analyze.py"), "workflow", str(source), str(output)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(output.read_bytes(), original)

    def test_authored_source_manifest_matches(self):
        manifest = json.loads((ROOT / "examples/SOURCES.json").read_text())
        sections = ("authored_workflow", "authored_handoff", "authored_inquiries", "public_data")
        self.assertEqual(set(manifest) - {"schema_version", "scope"}, set(sections))
        for section in sections:
            self.assertTrue(manifest[section], section)
            for relative, expected in manifest[section].items():
                with self.subTest(section=section, path=relative):
                    actual = hashlib.sha256((ROOT / "examples" / relative).read_bytes()).hexdigest()
                    self.assertEqual(actual, expected)
        public = json.loads((ROOT / "examples/live-inquiries/data/PROVENANCE.json").read_text())[
            "files"
        ]
        for name, item in public.items():
            self.assertEqual(
                manifest["public_data"]["live-inquiries/data/" + name], item["sha256"], name
            )
        workflow = {
            path.name
            for path in FIXTURE.iterdir()
            if path.is_file() and not path.name.startswith(".")
        }
        self.assertEqual(
            {name.split("/", 1)[1] for name in manifest["authored_workflow"]}, workflow
        )

    def test_examples_hold_no_historical_or_private_material(self):
        examples = ROOT / "examples"
        for retired in (
            "calibration-transfer",
            "readout-repair",
            "retained-state",
            "live-inquiries/recorded",
            "science/runs",
            "consequential-handoff/contributions.json",
            "extract.py",
        ):
            self.assertFalse((examples / retired).exists(), retired)
        markers = ("cooperation-foundations", "20261114-live-example-pod", "Syntelesis")
        for path in examples.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".md", ".json", ".txt", ".csv"}:
                text = path.read_text(encoding="utf-8")
                for marker in markers:
                    self.assertNotIn(marker, text, str(path.relative_to(ROOT)))


if __name__ == "__main__":
    unittest.main()
