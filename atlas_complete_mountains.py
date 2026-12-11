"""Complete private terrain catalogue.

No minimum elevation, name requirement,
popularity filter or regional quota.

Country provenance does not establish
geographic region membership.
"""

import math

from atlas_unified_registry import (
    encode_identity,
    COUNTRY_BITS
)

from atlas_geographic_provenance import (
    region_display
)

TERRAIN_CATEGORIES = frozenset({
    "peak",
    "hill",
    "saddle",
    "ridge",
    "arete",
    "mountain_range",
    "valley",
    "cliff",
    "rock",
    "sinkhole",
    "cave_entrance",
    "glacier"
})

MAX_PAGE_SIZE = 500


def validate_filters(country, category):

    if (
        country != "all"
        and country not in COUNTRY_BITS
    ):
        raise ValueError("Invalid source country")

    if (
        category != "all"
        and category not in TERRAIN_CATEGORIES
    ):
        raise ValueError("Invalid terrain category")


def valid_coordinate(value, bound):

    return (
        type(value) in (int, float)
        and -bound <= value <= bound
        and math.isfinite(value)
    )


def terrain_record(row):

    (
        rowid,
        country,
        identity,
        category,
        longitude,
        latitude,
        name_recorded,
        elevation_recorded,
        legacy_preview,
        source_sha256
    ) = row

    encoded = encode_identity(identity)

    position_available = (
        valid_coordinate(longitude, 180)
        and valid_coordinate(latitude, 90)
    )

    geometry = None

    if position_available:

        geometry = {
            "type": "Point",
            "coordinates": [
                longitude,
                latitude
            ]
        }

    return {
        "observation_id": rowid,
        "identity": identity,
        "encoded_identity": encoded,
        "category": category,
        "source_country": country,
        "source": "OpenStreetMap",
        "source_sha256": source_sha256,
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "name_recorded": bool(name_recorded),
        "elevation_recorded": bool(elevation_recorded),
        "legacy_preview_candidate": bool(
            legacy_preview
        ),
        "geometry": geometry,
        "geometry_pending": not position_available,
        "region_assignment_verified": False,
        "geographic_content_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "public_release_approved": False
    }


def mountain_page(
    db,
    country="all",
    category="all",
    page_size=100,
    cursor=None
):

    validate_filters(country, category)

    if (
        type(page_size) is not int
        or not 1 <= page_size <= MAX_PAGE_SIZE
    ):
        raise ValueError("Invalid page size")

    if cursor is not None:

        if (
            type(cursor) is not int
            or not 0 <= cursor <= 2**63 - 1
        ):
            raise ValueError("Invalid cursor")

    after = 0 if cursor is None else cursor

    rows = db.execute("""
        SELECT rowid,
               source_country,
               osm_identity,
               category,
               longitude,
               latitude,
               name_recorded,
               elevation_recorded,
               legacy_preview,
               source_sha256

        FROM terrain_observations

        WHERE rowid > ?
          AND (? = 'all' OR source_country = ?)
          AND (? = 'all' OR category = ?)

        ORDER BY rowid

        LIMIT ?
    """, (
        after,
        country, country,
        category, category,
        page_size + 1
    )).fetchall()

    more = len(rows) > page_size

    records = [
        terrain_record(row)
        for row in rows[:page_size]
    ]

    return {
        "records": records,
        "next_cursor": (
            records[-1]["observation_id"]
            if more else None
        ),
        "source_country_filter": country,
        "category_filter": category,
        "regional_quota_used": False,
        "minimum_elevation_used": False,
        "name_required": False,
        "coverage_complete": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }


def mountain_counts(
    db,
    country="all",
    category="all"
):

    validate_filters(country, category)

    row = db.execute("""
        SELECT COUNT(*),
               COUNT(DISTINCT osm_identity),
               COALESCE(
                   SUM(name_recorded = 0), 0
               ),
               COALESCE(
                   SUM(elevation_recorded = 0), 0
               )

        FROM terrain_observations

        WHERE (? = 'all' OR source_country = ?)
          AND (? = 'all' OR category = ?)

    """, (
        country, country,
        category, category
    )).fetchone()

    return {
        "observations": row[0],
        "unique_identities": row[1],
        "unnamed_observations": row[2],
        "elevation_missing_observations": row[3],
        "coverage_complete": False,
        "region_assignment_verified": False
    }


def terrain_category_summary(db):

    records = []

    for row in db.execute("""
        SELECT source_country,
               category,
               COUNT(*),
               COUNT(DISTINCT osm_identity),
               COALESCE(
                   SUM(name_recorded = 0), 0
               ),
               COALESCE(
                   SUM(elevation_recorded = 0), 0
               )

        FROM terrain_observations

        GROUP BY source_country, category

        ORDER BY source_country, category
    """):

        country, category, total, unique, unnamed, missing = row

        records.append({
            "source_country": country,
            "region_display": region_display(country),
            "category": category,
            "observations": total,
            "unique_identities": unique,
            "unnamed_observations": unnamed,
            "elevation_missing_observations": missing,
            "region_assignment_verified": False
        })

    return records
