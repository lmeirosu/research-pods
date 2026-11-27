"""Task-specific example binding used by the dynamic-harness validation.

This is an editable research adapter, not a new agent runtime. The two initial
harness gaps and their repairs are deliberately specified validation scenarios.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples/science"))


def main():
    mode, task, output = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    if mode == "task":
        import run

        sys.argv = ["run.py", "--task", task, "--output", str(output / "analysis")]
        return run.main()
    import checks
    import pandas as pd

    from research_pods.science import paired_effect

    try:
        if mode == "raw-pairs":
            # Real duplicated independent units: extra rows are not extra subjects.
            frame = pd.DataFrame(
                {
                    "unit": [1, 1, 2, 2],
                    "before": [0.0, 0.0, 0.0, 0.0],
                    "after": [1.0, 1.0, 3.0, 3.0],
                }
            )
            paired_effect(frame, unit="unit", before="before", after="after")
            status, summary = "fail", "Invalid raw repeats were unexpectedly accepted"
        else:
            checks.run()
            if task == "paired":
                frame = pd.DataFrame(
                    {
                        "unit": [1, 1, 2, 2],
                        "before": [0.0, 0.0, 0.0, 0.0],
                        "after": [1.0, 1.0, 3.0, 3.0],
                    }
                )
                result = paired_effect(
                    frame.groupby("unit", as_index=False).mean(),
                    unit="unit",
                    before="before",
                    after="after",
                )
                if result["mean_difference"] != 2 or result["df"] != 1:
                    raise ValueError("Independent-unit aggregation check failed")
            status, summary = (
                "pass",
                "Known-answer, leakage and unit checks completed for the declared adapter",
            )
    except (ValueError, AssertionError) as exc:
        status, summary = "fail", str(exc)
    (output / "check.json").write_text(
        json.dumps(
            {
                "status": status,
                "summary": summary,
                "limitations": [
                    "Checks are design-specific, not scientific certification or protected evaluation"
                ],
            },
            indent=2,
        )
        + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
