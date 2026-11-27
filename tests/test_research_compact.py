import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from research_pods.cli import research as pod_research
from research_pods.research import ledger as research
from research_pods.research import lineage as research_lineage


class CompactResearchTests(unittest.TestCase):
    def test_revision_read_omits_history_and_does_not_scan_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            pod = Path(folder).resolve()
            (pod / "pod.json").write_text("{}")
            proposal = json.loads((ROOT / "examples/research-workflow/direction.json").read_text())
            research.apply(pod, "direction", proposal, 0)
            proposal["question"] = "The new question"
            research.apply(pod, "direction", proposal, 1)
            stream = io.StringIO()
            with (
                patch.object(
                    research_lineage, "health", side_effect=AssertionError("must not scan")
                ),
                contextlib.redirect_stdout(stream),
            ):
                self.assertEqual(pod_research.main(["show", str(pod), "--compact"]), 0)
            data = json.loads(stream.getvalue())
            self.assertEqual(data["revision"], 2)
            self.assertEqual(data["question"]["question"], "The new question")
            self.assertEqual(data["counts"]["directions"], 2)
            self.assertNotIn("directions", data)
            self.assertNotIn("source_health", data)

    def test_compact_read_does_not_hide_corruption(self):
        with tempfile.TemporaryDirectory() as folder:
            pod = Path(folder).resolve()
            (pod / "pod.json").write_text("{}")
            (pod / "RESEARCH.json").write_text("{bad")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(pod_research.main(["show", str(pod), "--compact"]), 1)
