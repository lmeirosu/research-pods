"""Exact conditional risks on two fixed histories; no pooled-context claim."""

import argparse
from fractions import Fraction
from itertools import product
from pathlib import Path

from common import sha, write_csv, write_json

CONTEXTS = {"steady": (0, 0, 0), "step": (0, 0, 6)}
INPUT_COLUMNS = [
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
]


def case_id(context, noise):
    return context + "-" + "".join("p" if value == 1 else "m" for value in noise)


def generate_cases():
    records = []
    for context, latent in CONTEXTS.items():
        for noise in product((-1, 1), repeat=3):
            records.append(
                dict(
                    case_id=case_id(context, noise),
                    context=context,
                    **{f"latent_{i + 1}": value for i, value in enumerate(latent)},
                    **{f"noise_{i + 1}": value for i, value in enumerate(noise)},
                    weight_num=1,
                    weight_den=8,
                )
            )
    return records


def _integer(value):
    if isinstance(value, bool):
        raise ValueError("A boolean is not an integer measurement")
    try:
        return int(str(value))
    except (ValueError, TypeError):
        raise ValueError("Controlled inputs require integer fields") from None


def _estimates(latent, noise):
    observed = [Fraction(a + b) for a, b in zip(latent, noise, strict=True)]
    return observed, observed[-1], sum(observed) / len(observed)


def analyze(records):
    if not isinstance(records, list) or len(records) != 16:
        raise ValueError("The conditional support must contain exactly 16 cases")
    seen, cases, errors = set(), [], {name: {"latest": [], "trailing": []} for name in CONTEXTS}
    for source in records:
        if set(source) != set(INPUT_COLUMNS):
            raise ValueError("Unexpected controlled input columns")
        context = source["context"]
        if context not in CONTEXTS:
            raise ValueError("Unknown latent context")
        latent = tuple(_integer(source[f"latent_{i}"]) for i in (1, 2, 3))
        noise = tuple(_integer(source[f"noise_{i}"]) for i in (1, 2, 3))
        if latent != CONTEXTS[context] or any(n not in (-1, 1) for n in noise):
            raise ValueError("Input differs from the frozen latent/noise support")
        if source["case_id"] != case_id(context, noise) or (context, noise) in seen:
            raise ValueError("Case identity does not uniquely identify its support point")
        seen.add((context, noise))
        try:
            weight = Fraction(_integer(source["weight_num"]), _integer(source["weight_den"]))
        except ZeroDivisionError:
            raise ValueError("Noise weight denominator cannot be zero") from None
        if weight != Fraction(1, 8):
            raise ValueError("Every support point must have weight 1/8")
        observed, latest, trailing = _estimates(latent, noise)
        target = Fraction(latent[-1])
        row = dict(
            source,
            **{f"observed_{i + 1}": str(value) for i, value in enumerate(observed)},
            current_target=str(target),
            latest_estimate=str(latest),
            trailing_estimate=str(trailing),
        )
        for name, estimate in [("latest", latest), ("trailing", trailing)]:
            error = estimate - target
            errors[context][name].append((weight, error))
            row.update(
                {
                    f"{name}_error": str(error),
                    f"{name}_squared_error": str(error**2),
                    f"{name}_absolute_error": str(abs(error)),
                }
            )
        cases.append(row)
    expected_support = {(name, noise) for name in CONTEXTS for noise in product((-1, 1), repeat=3)}
    if seen != expected_support:
        raise ValueError("The noise support is incomplete")
    contexts, noiseless = {}, {}
    for name, latent in CONTEXTS.items():
        summary = {
            "n_cases": len(errors[name]["latest"]),
            "weight_sum": str(sum(w for w, _ in errors[name]["latest"])),
            "current_target": str(latent[-1]),
        }
        for estimator, values in errors[name].items():
            bias = sum(w * e for w, e in values)
            summary[estimator] = {
                "bias": str(bias),
                "variance": str(sum(w * (e - bias) ** 2 for w, e in values)),
                "mse": str(sum(w * e**2 for w, e in values)),
                "mae": str(sum(w * abs(e) for w, e in values)),
            }
        summary["mse_difference_trailing_minus_latest"] = str(
            Fraction(summary["trailing"]["mse"]) - Fraction(summary["latest"]["mse"])
        )
        contexts[name] = summary
        _, latest, trailing = _estimates(latent, (0, 0, 0))
        noiseless[name] = {
            "current_target": str(latent[-1]),
            "latest": str(latest),
            "trailing": str(trailing),
        }
    return {
        "task": "controlled",
        "status": "computed",
        "cases": cases,
        "contexts": contexts,
        "noiseless": noiseless,
        "overall": {
            "status": "not-assessed",
            "reason": "Relative context frequency and importance were not specified.",
        },
        "limitations": [
            "Exhaustive support of a stipulated noise law, not independently sampled experiments.",
            "No sampling interval, population claim or operational recommendation.",
            "The target is the current latent value, not the latent window average.",
        ],
    }


def run(input_path, output_dir):
    import pandas as pd

    from research_pods.science import audit_table

    source, output = Path(input_path), Path(output_dir)
    if source.stat().st_size > 1024 * 1024:
        raise ValueError("Controlled input exceeds 1 MiB")
    output.mkdir(parents=True, exist_ok=True)
    frame = pd.read_csv(source)
    audit = audit_table(frame, unit="case_id", group="context")
    write_json(output / "audit.json", audit)
    result = analyze(frame.to_dict("records"))
    if audit["status"] != "completed":
        raise ValueError("Structural table audit failed")
    result["input_sha256"] = sha(source)
    result["code_sha256"] = sha(Path(__file__))
    write_csv(output / "cases.csv", result["cases"])
    write_json(output / "result.json", result)
    write_json(
        output / "provenance.json",
        {
            "input": str(source),
            "input_sha256": result["input_sha256"],
            "code_sha256": result["code_sha256"],
            "libraries": audit["versions"],
            "arithmetic": "fractions.Fraction; exact finite weighted moments",
        },
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.input, args.output)
