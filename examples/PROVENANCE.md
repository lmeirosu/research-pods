# Example provenance

All inputs here are either authored for teaching or retained public data with its
notices. Expected values are exposed before execution. Nothing here derives from
a private study, a conversation transcript or a received peer message, and no
example inherits the conclusions or reviewers of earlier work.

| Example | Inputs | Origin |
| --- | --- | --- |
| Research workflow | Four rows, the two-context criterion, two proposals, a local reading source | Authored; [measurement](research-workflow/measurement.md) states the expected values |
| Scientific framing | Three source packets, proposals, worked resolutions, a waiting-time table | Authored synthetic cases |
| Consequential handoff | Sources S1 and S2, the seeded candidate, the `n−1` challenge, the explanation | Authored and prescribed; S2 is synthetic, not discovered |
| Harness impact | Four tiny record sets and their interpretations | Authored |
| Numerical inquiries, controlled | Two latent histories and a finite noise law | Authored model conditions in the [measurement contract](live-inquiries/MEASUREMENT.md) |
| Numerical inquiries, public | The palmerpenguins table, frozen at a pinned commit | CC0 public data; source, licence, attribution, units and limits in [SOURCES.md](live-inquiries/SOURCES.md) and [data/](live-inquiries/data/PROVENANCE.json) |
| Scientific tasks | scikit-learn's bundled diabetes data and a seeded generator | Loaded from the installed package (see the [science README](science/README.md)); the scikit-learn licence is kept in [SCIKIT-LEARN-LICENSE.txt](science/SCIKIT-LEARN-LICENSE.txt) |

Separate checkers are authored against the same exposed contracts. They catch
arithmetic, denominator, eligibility and pinning errors; they are not independent
scientific review. A recorded reading, consequence or explanation is an authored
scenario. Runtime receipts, output hashes and snapshots belong to each new run
and are never supplied in advance as if a run had already happened.

[SOURCES.json](SOURCES.json) pins the authored inputs and retained public files;
`tests/test_examples.py` checks those pins. When an authored input changes
deliberately, update only its current hash.

Earlier study extracts, recorded session notes and saved run outputs that once
lived in this directory are not part of the
[Research Pods repository](https://github.com/lmeirosu/research-pods). Maintainers
preserve the original bytes separately; current examples neither read nor modify them.
