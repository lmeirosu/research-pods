"""Finite-table mass/flipper descriptions; no population or causal inference."""

import argparse
import csv
import math
from pathlib import Path

from common import sha, write_csv, write_json

SPECIES = ("Adelie", "Chinstrap", "Gentoo")
COLUMNS = [
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "sex",
    "year",
]
X, Y = "flipper_length_mm", "body_mass_g"


def select_rows(records):
    eligible, excluded = [], []
    for index, source in enumerate(records, 1):
        reasons, numeric = [], {}
        species = source.get("species")
        if species not in SPECIES:
            reasons.append(
                "species:missing" if species in (None, "", "NA") else "species:unrecognized"
            )
        for name in (X, Y):
            raw = source.get(name)
            if raw in (None, "", "NA"):
                reasons.append(name + ":missing")
                continue
            try:
                if isinstance(raw, bool):
                    raise ValueError("boolean measurement")
                value = float(raw)
            except (ValueError, TypeError, OverflowError):
                reasons.append(name + ":nonnumeric")
                continue
            if not math.isfinite(value):
                reasons.append(name + ":nonfinite")
            elif value <= 0:
                reasons.append(name + ":nonpositive")
            else:
                numeric[name] = value
        if reasons:
            excluded.append({"source_row": index, "reasons": reasons, "values": dict(source)})
        else:
            eligible.append({**source, **numeric, "source_row": index})
    return eligible, excluded


def projections(records):
    import numpy as np

    if not records:
        raise ValueError("No eligible records for a projection")
    groups = {}
    for record in records:
        group = record["species"]
        if not isinstance(group, str) or not group:
            raise ValueError("Eligible rows need a group label")
        x, y = float(record[X]), float(record[Y])
        if (
            isinstance(record[X], bool)
            or isinstance(record[Y], bool)
            or not all(math.isfinite(v) and v > 0 for v in (x, y))
        ):
            raise ValueError("Eligible rows need finite positive measurements")
        groups.setdefault(group, []).append((x, y))

    def moments(values):
        x, y = np.asarray(values, dtype=np.float64).T
        mx, my = float(x.mean()), float(y.mean())
        dx, dy = x - mx, y - my
        return {
            "n": len(values),
            "x_mean": mx,
            "y_mean": my,
            "sxx": float(dx @ dx),
            "sxy": float(dx @ dy),
            "syy": float(dy @ dy),
            "x_min": float(x.min()),
            "x_max": float(x.max()),
            "distinct_x": len(np.unique(x)),
            "sum_x": float(x.sum()),
            "sum_y": float(y.sum()),
            "sum_xx": float(x @ x),
            "sum_xy": float(x @ y),
            "sum_yy": float(y @ y),
        }

    stats = {name: moments(values) for name, values in groups.items()}
    total = moments([(float(r[X]), float(r[Y])) for r in records])
    pooled_slope = total["sxy"] / total["sxx"] if total["sxx"] > 0 else None
    pooled_intercept = (
        total["y_mean"] - pooled_slope * total["x_mean"] if pooled_slope is not None else None
    )
    within_xx = math.fsum(s["sxx"] for s in stats.values())
    within_xy = math.fsum(s["sxy"] for s in stats.values())
    within_slope = within_xy / within_xx if within_xx > 0 else None
    pooled_sse, within_sse, separate_sse = [], [], []
    for name, values in groups.items():
        item = stats[name]
        slope = item["sxy"] / item["sxx"] if item["sxx"] > 0 else None
        intercept = item["y_mean"] - slope * item["x_mean"] if slope is not None else None
        within_intercept = (
            item["y_mean"] - within_slope * item["x_mean"] if within_slope is not None else None
        )
        errors = (
            [y - (pooled_intercept + pooled_slope * x) for x, y in values]
            if pooled_slope is not None
            else None
        )
        residual_mse = (
            math.fsum(e * e for e in errors) / len(errors) if errors is not None else None
        )
        item.update(
            slope=slope,
            intercept=intercept,
            within_intercept=within_intercept,
            pooled_residual_mean=math.fsum(errors) / len(errors) if errors is not None else None,
            pooled_residual_mse=residual_mse,
            pooled_residual_rmse=math.sqrt(residual_mse) if residual_mse is not None else None,
        )
        if errors is not None:
            pooled_sse.extend(e * e for e in errors)
        if within_slope is not None:
            within_sse.extend((y - (within_intercept + within_slope * x)) ** 2 for x, y in values)
        if slope is not None:
            separate_sse.extend((y - (intercept + slope * x)) ** 2 for x, y in values)
    return {
        "n": len(records),
        "total": total,
        "groups": stats,
        "pooled": {
            "slope": pooled_slope,
            "intercept": pooled_intercept,
            "sse": math.fsum(pooled_sse) if pooled_slope is not None else None,
        },
        "within": {
            "slope": within_slope,
            "sxx": within_xx,
            "sxy": within_xy,
            "sse": math.fsum(within_sse) if within_slope is not None else None,
        },
        "species_specific_sse": math.fsum(separate_sse)
        if all(s["slope"] is not None for s in stats.values())
        else None,
    }


