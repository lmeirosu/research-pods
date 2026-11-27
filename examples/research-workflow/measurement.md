# Authored arithmetic demonstration

This packet is authored teaching material. All values, decision criteria and
outcomes are exposed. It is not an observed study, independent peer review,
replication or comparison of collaboration methods. No model or external data is used.

## Workflow quantity

Four supplied units belong to two fixed contexts: `reference` and `target`. Each
has truth, baseline prediction and candidate prediction. Within each context,
weight the two units equally. Compute baseline and candidate mean absolute error
(MAE), then benefit = baseline MAE − candidate MAE. The authored suitability rule
requires benefit at least 2 in **both** contexts. This is a finite-table criterion,
not an estimated population effect or a universal acceptance threshold.

Expected values, fixed before implementing these scripts: reference MAEs 4 and 1,
benefit 3; target MAEs 4 and 3.5, benefit 0.5. The criterion fails. The reference
result cannot establish suitability in the target context. A useful next question
is what task requirement or candidate change addresses the target error; these
four authored rows do not identify a causal mechanism. No intervals are justified.

Require exactly the two named contexts, at least two unique units per context,
finite numeric values, no boolean-as-number and no missing fields or rows silently
removed. A duplicate ID is not another unit. The result carries its input hash.

## Handoff quantity

Given errors `[3,-4]`, MAE is 3.5. The seeded wrong quantity `abs(mean(error))`
is 0.5. The separate checker must reject that initial output even if its label is
changed to say MAE. Correction selects `mean(abs(error))`. Dividing the sum 7 by
`n−1` gives 7 and is an authored harmful challenge, not an appropriate correction.
The prescribed source amendment `[1,-2]` gives MAE 1.5; it is new synthetic input,
not newly discovered evidence. Preserve all three outputs and failed check.

## Contributions and closure

The explanatory note is written by the fixture author. There is **no supplied
peer response**. Its state stays pending in every proposed work snapshot, including
an amendment. Numeric passage does not satisfy that dependency. These standalone
scripts execute task/check processes only; actual pod registration, harness
revisions and snapshot publication must be exercised by the existing framework
integration. They are not simulated by this packet.
