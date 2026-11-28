# Research Pods artwork

The bees are the Research Pods brand: rounded square bees working across a cluster
of hexagonal cells. The hive stands for a research project and a highlighted group
of cells for one pod. Bees offer work, inspect findings together, ask for help and
save notes to a shared notebook. Their roles in a scene are illustrative, not ranks
or a required team structure.

The poster and the two concept images are illustrations. They are not
screenshots of the viewer, not telemetry from a real pod and not evidence that any
research improved. The collaboration GIF and MP4 are different: they are an edited
recording of the actual dashboard during one real research run (see provenance
below). It shows recorded activity, not evidence that the research or a team of
sessions performed better. The text around any of these files must explain the
same idea without needing the picture.

## Files

| File | Format | Conveys | Suggested alt text |
| --- | --- | --- | --- |
| [research-pods-collaboration.gif](research-pods-collaboration.gif) | GIF, 640 × 400, 15 fps, 30 s loop | The dashboard during a real six-session Claude Code run: recorded handoffs between sessions, registered outputs, and a newly recorded decision opened and inspected. Three chronological excerpts at 3× speed. | The Research Pods dashboard during a real research run with six Claude Code sessions: the sessions exchange handoffs, register outputs and record a decision, which is then opened and inspected. |
| [research-pods-collaboration.mp4](research-pods-collaboration.mp4) | MP4 (H.264), 1440 × 900, 30 fps, 30 s, no audio | The same recording at full resolution. | Same as the GIF. |
| [research-pods-poster.png](research-pods-poster.png) | PNG, 1600 × 900 | A still frame of the original bee animation. | Bees collaborating across the hexagonal cells of one research pod. |
| [research-pods-question-to-plan.png](research-pods-question-to-plan.png) | PNG, 1600 × 900 | Design together: four bees join separately prepared measurement and checking pieces into one plan. | Four bees join complementary halves of a research plan around a shared question. |
| [research-pods-evidence-to-decision.png](research-pods-evidence-to-decision.png) | PNG, 1600 × 900 | Let evidence lead: bees inspect a mismatch, save it in the notebook and adjust the test setup. | Bees inspect an unexpected mismatch, record it and revise the test together. |

The evidence-to-decision scene shows one possible response to evidence. Continuing
or stopping can be equally appropriate; the point is that a mismatch is kept, not
silently discarded.

## Usage

- Use the GIF once as the README hero, linked to the MP4 for full resolution, with
  a caption saying it is a time-compressed excerpt of a real run. Do not autoplay
  the video; offer the poster where motion is unwanted or for print.
- Use the two concept images beside the planning and review explanations they
  illustrate, at most once each per page.
- Always give alt text describing the concept, not the pixels.
- Keep image bytes unchanged. A replacement is a new reviewed asset with a new
  hash, not an edit to these files.

## Provenance and licence

The collaboration GIF and MP4 record the Research Pods dashboard while six
registered Claude Code sessions worked on one research question. A read-only
viewer captured the screen, with real pointer clicks and no drawn cursor. Three
chronological excerpts of that single recording are joined by two 0.3 s
crossfades and sped up uniformly 3×, giving 30 s in total. Nothing was added: no
labels, arrows, overlays or invented activity. Every line, badge and panel is the
viewer's own rendering of recorded records. "Runtime active" reflects observed
runtime state, not a claim about an agent's thinking. These two files replace an
earlier bee animation and are a newly reviewed asset with new hashes.

The poster and the concept images are original Research Pods artwork, rendered
from procedural 3D geometry written for this project. The square bee shapes, soft
terrain and game-like setting were informed by a reference clip; none of its
frames, sound or assets are included.
The renderer is not part of the product and adds no dependency to Research Pods or
to a research project.

The artwork and the recording are part of Research Pods and are distributed under
the project's [MIT License](../../LICENSE). They ship in the source distribution
so that the README and guides render from an unpacked sdist; the installed wheel
contains no media.

## Hashes

SHA-256 of each file. The recording is the reviewed 30 s export; the artwork is
unchanged from its original export:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| research-pods-collaboration.gif | 3686035 | `61bcbaa966c14c230863ac0d2b3a4263e720a3c6f01fcfe6a596abcf1997f907` |
| research-pods-collaboration.mp4 | 1802414 | `fce0e024f065be1b22d6b2bf7c99982bc255956567c5c6a2832ed81336cc8779` |
| research-pods-poster.png | 436159 | `a113dc4b6714da1726a64164d56f13927882799ecbf3cee7a563063371b3d390` |
| research-pods-question-to-plan.png | 293505 | `7567a8a914f9666bd26df1b509855b87808bc6de1aadeb53de8f50ead78243b9` |
| research-pods-evidence-to-decision.png | 315145 | `8189b3fab047c5de551affca2e4ba9d6d15c62954846cf48a3a256075cfd0196` |

Check a copy with `shasum -a 256 docs/assets/*` (macOS) or
`sha256sum docs/assets/*` (Linux) from the repository root.
