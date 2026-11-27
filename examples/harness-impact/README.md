# Four bounded harness-impact probes

These authored examples use the actual harness create, revise, check, run and
impact-record APIs. They illustrate how an operationally successful change can
leave scientific reuse unsupported. They do not discover code semantics, grade
research quality, demonstrate autonomous adaptation or establish a collaboration
benefit. Contributors know the constructed examples and their expected answers.

Run from the full checkout with Python 3.10+ and the standard library:

```sh
python3 examples/harness-impact/run.py --author "Your name" --output /absolute/path/to/new-impact-probes
```

Choose a new output directory outside the checkout, or a new subdirectory beneath
its reserved `.verification/` directory. Release verification uses the latter.
The `.verification` root itself, other checkout paths and existing output
directories are rejected. Use canonical paths without symlinks or `..` components.
Generated evidence is excluded from the example's implementation pin set.
No network acquisition,
scientific package installation or paid model calls are used. Existing evidence
is never overwritten; a failed attempt retains its failure and partial receipts.
The example creates four headless local pods. Computations and checks run through
the existing tracked harness runner. This script supplies task-specific inputs
and authored interpretations; it is not a separate execution engine.

| Probe | Frozen expectation | Scientific interpretation |
|---|---|---|
| Formatting | Equal-unit result 2 before and after; different JSON whitespace, equal parsed fields | A named contributor supports preservation only of the checked descriptive contrast. No assessment selected still means unassessed reuse. |
| Code-only weighting | A has two zeros, B six fours: equal-unit mean 2 becomes pooled mean 3; unchanged declared estimand; weak finite-value checks pass | The code change is visible but cannot support the old equal-unit claim. Reuse remains unassessed. A new target would require an explicit scientific revision. |
| Weakened check | Computed 3 versus independently expected 2: tolerance 0.1 fails and blocks the task; tolerance 1.0 passes and permits execution | The old failure remains; the new pass lost protection against the known mismatch. Scientific reuse remains unassessed. |
| Target exposure | Fixed predictions [5,5] versus targets [0,10] give MAE 5. Reading targets to build an ID lookup gives MAE 0 on those same IDs | The later score is development reuse. All reported exposure remains visible after an empty follow-up record supersedes the earlier judgment. |

The values are exact descriptions of tiny supplied records, not population
estimates. The tolerance change is deliberately insufficient; legitimate test
repairs remain possible with a separate basis. Harmless formatting here does not
include rounding, changed row membership or altered downstream parsing.

In the exposure case, authors know the targets from the outset. The initial task
writes predictions before its own target parse, then the example controller
actually reads targets to construct the next predictor. Those ordered access
receipts demonstrate the prescribed sequence, not genuine blindness. The local
framework also copies declared files before execution. Nothing enforces secrecy
from the same user. Authored prior exposure has unknown observation time; actual
program read events receive timestamps. Neither a new run ID nor an empty later
event list restores an untouched-evaluation claim.

Inspect each case's `summary.json`, `saved-diff.json` where present,
`review-request.json`, selected/unselected views and
`pod/runs/*/harness-receipt.json`. The receipt contains a separately attributed
impact section; operational status does not become scientific acceptance.
The original manifest, check failures and outputs are checked for preservation.
`provenance.json` pins the implementation used; `failure.json` retains incomplete
attempts. Source changes during execution invalidate the completed-probe claim
and require a new output directory after the source is stable.

Named reuse judgments in this example are supplied by its author, using visible
calculations and limits. Passing the narrow executable assertions verifies these
observed workflow boundaries; it cannot validate the reasoning of arbitrary future
assessments. Unknown exposure remains unknown, and external enforcement would need
its own mechanism and evidence. See the [harness guide](../../docs/harness.md) for
the general construction and interface boundaries.
