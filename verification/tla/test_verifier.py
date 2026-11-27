"""Check result handling; these unit tests do not replace TLC execution."""

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("tla_verifier", Path(__file__).with_name("verify.py"))
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)

SUCCESS = """Model checking completed. No error has been found.
10 states generated, 5 distinct states found, 0 states left on queue.
Finished in 00s at (fixture)
"""
COUNTEREXAMPLE = """Error: Invariant NoInvalidStart is violated.
Error: The behavior up to this point is:
State 1: <Initial predicate>
State 2: <Launch>
14 states generated, 14 distinct states found, 11 states left on queue.
Finished in 00s at (fixture)
"""


class ResultTests(unittest.TestCase):
    def test_success_requires_finished_nontrivial_exhaustion(self):
        self.assertEqual(verifier.classify(0, SUCCESS)["status"], "passed")
        for code, output in (
            (1, SUCCESS),
            (0, ""),
            (0, SUCCESS.replace("0 states left", "4 states left")),
            (0, SUCCESS.replace("5 distinct", "1 distinct")),
            (0, SUCCESS.split("Finished in")[0]),
            (0, "Error: evaluation failed\n" + SUCCESS),
        ):
            with self.subTest(code=code, output=output):
                self.assertEqual(verifier.classify(code, output)["status"], "failed")

    def test_mutant_requires_named_invariant_and_finished_counterexample(self):
        self.assertEqual(
            verifier.classify(12, COUNTEREXAMPLE, "NoInvalidStart")["status"], "passed"
        )
        for code, output, expected in (
            (12, COUNTEREXAMPLE, "ReceiptsMatch"),
            (255, "Error: Parse failed", "NoInvalidStart"),
            (-9, COUNTEREXAMPLE, "NoInvalidStart"),
            (0, COUNTEREXAMPLE, "NoInvalidStart"),
            (12, COUNTEREXAMPLE.replace("State 2:", "Incomplete:"), "NoInvalidStart"),
            (12, COUNTEREXAMPLE.split("Finished in")[0], "NoInvalidStart"),
        ):
            with self.subTest(code=code, output=output, expected=expected):
                self.assertEqual(verifier.classify(code, output, expected)["status"], "failed")

    def test_missing_or_duplicate_mutation_target_is_not_a_control(self):
        for raw in ("BadAdmission = TRUE", "  BadAdmission = FALSE\n  BadAdmission = FALSE"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                verifier.configuration(raw, "BadAdmission", None)

    def test_existing_output_is_never_reused_or_erased(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            sentinel = output / "report.json"
            sentinel.write_bytes(b"previous failure\n")
            with patch.object(verifier.subprocess, "run") as process:
                with self.assertRaises(FileExistsError):
                    verifier.verify(output, output / "absent.jar", "java")
                process.assert_not_called()
            self.assertEqual(sentinel.read_bytes(), b"previous failure\n")

    def test_wrong_tool_pin_preserves_failed_report_without_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            jar = base / "fake.jar"
            jar.write_bytes(b"not the reviewed TLC artifact")
            with patch.object(verifier.subprocess, "run") as process:
                report = verifier.verify(base / "result", jar, "java")
                process.assert_not_called()
            self.assertEqual(report["status"], "failed")
            self.assertIn("digest", report["error"])
            self.assertTrue((base / "result/report.json").is_file())

    def test_timeout_never_turns_partial_counterexample_into_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            jar = base / "fake.jar"
            jar.write_bytes(b"unit-test tool placeholder")
            version = subprocess.CompletedProcess(["java", "-version"], 0, "", "fixture java")
            outcomes = [version] + [
                subprocess.TimeoutExpired("fixture", 1, output=COUNTEREXAMPLE)
                for _ in verifier.CASES
            ]
            with (
                patch.object(verifier, "JAR_SHA256", verifier.sha(jar.read_bytes())),
                patch.object(verifier.shutil, "which", return_value="fixture-java"),
                patch.object(verifier.subprocess, "run", side_effect=outcomes),
            ):
                report = verifier.verify(base / "result", jar, "java", timeout=1)
            self.assertEqual(report["status"], "failed")
            self.assertEqual(len(report["cases"]), 10)
            self.assertTrue(
                all(case["status"] == "incomplete" for case in report["cases"].values())
            )


if __name__ == "__main__":
    unittest.main()
