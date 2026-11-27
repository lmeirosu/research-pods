# Runnable examples

Each example is an authored teaching fixture with exposed inputs and, where it
computes something, a real local process, a separate check and preserved
failures. None is a live collaboration, a benchmark or new scientific evidence.
A passing check is never a peer response: where a peer contribution is declared
but not supplied, it stays pending and the snapshot stays incomplete.

| Example | What it teaches | Needs | Entry point |
| --- | --- | --- | --- |
| [Research workflow](research-workflow/README.md) | A failed two-context criterion carried through receipts, pinned sources, an automated audit, scoped memory and a reading-to-decision record | Standard library | `examples/replay.py workflow`, `tools/verify_research.py` |
| [Scientific framing](scientific-framing/README.md) | Distinguishing the intended quantity from an attractive but different calculation | Hand arithmetic | Read the packets |
| [Consequential handoff](consequential-handoff/README.md) | A seeded wrong quantity, its correction, a rejected `n−1` challenge and a source amendment, with stable snapshots | Standard library | `consequential-handoff/replay.py` |
| [Harness impact](harness-impact/README.md) | Operational success that leaves scientific reuse unassessed | Standard library | `harness-impact/run.py` |
| [Numerical inquiries](live-inquiries/README.md) | Current-level error versus variance, and pooled versus species-specific descriptions of a public table | Science environment | `live-inquiries/replay.py` |
| [Scientific tasks](science/README.md) | Fixed retrospective prediction and independent-unit calibration with the optional adapters | Science environment | `science/run.py` |

The quickest check runs the workflow arithmetic and its separate exact checker:

```sh
python3 examples/replay.py workflow
```

Every other entry point writes to a new output directory, either outside the
checkout or beneath its `.verification` directory, and never overwrites earlier
evidence. See [PROVENANCE.md](PROVENANCE.md) for where each input comes from and
[SOURCES.json](SOURCES.json) for the pinned authored inputs.
