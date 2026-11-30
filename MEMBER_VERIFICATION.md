# Member registration and profile image safety

Owner decision 2026-11-30: supersedes all previous selfie and liveness requirements.

Ordinary registration uses verified email OTP and automatic user activation. No owner approval, compulsory selfie, camera capture, facial recognition or biometric processing. Master provisioning remains separate and owner-only. Apply rate limits and abuse prevention; email verification does not prove identity.

Optional profile images: members can upload, replace and remove their own image. No nudity, pornography, sexual violence, sexual exploitation of children or graphic violence. Automatic moderation before publication; fail closed if moderation is unavailable or uncertain. Provide an accessible appeal process without requiring founder approval of ordinary members. Validate actual decoded image format, limit bytes and dimensions, re-encode and strip EXIF/location metadata, use random storage identifiers, reject executable content, enforce ownership and visibility server-side. Pending images must not be public. Restrict retention and access, document lawful processing and vendor privacy before integration. No facial recognition. Profile visibility follows community privacy settings.

Apply content safety controls to future community media too. Status: requirements only; existing email OTP is implemented locally, image uploading and automated moderation are not yet implemented. No public release before privacy and security checks.
