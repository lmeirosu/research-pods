# Local dashboard frontend

This is the read-only browser client for the Research Pods local observer. It uses
React Flow for a pod map with agents around a shared-work hub. It contains no simulated agents, runs, results,
or fallback example data.

The Python server serves the committed `dist/` directory. End users do not need
Node.js, npm, or a network connection to use the dashboard. JavaScript build
dependencies are pinned in `package.json` and `package-lock.json`.

To change the frontend, from this directory:

```sh
npm ci --ignore-scripts
npm test
npm run build
```

Commit source and rebuilt `dist/` together. The build includes third-party license
notices and does not load fonts, scripts or styles from CDNs.

The client reads the launch token from the URL fragment, removes it from the URL,
stores it in origin-scoped session storage, and sends it only in an Authorization
header to the local API. Artifact previews are plain text. Downloads use the
registered artifact endpoint, never arbitrary filesystem paths.

The [API contract](../docs/observer.md#record-work-and-read-the-local-interface) defines the data consumed here. Runtime
observations, reported work, runner state, and scientific interpretation remain
separate. Missing/stale observations and connection failures display as unknown,
not idle. Green/red pod status follows the backend aggregate across all runs;
selecting a completed run does not declare the whole pod idle.

An optional research panel reads `/api/research`. It shows the current question,
selected next step, rationale, dissent, author and scope before the activity map.
Native disclosures compare alternatives. It is absent in pods without research
records; read failures display an error and mark retained content as stale.
Sessions write through `tools/pod_research.py`, never through the browser.
See [research workflow](../docs/records.md) for the portable record.

Browser QA uses the pinned development Playwright package and Chromium. Run
`npm ci` here, then `node node_modules/playwright/cli.js install chromium`.
The [release verifier](../docs/development.md) runs all checks together. It uses a
local fixture server to check agent rings, history panels, stable positions, global
communication alongside run-specific outputs, source-timestamp expiry, brief
new-event pulses, safe previews, downloads and mobile sizing. These
fixtures are UI tests, not research evidence.

```sh
node tests/browser-check.mjs
```

For read-only integration with an already-running real pod:

```sh
PLAYWRIGHT_MODULE=/absolute/path/to/playwright/index.mjs \
LIVE_POD_PATH=/absolute/path/to/pod node tests/live-browser-check.mjs
```

Set `CHROME_PATH` to use an existing Chrome instead of Playwright's Chromium.
Set `DASHBOARD_QA_DIR` to save screenshots outside the default ignored `qa/`
folder. The live check reads the pod's private launch state without printing its
token, starting work, or changing research records.

The canvas is a continuous honeycomb. A connected cluster of highlighted cells
forms the pod; five cells in its center hold Goal / Decisions / Build / Results / Outputs.
Square agent cards float above this workspace. Background, pod and shared-work
cells use one coordinate grid and stay aligned when panning or zooming. The
perimeter follows exposed cell edges, rather than drawing one large hexagon.
The first roster forms a ring. Afterwards every current agent keeps its position,
including manual drags, when the roster is reordered or agents join or leave; a
newcomer takes its ring slot if free, otherwise the nearest free spot that overlaps
neither shared work nor another card. Ordinary polls preserve positions and
measured dimensions, so updates do not hide cards.
Larger teams can pan and zoom. When the map's pane changes size, such as on phone
rotation or window narrowing, a view that is untouched since the last fit or Center
refits instantly; after a manual pan or zoom, its zoom and centered point are kept.
Polls never move the view. Cells beneath card corners remain part of the pod. Build includes all
recorded activities, not a claim that every pod follows a software pipeline.
A bee's runtime status comes from the
observer; its activity hint comes from a reported assignment or recorded activity
and carries its own timestamp. Selecting a run changes the central shared-work views and results below the map,
not the team or the pod's global status.

Communication lines require attributed event metadata. Solid lines represent a
message recorded in local runtime history; dashed lines represent an explicitly
reported handoff. Neither establishes readback, understanding or agreement. One
line per pair shows the latest direction: its arrowhead sits on the recipient's
card, and the line curves around shared work and, where possible, other cards.
Previous directions and sources remain available in the inspector; a selected
line is labelled sender → recipient with its evidence type and age. For 8
seconds after the source timestamp a marker travels the line from sender to
recipient; it marks that recorded event, not continuous traffic. Reduced motion
shows the static arrow without the marker. The map is live: after the marker
stops, the line fades and leaves the map 12 seconds after the source timestamp,
even when later polls return the same records, so lines appear and change only
as messages are recorded. A real message in the other direction turns the arrow
around while it is live. Every message stays in Event history and agent History. A
genuinely new event may also outline the two cards briefly; opening the page or
polling old events does not replay that outline. Future
timestamps, unknown endpoints and unsupported evidence never create a live edge.
Stale or disconnected snapshots stop these edges. No message content is displayed.

Recent communication may have no run attribution. It is never silently assigned
to the selected run. Click a card for its History tab, or use the overall Event
history below the graph. Saved events load from the complete local journal in
cursor-based pages; incoming updates retain already-loaded older pages. Agent
assignment summaries and attribution are captured at write time. Legacy agent
updates can be attributed by entity ID, but their missing old assignments cannot
be recovered. The history explicitly distinguishes this saved journal from
bounded recent native message receipts; it is not a complete conversation log.

Event history and Results & outputs are collapsed disclosures on initial load.
Opening a file through the center expands Results & outputs to its preview.
The Goal cell uses the selected run's explicit goal, never an inferred pod-wide
goal. Decisions counts separate agreement records with named participants and
evidence references; a legacy single run conclusion is not silently converted
into an agreement. Shared cells use light tinted fills and clear accent rims in
both themes, without icons, distinct from the muted pod cells.

While the page is open, a decision, run summary or registered output that is
added, or whose recorded content changes (an output's path, label, pin or health
state), marks its cell with a small New/Updated badge and one brief rim pulse.
Records present on load, identical or reordered polls, run-scope choices,
progress and timestamps do not signal, and stale or disconnected observations add
none until a current snapshot arrives. The badge counts the selected run's
records (or all runs). Selecting the cell, by pointer or keyboard, acknowledges
them; the panel lists the marked records first with their full text and
evidence. Changes arriving while the panel is open are marked there and on the
cell until it is selected again or closed. Reduced motion keeps the badge
without the pulse. Signals are per page: they are not stored or shared.

Fresh observed runtime activity is the only cause of bee motion: the bee inside
the avatar lifts and waggles gently, the status chip takes the active colour and
the card keeps a soft ring. Card text, status and ports stay still. The bee pauses
while the card is hovered or focused, and stops when the card is off screen or
the page is hidden; idle, ended, error, unknown, stale and disconnected agents do
not move. It shows runtime activity, not thinking or progress. New message
metadata briefly highlights both endpoints. An idle recipient stays idle. Initial
load and repeated polls do not replay contact highlights. Stale/disconnected
observations suppress live feedback. Reduced-motion users retain static state
and contact emphasis without motion.

The live browser check also makes an explicitly labelled, isolated clock replay
of the captured snapshot. It advances generation time to keep the snapshot fresh
while preserving every communication timestamp, then verifies that old contacts
disappear. This browser-only replay does not write pod records or represent new
live evidence. With `DASHBOARD_QA_DIR`, the script saves `live-browser-results.json`
and separately named live and replay screenshots.
