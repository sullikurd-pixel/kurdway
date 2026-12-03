# KURDWAY release gate

Development preview only. A successful automated build is not permission to launch publicly.

- Keep Codespaces port 8782 private. Run platform_preview.py, not the unrestricted server.
- Never commit SQLite databases, owner hashes, SMTP credentials, map API keys, OTP mail or personal tracks.
- Back up local SQLite using release_ops.py backup; keep the resulting private file outside the repository.
- Restore only to an isolated test directory after explicit review; no automatic overwrite.
- Use release_ops.py check before release.
- External membership requires production authentication, HTTPS, secure cookies, rate limits, privacy and abuse review.
- Complete browser tests, licensed asset review, verified geographic coverage, routing and offline tests before launch.
- No live billing, automatic moderation, rescue service or public media upload is enabled.
