# KURDWAY product experience standard
Proposed development priorities, 2026-11-30. Complements ProductRequirements.md; does not certify implementation.

## Navigation and onboarding
Five primary destinations: Explore, Maps, Start, Community, Profile. Keep emergency position accessible during active outings. Guest map exploration; email OTP automatic member registration, no selfie. Ask OS location permission transparently; automatic nearby location has persistent off switch, separate from recording and opt-in rescue sharing. English, Sorani RTL, Kurmanji. Use progressive disclosure, accessible controls, readable sunlight mode and large text.

## P0: reliable outdoor core
Actual regional route catalogue with source, freshness, access, difficulty, distance/ascent, uncertainty and local names. Install and validate routing engine. Licensed downloadable offline basemaps and routes; airplane-mode cold startup, integrity and storage checks. Offline GPS, route progress, off-route alerts, back-to-start; persist interrupted trips safely and recover after crash. No automatic claims of safety. Weather/hazards display coverage and stale status. Validate emergency position and native background behavior. No network-dependent login gate for already downloaded public maps.

## P1: member trust and usability
Owner-only master provisioning and MFA; server-side authorization; member audit history, account export/delete; opt-in narrowly scoped emergency last fix with audited access, no routine tracking. Optional moderated profile pictures; no biometric verification. Private-by-default profiles, voluntary trip publication, follow requests, block/report, media metadata stripping. Personal recommendations from real route distances/ascent and last completed activities, transparent criteria and user opt-out. Never infer fitness or safe suitability from a summit alone.

## P2: platform growth
Owner-approved guide/reseller/advertiser capabilities on ordinary accounts, not additional master identities. Contextual campaigns, no private GPS targeting. No payments or live ads without owner approval; preserve free period of at least 24 months from launch. Later likes/comments, messaging, calls/video, wearable integrations and automated Adventure Video last.

## Proposed acceptance targets (not measured results)
- At least 90% of representative usability-test participants find and start a downloaded route without help; aim for <=3 actions after selecting it.
- Cached startup target <=3 seconds on representative supported phones; measure cold and warm starts separately and report p95.
- 100% of required airplane-mode test cases pass for downloaded route/map navigation, including restart.
- No lost saved trips in interruption/recovery tests; no cross-account data exposure.
- Crash-free sessions target >=99.5% during pilot; privacy-preserving aggregate diagnostics only.
- Measure battery drain on actual devices with screen on/off, and define a baseline before promising hours of operation.
- Target member satisfaction >=4.5/5 from opt-in pilot feedback; measure task success and qualitative feedback as well.
- No unresolved critical/high security findings before public launch; independent review and tested backup restoration.
- Start with a curated local pilot and expand coverage based on verified data rather than fictitious route counts.

## Research references
Official: https://support.komoot.com/hc/en-us/articles/10356476920986-Download-routes-and-maps-for-offline-use
https://support.alltrails.com/hc/en-gb/articles/50085350563476-Turn-by-turn-directions
https://support.strava.com/en-us/articles/15401951-privacy-controls
Community-reported issues (not independently verified): https://www.reddit.com/r/komoot/comments/1xuro07/i_dont_understand_the_point_of_offline_mode_when/
https://www.reddit.com/r/komoot/comments/1uoau7a/the_ios_app_is_so_hilariously_slow_and_unstable/
https://www.reddit.com/r/komoot/comments/1rirz5x/please_no_more_map_clutter/

Status: roadmap and acceptance targets only. Last user-reported local suite 46 passed at da96ed5; no independent browser, offline, battery or security certification.
