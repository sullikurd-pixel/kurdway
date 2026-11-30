# KURDWAY engineering audit — 2026-11-30
Development target: main. Founder: Sulli Kurd.
Evidence: reviewed server.py, geography.py, places_catalogue.py, README.md, ROADMAP.md, ProductRequirements.md, Security.md and Check.md. Previous local evidence: 35 tests at e731d80; Safari displayed vector contours. Not a production security or field audit.

## Source decisions
- MapLibre GL JS: https://github.com/maplibre/maplibre-gl-js — retain existing renderer. Pin and audit dependencies; self-host executable assets before production.
- Valhalla: https://github.com/valhalla/valhalla and https://github.com/valhalla/valhalla/blob/master/docs/docs/api/route/api-reference.md — candidate self-hosted pedestrian routing engine with hiking difficulty configuration, route geometry and maneuvers. No public demo dependency or automatic transfer of private coordinates. Must install and test real regional graph and elevation data; inspect access restrictions.
- GraphHopper: https://github.com/graphhopper/graphhopper — alternative foot/hike engine, not a second default engine.
- PMTiles: https://github.com/protomaps/PMTiles and https://github.com/protomaps/basemaps — candidate archive and map styles. A PMTiles archive alone is not offline routing. Include local styles, fonts, sprites, dependencies and route geometry; verify integrity and regional licensing.
- Geofabrik: https://download.geofabrik.de/asia/ — OSM extracts for regional imports; verify individual country extract, source date, ODbL attribution and distribution obligations. Never claim complete coverage.
- OsmAnd: https://github.com/osmandapp/OsmAnd — reference behavior, not copied implementation; review licenses independently.

## User-reported failure cases (not independently reproduced)
- https://www.reddit.com/r/komoot/comments/1lj95zf — saved route did not start without cell coverage; test cold launch and navigation in airplane mode.
- https://www.reddit.com/r/komoot/comments/1vmct0g/massive_elevation_gain_glitch_in_komoot_over_the/ — elevation gain discrepancies; compare against reference tracks, handle missing and noisy elevations.
- https://www.reddit.com/r/komoot/comments/1vub3b8/whats_new_at_komoot_august_2026/ — custom offline areas; require size preview and verified completion.

## Implementation and acceptance
1. Data: bounded settlement import implemented from local Overpass JSON; actual extracts and import run pending. Approximate overlapping search boxes are not national borders. Require valid source timestamps, provenance, coverage and duplicate review. Peak importer exists. Never fabricate coordinates or routes.
2. Routing: missing. Implement local engine adapter and map waypoint selection; require real network-derived geometry, distance, duration and maneuvers; fail closed if engine/coverage unavailable. No straight-line fallback represented as trail routing.
3. Elevation: contour renderer exists, route profile missing. Require per-route elevation samples, uncertainty, ascent/descent tests and explicit missing-data behavior.
4. Offline: catalogue-only cache exists. Require licensed regional archive, local assets, route bundle, interrupted-download recovery, storage limits and physical-device airplane mode tests.
5. GPS: foreground recording exists; progress, off-route detection, route navigation and native background behavior remain missing. Preserve private local default.
6. Community: local drafts exist; shared database, consent, moderation, upload scanning, EXIF removal and deletion/export need implementation.
7. Operations: main is consolidated local development; no public deployment. Browser acceptance, data license inventory, dependency lock/scans, TLS, admin MFA, durable throttles, secure backups, authorization and release gates remain mandatory.
8. Adventure Video: deferred until core outdoor functions are complete, per founder.
No acceptance status upgraded merely because static tests pass. No automatic external sharing or unreviewed deployment.
