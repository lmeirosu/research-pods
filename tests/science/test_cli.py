"""Execute the documented adapter CLI; preserve evidence and identifier semantics."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ScienceCliTests(unittest.TestCase):
    def test_actual_paired_cli_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            source = p / "pairs.csv"
            output = p / "result.json"
            source.write_text("unit,a,b\n001,10,11\n002,11,13\n003,9,12\n004,12,16\n")
            cmd = [
                sys.executable,
                str(ROOT / "tools/pod_science.py"),
                "paired",
                str(source),
                "--unit",
                "unit",
                "--before",
                "a",
                "--after",
                "b",
                "--output",
                str(output),
            ]
            first = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            raw = output.read_bytes()
            r = json.loads(raw)
            self.assertEqual(r["mean_difference"], 2.5)
            self.assertEqual(r["inputs"][0]["rows"], 4)
            self.assertEqual(r["scientific_acceptance"], "not_automatically_established")
            second = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(raw, output.read_bytes())

    def test_numeric_looking_identifiers_are_not_conflated(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            source = p / "data.csv"
            output = p / "result.json"
            source.write_text("unit,x\n001,1\n1,2\n")
            run = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/pod_science.py"),
                    "audit",
                    str(source),
                    "--unit",
                    "unit",
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            r = json.loads(output.read_text())
            self.assertEqual(r["status"], "completed")
            self.assertEqual(
                next(c for c in r["checks"] if c["id"] == "row_identity")["status"], "passed"
            )

    def test_duplicate_csv_headers_fail_before_pandas_renames_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            source = p / "data.csv"
            output = p / "result.json"
            source.write_text("unit,x,x\n1,1,2\n2,3,4\n")
            run = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/pod_science.py"),
                    "audit",
                    str(source),
                    "--unit",
                    "unit",
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 2)
            self.assertFalse(output.exists())
