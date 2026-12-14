# Protected Atlas map

Run from the repository root with the development Python environment, Playwright
Chromium, Node 24 and the two local staging snapshots named in
`atlas_map_integration_audit.py`. Keep port forwarding disabled. The preview
uses an ephemeral loopback port and expires after 30 minutes. A Python HTTPX transport adds
the session header after browser interception. Playwright never receives
the credential. The relay uses a fixed loopback origin, strips cookies and
authorization, rejects redirects, and forwards only selected response headers.
Browser shutdown drains pending handlers. The gateway token stays in the server. The public website has no Atlas endpoint.

## Local verification and recovery

Set ATLAS_ASSETS to a private directory containing these files. The preview
checks each script and stylesheet against its pinned SHA-256 before serving.

| Local file | Source on unpkg.com |
| --- | --- |
| gl.js | maplibre-gl@5.6.2/dist/maplibre-gl.js |
| gl.css | maplibre-gl@5.6.2/dist/maplibre-gl.css |
| contour.js | maplibre-contour@0.1.0/dist/index.min.js |
| rtl.js | @mapbox/mapbox-gl-rtl-text@0.3.0/dist/mapbox-gl-rtl-text.js |

For the isolated browser test, also supply local Noto Sans Regular glyph
ranges from OpenFreeMap in that directory. The tested ranges were 0-255,
256-511, 1536-1791, 8192-8447, 64256-64511 and 65024-65279 with a .pbf suffix.
Keep all assets, snapshots and audit output outside Git.

```bash
set -e
: "${ATLAS_ASSETS:?Set ATLAS_ASSETS to the private asset directory}"
export KW_BACKUP="$(mktemp -d)"
.venv/bin/python -m pytest -q
node --test --test-isolation=none test-*.mjs test-*.cjs
.venv/bin/python atlas_map_integration_audit.py
.venv/bin/python atlas_preview.py "$ATLAS_ASSETS" --check
```

After interruption, check for an existing process and inspect the last test
log before repeating a missing gate. No import is needed. A digest mismatch
requires snapshot review. Never replace a digest just to pass the check.

The HTTP audit compares identities and coordinates across seven fixed
viewports and three locales. Chromium uses the real local gateway and the
existing map shell with a blank base style, local glyphs and simulated GPS.
Chromium clicks visible canvas features with the mouse and opens search
results by keyboard. A dense viewport exercises the incomplete state. A
controlled 503 verifies GPS origin, reversed endpoints and unavailable routing.
CI runs synthetic
gateway and loader tests without private data. For an interactive session on
a trusted workstation with a display, omit --check. External basemap services
can then receive viewport requests. Service workers are disabled in this
isolated session. Physical GPS, offline recovery and field navigation require
separate testing.

## Directions and GPS

Selecting a destination in an Atlas card clears the previous route. The user
can choose a start on the map or request a fresh GPS fix. The planner rejects
invalid coordinates, future timestamps, fixes older than ten seconds and
accuracy outside 0–100 m. Active navigation retains its stricter 30 m limit.
Reverse planning sends a new request to the local engine. A failed calculation
leaves follow and export unavailable. The map shell cache is version 24 so
the planner and GPS helper refresh together. API data stays outside that cache.

The local routing adapters check the 100 m snapping limit at the endpoints
and intermediate stops. BRouter needs matching vertices in traversal order.
Valhalla must return one leg per requested pair with at most five metres
between consecutive legs. These checks do not verify access or safety.
The local engines must be configured separately for successful route tests.

## Interpretation and security review

Search and category filters operate on loaded points. Zoom below 8 or extents
over two degrees defer requests. A result capped at 20 pages of 200 points
is marked incomplete. Draft labels and source coordinates provide no route
or safety verification. No elevation, route or photo is inferred.

The original 21 low Bandit findings included 15 audit assertions now replaced
by runtime checks. B404 and B603 cover the existing trusted curl command and
the local Node audit runner. Both use argument arrays without a shell.
Use a trusted developer PATH for Node. B105 flags the Boolean report field
secret_persisted. The preview's B101 findings are test assertions and the CLI
rejects optimized Python. No findings were suppressed.

For trail reconstruction, start from the matching raw extracts. The Iraq
staging extract has 61,687 ways but only one node. Preserve missing references
as unresolved and estimate temporary index space before a full import.

## Private trail research

The trail index reads the original PBF files and their local acquisition manifests.
Run with pyosmium 4.3.2 installed in the local development environment.
The standard CI tests exercise synthetic streams without installing pyosmium.

```bash
set -e
.venv/bin/python atlas_trail_index.py
.venv/bin/python atlas_trail_index.py --check
```

The first command creates one private SQLite file per source digest in
`~/KURDWAY/geodata/processed`. Existing completed files are checked and
reused. The second command only audits existing snapshots. It compares up
to 32 indexed lines per extract with independent way and node passes, checks
SQLite and R-tree integrity, and reports relation states. Store the printed
digests with the acquisition manifests in a trusted backup. Source hashes
establish consistency with the local manifest, not independent authenticity.

Each indexed point requires 16 bytes for the node reference and signed
longitude and latitude in ten-millionths of a degree. Source files retain
the original tags. A 640 MiB SQLite cap per extract, 128 MiB working margin
and 2 GiB free-space reserve apply. Interrupted builds never replace a
completed snapshot. An interrupted country import may need to restart.
The compact index replaces neither the original data nor the older routing
databases. No new public endpoint reads this data.

Use candidates for bounding-box overlaps. Use way_geometry for exact node
order and mapped distance. Connectivity measures shared node IDs on whole
candidate ways, including portions outside the search rectangle. Its default
window includes at most 200 lines and 50,000 references. A truncated window
has complete_window set to false. Separate source snapshots can overlap.
Never sum their observations as a count of unique regional identities.

Relation reconstruction uses member order and explicit forward/backward
roles. Unmarked ways can reverse only to connect shared node IDs. Missing
ways, unsupported roles and nested relations remain unresolved. Disconnected
parts remain separate. An explicit area with a closed, simple ring of at most 512 positions
can be read as a polygon. Open, crossing or ambiguous rings stay in review.
Areas are excluded from the line index. Multipolygon assembly is pending.
A connected sequence does not establish legal access, a documented start,
direction of permitted travel, an accessible path or a safe route. These
research records must stay outside the GPS routing adapters.
