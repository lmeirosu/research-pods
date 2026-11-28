# Research Pods artwork

The bees are the Research Pods brand: rounded square bees working across a cluster
of hexagonal cells. The hive stands for a research project and a highlighted group
of cells for one pod. Bees offer work, inspect findings together, ask for help and
save notes to a shared notebook. Their roles in a scene are illustrative, not ranks
or a required team structure.

These are conceptual illustrations. They are not screenshots of the viewer, not
telemetry from a real pod and not evidence that any research improved. The text
around them must explain the same idea without needing the picture.

The folder also holds one real [dashboard recording](#dashboard-recording). It is
kept apart from the artwork: it shows the actual viewer, not the brand.

## Files

| File | Format | Conveys | Suggested alt text |
| --- | --- | --- | --- |
| [research-pods-collaboration.gif](research-pods-collaboration.gif) | GIF, 640 × 360, 20 fps, 8 s loop | Six bees work on their own schedules, hand findings to peers, answer help signals and save notes. | Research collaborators work on separate questions, exchange findings and preserve shared evidence. |
| [research-pods-collaboration.mp4](research-pods-collaboration.mp4) | MP4, 1600 × 900, 60 fps, 8 s, no audio | The same animation at full resolution. | Same as the GIF. |
| [research-pods-poster.png](research-pods-poster.png) | PNG, 1600 × 900 | A still frame of the animation. | Bees collaborating across the hexagonal cells of one research pod. |
| [research-pods-question-to-plan.png](research-pods-question-to-plan.png) | PNG, 1600 × 900 | Design together: four bees join separately prepared measurement and checking pieces into one plan. | Four bees join complementary halves of a research plan around a shared question. |
| [research-pods-evidence-to-decision.png](research-pods-evidence-to-decision.png) | PNG, 1600 × 900 | Let evidence lead: bees inspect a mismatch, save it in the notebook and adjust the test setup. | Bees inspect an unexpected mismatch, record it and revise the test together. |

The evidence-to-decision scene shows one possible response to evidence. Continuing
or stopping can be equally appropriate; the point is that a mismatch is kept, not
silently discarded.

## Usage

- Use the GIF once as the README hero, linked to the MP4 for full resolution.
  Do not autoplay the video; offer the poster where motion is unwanted or for print.
- Use the two concept images beside the planning and review explanations they
  illustrate, at most once each per page.
- Always give alt text describing the concept, not the pixels.
- Keep image bytes unchanged. A replacement is a new reviewed asset with a new
  hash, not an edit to these files.

## Dashboard recording

| File | Format | Conveys | Suggested alt text |
| --- | --- | --- | --- |
| [research-pods-dashboard.mp4](research-pods-dashboard.mp4) | MP4 (H.264), 1440 × 900, 30 fps, 30 s, no audio | The read-only viewer during one real run with six Claude Code sessions: four join one at a time and two later; two cards are dragged outward and the pod grows; sessions exchange findings; a session's history and the Outputs and Results cells are opened; a saved decision is marked New and opened. | (used through the poster) |
| [research-pods-dashboard.jpg](research-pods-dashboard.jpg) | JPEG, 1440 × 900 | A still from the recording (six sessions, grown pod), used as its poster and link. | The Research Pods viewer with six session cards around the shared-work cells; the pod boundary has grown around cards dragged outward. |
| [research-pods-dashboard.html](research-pods-dashboard.html) | HTML page | Plays the MP4 with the browser's own controls in a local copy; no script, no autoplay. | Not applicable |

- Show the poster linked to the MP4, with a caption that says it opens a
  recording. Do not present it as a GIF or as an embedded player.
- The recording is edited from one real run: three parts in chronological order,
  joined by two 0.3 s fades, each sped up uniformly (about 5.4 to 5.7 times). The
  minutes between the parts are left out.
- One thing is added for the recording: a pointer arrow, with a ring while the
  button is pressed. It follows the real mouse input and is not part of the
  product. Nothing else is added: no invented sessions, messages, lines, badges,
  labels or clicks. "Runtime active" is observed runtime state, not a claim about
  thinking.
- It shows what the viewer displays. It is not evidence that the research, or a
  team of sessions, performed better.

## Provenance and licence

Original Research Pods artwork, rendered from procedural 3D geometry written for
this project. The square bee shapes, soft terrain and game-like setting were
informed by a reference clip; none of its frames, sound or assets are included.
The renderer is not part of the product and adds no dependency to Research Pods or
to a research project.

The dashboard recording was captured from a read-only viewer of a real pod,
using the product's own interface and real mouse input. Only the pointer overlay
described above was drawn by the capture; no capture tooling is part of the
product.

The artwork and the recording are part of Research Pods and are distributed under
the project's [MIT License](../../LICENSE). They ship in the source distribution
so that the README and guides render from an unpacked sdist; the installed wheel
contains no media.

## Original hashes

SHA-256 of each file as restored, unchanged from the original export:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| research-pods-collaboration.gif | 5059325 | `4acbbd64d9093eeff4f058fed4e66e5a28c407d851a21d56fb8d2f5c5a35fe51` |
| research-pods-collaboration.mp4 | 4009721 | `d941ad01b10d0bd86309904433ff5b32b62ac646fe52abf144c1c84060916239` |
| research-pods-poster.png | 436159 | `a113dc4b6714da1726a64164d56f13927882799ecbf3cee7a563063371b3d390` |
| research-pods-question-to-plan.png | 293505 | `7567a8a914f9666bd26df1b509855b87808bc6de1aadeb53de8f50ead78243b9` |
| research-pods-evidence-to-decision.png | 315145 | `8189b3fab047c5de551affca2e4ba9d6d15c62954846cf48a3a256075cfd0196` |

Dashboard recording, as reviewed:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| research-pods-dashboard.mp4 | 1964422 | `7fb3fbea43a39d69868dd682fc83addde962e9fba140d460c7de04e65c628679` |
| research-pods-dashboard.jpg | 141720 | `68511e144854e7671aeb54d6906f5cdf6a5286e6f9fcd2e63d4932e54812ba4d` |
| research-pods-dashboard.html | 1079 | `18607a6b7a42b67ad1adfc894a596ec30e1294bb2d03f92a3fdc3c9c1d4b40eb` |

Check a copy with `shasum -a 256 docs/assets/*` (macOS) or
`sha256sum docs/assets/*` (Linux) from the repository root.
