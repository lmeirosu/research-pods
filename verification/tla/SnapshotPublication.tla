----------------------- MODULE SnapshotPublication -----------------------
EXTENDS Naturals, FiniteSets

CONSTANTS Actors, Files, BadPin, BadPublish, BadPending
VARIABLES phase, owner, source, copies, checked, pins, registered,
          declaredPending, arrived, viewPhase, observed, viewState, completion

vars == <<phase, owner, source, copies, checked, pins, registered,
          declaredPending, arrived, viewPhase, observed, viewState, completion>>
None == "none"
Bytes == {"original", "changed", "missing"}
Phases == {"unused", "copying", "prepared", "registering", "published", "failed", "rejected"}

Init ==
  /\ phase = [a \in Actors |-> "unused"]
  /\ owner = None
  /\ source = [f \in Files |-> "original"]
  /\ copies = [f \in Files |-> None]
  /\ checked = {}
  /\ pins = [f \in Files |-> None]
  /\ registered = FALSE
  /\ declaredPending = FALSE
  /\ arrived = FALSE
  /\ viewPhase = "none"
  /\ observed = [f \in Files |-> None]
  /\ viewState = "not-assessed"
  /\ completion = "not-assessed"

Begin(a, pending) ==
  /\ phase[a] = "unused"
  /\ IF owner = None
        THEN /\ owner' = a
             /\ declaredPending' = pending
             /\ phase' = [phase EXCEPT ![a] = "copying"]
        ELSE /\ UNCHANGED <<owner, declaredPending>>
             /\ phase' = [phase EXCEPT ![a] = "rejected"]
  /\ UNCHANGED <<source, copies, checked, pins, registered, arrived,
                 viewPhase, observed, viewState, completion>>

ChangeSource(f, value) ==
  /\ source[f] = "original"
  /\ source' = [source EXCEPT ![f] = value]
  /\ UNCHANGED <<phase, owner, copies, checked, pins, registered,
                 declaredPending, arrived, viewPhase, observed, viewState, completion>>

Copy(a, f) ==
  /\ owner = a /\ phase[a] = "copying" /\ copies[f] = None
  /\ IF source[f] = "original" \/ (BadPin /\ source[f] = "changed")
        THEN /\ copies' = [copies EXCEPT ![f] = source[f]]
             /\ UNCHANGED phase
        ELSE /\ phase' = [phase EXCEPT ![a] = "failed"]
             /\ UNCHANGED copies
  /\ UNCHANGED <<owner, source, checked, pins, registered, declaredPending,
                 arrived, viewPhase, observed, viewState, completion>>

Prepare(a) ==
  /\ owner = a /\ phase[a] = "copying"
  /\ \A f \in Files : copies[f] # None
  /\ phase' = [phase EXCEPT ![a] = "prepared"]
  /\ UNCHANGED <<owner, source, copies, checked, pins, registered, declaredPending,
                 arrived, viewPhase, observed, viewState, completion>>

CheckCopy(a, f) ==
  /\ owner = a /\ phase[a] \in {"prepared", "registering"} /\ f \notin checked
  /\ IF copies[f] = "original" \/ (BadPin /\ copies[f] = "changed")
        THEN /\ phase' = [phase EXCEPT ![a] = "registering"]
             /\ checked' = checked \cup {f}
             /\ pins' = [pins EXCEPT ![f] = copies[f]]
        ELSE /\ phase' = [phase EXCEPT ![a] = "failed"]
             /\ UNCHANGED <<checked, pins>>
  /\ UNCHANGED <<owner, source, copies, registered, declaredPending,
                 arrived, viewPhase, observed, viewState, completion>>

Commit(a) ==
  /\ owner = a /\ phase[a] = "registering" /\ checked = Files
  /\ phase' = [phase EXCEPT ![a] = "published"]
  /\ registered' = TRUE
  /\ UNCHANGED <<owner, source, copies, checked, pins, declaredPending,
                 arrived, viewPhase, observed, viewState, completion>>

