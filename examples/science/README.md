# Two measured scientific tasks

These task adapters use the optional scientific core for distinct questions:
retrospective progression prediction in the bundled diabetes dataset, and
independent-unit improvement under a controlled repeated-measurement generator.
They illustrate scientific decisions as well as known-answer checks. They make
no claim about empirical interventions, personas, welfare or clinical deployment.

`contracts.json` fixes estimands, splits, seeds, adoption rules, calibration
limits, missing-data policies and work bounds before execution. `checks.py`
checks hand-derived arithmetic and invariance properties before either task.
These checks are authored with the examples; they are not independent peer review.
No network acquisition, paid model calls, parameter search or new runtime is used.

From the checkout root, with the scientific dependencies installed:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python examples/science/run.py --task both --output /absolute/path/to/new-science-run
```

The output directory must be new; keep it outside the checkout, because outputs
of earlier runs are not bundled with the product. Failed runs preserve their evidence. The
runner pins analysis/core file hashes and library versions, checks those source
hashes again at completion, and saves data, patient IDs, folds, generator seeds,
development decisions, adaptations and findings. One numerical thread is used.
The fixed work count is 1,000 calibration draws plus the two small analyses;
elapsed time and output size are checked after each task. This is not a sandbox,
an access-control system or a hard execution timeout. A surrounding Research Pods
runner/harness can record these invocations without changing their scientific scope.
Use `--checks-only` to write a separate measurement-check receipt without running
either research task. `--task diabetes` and `--task paired` run them individually.

For actual versioned harnesses, `harness_stage.py` exposes separate executable
stages over a saved run's development data. It requires `--task`, `--stage`,
`--run EXISTING_RUN` and `--output NEWDIR`. Diabetes stages are `initial` (BMI)
and `expanded` (all ten features). Paired stages are `initial` (raw repeats;
expected nonzero exit and a failed independent-unit check) and `aggregated`
(within-unit means; the repaired adapter). Each saves inputs, source pins and a
measurement receipt. These stage replays do not consume a fresh holdout. The
surrounding framework, not this script, records actual harness revisions.

`verify_saved.py --run EXISTING_RUN --output NEWDIR` recomputes all saved diabetes
predictions using scalar Python normal equations and pivoted elimination, plus
the main paired estimate and standard error. This separately implemented
arithmetic check was added after NumPy emitted matrix-multiplication warnings in
an earlier run. It does not establish independent scientific review or explain the
warning's cause. `tools/verify_science.py` runs the science tests, both
harness-built tasks and this scalar verification into a new output directory.

Diabetes uses `load_diabetes(as_frame=True, scaled=False)` so preprocessing can
be fitted on training rows only. The 309/133 split and five development folds are
fixed. Ridge alpha 1 compares BMI alone with all ten baseline features. Adopt the
expansion only if pooled development-fold squared error improves by at least 5%;
then evaluate both fixed models and a train-mean baseline on identical held-out
patients. The paired squared-loss contrast is BMI loss minus all-feature loss.
Its t interval is approximate and conditional on these fitted models; it excludes
training and selection uncertainty. This is a planned retrospective holdout,
not an access-isolated or preregistered confirmatory evaluation. Including the
target as a predictor is rejected; disguised target proxies still require review.

The paired task asks whether mean improvement exceeds one response unit when
the known population truth is two. Positive-effect units receive more repeats.
An initial one-repeat development view is extended to aggregate all observations
within each unit, preserving equal independent-unit weight. The main evaluation
uses 80 fresh units. Calibration at truths 0 and 2 checks bias, approximate
interval coverage and null rejection against frozen limits, with Monte Carlo
uncertainty reported. Pooling repeats is retained as an explicitly ineligible
counteranalysis: it overweights high-effect units and understates uncertainty.
Duplicate IDs are rejected, but arbitrary unique IDs cannot establish independence.
Tripling existing repeats must not change the unit estimate or uncertainty.

Each task retains initial, adapted, harmful and evaluation outcomes in
`adaptations.json`. These are predeclared stages within one analysis, not evidence
of autonomous discovery or a changed harness manifest. Actual harness revisions
and their checks need their own surrounding harness receipts. Any choice changed after evaluation requires a new exploratory
revision. A failed calibration withholds the paired inference; it must not be
repaired by choosing another seed or loosening limits after seeing results.

Method references: [diabetes data and scaling](https://scikit-learn.org/1.7/modules/generated/sklearn.datasets.load_diabetes.html),
[training-only pipelines](https://scikit-learn.org/1.7/modules/generated/sklearn.pipeline.Pipeline.html),
[leakage pitfalls](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage),
[paired t inference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_rel.html),
[pandas missing-value semantics](https://pandas.pydata.org/pandas-docs/version/2.3/reference/api/pandas.DataFrame.isna.html).
