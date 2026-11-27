# First use

Install the tested wheel using the [README](../README.md). The installed runtime
must not need the source checkout or adjacent research/archive directories. A
source distribution additionally supplies editable examples and development tests.
Use a new canonical output path without symlink ancestors; preserve prior attempts.

## Record a small computation

```sh
research-pods pod init /absolute/project/mean-pod --name finite-mean --no-dashboard
research-pods dashboard run /absolute/project/mean-pod --id mean-01 \
  --goal "Calculate the arithmetic mean of 2, 4 and 6" \
  -- python -c "print((2 + 4 + 6) / 3)"
research-pods dashboard snapshot /absolute/project/mean-pod
```

This is an authored arithmetic example. Its answer is 4 in the supplied units;
there is no sampled population or uncertainty interval. Inspect the run log and
terminal receipt under `runs/mean-01/`. They establish what the process recorded,
not that an independently checked scientific measurement was performed.

Start or stop the local viewer explicitly when needed:

```sh
research-pods dashboard start /absolute/project/mean-pod
research-pods dashboard stop /absolute/project/mean-pod
```

Treat the launch URL as a local credential. Do not share it or the pod's private
runtime directory. Runner output can contain anything the task prints.

## Add a measurement and checks

For a consequential calculation, use a [task harness](harness.md). The small mean
example supplies task code, a measurement in its specification, known answers and
invalid inputs. Read the check before running: it distinguishes a correct mean
from a sum, sign error, empty list or nonfinite input. It does not establish an
empirical sampling design.

Run a new attempt after a failure. Preserve the failed receipt and state whether
the next change alters tooling, scientific meaning or authority. Do not overwrite
the first attempt or weaken its criterion merely to obtain a pass.

## Continue your own question

Write the aim, unit, intended quantity, strongest rival and next separating
observation in the pod note. Use only the sources and tools the question needs.
Register actual existing collaborators when useful; setup creates no chat or peer.
Give a consequential objection to its dependent contributor and record a substantive
response. Small synchronous work can use a note alone.

Read [scientific practice](practice.md), [records](records.md) and
[observer recovery](observer.md) when those dependencies arise. New inquiries own
their task code and measurements; a worked example driver does not accept arbitrary
research questions.
