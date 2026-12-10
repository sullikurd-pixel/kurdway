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
