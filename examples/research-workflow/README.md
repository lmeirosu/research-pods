# Authored research workflow

Four exposed rows compare baseline and candidate mean absolute error (MAE) in two
contexts. The reference benefit is 3 and the target benefit is 0.5. The fixed
requirement of at least 2 in each context therefore fails. Read
[measurement.md](measurement.md) and [workflow-input.json](workflow-input.json).
These are authored teaching inputs, not observations from a study.

From the checkout:

```sh
python3 examples/replay.py workflow
python3 tools/verify_research.py --output /absolute/path/to/new-report.json
```

The first command runs the calculation and a separate exact arithmetic checker.
The second uses actual tracked processes, registered output and receipt pins,
question ancestry, an attributed automated audit, scoped memories and an authored
reading-to-decision example. It preserves evidence beside the report. Add
`--browser` to check desktop and mobile presentation; it needs the dashboard's
development dependencies, and `CHROME_PATH` selects an installed Chrome.

`analyze.py` and `check.py` were authored separately; the checker does not import
the candidate. Their shared exposed contract supplies no evidence of independent
scientific judgment. The arithmetic audit reads four pinned inputs and the existing
lineage API checks the canonical registered process receipt. Later source drift
remains visible without changing earlier records.

[reading-source.md](reading-source.md) is local teaching text. Its recorded access,
starting position and consequence are explicitly authored scenarios. No received
peer response, population inference, practical adequacy or scientific acceptance
is claimed. Failed criteria remain failed; choosing a next question starts no run.