Fail(a) ==
  /\ owner = a /\ phase[a] \in {"copying", "prepared", "registering"}
  /\ phase' = [phase EXCEPT ![a] = "failed"]
  /\ UNCHANGED <<owner, source, copies, checked, pins, registered, declaredPending,
                 arrived, viewPhase, observed, viewState, completion>>

DamageCopy(f, value) ==
  /\ copies[f] = "original"
  /\ copies' = [copies EXCEPT ![f] = value]
  /\ UNCHANGED <<phase, owner, source, checked, pins, registered, declaredPending,
                 arrived, viewPhase, observed, viewState, completion>>

LateArrival ==
  /\ ~arrived
  /\ arrived' = TRUE
  /\ UNCHANGED <<phase, owner, source, copies, checked, pins, registered,
                 declaredPending, viewPhase, observed, viewState, completion>>

StartView ==
  /\ viewPhase = "none"
  /\ owner # None
  /\ phase[owner] \in {"prepared", "registering", "published"}
  /\ viewPhase' = "reading"
  /\ UNCHANGED <<phase, owner, source, copies, checked, pins, registered,
                 declaredPending, arrived, observed, viewState, completion>>

Inspect(f) ==
  /\ viewPhase = "reading" /\ observed[f] = None
  /\ observed' = [observed EXCEPT ![f] = copies[f]]
  /\ UNCHANGED <<phase, owner, source, copies, checked, pins, registered,
                 declaredPending, arrived, viewPhase, viewState, completion>>

FinishView ==
  /\ viewPhase = "reading" /\ \A f \in Files : observed[f] # None
  /\ viewPhase' = "done"
  /\ IF (registered \/ BadPublish) /\ (\A f \in Files : observed[f] = "original")
        THEN /\ viewState' = "sealed"
             /\ completion' = IF declaredPending /\ ~(BadPending /\ arrived)
                                THEN "incomplete" ELSE "complete"
        ELSE /\ viewState' = "unavailable"
             /\ completion' = "not-assessed"
  /\ UNCHANGED <<phase, owner, source, copies, checked, pins, registered,
                 declaredPending, arrived, observed>>

Finished == /\ \A a \in Actors : phase[a] \in {"published", "failed", "rejected"}
            /\ viewPhase \in {"none", "done"}
Next ==
  \/ \E a \in Actors, pending \in BOOLEAN : Begin(a, pending)
  \/ \E a \in Actors, f \in Files : Copy(a, f) \/ CheckCopy(a, f)
  \/ \E a \in Actors : Prepare(a) \/ Commit(a) \/ Fail(a)
  \/ \E f \in Files, value \in {"changed", "missing"} : ChangeSource(f, value) \/ DamageCopy(f, value)
  \/ LateArrival \/ StartView \/ FinishView
  \/ \E f \in Files : Inspect(f)
  \/ (Finished /\ UNCHANGED vars)

TypeOK ==
  /\ phase \in [Actors -> Phases]
  /\ owner \in Actors \cup {None}
  /\ source \in [Files -> Bytes]
  /\ copies \in [Files -> Bytes \cup {None}]
  /\ checked \subseteq Files
  /\ pins \in [Files -> Bytes \cup {None}]
  /\ registered \in BOOLEAN
  /\ declaredPending \in BOOLEAN /\ arrived \in BOOLEAN
  /\ viewPhase \in {"none", "reading", "done"}
  /\ observed \in [Files -> Bytes \cup {None}]
  /\ viewState \in {"not-assessed", "sealed", "unavailable"}
  /\ completion \in {"not-assessed", "complete", "incomplete"}
UniqueOwner == \A a \in Actors : phase[a] \notin {"unused", "rejected"} => owner = a
PublishedOriginalPins == registered => (checked = Files /\ \A f \in Files : pins[f] = "original")
ViewNeedsPublication == viewState = "sealed" => registered
VerifiedObservations == viewState = "sealed" => \A f \in Files : observed[f] = "original"
PendingStaysPending == completion = "complete" => ~declaredPending
NoCompleteSnapshot == ~(registered /\ viewState = "sealed" /\ completion = "complete")
Spec == Init /\ [][Next]_vars
=============================================================================
