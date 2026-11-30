# KURDWAY account security requirements
Owner-approved direction, 2026-11-30.

- Exactly one master owner identity; initial provisioning only through trusted local owner setup. No public registration, reseller, guide, or customer endpoint may create a master identity. Production must implement strong owner authentication, MFA and audited recovery before release.
- Every public registration creates an ordinary user. Guide, reseller and advertiser privileges are separate owner-approved capabilities, not master identities. Deny by default; enforce authorization on the server for every operation. Revoke sessions when privileges are revoked.
- Member data is private by default. Scope all private records to the authenticated member. Owner console exposes only operational information necessary for administration; no routine access to private GPS tracks, private media or credentials.
- No passwords or OTPs in public logs. Store password hashes using Argon2id and session token hashes. Require HTTPS, secure cookies, rate limits, CSRF defenses, encrypted backups and restricted database access for production.
- No personal GPS targeting, sale of member information, or sharing private data with guides, resellers or advertisers. Campaigns may use contextual region selection and aggregate metrics. No live ads or payments without owner approval.
- Provide members with access, export, correction and deletion workflows; document retention, consent, and lawful processing before launch. Do not claim GDPR compliance until independently reviewed.
- Local preview remains loopback-only; no public deployment until security testing, authorization isolation tests, recovery, privacy review and production hardening pass.
- Existing owner setup and user registration are a local foundation, not a complete implementation of these requirements.
