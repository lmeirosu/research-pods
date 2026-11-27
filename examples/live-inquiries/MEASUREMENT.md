# Prospective measurement contracts

27 November 2026. These contracts precede local decision-bearing runs. The two
inquiries have separate pods and results. Analytic predictions, source metadata
and observed outcomes must remain separately identified. No result is supplied
here for the public table.

## Controlled: current level under steady and abrupt change

For latent histories `[0,0,0]` and `[0,0,6]`, enumerate the eight independent,
equally probable noise triples in `{−1,+1}³` separately. Target: the last latent
value. Estimators: last observed reading and causal mean of all three readings.
Each `(context, noise triple)` identifies one support case with weight 1/8 within
context. These 16 cases exhaust a specified finite distribution; they are not
sampled independent trajectories. No context mixture weights are specified.

Preserve inputs, target, predictions, signed errors and squared errors. Within
each context report mean signed error and mean squared error (MSE); contrast is
`mse_difference_trailing_minus_latest`: trailing-mean MSE minus latest-reading
MSE, negative when averaging helps. Prospective contrasts are −2/3 for steady
and 46/3 for step. The candidate interface and the separate checker's derivation
use this same convention.
There is no sampling confidence interval, paired-effect inference, train/test
split or filter tuning. The pandas audit checks case IDs and missingness; a
task-owned check must also establish complete support and correct weights.

Before interpreting outcomes, check both zero-noise histories and independently
derive `MSE = bias² + variance`. Latest-reading MSE is 1 in both contexts;
trailing mean has bias 0/−4 and MSE 1/3 and 49/3. Zero-noise predictions are 0/0
and 6/2 respectively. These are prospective implications of the specified model,
not observed discoveries. Prefer exact arithmetic; any floating
comparison uses absolute tolerance 1e−12. Wrong target/window, missing/duplicated
support or incorrect weights holds the interpretation. Never change the noise
or step to obtain agreement.

Opposite conditional signs justify a scoped benefit/cost statement. They do not
establish an overall benefit or choose a real operational filter without context
frequencies, noise structure and transition costs. A window-average target is a
different question. Retention, narrowing or a justified stop are valid outcomes.

## Public: recorded mass/flipper association by species

Source identity and rights: [SOURCES.md](SOURCES.md). Unit: one original CSV record,
identified by its 1-based data-row number, not an asserted unique bird. Let
`x = flipper_length_mm`, `y = body_mass_g`, `g = species`. Preserve raw bytes/order.
Before any fits, audit all columns and missingness by species. Include only usable
species and finite, numeric, positive x/y. Missing tokens are `NA` or empty fields;
unrecognized species, nonnumeric/nonfinite/nonpositive measurements are flagged
with explicit reasons. Unexpected parsing/schema failures hold interpretation.
Save every excluded row number/reason; report overlapping reasons without double
counting excluded rows. No imputation, trimming or deduplication. Missing sex,
island or year alone does not exclude a row from this primary question.

Use exactly the same eligible rows and equal row weights in three prespecified
least-squares descriptions, all with intercepts:

1. Pooled slope `sum((x−mean(x))*(y−mean(y))) / sum((x−mean(x))²)`.
2. Species intercepts with common slope
   `sum_g sum_i((x_i−mean_g(x))*(y_i−mean_g(y))) /
   sum_g sum_i((x_i−mean_g(x))²)`; intercept `mean_g(y)−slope*mean_g(x)`.
3. Separate species slopes using the pooled formula within each species and
   corresponding intercepts.

Slopes are grams per millimetre. A zero denominator means the slope is undefined,
not zero; identify empty groups and groups with fewer than two distinct x values.
No model silently receives a different subset to conceal an undefined fit.
The common within-species slope is weighted by within-group x variation, not an
equal-species mean. It does not adjust for sex, island, year or dependence.

Report eligible/group counts, x ranges, coefficients and per-species mean/RMSE
of the pooled residual `y−prediction` in grams. Preserve row-level predictions
and residuals for all estimable fits and sufficient sums for independent
reconstruction. RMSE is `sqrt(sum(residual²)/group_count)`, not a residual-degree-
of-freedom estimate. Plot the observations and lines only over observed support, with
common labelled axes; a residual view can reveal remaining structure. A line at
x=0 is not a biological interpretation of its intercept.

Separate verification uses a small hand-derived grouped fixture, sufficient-sum
reconstruction, row-order invariance and invalid/constant-x cases, implemented
apart from the candidate; neither agreement with the fitted implementation nor
the cited publication alone is a check. Float tolerance for this reconstruction:
relative 1e−10 and absolute 1e−8 in each reported quantity's units. These are
numerical tolerances, not thresholds for scientific or practical adequacy.

Different descriptions can motivate narrowing a pooled statement; similar
descriptions can justify retaining it. More parameters reduce training residuals
mechanically, so lower RSS/RMSE is not an automatic improvement verdict. No p-value,
held-out predictive claim, error-tolerance verdict or causal/species mechanism is
licensed. Range restriction, sex composition, island/year and source selection
remain rivals. With uncertain individual/nest dependence, retain finite-table
description without population intervals. Additional variables require a new
explicit question rather than automatic search.

## Bounds and evidence

Each inquiry: one CPU, five minutes computation and 20 MiB outputs total across
its bounded attempts; preserve failures and report cumulative usage. No paid
model API calls. The public table was acquired once and every run uses its frozen
local copy. Report actual commands, wall time, rows, bytes and attempts; unavailable
session/token costs remain unknown. A peer readback is recorded only when one is
actually supplied, with its author; otherwise it stays pending and the snapshot
incomplete. A passing check establishes its named scope, not scientific approval,
a peer response or a collaboration advantage.
