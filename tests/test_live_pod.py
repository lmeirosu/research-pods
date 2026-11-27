"""Actual authored computations retain receipts, source pins and unknown timing."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT / "src", ROOT / "tools"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
import research_scenarios

from research_pods.research import ledger


class AuthoredPodTests(unittest.TestCase):
    def test_actual_computation_audit_and_receipt_loss(self):
        with tempfile.TemporaryDirectory() as temporary:
            pod = Path(temporary).resolve() / "pod"

            def cli(tool, *args):
                return subprocess.run(
                    [sys.executable, str(ROOT / "tools" / tool), *map(str, args)],
                    cwd=temporary,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=30,
                ).stdout

            proposal, result = research_scenarios.start(pod, cli)
            lineage = research_scenarios.lineage(pod, cli, proposal)
            audit = research_scenarios.audit(pod, cli, lineage)
            memories = research_scenarios.memory(pod, cli, lineage, audit)
            reading = research_scenarios.reading(pod, cli, proposal, lineage)
            self.assertFalse(result["criterion_met"])
            view = ledger.view(pod)
            receipt = view["source_health"][lineage["receipt"]]["receipt"]
            self.assertEqual((receipt["state"], receipt["returncode"]), ("complete", 0))
            self.assertEqual(view["source_health"][lineage["observation"]]["timing"], "after_run")
            self.assertEqual(view["audit_results"][0]["coverage"], "complete")
            self.assertEqual(view["choice"]["id"], reading["choice_id"])
            self.assertEqual(memories["queries"]["scientific"]["returned_count"], 1)
            before = (pod / "RESEARCH.json").read_bytes()
            (pod / "runs/workflow-computation/runner-receipt.json").unlink()
            view = ledger.view(pod)
            self.assertEqual(view["source_health"][lineage["observation"]]["timing"], "unknown")
            self.assertTrue(view["source_health"][lineage["observation"]]["limitations"])
            (pod / "measurement.md").write_text("Authored adverse control: changed requirement.")
            view = ledger.view(pod)
            self.assertEqual(view["source_health"][lineage["measurement"]]["state"], "changed")
            self.assertTrue(view["memory_health"][memories["scientific_id"]]["limitations"])
            self.assertEqual((pod / "RESEARCH.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
