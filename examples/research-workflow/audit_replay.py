"""Check four pinned authored inputs; receipt identity is checked by lineage."""

import argparse
import hashlib
import json
from pathlib import Path

from check import check, require


def audit(root):
    brief = json.loads((root / "audit-brief.json").read_text())
    require(len(brief["sources"]) == 4, "Exactly four requested inputs required")
    receipts = []
    remaining = 1024 * 1024
    paths = {}
    for source in brief["sources"]:
        pin = source["source"]
        path = root / pin["path"]
        with path.open("rb") as stream:
            raw = stream.read(remaining + 1)
        require(len(raw) <= remaining, "Audit input byte bound exceeded")
        remaining -= len(raw)
        actual = hashlib.sha256(raw).hexdigest()
        require(actual == pin["expected_sha256"], "Requested source revision changed")
        paths[path.name] = path
        receipts.append(
            {
                "source_id": source["id"],
                "path": pin["path"],
                "observed_sha256": actual,
                "bytes": len(raw),
            }
        )
    require(
        set(paths)
        == {"measurement.md", "workflow-input.json", "result.json", "runner-receipt.json"},
        "Unexpected audit inputs",
    )
    check("workflow", paths["workflow-input.json"], paths["result.json"])
    actual = json.loads(paths["result.json"].read_text())
    require(
        actual["contexts"]["target"]["benefit"] == 0.5 and actual["criterion_met"] is False,
        "The exact authored finding is not supported",
    )
    return {
        "status": "pass",
        "failure_finding_supported_arithmetically": True,
        "input_receipts": receipts,
        "input_bytes": 1024 * 1024 - remaining,
        "scope": "Authored arithmetic only; no peer review or scientific acceptance.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pod", type=Path)
    print(json.dumps(audit(parser.parse_args().pod), indent=2))
