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

## Delivery gates
1. Verify current map rendering, mobile layout, multilingual navigation and GPS controls; browser regression tests.
2. Weather provider evaluation and adapter, timestamped forecasts and failure states.
3. Verified route model, elevation profile, duration ranges and route challenge/benefit panel; validated reference fixtures.
4. Routing/navigation, offline packages and PWA HTTPS deployment with safety/accessibility QA.
5. Accounts/sync, community moderation, live GPS and native apps/watch.
6. Operational ingestion scheduler, observability, release pipeline, rollback drills and continuous security reviews.
Stages can overlap through stable API contracts; no feature claimed complete until implemented and tested. Public launch requires safety, privacy, licensing and end-to-end acceptance review.
