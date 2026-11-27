-------------------------- MODULE RunAdmission --------------------------
EXTENDS Naturals, FiniteSets

CONSTANTS Actors, Runs, BadAdmission, BadReceipt, BadTerminal
VARIABLES phase, chosen, eligible, owner, started, cancelled,
          outcome, terminal, recorded, receipt, published

vars == <<phase, chosen, eligible, owner, started, cancelled,
          outcome, terminal, recorded, receipt, published>>
None == "none"
Outcomes == {"complete", "failed", "cancelled"}
Phases == {"unused", "reserved", "running", "exited", "receipted",
           "published", "publication-failed", "rejected"}

Init ==
  /\ phase = [a \in Actors |-> "unused"]
  /\ chosen = [a \in Actors |-> None]
  /\ eligible = [a \in Actors |-> FALSE]
  /\ owner = [r \in Runs |-> None]
  /\ started = {}
  /\ cancelled = [a \in Actors |-> FALSE]
  /\ outcome = [a \in Actors |-> None]
  /\ terminal = [r \in Runs |-> None]
  /\ recorded = [r \in Runs |-> "planned"]
  /\ receipt = [r \in Runs |-> None]
  /\ published = {}

Attempt(a, r, valid) ==
  /\ phase[a] = "unused"
  /\ chosen' = [chosen EXCEPT ![a] = r]
  /\ eligible' = [eligible EXCEPT ![a] = valid]
  /\ IF (valid /\ owner[r] = None) \/ BadAdmission
        THEN /\ owner' = [owner EXCEPT ![r] = a]
             /\ phase' = [phase EXCEPT ![a] = "reserved"]
        ELSE /\ UNCHANGED owner
             /\ phase' = [phase EXCEPT ![a] = "rejected"]
  /\ UNCHANGED <<started, cancelled, outcome, terminal, recorded, receipt, published>>

Launch(a) ==
  /\ phase[a] = "reserved"
  /\ phase' = [phase EXCEPT ![a] = "running"]
  /\ started' = started \cup {a}
  /\ recorded' = [recorded EXCEPT ![chosen[a]] = "running"]
  /\ UNCHANGED <<chosen, eligible, owner, cancelled, outcome, terminal, receipt, published>>

Cancel(a) ==
  /\ phase[a] = "running"
  /\ ~cancelled[a]
  /\ cancelled' = [cancelled EXCEPT ![a] = TRUE]
  /\ UNCHANGED <<phase, chosen, eligible, owner, started, outcome,
                 terminal, recorded, receipt, published>>

Exit(a, result) ==
  LET actual == IF cancelled[a] THEN "cancelled" ELSE result IN
  /\ phase[a] = "running"
  /\ phase' = [phase EXCEPT ![a] = "exited"]
  /\ outcome' = [outcome EXCEPT ![a] = actual]
  /\ terminal' = [terminal EXCEPT ![chosen[a]] = actual]
  /\ recorded' = [recorded EXCEPT ![chosen[a]] = actual]
  /\ UNCHANGED <<chosen, eligible, owner, started, cancelled, receipt, published>>

WriteReceipt(a) ==
  /\ phase[a] = "exited"
  /\ phase' = [phase EXCEPT ![a] = "receipted"]
  /\ receipt' = [receipt EXCEPT ![chosen[a]] =
       IF BadReceipt THEN (IF outcome[a] = "complete" THEN "failed" ELSE "complete")
                     ELSE outcome[a]]
  /\ UNCHANGED <<chosen, eligible, owner, started, cancelled, outcome, terminal, recorded, published>>

Publish(a) ==
  /\ phase[a] = "receipted"
  /\ phase' = [phase EXCEPT ![a] = "published"]
  /\ published' = published \cup {chosen[a]}
  /\ UNCHANGED <<chosen, eligible, owner, started, cancelled, outcome, terminal, recorded, receipt>>

PublicationFailure(a) ==
  /\ phase[a] \in {"exited", "receipted"}
  /\ phase' = [phase EXCEPT ![a] = "publication-failed"]
  /\ UNCHANGED <<chosen, eligible, owner, started, cancelled, outcome, terminal, recorded, receipt, published>>

Reopen(a) ==
  /\ BadTerminal
  /\ phase[a] = "exited"
  /\ phase' = [phase EXCEPT ![a] = "running"]
  /\ recorded' = [recorded EXCEPT ![chosen[a]] = "running"]
  /\ UNCHANGED <<chosen, eligible, owner, started, cancelled, outcome, terminal, receipt, published>>

Finished == \A a \in Actors : phase[a] \in {"published", "publication-failed", "rejected"}
Next ==
  \/ \E a \in Actors, r \in Runs, valid \in BOOLEAN : Attempt(a, r, valid)
  \/ \E a \in Actors : Launch(a) \/ Cancel(a) \/ WriteReceipt(a) \/ Publish(a)
                         \/ PublicationFailure(a) \/ Reopen(a)
  \/ \E a \in Actors, result \in {"complete", "failed"} : Exit(a, result)
  \/ (Finished /\ UNCHANGED vars)

TypeOK ==
  /\ phase \in [Actors -> Phases]
  /\ chosen \in [Actors -> Runs \cup {None}]
  /\ eligible \in [Actors -> BOOLEAN]
  /\ owner \in [Runs -> Actors \cup {None}]
  /\ started \subseteq Actors
  /\ cancelled \in [Actors -> BOOLEAN]
  /\ outcome \in [Actors -> Outcomes \cup {None}]
  /\ terminal \in [Runs -> Outcomes \cup {None}]
  /\ recorded \in [Runs -> Outcomes \cup {"planned", "running"}]
  /\ receipt \in [Runs -> Outcomes \cup {None}]
  /\ published \subseteq Runs
NoInvalidStart == \A a \in started : eligible[a]
ReservationMatches == \A a \in Actors :
  phase[a] \notin {"unused", "rejected"} => owner[chosen[a]] = a
NoTerminalReopen == \A r \in Runs : terminal[r] # None => recorded[r] = terminal[r]
ReceiptsMatch == \A r \in Runs : receipt[r] # None => receipt[r] = terminal[r]
PublishedHasReceipt == \A r \in published :
  /\ receipt[r] \in Outcomes
  /\ receipt[r] = terminal[r]
  /\ phase[owner[r]] = "published"
NoPublishedReceipt == published = {}
Spec == Init /\ [][Next]_vars
=============================================================================
