# KURDWAY development rules
Founder & Developer: Sulli Kurd.

Use main as the single active development target. Implement real features, not mockups; distinguish code, installed dependencies, imported data, and verified end-to-end behavior. Research upstream documentation, open-source GitHub projects, OSM tagging and relevant community feedback before implementation. Community reports are test ideas, not verified defects. Do not copy incompatible licensed code or scrape proprietary map data.

References reviewed 2026-11-30:
- https://github.com/openmaptiles/openmaptiles
- https://github.com/openmaptiles/openmaptiles/blob/master/layers/transportation/transportation.yaml
- https://wiki.openstreetmap.org/wiki/Hiking
- https://github.com/valhalla/valhalla/blob/master/docker/README.md
- https://www.reddit.com/r/komoot/comments/1wf2ie1/map_loading_broken/
- https://www.reddit.com/r/komoot/comments/1vsmk37/new_offline_tab_in_android_app_thoughts/

Acceptance backlog: named peaks, settlements, road and trail names, cycleways, hiking/cycling route relations, surface/access metadata, water and shelters, search, real routing, elevation, offline, GPS progress, native clients. Verify tile schema and geographic coverage; missing names must not be invented. Test map startup, detailed zoom, and offline cold launch on actual devices. Use public datasets under their terms, with attribution. Never mark route safety as verified from OSM tags alone.

Current development: bounded settlement ingestion via python -m places_catalogue iq --bounds 35.4 45.2 35.8 45.6 or --file path.json. CLI sends public area bounds, not GPS. Import and inspect actual data before claiming coverage. Valhalla remains uninstalled; no public deployment. Main regression and browser checks mandatory. Adventure Video remains deferred.
