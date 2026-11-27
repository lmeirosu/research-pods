# Bounded TLA+ checks

These two specifications are checked by the actual TLC engine. They describe
admission, publication and evidence identity rules. They do **not** prove the
Python implementation, filesystem isolation, scientific correctness or research
benefit. Python, HTTP, numerical, JavaScript and installed-package checks remain
separate requirements.

## Run

Use the reviewed TLA+ tools v1.7.4 artifact and Java 21. The verifier requires jar
SHA-256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`.
This is a locally recorded acquisition pin, not a publisher-signed checksum.
Supply tools explicitly; this command downloads nothing.

```sh
python3 -m unittest discover -s verification/tla -p test_verifier.py -v
python3 verification/tla/verify.py --jar /path/to/tla2tools.jar \
  --java /path/to/java --output /new/evidence/directory
```

`TLA2TOOLS_JAR` and `TLC_JAVA` are equivalent tool defaults. The output directory
must not exist. Each case preserves its exact specification, configuration,
command, complete log and hashes. `report.json` also records Java's version and
the verifier hash. A timeout is incomplete, a tool error is failure, and previous
evidence is never reused. TLC may require permission to open its local monitoring
socket. No network acquisition or remote model-checking service is used.

The verifier uses one worker, fixed seed/fingerprint, no symmetry reduction and
explicit deadlock checks. Terminal self-loops represent intentional quiescence.
There is no fairness or liveness property: a permitted publication trace does
not establish that every attempt eventually publishes. See the official
[TLC instructions](https://docs.tlapl.us/using:tlc:start) and
[configuration reference](https://docs.tlapl.us/using:tlc:config_file).

## Run admission and terminal receipt

`RunAdmission.tla` has two actors and two run identities. Each actor makes one
admission attempt. A Boolean eligibility value abstracts valid generated IDs,
available paths and authorization; exclusive ownership abstracts the successful
registry reservation. An admitted child can complete, fail or receive a
cancellation before exit. Receipt writing and registry publication are distinct
steps, with an explicit publication-failure branch.

Checked invariants prohibit starting an ineligible attempt, shared reservation,
reopening a recorded terminal state, mismatched terminal receipts and publication
without the matching receipt. Child exit and its recorded state are one abstract
step. This assumes the implementation can observe and persist that transition;
it does not prove crash recovery, guaranteed receipt durability, signal delivery
or absence of orphan OS processes. Storage failure and process cleanup still
need actual implementation checks.

| Specification obligation | Implementation and separate checks |
| --- | --- |
| Eligibility before launch; exclusive ownership | `research_pods.pod.runner.run_process` / `tracked_process`, `Store.record(new_ids=...)`; `tests/test_runner_preflight.py` rejects long generated IDs and collisions before a real child's marker. |
| Terminal state cannot reopen | `research_pods.pod.registry.Store.record`; `tests/test_dashboard_store.py` and `verification/storage_contracts.py` exercise terminal transitions. |
| Receipt describes the observed outcome | `tracked_process`; the preflight positive control observes real exit and registered receipt. Harness lifecycle tests cover failures. The model does not hash code: the separate byte-substitution regression covers custom runner provenance. |

`BadAdmission`, `BadReceipt` and `BadTerminal` introduce specific broken
transitions. Each must produce the named invariant violation and an actual
multi-state counterexample, with TLC's invariant-violation exit code. A syntax
error or arbitrary nonzero exit does not count as detecting a mutation.

## Copied snapshot publication

`SnapshotPublication.tla` has two competing actors, one snapshot identity and
two files. Files have abstract original/changed/missing bytes. Source and copied
bytes may change or disappear between capture, pin checks, publication and view
reads. Only a registered manifest publishes a snapshot; a prepared candidate is
insufficient. A later contribution cannot alter the original pending declaration.
Each source and copy can change away from its original value at most once; this
instance permits one view, whose individual observations remain recorded.

Checked invariants enforce one owner, original registered pins, registration
before a sealed view, matching observed bytes, and retention of pending status.
Digest equality is abstracted as collision-free byte identity. Registry commit
is atomic; individual file checks and reads are not atomic together. A sealed
result refers to the bytes that its view observed, not a claim that files can
never subsequently change. A changed copy is not repaired from its source.

| Specification obligation | Implementation and separate checks |
| --- | --- |
| Original pin survives capture and registration | `research_pods.pod.closure.seal_work`, `Store.record(expected_artifact_hashes=..., create_only=True)`; closure tests inject source replacement and copy drift during registration. |
| One identity cannot be adopted twice | Exclusive snapshot directory plus create-only registry transaction; closure adversarial tests cover concurrent creators and planned/generated-ID collisions. |
| Candidate is not published evidence | `closure_view` requires the registered manifest and checks copied bytes; closure tests retain failed candidates, reject corrupt manifests and report missing copies. |
| Late work cannot silently complete an earlier snapshot | `_completion` uses the captured payload; adversarial late-contribution and amendment tests preserve the old bytes and use a new identity. |

`BadPin` accepts repinned changed bytes, `BadPublish` treats a candidate as
published, and `BadPending` converts a late arrival into completion. Each must
yield its corresponding counterexample. Amendments, paths, symlinks, size bounds,
manifest parsing, contributor attribution and actual file-descriptor behavior
are intentionally outside this finite model and retain their Python tests.

## Non-vacuity and observed scope

Each unmutated model also checks a deliberately false invariant: no publication
is reachable. Its counterexample must reach a published receipt or a registered,
sealed, complete snapshot. These witnesses prevent a model that blocks every
useful action from passing solely because nothing happens. They prove existence
of those finite paths, not progress or correctness of every omitted behavior.

The checked two-actor configurations produced 945 distinct run states and
131,634 distinct snapshot states, with empty search queues. Six mutation controls
and two reachability witnesses produced their required invariant counterexamples.
The latter deliberately stop at a witness, so their nonempty queues are expected.
No claim extends to arbitrary actor/file counts or an unbounded number of edits.

These counts are a reproducibility reference, not an acceptance threshold. A
change to either model, its bounds, implementation or mapping requires review
of what remains represented. Passing a model after weakening an invariant is
not a repair of a failing implementation.
