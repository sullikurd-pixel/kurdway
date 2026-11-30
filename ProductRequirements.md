# KURDWAY — integrated product requirements
Founder & Developer: Sulli Kurd

## Product direction
One independent map-first web app, installable PWA and future native iOS, Android and watchOS clients sharing versioned APIs. English, Sorani (RTL), Kurmanji. Core outdoor functionality free. Existing website branding retained. Keep the map dominant, with progressive disclosure of advanced tools. Cover Kurdish regions across Iraq, Iran, Türkiye and Syria; distinguish approximate search regions from verified geographic boundaries.

## Integrated mountain and route intelligence
- Each verified route: geometry, start/end, distance, ascent/descent, elevation profile, surface, trail visibility, steepness, technical difficulty, exposure, seasonal access, water and facilities where verified, source, last checked time, confidence.
- Estimated ascent, descent and total duration separately; use distance, elevation, gradient, surface and optional user pace. Provide ranges, breaks and uncertainty. Never infer a safe route or reliable duration from a summit coordinate alone.
- Route benefits: scenery, viewpoints, cultural/natural interest, fitness opportunities, verified amenities. Challenges: steep slopes, scrambling, exposure, navigation complexity, water scarcity, snow/ice, heat, river crossings, access restrictions, mines/unexploded ordnance and other locally documented hazards. Unknown does not mean safe. Avoid routing into restricted or unverified hazardous areas.
- GPS position, route progress, remaining distance/time, elevation, off-route alerts, compass, offline route and map packages with licensing compliance. Emergency information region-specific and verified. No guarantee of rescue or connectivity.

## Weather integration
Provider adapter for coordinate/elevation-aware forecasts at trailhead, summit and intermediate waypoints; time-aligned with estimated route progress. Temperature, feels-like where available, precipitation, wind/gusts, visibility/cloud, freezing level, daylight, lightning and official warnings where available. Explicit provider coverage, timestamps, time zone, freshness, units, attribution, uncertainty. Forecast models are not observations; summit forecasts may be inaccurate. Never invent warnings or claim all-clear when sources are missing. No automatic go/no-go guarantee. Cached forecast visibly marked stale offline. Select providers only after verifying terms, regional coverage, quota and costs; do not hardcode credentials.

## Architecture
Versioned domain models and API contracts for places, routes, conditions, forecasts, activities, users and permissions. Provider adapters separate external feeds from interface. Spatial storage and migrations, source provenance, deduplication, verification workflow, multilingual labels. Shared account and sync APIs with explicit authorization; local offline queue and conflict handling. Responsive accessible UI, RTL, keyboard controls, large touch targets, map attribution always visible. PWA manifest, secure origin, carefully scoped service worker, safe updates; never cache private API responses by default.

## Continuous updates (controlled, not autonomous code rewriting)
Scheduled data ingestion with rate limits, backoff, timeouts, validation, provenance and freshness monitoring. Refresh weather by provider cadence, geographic data incrementally, closures and alerts according to availability. Last-known-good data retained if updates fail, visible stale status. Community submissions moderated and verified separately. Dependency/security scanning, automated unit/API/browser tests and deployment gates; staging, signed/versioned releases, rollback, backups and tested restoration. No automatic unreviewed production code changes, no secret exposure, no bypass of provider restrictions. User opt-in for alerts and location sharing.

## Privacy and safety
HTTPS, least privilege, separate admin surface, session security, consent, data minimization, deletion/export, encrypted transport and protected storage. Live GPS opt-in, expiring revocable private links, stale/offline indicators and no implied rescue service. Native watch companion and HealthKit optional. Public sharing never exposes private tracks by default.

