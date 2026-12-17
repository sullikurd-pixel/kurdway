# Private routing on a future Linux host

Development guidance only. No provisioning or navigation approval is implied.
Keep the planner off in Codespaces. The one legacy container must remain
stopped with restart policy `no`. Keep its image, read-only segment mount,
metadata and logs intact. Do not start it as a fallback.

## Retirement check

Run `.venv/bin/python -B KURDWAY_ROUTING_BUILD.py retirement-check` from the
Codespace host terminal with the existing operator permissions. This read-only
check uses local Docker metadata, Linux TCP/UDP tables and the current GitHub
forward list. A missing tool, unreadable table, unknown state or any forward
for 17777 prevents a pass. Confirm the full ID separately against the private
recovery record, especially after rebuilds. Never grant Docker access to the API.

The workspace asks VS Code to ignore automatic forwarding for 17777. This
setting does not close an existing tunnel. Use **Ports → 17777 → Stop Forwarding
Port** and verify again after reconnect. Do not change visibility to public.
An operator with Docker access could still restart a retained container.
Remove that access from service identities during approved provisioning.
Do not use a privileged watchdog to stop arbitrary containers.

## Prerequisites for a separately approved host

1. Confirm total prepaid cost including compute, tax, storage, backup and
   egress stays within 100 NOK/month. Require owner evidence and hard provider
   spend controls. Unknown costs block startup. No automatic purchases or pulls.
2. Select Linux with a delegated cgroup v2 user service, CPU, PID, memory and
   swap controls, subordinate ID ranges, UID mapping helpers and a rootless
   Docker socket for one dedicated worker. Confirm actual enforcement with
   a disposable public-fixture workload. Do not rely on CLI flags alone.
3. Provide a read-only release and Python environment. Use two distinct,
   unprivileged UIDs with a dedicated shared group. Neither gets admin
   privileges or access to the rootful daemon. Only the worker gets its own
   rootless socket. Keep secrets, GitHub credentials and billing credentials
   out of both service environments. Disable core dumps and access logs.
4. Verify the pinned image in routing_runtime.py is already cached in the
   worker store. Verify eight approved RD5 digests under the worker's
   ~/.kurdway-routing/segments4 and preserve originals. Never borrow the
   rootful socket. Enforce at least 2 GiB free plus 576 MiB headroom on
   relevant disks. Account for the 768 MiB worker, 128 MiB supervisor and
   1 GiB available memory reserve. Verify /run capacity separately. The
   current guard includes /run and can reject a small tmpfs.
5. The administrator owns /etc/kurdway and routing.json there. Neither
   may be writable by a service or group. Provide non-secret api_uid,
   worker_uid, shared_gid, expires (Unix seconds), monthly_nok, prepaid,
   development, autostart and segments (filename to SHA-256). Set autostart
   false. Never assert prepaid or development without verification.
6. Recreate /run/kurdway at boot as worker and shared group, mode 0750,
   without inherited ACLs. Require planner.sock mode 0660. Check TCP/UDP
   17777 from the host and confirm no NAT, proxy or forwarding rules. The
   container's internal loopback port must never be published.

## Acceptance and recovery

Use the release interpreter and KURDWAY_ROUTING_BUILD.py. Run preflight as
worker and api-check as API. Both must succeed. After separate test approval,
supervise the foreground start action as the worker with no external restart
loop. Use status and stop as that same identity. Never enable the API flag
in a production service. Use fixed public fixtures and isolated accounts.
Test genuine cross-UID denial, session revocation, expired approval, GPS
redaction, concurrency, corrupted frames, process failure, idle cutoff, cost
expiry and restart limits. Verify no data is sent to external integrations.
Measure effective resource limits and a cold restart. Re-run local QA and both
CI gates. A mapped result does not authorize navigation.

If a gate fails, disable API opt-in, close intake, stop only the owned
supervisor through its service manager if control IPC is unavailable and
verify the socket and listener are gone. Preserve diagnostics without request
bodies. Roll back to a reviewed, disabled release. Never restore an old
host-port launcher or unreviewed route data.

## V19.8I continuation without a live engine

1. Keep the planner disabled. Test authenticated legacy and v1 error
   contracts using synthetic sessions, canned geometry and an unavailable
   engine. Deny anonymous fallback and never replay a GPS fix.
2. Exercise offline catalogue discovery, package integrity and recovery,
   independent access, hike and return states, and stale approval rejection.
   Show clear unavailable states in English, Sorani RTL and Kurmanji LTR.
3. Use isolated browser and fixture tests for desktop, tablet and mobile.
   Verify no GPS in URLs, caches, logs or analytics. Require full regression,
   Fortress and founder review before a development checkpoint. Defer real
   routing, physical-device validation and deployment to separate approvals.
