"""Complete private non-settlement catalogue.

Preserves every collected classification.
No popularity, size or name requirements.

Sensitive records are retained internally.
Public publication is not enabled.
"""

import re

from atlas_unified_registry import (
    COUNTRY_BITS,
    encode_identity
)

from atlas_complete_mountains import (
    valid_coordinate
)

from atlas_geographic_provenance import (
    region_display
)

MAX_PAGE_SIZE = 500

CLASSIFICATION_PATTERN = re.compile(
    r"[a-z_]{1,40}=[a-z_]{1,60}"
)

SENSITIVE = frozenset({
    "historic=archaeological_site",
    "historic=ruins",
    "amenity=police"
})


def validate_filters(country, classification):

    if not isinstance(country, str):

        raise ValueError("Invalid country")

    if country != "all" and country not in COUNTRY_BITS:

        raise ValueError("Invalid country")

    if not isinstance(classification, str):

        raise ValueError("Invalid classification")

    if classification != "all":

        if not CLASSIFICATION_PATTERN.fullmatch(
            classification
        ):

            raise ValueError("Invalid classification")

        if classification.startswith("place="):

            raise ValueError(
                "Use settlement catalogue"
            )


def nature_record(row):

    (
        rowid,
        country,
        identity,
        classification,
        longitude,
        latitude,
        name_recorded,
        legacy_preview,
        source_sha256,
        review_required
    ) = row

    key, separator, category = classification.partition("=")

    sensitive = (
        bool(review_required)
        or classification in SENSITIVE
    )

    position_available = (
        valid_coordinate(longitude, 180)
        and valid_coordinate(latitude, 90)
    )

    geometry = None

    if position_available and not sensitive:

        geometry = {
            "type": "Point",
            "coordinates": [
                longitude, latitude
            ]
        }

    return {
        "observation_id": rowid,
        "identity": identity,
        "encoded_identity": encode_identity(identity),
        "source_country": country,
        "classification": classification,
        "category": category,
        "category_group": key,
        "source": "OpenStreetMap",
        "source_sha256": source_sha256,
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "name_recorded": bool(name_recorded),
        "legacy_preview_candidate": bool(legacy_preview),
        "geometry": geometry,
        "geometry_pending": not position_available,
        "geometry_withheld": sensitive,
        "publication_review_required": sensitive,
        "region_assignment_verified": False,
        "geographic_content_verified": False,
        "water_quality_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "public_release_approved": False
    }


def nature_page(
    db,
    country="all",
    classification="all",
    page_size=100,
    cursor=None
):

    validate_filters(country, classification)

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
               classification,
               longitude,
               latitude,
               name_recorded,
               legacy_preview,
               source_sha256,
               review_required

        FROM observations

        WHERE rowid > ?
          AND classification NOT LIKE 'place=%'
          AND (? = 'all' OR source_country = ?)
          AND (? = 'all' OR classification = ?)

        ORDER BY rowid

        LIMIT ?
    """, (
        after,
        country, country,
        classification, classification,
        page_size + 1
    )).fetchall()

    more = len(rows) > page_size

    records = [
        nature_record(row)
        for row in rows[:page_size]
    ]

    return {
        "records": records,
        "next_cursor": (
            records[-1]["observation_id"]
            if more else None
        ),
        "source_country_filter": country,
        "classification_filter": classification,
        "regional_quota_used": False,
        "name_required": False,
        "minimum_size_used": False,
        "coverage_complete": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }


def nature_counts(
    db,
    country="all",
    classification="all"
):

    validate_filters(country, classification)

    row = db.execute("""
        SELECT COUNT(*),
               COUNT(DISTINCT osm_identity),
               COALESCE(SUM(name_recorded = 0), 0),
               COALESCE(SUM(
                   review_required != 0
                   OR classification IN (
                       'historic=archaeological_site',
                       'historic=ruins',
                       'amenity=police'
                   )
               ), 0)

        FROM observations

        WHERE classification NOT LIKE 'place=%'
          AND (? = 'all' OR source_country = ?)
          AND (? = 'all' OR classification = ?)
    """, (
        country, country,
        classification, classification
    )).fetchone()

    return {
        "observations": row[0],
        "unique_identities": row[1],
        "unnamed_observations": row[2],
        "publication_review_observations": row[3],
        "coverage_complete": False,
        "region_assignment_verified": False
    }


def classification_summary(db):

    result = []

    for row in db.execute("""
        SELECT classification,
               COUNT(*),
               COUNT(DISTINCT osm_identity),
               COALESCE(SUM(name_recorded = 0), 0)

        FROM observations

        WHERE classification NOT LIKE 'place=%'

        GROUP BY classification

        ORDER BY classification
    """):

        result.append({
            "classification": row[0],
            "observations": row[1],
            "unique_identities": row[2],
            "unnamed_observations": row[3]
        })

    return result


def country_summary(db):

    return [
        {
            "source_country": country,
            "region_display": region_display(country),
            "counts": nature_counts(
                db, country=country
            )
        }
        for country in COUNTRY_BITS
    ]
