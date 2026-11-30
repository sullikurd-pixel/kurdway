# KURDWAY Safety & Rescue
Owner requirement 2026-11-30.

Private GPS recording remains local by default. Separate explicit opt-in safety sharing per trip allows storing a minimal last known location, fix time and accuracy for emergency use. Clearly explain recipients, retention, network and battery limitations, and allow revocation. No hidden or unrestricted master tracking, no advertising or partner access, no tracking after opt-out. Default retention proposal: expire last fix within 24 hours after trip ends unless a legitimate emergency preservation requirement applies; review before launch.

Emergency access requires authenticated owner with MFA, documented emergency reason, narrowly scoped time-limited authorization and immutable access audit, member notification when safe, and review. Prefer sharing with user-selected trusted contacts and authorized rescue personnel. No bulk location search or routine owner map of members. Encrypt transport and stored location, isolate safety records, validate timestamps and accuracy, enforce ownership and rate limits. Provide deletion and access history. Do not claim emergency service integration unless tested and agreed with authorities.

Future features: check-ins, overdue trip alerts, SOS contact notification and last fix retrieval. Clearly label stale fixes; offline transmission cannot be guaranteed. Browser background tracking is unreliable; native mobile implementation and device tests needed. No automatic dispatch or guarantee of rescue.

Status: design requirements only. Existing GPS stays local. Do not collect real member coordinates until privacy impact assessment, legal review, security tests and explicit opt-in flow are complete.
