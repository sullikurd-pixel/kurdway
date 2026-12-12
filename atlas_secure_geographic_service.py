"""Private signed geographic pagination.

No HTTP endpoint or production publication.
"""

import re

from atlas_geographic_service import geographic_viewport

from atlas_geographic_cursor import (
    CursorSigner,
    CURSOR_TTL
)

from atlas_spatial_index import validate_viewport

from atlas_spatial_query import validate_filters

from atlas_language_engine import LOCALES


def request_scope(
    snapshot,
    west,
    south,
    east,
    north,
    locale,
    country,
    category,
    limit
):

    if (
        not isinstance(snapshot, str)
        or not re.fullmatch(r"[0-9a-f]{64}", snapshot)
    ):

        raise ValueError("Invalid snapshot identity")

    validate_viewport(
        west, south, east, north
    )

    validate_filters(
        country, category, 0, limit
    )

    if (
        not isinstance(locale, str)
        or locale not in LOCALES
    ):

        raise ValueError("Invalid locale")

    return {
        "service": "geographic_viewport",
        "schema_version": 1,
        "snapshot": snapshot,
        "bounds": [
            float(west),
            float(south),
            float(east),
            float(north)
        ],
        "locale": locale,
        "country": country,
        "category": category,
        "limit": limit
    }


def secure_geographic_viewport(
    spatial_db,
    name_db,
    language_engine,
    signer,
    snapshot,
    west,
    south,
    east,
    north,
    locale="en",
    country="all",
    category="all",
    cursor=None,
    limit=200
):

    if not isinstance(signer, CursorSigner):

        raise ValueError("Invalid cursor signer")

    if any(
        db.execute(
            "PRAGMA query_only"
        ).fetchone()[0] != 1

        for db in (spatial_db, name_db)
    ):

        raise ValueError(
            "Read-only query mode required"
        )

    scope = request_scope(
        snapshot,
        west, south, east, north,
        locale, country, category, limit
    )

    position = None

    if cursor is not None:

        position = signer.verify(cursor, scope)

    result = geographic_viewport(
        spatial_db,
        name_db,
        language_engine,
        west,
        south,
        east,
        north,
        locale=locale,
        country=country,
        category=category,
        cursor=position,
        limit=limit
    )

    next_position = result["next_cursor"]

    result["next_cursor"] = (
        signer.issue(next_position, scope)
        if next_position is not None
        else None
    )

    result.update({
        "api_version": "1",
        "cursor_authenticated": True,
        "cursor_ttl_seconds": CURSOR_TTL,
        "cursor_scope": "snapshot_and_request",
        "snapshot": snapshot,
        "public_api_enabled": False,
        "public_release_approved": False
    })

    return result
