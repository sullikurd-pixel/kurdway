"""Isolated local development HTTP gateway.

Never registered automatically in the production app.
No public access or publication approval.
"""

import hashlib
import hmac
import secrets
import sqlite3

from pathlib import Path
from contextlib import closing

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import (
    TrustedHostMiddleware
)

from atlas_map_bridge import map_viewport
from atlas_language_engine import load_language_engine
from atlas_geographic_cursor import CursorSigner

MAX_QUERY_BYTES = 4096

ALLOWED_PARAMS = frozenset({
    "west", "south", "east", "north",
    "zoom", "locale", "country",
    "category", "cursor", "limit"
})

REQUIRED_PARAMS = frozenset({
    "west", "south", "east", "north", "zoom"
})

RESPONSE_HEADERS = {
    "Cache-Control": "no-store, private",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
    "Referrer-Policy": "no-referrer"
}


def file_digest(path):

    with path.open("rb") as stream:

        return hashlib.file_digest(
            stream, "sha256"
        ).hexdigest()


def verified_file(path, expected):

    path = Path(path)

    if not path.is_file() or path.is_symlink():

        raise ValueError("Invalid database file")

    if file_digest(path) != expected:

        raise ValueError("Database integrity mismatch")

    return path.resolve()


def read_only_database(path):

    db = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True,
        timeout=2
    )

    db.execute("PRAGMA query_only=ON")

    return db


def response(data, status=200):

    return JSONResponse(
        data,
        status_code=status,
        headers=RESPONSE_HEADERS
    )


def error(code, status):

    return response({
        "error": code,
        "public_release_approved": False
    }, status)


def parse_request(request):

    if len(
        request.scope.get("query_string", b"")
    ) > MAX_QUERY_BYTES:

        raise ValueError("Query too large")

    params = {}

    for key, value in request.query_params.multi_items():

        if key not in ALLOWED_PARAMS:

            raise ValueError("Unknown parameter")

        if key in params:

            raise ValueError("Duplicate parameter")

        maximum = 1024 if key == "cursor" else 100

        if len(value) > maximum:

            raise ValueError("Parameter too large")

        params[key] = value

    if not REQUIRED_PARAMS <= params.keys():

        raise ValueError("Missing map bounds")

    bounds = []

    for key in (
        "west", "south", "east", "north", "zoom"
    ):

        value = params[key]

        if not value.isascii() or len(value) > 40:

            raise ValueError("Invalid numeric parameter")

        bounds.append(float(value))

    limit = params.get("limit", "200")

    if (
        not limit.isascii()
        or not limit.isdigit()
        or len(limit) > 3
    ):

        raise ValueError("Invalid page limit")

    return bounds, {
        "locale": params.get("locale", "en"),
        "country": params.get("country", "all"),
        "category": params.get("category", "all"),
        "cursor": params.get("cursor"),
        "limit": int(limit)
    }


def create_private_app(
    spatial_path,
    spatial_sha256,
    names_path,
    names_sha256,
    access_secret
):

    if (
        not isinstance(access_secret, str)
        or not access_secret.isascii()
        or not 43 <= len(access_secret) <= 128
        or not all(
            c.isalnum() or c in "-_"
            for c in access_secret
        )
    ):

        raise ValueError("Invalid private access secret")

    spatial_path = verified_file(
        spatial_path, spatial_sha256
    )

    names_path = verified_file(
        names_path, names_sha256
    )

    engine = load_language_engine()

    signer = CursorSigner(
        secrets.token_bytes(32)
    )

    snapshot_hash = hashlib.sha256()

    for value in (
        spatial_sha256,
        names_sha256
    ):

        snapshot_hash.update(
            value.encode("ascii")
        )

    root = Path(__file__).resolve().parent

    for path in sorted(
        root.glob("atlas_*.py")
    ):

        snapshot_hash.update(
            path.name.encode("utf-8")
        )

        snapshot_hash.update(
            file_digest(path).encode("ascii")
        )

    for name in (
        "kurdway_terminology_draft.json",
        "kurdway_geographic_categories_draft.json",
        "customer-language.js"
    ):

        snapshot_hash.update(
            file_digest(root / name).encode("ascii")
        )

    snapshot = snapshot_hash.hexdigest()

    app = FastAPI(
        title="KurdWay Private Map Gateway",
        docs_url=None,
        redoc_url=None,
        openapi_url=None
    )

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1"]
    )

    @app.get("/api/private/atlas/viewport")
    def private_viewport(request: Request):

        if (
            request.client is None
            or request.client.host not in {
                "127.0.0.1", "::1"
            }
        ):

            return error("private_access_required", 403)

        # This development gateway must not be
        # exposed through a reverse proxy.

        if any(
            key in request.headers
            for key in (
                "forwarded",
                "x-forwarded-for",
                "x-forwarded-host",
                "x-forwarded-proto",
                "x-real-ip"
            )
        ):

            return error("proxy_not_allowed", 403)

        supplied = request.headers.getlist(
            "x-kurdway-private-token"
        )

        if (
            len(supplied) != 1
            or len(supplied[0]) > 128
            or not supplied[0].isascii()
            or not hmac.compare_digest(
                supplied[0], access_secret
            )
        ):

            return error("private_access_required", 403)

        try:

            bounds, filters = parse_request(request)

            with closing(
                read_only_database(spatial_path)
            ) as spatial, closing(
                read_only_database(names_path)
            ) as names:

                result = map_viewport(
                    spatial,
                    names,
                    engine,
                    signer,
                    snapshot,
                    *bounds,
                    **filters
                )

            result.update({
                "api_version": "1",
                "private_preview": True,
                "public_release_approved": False
            })

            return response(result)

        except (ValueError, OverflowError):

            return error("invalid_map_request", 400)

        except (
            sqlite3.Error,
            OSError,
            RuntimeError,
            KeyError
        ):

            return error("map_service_unavailable", 503)

    return app
