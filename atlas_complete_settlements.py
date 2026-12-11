"""Private, complete settlement observation catalogue.

Preserves all collected settlement classifications.

No population threshold, name requirement,
popularity filter or regional quota.

Country provenance is not verified membership
of a Kurdish geographic region.
"""

from atlas_unified_registry import (
    COUNTRY_BITS,
    encode_identity
)

from atlas_geographic_provenance import (
    region_display
)

from atlas_complete_mountains import (
    valid_coordinate
)

SETTLEMENT_TYPES = frozenset({
    "city",
    "town",
    "village",
    "hamlet",
    "isolated_dwelling",
    "locality",
    "suburb",
    "neighbourhood"
})

MAX_PAGE_SIZE = 500


def validate_filters(country, category):

    if not isinstance(country, str):
        raise ValueError("Invalid source country")

    if country != "all" and country not in COUNTRY_BITS:
        raise ValueError("Invalid source country")

    if not isinstance(category, str):
        raise ValueError("Invalid settlement category")

    if category != "all" and category not in SETTLEMENT_TYPES:
        raise ValueError("Invalid settlement category")


def settlement_record(row):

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

    category = classification.removeprefix("place=")

    if (
        not classification.startswith("place=")
        or category not in SETTLEMENT_TYPES
    ):
        raise ValueError("Invalid classification")

    encoded = encode_identity(identity)

    sensitive = (
        bool(review_required)
        or category == "isolated_dwelling"
    )

    position_available = (
        valid_coordinate(longitude, 180)
        and valid_coordinate(latitude, 90)
    )

    geometry = None

    if position_available and not sensitive:

        geometry = {
            "type": "Point",
            "coordinates": [longitude, latitude]
        }

    return {
        "observation_id": rowid,
        "identity": identity,
        "encoded_identity": encoded,
        "category": category,
        "classification": classification,
        "source_country": country,
        "source_sha256": source_sha256,
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "name_recorded": bool(name_recorded),
        "legacy_preview_candidate": bool(legacy_preview),
        "geometry": geometry,
        "geometry_pending": not position_available,
        "geometry_withheld": sensitive,
        "privacy_review_required": sensitive,
        "region_assignment_verified": False,
        "geographic_content_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "public_release_approved": False
    }


def settlement_page(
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

    classification = (
        "all" if category == "all"
        else "place=" + category
    )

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

          AND classification IN (
              'place=city',
              'place=town',
              'place=village',
              'place=hamlet',
              'place=isolated_dwelling',
              'place=locality',
              'place=suburb',
              'place=neighbourhood'
          )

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
        settlement_record(row)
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
        "minimum_population_used": False,
        "name_required": False,
        "coverage_complete": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }


def settlement_counts(
    db,
    country="all",
    category="all"
):

    validate_filters(country, category)

    classification = (
        "all" if category == "all"
        else "place=" + category
    )

    row = db.execute("""
        SELECT COUNT(*),
               COUNT(DISTINCT osm_identity),
               COALESCE(SUM(name_recorded = 0), 0),
               COALESCE(SUM(
                   review_required != 0
                   OR classification = 'place=isolated_dwelling'
               ), 0)

        FROM observations

        WHERE classification IN (
            'place=city',
            'place=town',
            'place=village',
            'place=hamlet',
            'place=isolated_dwelling',
            'place=locality',
            'place=suburb',
            'place=neighbourhood'
        )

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
        "privacy_review_observations": row[3],
        "coverage_complete": False,
        "region_assignment_verified": False
    }


def settlement_summary(db):

    result = []

    for country in COUNTRY_BITS:

        result.append({
            "source_country": country,
            "region_display": region_display(country),
            "counts": settlement_counts(db, country),
            "region_assignment_verified": False
        })

    return result
