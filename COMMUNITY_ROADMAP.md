# KURDWAY Community
Founder & Developer: Sulli Kurd
Requirements recorded 2026-11-30.

## Current implementation priority
All members register as ordinary users. Add user-owned profiles, voluntary trip publication, activity feed, follow/unfollow, private follow requests, blocking and reporting. Trip drafts and exact GPS tracks remain private unless deliberately shared. Provide visibility choices, preview before publishing, and deletion. Remove sensitive location metadata from shared media; support hiding start/end locations. Enforce visibility and blocking server-side for every read and write, including feeds and direct object access. No automatic contact discovery or location sharing.

## Later phases
Phase 2: likes, comments, notifications and moderation.
Phase 3: private messaging and group chat, recipient consent, abuse reporting, rate limits, retention and deletion.
Phase 4: opt-in voice/video calls, call blocking and permission controls; evaluate WebRTC, signaling, TURN infrastructure and encryption with documented threat model before release. No default recording.

## Acceptance and release
Test cross-account access, private profiles, pending follows, block behavior, deleted content, unauthorized writes, and media visibility. No public deployment until security/privacy review. Do not claim end-to-end encryption or GDPR compliance without validation. Preserve single founder-only master identity and ordinary user registration. No advertising access to private social or location data.

Status: requirements only; social features not yet implemented. Existing private activity dashboard is the starting point. All active development remains in main.
