# Optional scientific tools

*Reference. For choosing task-local tools and environments, see the
[user guide](user-guide.md#7-customise-a-pod).*

These three adapters compute narrow quantities with established libraries. The
task owns the scientific design, assumptions and interpretation. Core coordination
runs without the scientific dependencies, on Python 3.10+. A successful tool call
is not scientific acceptance.

## Set up the tested environment

From a source checkout, create a separate Python 3.12 environment and install the
exact transitive recipe that the science checks were run against:

```sh
python3.12 -m venv /absolute/workspace/environments/pods-science
. /absolute/workspace/environments/pods-science/bin/activate
python -m pip install -r environments/science/requirements.txt
python -m pip install .
python tools/verify_science.py --output /absolute/workspace/evidence/science-01
```

`verify_science.py` refuses to run when an installed version differs from the
recipe. Installing with the extra, from PyPI
(`pip install 'research-pods[science]==VERSION'`) or from a wheel
(`pip install '/absolute/downloads/research_pods-VERSION-py3-none-any.whl[science]'`),
pins only the four direct libraries (NumPy, pandas, SciPy, scikit-learn) to the
same versions; pip then resolves their dependencies, which are not the tested set. The editable examples in
[examples/science](../examples/science/README.md) need a source checkout.

## Audit a table

`audit_table(frame, unit=..., split=None, group=None)` reports structure,
missingness, nonfinite numeric values, duplicate/missing identifiers and declared
cross-split reuse. It never repairs or silently drops rows.

Name a unique row identifier. For repeated measurements, identify the independent
entity separately as `group`; distinct row labels do not establish independence.
A split column contains explicit, nonmissing role labels. Missing split semantics
leave leakage unassessed. Repeated group members within one role can be valid;
the same independent group in different roles is an overlap problem. A clean
overlap check does not establish temporal availability or absence of target-derived features.

Keep hand-counted duplicate/missing/group cases and a nonmutation check. Inspect
the actual audit diagnostics before deciding whether a task may continue.

## Estimate a paired difference

`paired_effect(frame, unit=..., before=..., after=..., confidence=.95)` requires
one wide row per independent paired unit, at least two complete finite pairs and
unique, nonmissing units. Define `d = after - before`. It reports the mean difference,
standard error `sd(d)/sqrt(n)`, a two-sided t interval and p-value with `n-1` degrees
of freedom, conditional on the task's assumptions.

Missing or duplicated pairs fail instead of being dropped. Degenerate or nonfinite
difference variance leaves only the descriptive contrast, with uncertainty
not-assessed. Arithmetic overflow must not produce a finite-looking success.
Assignment, independence, exchangeability and the approximation for differences
require scientific justification; the estimate alone does not identify causation.

Differences `[1,2,3,4]` have mean 2.5 and standard error `sqrt(5/12)`. Reversing the
conditions reverses the effect and interval; reordering rows changes neither.
Duplicating a unit is an invalid input, not another independent observation.
Aggregate justified repeated observations at the independent-unit level upstream.

## Fit a prespecified predictive baseline

`predictive_baseline(train, test, features=..., target=..., unit=..., group=None,
alpha=1.0)` compares numeric Ridge regression to a training-mean baseline. The
caller supplies the split and features. Training-median imputation and scaling
are fitted on training rows only. No automatic search, feature selection or
evaluation split is performed.

Reject overlapping unit/group identifiers, missing IDs/targets, role collisions,
infinite values and all-missing training features. Missing predictor values use
the declared training imputation. Outputs include predictions, MAE/RMSE/descriptive
R-squared, fit preprocessing values, library versions and recorded warnings.
Degenerate evaluation targets leave R-squared unavailable. Changing evaluation
labels must change scores, not predictions or fitted preprocessing.

The caller can access evaluation labels; the API does not isolate a holdout from
agents with filesystem access. Distinct IDs do not rule out temporal/proxy leakage.
Metrics omit training/selection uncertainty and do not establish clinical or
practical adequacy. Inspect warnings and independently check affected calculations.

## Files and examples

For a local CSV:

```sh
research-pods science paired /absolute/project/pairs.csv \
  --unit unit --before before --after after --output /absolute/project/new-result.json
```

Use a new output path. The CSV adapter records source identity, preserves numeric-
looking identifiers and rejects duplicate headers; its byte/row limits are explicit.
It does not silently truncate a larger scientific dataset.

The controlled smoothing example uses exact finite conditional moments, not paired
t inference. The penguin example describes the same eligible recorded rows under
pooled/within-species models, retaining source units, CC0 notice and selection/
identity caveats. Lower training residuals alone do not choose a practical model.
The optional paired-generator and prediction examples have their own measurement,
split and independent checks. No example establishes comparative research benefit.

For a new tool, specify inputs, quantity, invalid cases, known answer and meaningful
negative control before dependent claims. Keep it task-local unless a reusable
contract and verification justify adding another supported default.

## Ad hoc extension catalogue

These tools are established options, not installed or admitted defaults. Select
only what the pod needs. A successful import is not method validation.

| Need | Proven tools and primary reference | Minimum task check | Common misuse |
|---|---|---|---|
| Larger tabular/SQL data | [DuckDB](https://duckdb.org/docs/stable/data/overview), [Polars](https://docs.pola.rs/) | Row/group counts and joins against a small independent fixture; check scan limits | Many-to-many joins silently multiply units |
| Declarative data contracts | [Pandera](https://pandera.readthedocs.io/en/stable/), [Pydantic](https://docs.pydantic.dev/) | Invalid schema, nullable and domain counterexamples | Schema pass mistaken for valid study |
| Regression and clustered inference | [statsmodels](https://www.statsmodels.org/stable/) | Known coefficient/cluster fixture; design matrix and inferential unit review | Independent-row errors for repeated units |
| Randomization, resampling, power | [SciPy](https://docs.scipy.org/doc/scipy/reference/stats.html), NumPy generators | Design-respecting permutations; null calibration and known effects | Resampling wrong units or stopping when significant |
| Bayesian inference | [PyMC](https://www.pymc.io/projects/docs/en/stable/), [ArviZ](https://python.arviz.org/) | Prior/posterior predictive checks, convergence, sensitivity; absent diagnostics unknown | Good sampler diagnostics mistaken for correct model |
| Causal inference | [DoWhy](https://www.pywhy.org/dowhy/), [EconML](https://www.pywhy.org/EconML/) | Identification assumptions, overlap, negative controls and sensitivity | Regression or SHAP treated as causal identification |
| Classical ML | [scikit-learn](https://scikit-learn.org/stable/common_pitfalls.html) | Fold-local transformations; group/time split; untouched external evaluation | Tuning on the test set; target-derived predictors |
| Neural training and probing | [PyTorch](https://docs.pytorch.org/), [Transformers](https://huggingface.co/docs/transformers/) | Actual device probe, deterministic tiny test, intervention delivery and sham controls | Model loads but hook/device/intervention silently fails |
| Notebook execution | [nbclient](https://nbclient.readthedocs.io/en/latest/client.html) | Clean kernel execution and fresh output; capture dependencies | Hidden cell state or stale displayed outputs |
| Analysis and figures | [Matplotlib](https://matplotlib.org/stable/), [Seaborn](https://seaborn.pydata.org/) | Plotted counts/units/intervals compared with result table | Decoration conceals missing observations or uncertainty |
| Experiment tracking | [MLflow](https://mlflow.org/docs/latest/ml/tracking/) | Link exact data/model/code to existing run ID; verify artifact restore | Creating two inconsistent sources of truth |
| Data lineage/versioning | [DVC](https://dvc.org/doc), [DataLad](https://docs.datalad.org/) | Restore an exact small dataset and check hash/licence | Pointer file treated as preserved data |
| Scientific pipelines | [Snakemake](https://snakemake.readthedocs.io/), [Nextflow](https://www.nextflow.io/docs/latest/) | Resume only completed compatible stages; failed dependency test | Workflow success mistaken for scientifically valid outputs |
| Remote/GPU execution | [Modal](https://modal.com/docs), institution Slurm/cloud containers | Tiny real job, cost cap, stop/recovery, artifact return | Machine availability treated as budget or access authorization |

## Admission recipe for a new task tool

1. **Research:** inspect the method's primary source, library documentation and
   relevant implementation. State what problem it solves and its assumptions.
2. **Plan/design:** fix input roles, outputs, units, expected failure modes and the
   decision the result will change. Distinguish exploratory from confirmatory work.
3. **Implement:** use the established library in a small adapter or project script.
   Keep novel scientific logic visible; pin sources and environment in the harness.
4. **Test:** define known-answer, null/negative and adversarial cases before running
   the study. Test leakage, missingness and dependent-unit behavior where applicable.
5. **Validate on a task:** execute the real pipeline and interpret the result. An
   unchanged design, a narrower claim, an inconclusive estimate or a hold can be
   the adequate outcome; no adaptation is required. Where a tempting shortcut
   exists, show the control that rejects it.
6. **Review/admit:** link the evidence and limits. Only then make the tool a default
   for that supported scope. Expansion of scope needs new evidence.

A task-specific candidate can be used in bounded exploration with its open checks
visible. It must not acquire an established status by being copied into a folder.
A default tool's use in a different design still needs task-specific validation.


Keep cleaning in a versioned task script: immutable raw input, derived output,
row/unit counts and explicit exclusions. Fit preprocessing inside each training
fold. A task-local candidate can support bounded exploration with open checks;
copying it into a folder does not establish a reusable default.
