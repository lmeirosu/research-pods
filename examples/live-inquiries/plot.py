#!/usr/bin/env python3
"""Optional task-specific figure from already saved public rows and coefficients."""

import argparse
import json
import time
from pathlib import Path

from common import sha, write_json


def main():
    started, cpu = time.monotonic(), time.process_time()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    root = Path(__file__).resolve().parents[2]
    if ".." in output.parts or any(p.is_symlink() for p in (output, *output.parents)):
        parser.error("Use a new canonical output directory without symlinks")
    if output == root or (root in output.parents and root / ".verification" not in output.parents):
        parser.error("Use external output or a new .verification descendant")
    result = json.loads(args.result.read_text())
    if result.get("task") != "public" or result.get("status") != "computed":
        parser.error("A computed public result is required")
    output.mkdir(parents=True, exist_ok=False)
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    fits = result["projections"]
    rows = result["eligible_rows"]
    predictions = {r["source_row"]: r for r in result["predictions"]}
    if len(predictions) != len(rows) or set(predictions) != {r["source_row"] for r in rows}:
        raise ValueError("Saved prediction identities differ from eligible rows")
    groups = list(result["coverage"])
    fig, axes = plt.subplots(
        2, len(groups), figsize=(12, 7), sharex=True, sharey="row", squeeze=False
    )
    counts, ranges = {}, {}
    for column, name in enumerate(groups):
        selected = [r for r in rows if r["species"] == name]
        counts[name] = len(selected)
        upper, lower = axes[:, column]
        upper.set_title(f"{name} · n={len(selected)}")
        if not selected:
            upper.text(0.5, 0.5, "No eligible records", transform=upper.transAxes, ha="center")
            continue
        stats = fits["groups"][name]
        if stats["n"] != len(selected):
            raise ValueError("Saved group count mismatch")
        x = [r["flipper_length_mm"] for r in selected]
        y = [r["body_mass_g"] for r in selected]
        upper.scatter(x, y, s=20, alpha=0.6, color="#596d82", edgecolors="none")
        endpoints = [stats["x_min"], stats["x_max"]]
        ranges[name] = endpoints
        for slope, intercept, color, style in (
            (fits["pooled"]["slope"], fits["pooled"]["intercept"], "#252525", "-"),
            (fits["within"]["slope"], stats["within_intercept"], "#16709b", "--"),
            (stats["slope"], stats["intercept"], "#b55220", ":"),
        ):
            if slope is not None:
                upper.plot(
                    endpoints,
                    [intercept + slope * value for value in endpoints],
                    color=color,
                    linestyle=style,
                    linewidth=2,
                )
        residuals = [predictions[r["source_row"]]["pooled_residual"] for r in selected]
        if all(value is not None for value in residuals):
            lower.scatter(x, residuals, s=20, alpha=0.6, color="#596d82", edgecolors="none")
        else:
            lower.text(0.5, 0.5, "Pooled slope undefined", transform=lower.transAxes, ha="center")
        lower.axhline(0, color="#252525", linewidth=1)
        lower.set_xlabel("Flipper length (mm)")
        for axis in (upper, lower):
            axis.grid(alpha=0.18)
            axis.spines[["top", "right"]].set_visible(False)
    axes[0, 0].set_ylabel("Body mass (g)")
    axes[1, 0].set_ylabel("Pooled residual: observed − fitted (g)")
    fig.suptitle(f"Recorded penguin morphology · {len(rows)} eligible source records", fontsize=15)
    fig.legend(
        handles=[
            Line2D([], [], color=c, linestyle=s, label=label)
            for c, s, label in (
                ("#252525", "-", "Pooled line"),
                ("#16709b", "--", "Species intercepts, common slope"),
                ("#b55220", ":", "Species-specific line"),
            )
        ],
        loc="lower center",
        bbox_to_anchor=(0.5, 0.025),
        ncol=3,
    )
    fig.text(
        0.5,
        0.012,
        "Same eligible rows; lines stop at each species’ observed range. Descriptive fits, not causal or population estimates.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.09, 1, 0.95))
    for suffix in ("png", "svg"):
        fig.savefig(output / ("morphology." + suffix), dpi=150)
    plt.close(fig)
    write_json(
        output / "plot-receipt.json",
        {
            "task": "public",
            "input_result_sha256": sha(args.result),
            "plot_source_sha256": sha(__file__),
            "matplotlib": matplotlib.__version__,
            "backend": matplotlib.get_backend(),
            "eligible_rows": len(rows),
            "group_counts": counts,
            "line_ranges": ranges,
            "elapsed_seconds": time.monotonic() - started,
            "cpu_seconds": time.process_time() - cpu,
            "files": {
                p.name: {"sha256": sha(p), "bytes": p.stat().st_size}
                for p in sorted(output.glob("morphology.*"))
            },
            "scope": "Optional task-owned rendering of saved rows/coefficients, not a new analysis or default adapter.",
        },
    )
    print(str(output / "morphology.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
