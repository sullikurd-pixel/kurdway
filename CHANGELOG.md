# Changelog
## 0.8.0-rc1 (local release candidate)
- Private SQLite snapshots with integrity check; isolated restore drill passed.
- Centralized SQLite connection policy and foreign-key enforcement.
- OTP delivery no longer holds the shared lock during SMTP; controlled delivery errors.
- Added isolated regression and OTP edge-case tests.
- Browser language persistence, media object URL cleanup and blank GPX coordinate rejection.
- Owner-reported five automated tests and seven manual browser checks passed on 417c53e; final candidate retest pending.
- Updated security documentation; production deployment remains blocked.

## Initial planning (historical)
- Initialize project planning and security requirements. Existing local application not yet imported.
