"""Known-truth paired data: change the adapter when repeats change the unit."""

import math

import numpy as np
import pandas as pd
from common import assert_close, contract, expect_rejection, write_json

from research_pods.science import audit_table, paired_effect


def generate(seed, n_units, tau):
    rng = np.random.default_rng(seed)
    latent = rng.normal(0, 1, n_units)
    intercept = rng.normal(0, 4, n_units)
    records = []
    for unit, (v, b) in enumerate(zip(latent, intercept, strict=True)):
        count = 2 if v < 0 else 8
        before = 10 + b + rng.normal(0, 1, count)
        after = 10 + b + tau + v + rng.normal(0, 1, count)
        for repeat in range(count):
            records.append(
                {
                    "observation_id": f"u{unit}-r{repeat}",
                    "unit_id": unit,
                    "replicate_id": repeat,
                    "before": before[repeat],
                    "after": after[repeat],
                    "latent_effect": tau + v,
                }
            )
    return pd.DataFrame(records)


def aggregate(raw):
    if raw.duplicated(["unit_id", "replicate_id"]).any():
        raise ValueError("Duplicate observation key; no automatic deduplication")
    if raw.isna().any().any() or not np.isfinite(raw[["before", "after"]].to_numpy()).all():
        raise ValueError("Incomplete or nonfinite paired observation; no automatic row deletion")
    return raw.groupby("unit_id", as_index=False)[["before", "after"]].mean()


def estimate(frame, unit="unit_id"):
    return paired_effect(
        frame,
        unit=unit,
        before="before",
        after="after",
        confidence=contract()["paired"]["confidence"],
    )


def calibration(cfg, output):
    records = []
    for tau_index, tau in enumerate(cfg["simulation_taus"]):
        for draw in range(cfg["draws_per_tau"]):
            seed = [cfg["simulation_seed"], tau_index, draw]
            raw = generate(np.random.SeedSequence(seed), cfg["evaluation_units"], tau)
            valid = estimate(aggregate(raw))
            pooled = estimate(raw, unit="observation_id")
            low, high = valid["interval"]
            plow, phigh = pooled["interval"]
            records.append(
                {
                    "seed": ":".join(map(str, seed)),
                    "draw": draw,
                    "tau": tau,
                    "n_units": valid["n_pairs"],
                    "n_rows": len(raw),
                    "estimate": valid["mean_difference"],
                    "standard_error": valid["standard_error"],
                    "low": low,
                    "high": high,
                    "covers_truth": low <= tau <= high,
                    "rejects_zero": low > 0 or high < 0,
                    "ineligible_pooled_estimate": pooled["mean_difference"],
                    "ineligible_pooled_standard_error": pooled["standard_error"],
                    "ineligible_pooled_covers_unit_truth": plow <= tau <= phigh,
                }
            )
    draws = pd.DataFrame(records)
    draws.to_csv(output / "calibration-draws.csv", index=False)
    summaries = []
    for tau, part in draws.groupby("tau", sort=True):
        n = len(part)
        bias = float(part.estimate.mean() - tau)
        coverage = float(part.covers_truth.mean())
        rejects = float(part.rejects_zero.mean())
        lo, hi = cfg["calibration_coverage_limits"]
        criteria = {
            "absolute_bias": abs(bias) <= cfg["calibration_absolute_bias_limit"],
            "coverage": lo <= coverage <= hi,
            "null_rejection": rejects <= cfg["null_rejection_limit"] if tau == 0 else None,
        }
        summaries.append(
            {
                "tau": float(tau),
                "draws": n,
                "bias": bias,
                "bias_mc_standard_error": float(part.estimate.std(ddof=1) / math.sqrt(n)),
                "coverage": coverage,
                "coverage_mc_standard_error": math.sqrt(coverage * (1 - coverage) / n),
                "rejects_zero_rate": rejects,
                "ineligible_pooled_bias": float(part.ineligible_pooled_estimate.mean() - tau),
                "ineligible_pooled_coverage": float(
                    part.ineligible_pooled_covers_unit_truth.mean()
                ),
                "mean_unit_standard_error": float(part.standard_error.mean()),
                "mean_ineligible_pooled_standard_error": float(
                    part.ineligible_pooled_standard_error.mean()
                ),
                "criteria": criteria,
                "passed": all(v is not False for v in criteria.values()),
            }
        )
    result = {
        "status": "passed" if all(s["passed"] for s in summaries) else "failed",
        "scope": "Calibration for this declared DGP, not universal estimator validity",
        "seed_rule": "numpy.random.SeedSequence([simulation_seed, tau_index, draw_index])",
        "limits": {
            k: cfg[k]
            for k in [
                "calibration_absolute_bias_limit",
                "calibration_coverage_limits",
                "null_rejection_limit",
            ]
        },
        "summaries": summaries,
        "uncertainty": "Monte Carlo standard errors describe the finite simulation; empirical coverage is not exact coverage.",
    }
    write_json(output / "calibration.json", result)
    return result