def analyze(records):
    if not isinstance(records, list) or not records or len(records) > 10000:
        raise ValueError("Expected 1–10000 finite source records")
    eligible, excluded = select_rows(records)
    fitted = projections(eligible) if eligible else None
    predictions = []
    for row in eligible:
        group = fitted["groups"][row["species"]]
        entry = {"source_row": row["source_row"], "species": row["species"], X: row[X], Y: row[Y]}
        for name, slope, intercept in (
            ("pooled", fitted["pooled"]["slope"], fitted["pooled"]["intercept"]),
            ("within", fitted["within"]["slope"], group["within_intercept"]),
            ("species", group["slope"], group["intercept"]),
        ):
            predicted = intercept + slope * row[X] if slope is not None else None
            entry[name + "_prediction"] = predicted
            entry[name + "_residual"] = row[Y] - predicted if predicted is not None else None
        predictions.append(entry)
    coverage = {}
    for name in SPECIES:
        group = fitted["groups"].get(name) if fitted else None
        coverage[name] = {
            "n": group["n"] if group else 0,
            "distinct_x": group["distinct_x"] if group else 0,
            "state": "absent"
            if group is None
            else "slope-undefined"
            if group["slope"] is None
            else "observed",
        }
    return {
        "task": "public",
        "status": "computed" if eligible else "not-assessed",
        "input_rows": len(records),
        "eligible_rows": eligible,
        "excluded_rows": excluded,
        "projections": fitted,
        "coverage": coverage,
        "predictions": predictions,
        "limits": [
            "Finite source records, not asserted independent birds; no population interval or causal interpretation.",
            "Every estimable description uses the same eligible rows and equal row weights.",
            "Lower training residuals with more parameters do not establish practical adequacy.",
            "Species adjustment does not control sex, island, year, selection or dependence.",
            "Undefined coefficients/predictions remain null; no silent constant fit or altered subset.",
        ],
    }


def run(input_path, output_dir):
    import pandas as pd

    from research_pods.science import audit_table

    source, output = Path(input_path), Path(output_dir)
    if source.stat().st_size > 1024 * 1024:
        raise ValueError("Public task input exceeds 1 MiB")
    with source.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != COLUMNS:
            raise ValueError("Source CSV schema/order differs from the pinned table contract")
        records = list(reader)
    if any(
        set(row) != set(COLUMNS) or any(value is None for value in row.values()) for row in records
    ):
        raise ValueError("CSV contains malformed records")
    output.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame([{"source_row": i, **row} for i, row in enumerate(records, 1)]).replace(
        {"NA": pd.NA, "": pd.NA}
    )
    audit = audit_table(frame, unit="source_row", group="species")
    audit["task_missingness_by_species"] = {
        str(name) if not pd.isna(name) else "<missing>": {
            col: int(group[col].isna().sum()) for col in COLUMNS
        }
        for name, group in frame.groupby("species", dropna=False)
    }
    audit["task_scope"] = (
        "Row identifiers locate source records only. Explicit eligibility/exclusions follow this raw-table audit."
    )
    write_json(output / "audit.json", audit)
    result = analyze(records)
    result.update(input_sha256=sha(source), code_sha256=sha(__file__))
    write_json(output / "result.json", result)
    write_json(output / "excluded.json", result["excluded_rows"])
    write_csv(output / "eligible.csv", result["eligible_rows"], COLUMNS + ["source_row"])
    write_csv(
        output / "predictions.csv",
        result["predictions"],
        ["source_row", "species", X, Y]
        + [
            name + suffix
            for name in ("pooled", "within", "species")
            for suffix in ("_prediction", "_residual")
        ],
    )
    write_json(
        output / "provenance.json",
        {
            "input": str(source),
            "input_sha256": result["input_sha256"],
            "code_sha256": result["code_sha256"],
            "libraries": audit["versions"],
            "arithmetic": "NumPy float64 centered sums; no inference or model selection",
        },
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.input, args.output)
