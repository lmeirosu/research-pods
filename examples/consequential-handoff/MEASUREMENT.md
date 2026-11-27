# Consequential handoff: finite-record MAE

For the two supplied prediction/target pairs, calculate
`sum(abs(prediction - target)) / number_of_pairs`. Compare with the stipulated
threshold 2: at most 2 meets the teaching criterion; greater than 2 does not.
The unit is one recorded pair; there is no population or causal inference.
Reject empty, unequal-length or nonfinite input; no exclusion or imputation.

The initial implementation deliberately computes absolute mean signed error.
Its residuals are -3 and 4, so it reports 0.5. The defined MAE is 3.5. A weak
structural preflight lets the seeded computation run; its operational pass is not
scientific acceptance. The known-answer check must fail on the seeded code and
both the initial result and that failure must be preserved. Dividing by `n−1`
gives 7: a different quantity, not a correction, and the same check must reject it.

All data, the error and the adverse controls are authored teaching material.
The correction follows the authored explanation; no live objection, response or
late contribution is implied. A peer response, if one is supplied later, must
address the corrected code, the affected claim or an explicit hold;
acknowledgment alone does not resolve it. Until then the peer dependency stays
pending. Later source versions require distinct identities and their own computation.