def run(output):
    output.mkdir()
    cfg = contract()["paired"]
    development = generate(cfg["development_seed"], cfg["development_units"], cfg["tau"])
    evaluation = generate(cfg["evaluation_seed"], cfg["evaluation_units"], cfg["tau"])
    audits = {}
    for label, raw in [("development", development), ("evaluation", evaluation)]:
        raw.to_csv(output / f"{label}-raw.csv", index=False)
        audits[label] = audit_table(raw, unit="observation_id", group="unit_id")
        if audits[label]["status"] != "completed":
            raise ValueError(f"{label} input audit failed")
        aggregate(raw).to_csv(output / f"{label}-unit-means.csv", index=False)
    write_json(output / "audit.json", audits)
    write_json(
        output / "seeds-and-units.json",
        {
            "development": {
                "seed": cfg["development_seed"],
                "unit_ids": development.unit_id.unique().tolist(),
            },
            "evaluation": {
                "seed": cfg["evaluation_seed"],
                "unit_ids": evaluation.unit_id.unique().tolist(),
            },
            "identity_scope": "Unit IDs are local to each independently generated dataset; dataset label plus ID identifies a unit",
            "evaluation_boundary": "Fresh draw under a fixed design, not an access-isolated or preregistered study",
        },
    )
    first = development[development.replicate_id == 0].copy()
    initial = estimate(first)
    adapted = estimate(aggregate(development))
    rejection = expect_rejection(lambda: estimate(development))
    means = aggregate(evaluation)
    main = estimate(means)
    pooled = estimate(evaluation, unit="observation_id")
    # Replicate every observation equally within each unit: extra rows add no information.
    duplicated = pd.concat(
        [
            evaluation.assign(
                replicate_id=evaluation.replicate_id + 8 * k,
                observation_id=evaluation.observation_id + f"-copy{k}",
            )
            for k in range(3)
        ],
        ignore_index=True,
    )
    invariant = estimate(aggregate(duplicated))
    assert_close(invariant["mean_difference"], main["mean_difference"], 1e-12)
    assert_close(invariant["standard_error"], main["standard_error"], 1e-12)
    checks = {
        "repeated_units_rejected": rejection,
        "threefold_copy_replication_invariance": {
            "passed": True,
            "original_rows": len(evaluation),
            "copied_rows": len(duplicated),
            "unit_mean_estimate": main["mean_difference"],
            "unit_standard_error": main["standard_error"],
        },
        "duplicate_observation_rejection": expect_rejection(
            lambda: aggregate(pd.concat([evaluation, evaluation.iloc[[0]]]))
        ),
        "missing_observation_rejection": expect_rejection(
            lambda: aggregate(evaluation.assign(before=np.nan))
        ),
    }
    write_json(output / "adapter-checks.json", checks)
    counterexample = {
        "status": "scientifically_ineligible_for_unit_estimand",
        "core_result": pooled,
        "why": "Unique observation IDs conceal clustering. Informative repeat counts weight high-effect units more heavily, and repeated rows are dependent.",
        "target": "E[n_i * (tau + v_i)] / E[n_i] in the large-sample limit",
        "population_bias_for_unit_target": 6 / (5 * math.sqrt(2 * math.pi)),
        "caveat": "This population ratio is not the exact finite-sample expectation of the ratio estimator.",
        "structural_boundary": "The tool cannot infer independence or intended weights from an arbitrary unique identifier.",
    }
    write_json(output / "harmful-adaptation.json", counterexample)
    calibrated = calibration(cfg, output)
    low, high = main["interval"]
    answer = (
        "minimum_effect_supported_under_this_dgp"
        if low > cfg["minimum_effect"]
        else "minimum_effect_not_supported_under_this_dgp"
        if high < cfg["minimum_effect"]
        else "minimum_effect_unresolved"
    )
    if calibrated["status"] != "passed":
        answer = "calibration_failed_inference_withheld"
    result = {
        "question": cfg["question"],
        "status": "completed" if calibrated["status"] == "passed" else "validation_failed",
        "scope": "Controlled simulation; no empirical treatment, persona or welfare claim",
        "population_truth": cfg["tau"],
        "minimum_effect": cfg["minimum_effect"],
        "finite_evaluation_latent_mean": float(
            evaluation.groupby("unit_id").latent_effect.first().mean()
        ),
        "development_initial_first_repeat": initial,
        "development_adapted_unit_means": adapted,
        "evaluation_unit_means": main,
        "answer": answer,
        "calibration": calibrated,
        "limitations": [
            "Unit-level t inference is approximate for this non-normal mixture",
            "B0 and B1 share development units; their contrast is not an independent replication",
            "The repeated-count rule is deliberately informative",
            "Calibration uses the known DGP, not evidence that real-world units are independent",
        ],
    }
    write_json(output / "results.json", result)
    write_json(
        output / "adaptations.json",
        [
            {
                "revision": "B0",
                "capability": "One repeat per independent development unit",
                "estimate": initial["mean_difference"],
            },
            {
                "revision": "B1",
                "capability": "Audit repeat keys and aggregate within-unit means before inference",
                "reason": "Repeated measurements require preserving independent units and equal unit weighting",
                "estimate": adapted["mean_difference"],
            },
            {
                "revision": "B-bad",
                "capability": "Relabel and pool repeated observations",
                "decision": "scientifically_ineligible",
                "receipt": "harmful-adaptation.json",
            },
            {
                "revision": "B2",
                "capability": "Fixed adapter on fresh independent units and frozen calibration draws",
                "decision": answer,
                "scientific_revision_boundary": "Changing the generator, minimum effect or seeds after these results requires a new exploratory revision",
            },
        ],
    )
    lines = [
        "# Paired improvement with informative repeat counts",
        "",
        "Controlled simulation with known population mean improvement 2.0; no empirical intervention conclusion.",
        "",
        f"On {len(means)} fresh independent units, mean improvement was {main['mean_difference']:.4f}, with approximate 95% interval [{low:.4f}, {high:.4f}]. The stipulated minimum is {cfg['minimum_effect']:.1f}. Outcome: **{answer}**.",
        "",
        f"Pooling {len(evaluation)} repeated rows instead gave {pooled['mean_difference']:.4f}. That number targets a different weighted population and its row-level interval treats dependent rows as independent. The theoretical large-sample weighting bias is +{counterexample['population_bias_for_unit_target']:.4f}.",
        "",
        "Across the fixed calibration draws:",
        "",
    ]
    for s in calibrated["summaries"]:
        lines.append(
            f"- Truth {s['tau']:.1f}, {s['draws']} draws: unit bias {s['bias']:+.4f} (Monte Carlo SE {s['bias_mc_standard_error']:.4f}), interval coverage {s['coverage']:.3f}; pooled bias {s['ineligible_pooled_bias']:+.4f}, pooled coverage {s['ineligible_pooled_coverage']:.3f}."
        )
    lines += [
        "",
        f"Calibration status: **{calibrated['status']}** against the frozen limits. Duplicating existing repeats left the unit estimate and uncertainty unchanged. Raw duplicate units were rejected; relabeling them as distinct rows remains a scientific failure that an ID check alone cannot detect.",
        "",
    ]
    (output / "FINDINGS.md").write_text("\n".join(lines))
    return {
        "answer": answer,
        "status": result["status"],
        "mean_difference": main["mean_difference"],
        "interval": main["interval"],
        "calibration": calibrated["status"],
    }
