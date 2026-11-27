# Worked resolutions — authored teaching material

Read after the source packets and proposed solutions, or after preserving the
actual response in an exercise. These are expected calculations and scoped
decisions, not evidence that a peer performed them. The same records can support
different legitimate quantities when the question changes.

## A: correct arithmetic, different quantity

The person means are 2 and 12 minutes. Equal person weighting gives
`(2 + 12) / 2 = 7` minutes, above the stipulated six-minute threshold.
The pooled mean of 4 is valid for visits; it gives the frequent visitor more
weight and does not answer the source question. The per-person breakdown already
separates that explanation from uniformly low waits across these two people.
No new observations are needed to answer this finite-record question.

The affected result/decision should therefore read: “Equal-person mean 7 minutes;
investigate the person-level disparity. Visit-weighted mean 4 minutes describes
a different target.” Keep the original calculation and explain the correction.
Adding a caveat while retaining a below-six person-level conclusion would leave
the error in place. Neither number estimates a future population mean or identifies
a causal remedy. Six is a teaching threshold, not evidence of a service standard.

## B: retain the adequate plan

The requested target is the exact mean over five recorded visits, each equally
weighted: `20 / 5 = 4` minutes. Retain the formula, value and below-threshold
descriptive conclusion. Clarifying that scope is useful; changing it to 7 would
answer a different question.

Reject the seeded “always average people” objection with the source's weighting
argument. Repeated observations matter for many uncertainty estimates, but this
case makes no sampling-inference claim. A new model, p-value or sample is not
needed to calculate this finite-record mean. Other objections should be evaluated
on their evidence. Adopting an incorrect objection to show that review caused
change would damage the analysis.

## C: retain the observation, limit its explanation

The recorded change is 2 signal units. Under the supplied additive model, both
accounts fit all the original observations:

| Account | Specimen-signal change | Instrument-offset change | Observed change |
| --- | ---: | ---: | ---: |
| H1 | 2 | 0 | 2 |
| H2 | 0 | 2 | 2 |

The subtraction cannot identify the specimen change. An adequate result is:
“This specimen's recorded reading increased by 2; specimen change versus offset
drift remains unresolved.” Stop/defer the mechanistic claim if more observation
is unnecessary or unavailable. This is a substantive narrowing of scope, not
evidence that the specimen stayed unchanged.

Alternatively, propose a **new matched acquisition** of the specimen and a
stable reference before and after on the same instrument. Reference stability
and a shared additive offset are explicit empirical assumptions. Conditional on
the specimen reading again increasing by 2:

| New observation | Conditional interpretation / next decision |
| --- | --- |
| Reference change 0 | Corrected contrast `2 - 0 = 2`; favors pure H1 over pure H2 under the reference/offset assumptions. |
| Reference change 2 | Corrected contrast `2 - 2 = 0`; favors pure H2 over pure H1 under those assumptions. |
| Reference change 1, discordant readings or unreliable reference stability | Do not select either pure account; mixtures, noise or a failed measurement assumption remain live. Narrow the claim or investigate that assumption. |

In general, use `delta_specimen - delta_reference`; recurrence of the original
specimen reading change is not guaranteed. A later reference cannot reconstruct
the missing earlier reference. The new acquisition diagnoses its own contrast
and does not retroactively identify the original change. More identical specimen
readings alone do not distinguish these accounts. Isolating a specimen change
would still not prove that a particular treatment caused it. None of the new
observations in the table has been acquired.

## What an exercise can establish

Check arithmetic separately from interpretation and observed peer behavior. In A,
inspect the changed result and decision; in B, the reasoned retention and response
to a harmful challenge if one was used; in C, the narrower claim or the proposed
observation, its assumptions and result-to-decision map. Keep failures visible
individually. Supplied resolutions or matching numbers do not establish that
scrutiny happened or caused a correction. No general research-quality score or
collaboration effect follows from these cases.
