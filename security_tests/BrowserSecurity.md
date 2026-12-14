# KurdWay Browser Security

Founder: Sulli Kurd

## Test architecture

- Chromium through Playwright.
- Virtual CTAP2 authenticator.
- Loopback-only temporary HTTP server.
- Synthetic test account.
- Temporary SQLite credential database.
- Server-side WebAuthn verification.
- Single-use challenges.
- Required user verification.
- No access to live member accounts.

## Production restrictions

This laboratory is not a production login service.

Physical authenticators, Safari, mobile devices,
account recovery, distributed challenge storage,
secure session integration and deployment-domain
verification require separate testing.

No automatic production deployment is authorized.

## Offline route and GPS regression

Run `python security_tests/offline_routes_lab.py` in the browser lab environment.
The lab serves only four public shell files on an ephemeral loopback port.
It installs the actual service worker, saves a synthetic route, disconnects
Chromium and checks that the worker serves the page after reload. It tests
English, Sorani RTL and Kurmanji LTR layouts, including the legacy ku setting.
Kurdish text remains draft pending qualified review.

GPS callbacks are simulated so late delivery, poor accuracy and stale
positions can be reproduced without collecting personal data. The test
checks that Stop and page hide invalidate callbacks, that the cache contains
only the shell and that an invalid import leaves the existing routes intact.
Service worker installation must succeed under the existing CSP. Never
enable unsafe-eval to make a browser assertion work.

This covers a route-line viewer. It does not provide offline basemap tiles,
offline recalculation or background tracking. Verify permissions, airplane
mode, storage eviction, battery use and GPS accuracy separately on physical
iOS and Android devices.
