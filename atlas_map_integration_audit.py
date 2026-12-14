"""Local development integration audit.

Starts a temporary loopback-only server.
Never forwards a port or enables production access.
"""

import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import threading
import time

from pathlib import Path
from contextlib import closing

import uvicorn

from atlas_private_http import (
    create_private_app,
    file_digest
)

from atlas_spatial_query import unique_viewport

from atlas_geographic_service import (
    identity_position_review
)

ROOT = Path(__file__).resolve().parent

STAGING = Path.home() / "KURDWAY/geodata/staging"

SPATIAL = STAGING / (
    "V198D7A-20261212-085048-spatial.sqlite3"
)

NAMES = STAGING / (
    "V198D6B-20261211-232803-name-search.sqlite3"
)

EXPECTED = {
    SPATIAL: (
        "c0b3cdb1b42d6712b67350902b6c562b3"
        "6ab1746aa25ae90acd6efaf6e478a0d"
    ),
    NAMES: (
        "f19e85a0b073869063fffa40c99f749355"
        "579aa9c11d089dd621b5a0736439e2"
    )
}

AREAS = (
    ("Hewler", (43.8, 36.0, 44.3, 36.5), 1128),
    ("Slemani", (45.1, 35.3, 45.6, 35.8), 973),
    ("Hewraman", (45.8, 34.8, 46.3, 35.3), 515),
    ("Amed", (39.9, 37.7, 40.4, 38.2), 446),
    ("Qamishlo", (41.0, 36.8, 41.5, 37.3), 486),
    ("Mahabad", (45.5, 36.5, 46.0, 37.0), 212),
    ("Qendil", (44.7, 36.2, 45.2, 36.7), 653)
)


def verify_sources():

    for path, digest in EXPECTED.items():

        if path.is_symlink() or not path.is_file() or file_digest(path) != digest:
            raise RuntimeError("Unexpected geographic snapshot")


def reference_fixtures():

    fixtures = []

    with closing(sqlite3.connect(
        SPATIAL.resolve().as_uri() + "?mode=ro",
        uri=True
    )) as db:

        db.execute("PRAGMA query_only=ON")

        for area, bounds, expected_count in AREAS:

            identities = []
            coordinates = []
            cursor = 0

            while True:

                page = unique_viewport(
                    db, *bounds,
                    after_identity=cursor,
                    limit=500
                )

                for feature in page["features"]:

                    review = identity_position_review(
                        db,
                        feature["encoded_identity"]
                    )

                    if (
                        not review["withheld"]
                        and not review["coordinate_conflict"]
                        and not feature["coordinate_conflict"]
                    ):

                        coordinates.append(feature["geometry"]["coordinates"])
                        identities.append(
                            feature["identity"]
                        )

                next_cursor = page["next_cursor"]

                if next_cursor is None:
                    break

                if next_cursor <= cursor:
                    raise RuntimeError("Reference cursor did not advance")
                cursor = next_cursor

            if len(identities) != expected_count or len(set(identities)) != expected_count:
                raise RuntimeError("Reference inventory mismatch")

            request = dict(zip(
                ("west", "south", "east", "north"),
                bounds
            ))

            request.update({
                "zoom": 12,
                "limit": 200,
                "country": "all",
                "category": "all"
            })

            fixtures.append({
                "area": area,
                "request": request,
                "coordinates": coordinates,
                "identities": identities
            })

    return fixtures


def main():
    if not __debug__:
        raise RuntimeError("Audit requires enabled assertions")

    backup = Path(os.environ["KW_BACKUP"])

    verify_sources()

    fixtures = reference_fixtures()

    secret = secrets.token_urlsafe(32)

    app = create_private_app(
        SPATIAL,
        EXPECTED[SPATIAL],
        NAMES,
        EXPECTED[NAMES],
        secret
    )

    node = shutil.which("node")

    if node is None:
        raise RuntimeError("Node.js unavailable")

    # Reserve an ephemeral local port.
    # No public binding or port forwarding.

    with socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    ) as sock:

        sock.bind(("127.0.0.1", 0))

        port = sock.getsockname()[1]

        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            proxy_headers=False,
            access_log=False,
            log_level="warning",
            timeout_keep_alive=2
        )

        server = uvicorn.Server(config)

        thread = threading.Thread(
            target=server.run,
            kwargs={"sockets": [sock]},
            daemon=True
        )

        thread.start()

        try:

            deadline = time.monotonic() + 15

            while not server.started:

                if (
                    not thread.is_alive()
                    or time.monotonic() >= deadline
                ):

                    raise RuntimeError(
                        "Private test server startup failed"
                    )

                time.sleep(0.05)

            # Minimal child environment.
            # Secret exists only during the audit.

            env = {
                "PATH": os.defpath,
                "KW_AUDIT_ORIGIN": (
                    f"http://127.0.0.1:{port}"
                ),
                "KW_AUDIT_SECRET": secret
            }

            result = subprocess.run(
                [
                    str(Path(node).resolve()),
                    str(ROOT / "atlas-map-http-audit.mjs")
                ],
                input=json.dumps(fixtures),
                text=True,
                capture_output=True,
                timeout=120,
                cwd=ROOT,
                env=env,
                check=False
            )

            if result.returncode != 0:

                raise RuntimeError(
                    "Node HTTP integration failed"
                )

            reports = []

            for line in result.stdout.splitlines():

                if line.startswith("{"):

                    row = json.loads(line)

                    if "audit_report" in row:

                        reports.append(
                            row["audit_report"]
                        )

                    else:

                        print(json.dumps(
                            row,
                            ensure_ascii=False
                        ))

            if len(reports) != 1:
                raise RuntimeError("Expected one HTTP audit report")
            report = reports[0]
            expected = {
                "areas": len(AREAS),
                "language_area_combinations": 3 * len(AREAS),
                "identity_deliveries": 3 * sum(count for _, _, count in AREAS),
                "complete_pages_checked": 78,
                "identity_parity": True,
                "duplicate_identities": 0,
                "stale_request_protection": True,
                "low_zoom_request_suppression": True,
                "unauthorized_requests_rejected": True,
            }
            for key, value in expected.items():
                if type(report.get(key)) is not type(value) or report[key] != value:
                    raise RuntimeError(f"HTTP integration failed for {key}")

        finally:

            server.should_exit = True
            thread.join(timeout=15)

            if thread.is_alive():

                server.force_exit = True
                thread.join(timeout=5)

            if thread.is_alive():

                raise RuntimeError(
                    "Private server shutdown failed"
                )

    # Confirm that the temporary port is closed.

    with socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    ) as check:

        check.settimeout(1)

        if check.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError("Audit port still open")

    verify_sources()

    report.update({
        "source_integrity_verified": True,
        "temporary_server_stopped": True,
        "secret_persisted": False,
        "existing_map_modified": False,
        "browser_integration_completed": False,
        "public_network_listener": False,
        "public_release_approved": False
    })

    (backup / "real-map-integration-report.json").write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("===== REAL MAP INTEGRATION SUMMARY =====")

    print(json.dumps({
        key: value
        for key, value in report.items()
        if key != "results"
    }, ensure_ascii=False, indent=2))

    print("REAL HTTP MAP INTEGRATION: PASS")
    print("MULTILINGUAL IDENTITY PARITY: PASS")
    print("TEMPORARY SERVER SHUTDOWN: PASS")
    print("SOURCE INTEGRITY: PASS")


if __name__ == "__main__":
    main()