## Safety-first priorities and regional adapters
P0 (required before public hiking/navigation release): downloadable high-detail offline maps, offline route geometry and GPS coordinates, weather and authoritative hazard warnings where available, emergency position card, GPX import/export, elevation profile and route progress. Prioritize reliability over community features.
- Offline packages: selectable area, size estimate, licensing/attribution, download progress, integrity check, update/delete, storage quota and expiry handling. Test in airplane mode on real phones. Never bulk download public tile services without permission.
- Emergency position card: latitude/longitude WGS84, fix timestamp, horizontal accuracy, altitude and vertical accuracy when available; clearly distinguish last known from current position. Copy/read aloud offline; share via system share or SMS only if supported and service is available. No claim of emergency-service dispatch or Hjelp 113 integration without verified authorization and working interface. Country-specific emergency guidance must be verified.
- Hazard overlays: terrain slope in degrees from documented DEM resolution, highlight >=30 degrees as a screening layer, not a safe/unsafe classification. Include runout/connected terrain limitations. Snow avalanche, landslide, flood and other regional official warning feeds where available; show coverage, issue/valid times, freshness and missing coverage explicitly. No warning does not mean no danger.
- Route assets: marked seasonal trails, huts/shelters, bridges, crossings, water points; source and verification date, access and opening conditions if known.
- Trip plan sharing: opt-in private expiring link with planned route and estimated return, revocation and explicit notification limitations; no automatic rescue promise.
- Duration: Naismith-style baseline adjusted for user pace, terrain, descent and breaks; validate against documented routes; show ranges and remaining time/ascent.
- Battery mode: configurable sampling and screen behavior where OS permits; test accuracy vs battery impact. Web app cannot guarantee continuous background tracking or screen control; native support later.
- Personal trip log: distance, speed, ascent, timestamps, route and optional photos; local-first privacy, export/delete, consented sync.
- P2: AR peak identification (camera/heading permissions, calibration and uncertainty), packing checklist adjusted for season, forecast, route difficulty and overnight plans; no guarantee of completeness.
- Regional adapters: Kurdistan first. Norway optional reference/expansion: evaluate Kartverket, DNT route/hut sources, MET Norway/Yr and NVE Varsom APIs and terms; verify Hjelp 113 interoperability separately. Do not assume Norwegian hazard feeds, trail data or emergency services cover Kurdish regions. Each country gets explicit provider coverage and capability flags. Missing reliable sources remain visibly unavailable rather than invented.

## Delivery gates (revised safety-first order)
1. Verify map rendering, mobile layout, multilingual navigation, browser GPS and regression tests.
2. Secure HTTPS PWA foundation, licensed offline map/route packages and emergency position card; real-device offline acceptance tests.
3. Weather and hazard provider evaluation, adapters, route forecasts, warning freshness and slope overlay; validate missing-data behavior.
4. Verified route model, GPX, duration ranges, elevation profiles, trail infrastructure, route challenge/benefit panel, navigation and off-route alerts.
5. Battery modes, activity logs, trip-plan sharing, account sync, opt-in live GPS and native mobile/watch clients.
6. Community moderation, AR and packing lists after core safety gates.
Operational ingestion, observability, backup/restore, security scanning and controlled release gates run throughout. Stages can overlap via stable API contracts. No feature claimed complete until implemented and tested. Public launch requires safety, privacy, licensing and end-to-end acceptance review.

## Outdoor UX design standard
- Map-first interface, minimal visual clutter, progressive disclosure, no mandatory account for basic map exploration and emergency coordinates.
- High contrast in sunlight: WCAG AA target (4.5:1 normal text, 3:1 large text and relevant UI boundaries), readable map labels, outdoor contrast mode, redundant text/icons/patterns rather than color alone. Primary touch controls at least 48x48 CSS px with generous spacing; test with thin gloves and one-handed use. Emergency position always accessible within one tap from the map; avoid accidental external sharing.
- Light, dark and system theme; manual override retained locally. Dark maps must preserve terrain, hazard and route readability. OLED power savings depend on display and brightness; dark mode is not a guarantee of preserved night vision.
- Explicit connectivity and offline readiness indicators: distinguish online, offline-ready for selected route/area, incomplete download, stale data, and unavailable data. Display package coverage, download progress, size, last update, weather/alert validity, GPS accuracy and last fix. Never label a route offline-ready unless required map and route assets pass integrity and coverage checks. Offline does not mean current weather or hazard warnings.
- Fast mode: prioritize map, route, remaining distance/ascent/time, GPS accuracy and battery controls. Lazy-load nonessential media, minimize network and CPU use, test on older phones. Battery estimates and background GPS behavior must be measured, not promised.
- Topptur/winter profile: slope and documented avalanche terrain overlays, sun/shade simulation based on DEM, location and time with model uncertainty; show snow/ice, seasonal closures and warning coverage. Slope or sun exposure alone cannot establish avalanche safety.
- Family profile: filters for documented stroller suitability, trail surface, gradient, accessible facilities, short stages, designated fire sites and swimming places. Show access restrictions, seasonal conditions, water hazards and source freshness. Unknown suitability must remain unknown. Suggested milestones and points of interest must be based on mapped or verified locations.
- Keep all profiles within the same app and shared data model; no duplicate apps or incompatible route stores.
- Acceptance: test actual phones in bright sunlight, low light, portrait/landscape, RTL Sorani, large text, screen readers, airplane mode, interrupted downloads, low battery and slow network. Verify map attribution remains visible and controls never obscure emergency information. Measure startup and interaction latency on representative low-end devices; set budgets after baseline measurement.
