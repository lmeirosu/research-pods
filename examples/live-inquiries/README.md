# Two numerical inquiries

Two fixed tasks use the existing harness to connect a question, a measurement
contract, a candidate analysis, separately derived checks and a sealed snapshot.
The explanations are authored teaching material: no peer response is supplied,
so each snapshot stays `incomplete` with that response `pending`. They are not
a benchmark, a live collaboration or a comparison with solo work.

| Inquiry | Question | Data |
| --- | --- | --- |
| Controlled | When does trailing averaging help or harm estimation of a current level under a specified finite noise law? | Generated exhaustively from the [measurement contract](MEASUREMENT.md#controlled-current-level-under-steady-and-abrupt-change) |
| Public | What does a pooled mass/flipper line describe alongside species-specific summaries of the same recorded rows? | Bundled frozen CC0 table; see [SOURCES.md](SOURCES.md) |

## Run them

Use the optional scientific environment (pandas is needed for the table audit;
see the [science guide](../../docs/science.md)). From the checkout root:

```sh
python examples/live-inquiries/replay.py --output /absolute/path/to/new-inquiry-run
```

The output must be new and either outside the checkout or beneath its
`.verification` directory. For each task the replay runs `run.py prepare`, `run`
and `finalize` as separate processes, each with its own pod, logs and usage
receipt. Nothing is downloaded and no model is called. A failure returns nonzero
and keeps that attempt's logs and receipts.

Read `summary.json`, then each task's `evidence.json`, `snapshot.json`,
`pod/runs/<run>/outputs/result.json` and `postcheck.json`. The result and
snapshot hashes identify that run only.

## What the computations show

**Controlled.** The latest reading has MSE 1 in both histories. The trailing
three-reading mean has variance 1/3 in both, but its bias is −4 after the step,
so its MSE is 1/3 when steady and 49/3 at the step. The trailing-minus-latest
contrasts are −2/3 and 46/3: lower variance does not imply lower current-level
error. The 16 cases are the complete specified support, not samples, so there is
no sampling interval. No context frequencies are specified, so
`overall.status` stays `not-assessed`; an operational choice would need
representative histories, noise and a stated loss.

**Public.** 342 of 344 source rows are eligible. Rows 4 and 272 lack both target
measurements; missing sex alone excludes nothing. The literal source label is
`Adelie`, and an allowlist spelled `Adélie` would silently drop that whole group:
the checker rebuilds eligibility from the raw rows to catch exactly that. On the
same rows the pooled slope is about 49.7 g/mm, the common within-species slope
about 40.7 g/mm, and the separate species slopes about 32.8 (Adelie), 34.6
(Chinstrap) and 54.6 (Gentoo). The pooled line overpredicts Chinstrap mass by
about 216 g on average. These are descriptions of a finite table. Extra
parameters reduce training residuals mechanically, so they are not a predictive,
population, causal or practical-adequacy verdict. Range, sex, island, year,
nest selection and dependence remain rival context.

## Checks and contributions

[checks.py](checks.py) derives its expectations separately from the candidates
([controlled.py](controlled.py), [public.py](public.py)). It runs as the harness's
required check, and the `run` stage applies it again to the saved result. The
controlled checks cover complete support and weights, the current-level target
rather than a window mean, variance versus MSE and the absence of invented
intervals or pooling. The public checks rebuild eligibility from every raw row
with literal labels, reconstruct exact centered sums and every saved prediction and
residual, and keep undefined fits null. `tests/science/test_live_inquiries.py`
adds hand-derived fixtures, row-order invariance and further negative controls.

[run.py](run.py) exposes the three stages for these fixed tasks only. `finalize`
records the authored explanation as received from its declared author. Add
`--readback FILE --readback-author NAME` (both or neither) to record an actual
peer response; software records that attribution but does not verify it.
Without a response the peer slot stays pending. A passing check is never
recorded as that response. A new question needs its own task code, measurement
and checks; see the [harness guide](../../docs/harness.md).

The optional [plot.py](plot.py) draws a figure from a saved public result;
Matplotlib ([requirements-plot.txt](requirements-plot.txt)) is not a core
requirement.
