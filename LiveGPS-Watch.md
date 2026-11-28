# KURDWAY Live GPS and Apple Watch

## Current prototype
Foreground browser location only, opt-in per tab, memory-only track, explicit stop/clear and GeoJSON export. No location upload. External map tile providers may infer the viewed area. Closing/reloading loses unexported track. Browser location may be approximate, and background operation is not guaranteed.

## Native delivery
Use Core Location and appropriate authorized workout sessions on watchOS; iPhone companion sync via WatchConnectivity; Android native location service with platform permissions. Validate supported devices and OS versions before selecting deployment targets. HealthKit is optional, separately authorized. No health data sent to tracking viewers. Test real devices, locked screen, permission denial, low battery, loss of connectivity and recovery. Offline route data and encrypted local queue must precede claims of standalone navigation.

## Live sharing architecture (not implemented)
Authenticated session owner, explicit start/stop, short-lived revocable read-only invitation, high-entropy token hashed at rest, TLS, no coordinates in URLs or logs, no third-party scripts on viewer, rate limits and per-session authorization. Validate coordinate bounds, timestamps, accuracy and ordering. Limit retention and delete expired sessions; disclose retention before opt-in. Distinguish last fix from last server receipt and show stale/offline status. Never infer a missing fix or advertise emergency response. Test token guessing, cross-account access, revoke, expiry, replay, offline queues, and abuse. Do not expose local prototype to the internet.

## Maps
Select satellite tiles only after licensing, attribution, coverage, quotas and costs are confirmed. No commercial key in source. Relief shading is not contour lines; generate contours from licensed DEM with documented resolution. Validate rendering in Safari, iOS and Android.
