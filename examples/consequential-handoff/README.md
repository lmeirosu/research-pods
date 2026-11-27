# Consequential handoff and stable closure

This authored teaching case preserves a wrong calculation, a correction, a
rejected harmful challenge and a late prescribed source amendment. The error, the
challenge and the amendment are seeded and exposed before execution. No peer
exchange took place: [EXPLANATION.md](EXPLANATION.md) is fixture text, and the
one declared peer response stays pending throughout. This is not independent
discovery or evidence that collaboration improves science.

## Run it

From the checkout root, with Python 3.10+ and the standard library:

```sh
python3 examples/consequential-handoff/replay.py --output /absolute/path/to/new-handoff-run
```

Use a new external directory or a new child of the checkout's `.verification`
directory. Existing destinations, symlinks and parent traversal are rejected.
Failure returns nonzero and keeps `failure.json` and `traceback.txt` in that
attempt. The run uses the existing harness, Store and closure APIs.

| Stage | Observable consequence |
| --- | --- |
| `initial`, harness v1 | The weak structural check passes, but the separate known-answer check fails when run against the seeded candidate's exact bytes: it reports 0.5 where MAE is 3.5. |
| `corrected`, v2 | Absolute value moves inside the average. MAE is 3.5, so threshold 2 is not met. The known-answer check now passes, including the cancellation case with MAE 3. |
| `n−1` challenge | The same check runs against a variant dividing by `n−1`. It reports 7 and fails. The code keeps division by the number of pairs. |
| `incomplete-01` | The source, results, failed checks, explanation and review are copied and sealed. The peer response and the source amendment are both declared pending. |
| `amended`, v3 | Only after that capture, the prescribed targets change from `[4,3]` to `[4,7]`. MAE becomes 1.5 with the unchanged corrected code. This is a source change, not another algorithm fix. |
| `amendment-01` | A new snapshot links the amendment note. The peer response is still pending, so it is also `incomplete`. `incomplete-01` and its copies stay byte-identical. |

Inspect `summary.json`, `replay-receipt.json`, `initial-evidence.json`,
`corrected-evidence.json`, `amended-evidence.json` and the two `*-snapshot.json`
files. `pod/initial-quantity-check/` and `pod/challenge-n-minus-1/` hold the
executed known-answer checks, and `pod/closures/` holds the copied artifacts.
`replay-provenance.json` pins the example inputs and the harness, registry, runner
and closure modules; the run fails if any of them change during execution.
Scientific reuse stays unassessed in the harness receipts.

## Files

- [MEASUREMENT.md](MEASUREMENT.md) defines the finite-list quantity and threshold.
- [candidate.py](candidate.py) is the seeded wrong computation, and
  [check.py](check.py) is its deliberately weak structural preflight.
- [quantity_check.py](quantity_check.py) holds the known answers derived from the
  definition: 3.5, cancellation 3, invalid inputs and current finiteness.
- [run.py](run.py) captures only the initial negative control (`--output NEWDIR`).
- [stages.py](stages.py) provides `repair`, `capture`, `amend_data` and `finalize`,
  each taking only the attempt directory. [replay.py](replay.py) runs them in order.
- [data.json](data.json) is prescribed synthetic source S1.

To attach a real peer response, register its actual bytes and record that
contribution as received in a new amendment with its true author. Do not relabel
the explanation or a passing check as that response.

A pass establishes these arithmetic consequences, the declared contribution
states and preservation of copied bytes. It does not establish scientific
approval, real-source validity, population inference, reviewer independence or a
collaboration benefit.
