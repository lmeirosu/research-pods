"""Task-owned arithmetic checks; no scientific approval or sampling inference."""

from __future__ import annotations

import argparse
import csv
import json
import math
from fractions import Fraction
from itertools import product
from pathlib import Path

INPUT_FIELDS = (
    "case_id",
    "context",
    "latent_1",
    "latent_2",
    "latent_3",
    "noise_1",
    "noise_2",
    "noise_3",
    "weight_num",
    "weight_den",
)
HISTORIES = {"steady": (0, 0, 0), "step": (0, 0, 6)}
CONTROLLED_EXPECTATIONS = {
    "steady": {
        "bias": 0,
        "variance": Fraction(1, 3),
        "mse": Fraction(1, 3),
        "mae": Fraction(1, 2),
        "difference": Fraction(-2, 3),
    },
    "step": {
        "bias": -4,
        "variance": Fraction(1, 3),
        "mse": Fraction(49, 3),
        "mae": 4,
        "difference": Fraction(46, 3),
    },
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rational(value):
    require(not isinstance(value, bool), "Boolean is not a measurement")
    try:
        return Fraction(str(value))
    except (ValueError, ZeroDivisionError, TypeError) as exc:
        raise ValueError(f"Invalid finite number: {value!r}") from exc


def near(actual, expected, label, *, abs_tol=1e-12, rel_tol=0):
    observed = rational(actual)
    require(
        observed == expected
        or math.isclose(float(observed), float(expected), rel_tol=rel_tol, abs_tol=abs_tol),
        f"{label}: {actual!r} differs from {expected}",
    )


def controlled_inputs(records):
    require(len(records) == 16, "Expected 16 support cases")
    ids, supports = set(), {name: set() for name in HISTORIES}
    for row in records:
        require(set(INPUT_FIELDS) <= set(row), "Missing controlled input field")
        case_id, context = row["case_id"], row["context"]
        require(
            isinstance(case_id, str) and case_id and case_id not in ids,
            "Repeated or missing case identity",
        )
        ids.add(case_id)
        require(context in HISTORIES, "Unexpected context")
        latent = tuple(rational(row[f"latent_{i}"]) for i in (1, 2, 3))
        noise = tuple(rational(row[f"noise_{i}"]) for i in (1, 2, 3))
        require(latent == HISTORIES[context], "Latent history changed")
        require(all(value in (-1, 1) for value in noise), "Noise outside the frozen support")
        require(noise not in supports[context], "Repeated noise triple")
        supports[context].add(noise)
        numerator, denominator = rational(row["weight_num"]), rational(row["weight_den"])
        require(
            numerator.denominator == denominator.denominator == 1 and denominator > 0,
            "Weights require integer numerator and positive denominator",
        )
        require(numerator / denominator == Fraction(1, 8), "Each case must carry weight 1/8")
    for support in supports.values():
        require(support == set(product((-1, 1), repeat=3)), "Incomplete noise support")
    return {row["case_id"]: row for row in records}


def _no_sample_inference(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"confidence_interval", "interval", "ci", "standard_error", "p_value"}:
                require(
                    item is None, "Sampling inference is not defined for this exhaustive inquiry"
                )
            _no_sample_inference(item)
    elif isinstance(value, list):
        for item in value:
            _no_sample_inference(item)


def verify_controlled(result, input_records=None):
    """Check saved candidate quantities against the separately derived finite law."""
    cases = result["cases"]
    by_id = controlled_inputs(cases)
    if input_records is not None:
        source = controlled_inputs(input_records)
        require(set(source) == set(by_id), "Output case IDs differ from the supplied input")
        for case_id, row in by_id.items():
            for field in INPUT_FIELDS:
                if field in ("case_id", "context"):
                    require(row[field] == source[case_id][field], f"Input {field} changed")
                else:
                    require(
                        rational(row[field]) == rational(source[case_id][field]),
                        f"Input {field} changed",
                    )
    for row in cases:
        context = row["context"]
        history = HISTORIES[context]
        noise = tuple(rational(row[f"noise_{i}"]) for i in (1, 2, 3))
        target = history[-1]
        latest_error = noise[-1]
        trailing_error = CONTROLLED_EXPECTATIONS[context]["bias"] + sum(noise) / 3
        expected = {
            "current_target": target,
            "latest_estimate": target + latest_error,
            "trailing_estimate": target + trailing_error,
            "latest_error": latest_error,
            "trailing_error": trailing_error,
            "latest_squared_error": latest_error**2,
            "trailing_squared_error": trailing_error**2,
            "latest_absolute_error": abs(latest_error),
            "trailing_absolute_error": abs(trailing_error),
        }
        expected.update({f"observed_{i}": history[i - 1] + noise[i - 1] for i in (1, 2, 3)})
        for key, value in expected.items():
            near(row[key], value, f"{row['case_id']}.{key}")
    require(set(result["contexts"]) == set(HISTORIES), "Context set changed")
    for name, expected in CONTROLLED_EXPECTATIONS.items():
        summary = result["contexts"][name]
        require(summary["n_cases"] == 8, "Each context needs eight support points")
        near(summary["weight_sum"], 1, name + ".weight_sum")
        near(summary["current_target"], HISTORIES[name][-1], name + ".target")
        for metric, value in {"bias": 0, "variance": 1, "mse": 1, "mae": 1}.items():
            near(summary["latest"][metric], value, name + ".latest." + metric)
        for metric in ("bias", "variance", "mse", "mae"):
            near(summary["trailing"][metric], expected[metric], name + ".trailing." + metric)
        near(
            summary["mse_difference_trailing_minus_latest"],
            expected["difference"],
            name + ".difference",
        )
        for estimator in ("latest", "trailing"):
            metrics = summary[estimator]
            near(
                metrics["mse"],
                rational(metrics["bias"]) ** 2 + rational(metrics["variance"]),
                name + ".decomposition",
            )
        for field, value in {
            "current_target": HISTORIES[name][-1],
            "latest": HISTORIES[name][-1],
            "trailing": 0 if name == "steady" else 2,
        }.items():
            near(result["noiseless"][name][field], value, name + ".noiseless." + field)
    overall = result["overall"]
    require(
        (overall.get("status") if isinstance(overall, dict) else overall) == "not-assessed",
        "No context weights define an overall comparison",
    )
    _no_sample_inference(result)
    return {
        "support_cases": 16,
        "target": "current latent value",
        "expected_trailing_mse": {"steady": "1/3", "step": "49/3"},
        "basis": "Prospective exact arithmetic over all eight equally weighted sign triples per context",
        "limits": "No context mixture, sampling interval, real-signal or collaboration-effect inference",
    }


def reference_projections(records, *, x="flipper_length_mm", y="body_mass_g", group="species"):
    """Exact centered sums for an already eligible finite table, independent of candidate code."""
    require(bool(records), "No eligible records")
    groups = {}
    for row in records:
        name = row[group]
        require(isinstance(name, str) and bool(name.strip()), "Missing group")
        a, b = rational(row[x]), rational(row[y])
        require(a > 0 and b > 0, "Eligible measurements must be positive")
        groups.setdefault(name, []).append((a, b))

    def moments(values):
        n = len(values)
        mx = sum(a for a, b in values) / n
        my = sum(b for a, b in values) / n
        xx = sum((a - mx) ** 2 for a, b in values)
        xy = sum((a - mx) * (b - my) for a, b in values)
        yy = sum((b - my) ** 2 for a, b in values)
        return {
            "n": n,
            "x_mean": mx,
            "y_mean": my,
            "sxx": xx,
            "sxy": xy,
            "syy": yy,
            "x_min": min(a for a, b in values),
            "x_max": max(a for a, b in values),
            "sum_x": sum(a for a, b in values),
            "sum_y": sum(b for a, b in values),
            "sum_xx": sum(a * a for a, b in values),
            "sum_xy": sum(a * b for a, b in values),
            "sum_yy": sum(b * b for a, b in values),
            "distinct_x": len({a for a, b in values}),
        }

    per_group = {name: moments(values) for name, values in groups.items()}
    total = moments([value for values in groups.values() for value in values])
    pooled_slope = total["sxy"] / total["sxx"] if total["sxx"] else None
    pooled_intercept = (
        total["y_mean"] - pooled_slope * total["x_mean"] if pooled_slope is not None else None
    )
    within_xx = sum(m["sxx"] for m in per_group.values())
    within_xy = sum(m["sxy"] for m in per_group.values())
    within_slope = within_xy / within_xx if within_xx else None
    pooled_sse = within_sse = separate_sse = Fraction(0)
    for name, stats in per_group.items():
        slope = stats["sxy"] / stats["sxx"] if stats["sxx"] else None
        stats["slope"] = slope
        stats["intercept"] = (
            stats["y_mean"] - slope * stats["x_mean"] if slope is not None else None
        )
        stats["within_intercept"] = (
            stats["y_mean"] - within_slope * stats["x_mean"] if within_slope is not None else None
        )
        errors = (
            [b - (pooled_intercept + pooled_slope * a) for a, b in groups[name]]
            if pooled_slope is not None
            else [b - total["y_mean"] for a, b in groups[name]]
        )
        stats["pooled_residual_mean"] = sum(errors) / len(errors)
        stats["pooled_residual_mse"] = sum(error**2 for error in errors) / len(errors)
        pooled_sse += sum(error**2 for error in errors)
        within_sse += (
            sum(
                (b - stats["y_mean"] - within_slope * (a - stats["x_mean"])) ** 2
                for a, b in groups[name]
            )
            if within_slope is not None
            else stats["syy"]
        )
        separate_sse += (
            stats["syy"] - stats["sxy"] ** 2 / stats["sxx"] if stats["sxx"] else stats["syy"]
        )
    return {
        "n": len(records),
        "total": total,
        "groups": per_group,
        "pooled": {"slope": pooled_slope, "intercept": pooled_intercept, "sse": pooled_sse},
        "within": {"slope": within_slope, "sxx": within_xx, "sxy": within_xy, "sse": within_sse},
        "species_specific_sse": separate_sse,
    }


def verify_projections(observed, records):
    """Compare saved projections; an unidentified line must stay null, not become intercept-only."""
    expected = reference_projections(records)
    if expected["pooled"]["slope"] is None:
        expected["pooled"]["sse"] = None
        for stats in expected["groups"].values():
            stats["pooled_residual_mean"] = stats["pooled_residual_mse"] = None
    if expected["within"]["slope"] is None:
        expected["within"]["sse"] = None
    if any(stats["slope"] is None for stats in expected["groups"].values()):
        expected["species_specific_sse"] = None
    for stats in expected["groups"].values():
        mse = stats["pooled_residual_mse"]
        stats["pooled_residual_rmse"] = math.sqrt(float(mse)) if mse is not None else None

    def compare(actual, target, path):
        if isinstance(target, dict):
            require(isinstance(actual, dict), path + ": missing mapping")
            for key, value in target.items():
                require(key in actual, path + ": missing " + key)
                compare(actual[key], value, path + "." + key)
        elif target is None:
            require(actual is None, path + ": undefined quantity must remain null")
        else:
            near(actual, target, path, abs_tol=1e-8, rel_tol=1e-10)

    require(set(observed["groups"]) == set(expected["groups"]), "Observed group set changed")
    compare(observed, expected, "projections")
    total = expected["total"]
    between_xx = sum(
        g["n"] * (g["x_mean"] - total["x_mean"]) ** 2 for g in expected["groups"].values()
    )
    between_xy = sum(
        g["n"] * (g["x_mean"] - total["x_mean"]) * (g["y_mean"] - total["y_mean"])
        for g in expected["groups"].values()
    )
    require(
        total["sxx"] == expected["within"]["sxx"] + between_xx, "Reference Sxx decomposition failed"
    )
    require(
        total["sxy"] == expected["within"]["sxy"] + between_xy, "Reference Sxy decomposition failed"
    )
    return expected


PUBLIC_SPECIES = ("Adelie", "Chinstrap", "Gentoo")
PUBLIC_COLUMNS = (
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "sex",
    "year",
)


def public_selection(records):
    """Reconstruct primary eligibility from raw rows, including overlapping reasons."""
    eligible, excluded = [], []
    for index, row in enumerate(records, 1):
        reasons = []
        name = "" if row.get("species") is None else str(row["species"])
        if name in ("", "NA"):
            reasons.append("species:missing")
        elif name not in PUBLIC_SPECIES:
            reasons.append("species:unrecognized")
        selected = dict(row, source_row=index, species=name)
        for field in ("flipper_length_mm", "body_mass_g"):
            raw = "" if row.get(field) is None else str(row[field])
            if raw in ("", "NA"):
                reasons.append(field + ":missing")
                continue
            try:
                value = float(raw)
            except ValueError:
                reasons.append(field + ":nonnumeric")
                continue
            if not math.isfinite(value):
                reasons.append(field + ":nonfinite")
            elif value <= 0:
                reasons.append(field + ":nonpositive")
            else:
                selected[field] = value
        if reasons:
            excluded.append({"source_row": index, "reasons": reasons})
        else:
            eligible.append(selected)
    return eligible, excluded


def verify_public(result, input_records=None):
    require(
        input_records is not None,
        "Raw input records are required to verify eligibility, not only the reported subset",
    )
    eligible, excluded = public_selection(input_records)
    require(result["input_rows"] == len(input_records), "Input row count changed")
    require(
        [r["source_row"] for r in result["eligible_rows"]] == [r["source_row"] for r in eligible],
        "Eligible source rows differ from the primary contract",
    )
    for actual, expected in zip(result["eligible_rows"], eligible, strict=True):
        for key, value in expected.items():
            if key in ("flipper_length_mm", "body_mass_g"):
                near(actual[key], rational(value), "eligible." + key, abs_tol=1e-8, rel_tol=1e-10)
            else:
                require(actual.get(key) == value, f"Eligible source field changed: {key}")
    require(
        [r["source_row"] for r in result["excluded_rows"]] == [r["source_row"] for r in excluded],
        "Excluded source rows differ from the primary contract",
    )
    for actual, expected in zip(result["excluded_rows"], excluded, strict=True):
        require(
            set(actual["reasons"]) == set(expected["reasons"])
            and len(actual["reasons"]) == len(expected["reasons"]),
            f"Exclusion reasons changed for source row {expected['source_row']}",
        )
    if eligible:
        expected = verify_projections(result["projections"], eligible)
        require(result["status"] == "computed", "Nonempty descriptive result status changed")
    else:
        expected = {"groups": {}}
        require(
            result["projections"] is None and result["status"] == "not-assessed",
            "Empty eligible sample must not invent a fit",
        )
    require(
        set(result["coverage"]) == set(PUBLIC_SPECIES),
        "Coverage must show every declared source species",
    )
    for name in PUBLIC_SPECIES:
        group = expected["groups"].get(name)
        required = {
            "n": group["n"] if group else 0,
            "distinct_x": group["distinct_x"] if group else 0,
            "state": "absent"
            if group is None
            else "slope-undefined"
            if group["slope"] is None
            else "observed",
        }
        for key, value in required.items():
            require(result["coverage"][name][key] == value, "Incorrect coverage for " + name)
    require(
        [r["source_row"] for r in result["predictions"]] == [r["source_row"] for r in eligible],
        "Prediction rows must retain the same eligible sample",
    )
    for observed, row in zip(result["predictions"], eligible, strict=True):
        x, y = rational(row["flipper_length_mm"]), rational(row["body_mass_g"])
        require(observed["species"] == row["species"], "Prediction group identity changed")
        for key in ("flipper_length_mm", "body_mass_g"):
            near(
                observed[key], rational(row[key]), "prediction." + key, abs_tol=1e-8, rel_tol=1e-10
            )
        stats = expected["groups"][row["species"]]
        fits = [
            ("pooled", expected["pooled"]["slope"], expected["pooled"]["intercept"]),
            ("within", expected["within"]["slope"], stats["within_intercept"]),
            ("species", stats["slope"], stats["intercept"]),
        ]
        for name, slope, intercept in fits:
            for suffix, value in [
                ("prediction", intercept + slope * x if slope is not None else None),
                ("residual", y - intercept - slope * x if slope is not None else None),
            ]:
                actual = observed[name + "_" + suffix]
                if value is None:
                    require(
                        actual is None, "Undefined " + name + " " + suffix + " must remain null"
                    )
                else:
                    near(actual, value, name + "." + suffix, abs_tol=1e-8, rel_tol=1e-10)
    _no_sample_inference(result)
    return {
        "input_rows": len(input_records),
        "eligible_rows": len(eligible),
        "excluded_rows": len(excluded),
        "basis": "Raw-row eligibility and exact centered sums reconstructed independently; hand-derived grouped control",
        "limits": "Finite-table descriptions; no independence, population interval, causal or practical-adequacy inference",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["controlled", "public"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--result", type=Path, help="Check an existing result instead of invoking the candidate"
    )
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    details = {}
    try:
        with args.input.open(newline="") as stream:
            reader = csv.DictReader(stream)
            if args.task == "public":
                require(
                    reader.fieldnames == list(PUBLIC_COLUMNS), "Unexpected public CSV schema/order"
                )
            records = list(reader)
        if args.task == "controlled":
            controlled_inputs(records)
        else:
            require(
                all(
                    set(row) == set(PUBLIC_COLUMNS) and all(v is not None for v in row.values())
                    for row in records
                ),
                "Malformed public CSV record",
            )
        if args.result:
            result = json.loads(args.result.read_text())
        else:
            if args.task == "controlled":
                from controlled import analyze
            else:
                from public import analyze
            result = analyze(records)
        details = (
            verify_controlled(result, records)
            if args.task == "controlled"
            else verify_public(result, records)
        )
        status = "pass"
        summary = (
            "Complete weighted support and current-target row/summary arithmetic agree with prospective derivation"
            if args.task == "controlled"
            else "Raw-row eligibility, three projections and saved predictions match independent finite-table reconstruction"
        )
    except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError) as exc:
        status, summary = (
            "fail",
            "Independent arithmetic check did not establish the protected quantity",
        )
        details = {"error": f"{type(exc).__name__}: {exc}"}
    report = {
        "status": status,
        "summary": summary,
        "limitations": [
            "Bounded finite arithmetic and declared input contract, not scientific approval or population inference."
        ],
    }
    with (args.output / "observations.json").open("x") as stream:
        json.dump(details, stream, indent=2, allow_nan=False)
        stream.write("\n")
    with (args.output / "check.json").open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return 0 if status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
