"""Private deduplicated geographic viewport queries.

Source observations remain unchanged.
One result per OSM identity within each query.
No public release or navigation verification.
"""

from atlas_spatial_index import (
    validate_viewport,
    MAX_RESULTS
)

from atlas_unified_registry import (
    COUNTRY_BITS,
    decode_identity
)

from atlas_category_translation import SOURCE_CATEGORIES


def validate_filters(
    country, category, after_identity, limit
):

    if not isinstance(country, str):
        raise ValueError("Invalid country")

    if country != "all" and country not in COUNTRY_BITS:
        raise ValueError("Invalid country")

    if not isinstance(category, str):
        raise ValueError("Invalid category")

    if (
        category != "all"
        and category not in SOURCE_CATEGORIES
    ):
        raise ValueError("Invalid category")

    if (
        type(after_identity) is not int
        or not 0 <= after_identity <= 2**63 - 1
    ):
        raise ValueError("Invalid identity cursor")

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid result limit")


def unique_viewport(
    db, west, south, east, north,
    country="all",
    category="all",
    after_identity=0,
    limit=200
):

    validate_viewport(west, south, east, north)

    validate_filters(
        country, category,
        after_identity, limit
    )

    rows = db.execute("""
        WITH candidates AS (

            SELECT
                o.id,
                o.identity,
                o.source_country,
                o.category,
                o.longitude,
                o.latitude,
                o.name_recorded

            FROM spatial_points AS p

            JOIN spatial_observations AS o
              ON o.id = p.id

            WHERE p.min_lon <= :east
              AND p.max_lon >= :west
              AND p.min_lat <= :north
              AND p.max_lat >= :south

              AND o.longitude BETWEEN :west AND :east
              AND o.latitude BETWEEN :south AND :north

              AND o.identity > :after_identity

              AND (
                  :country = 'all'
                  OR o.source_country = :country
              )

              AND (
                  :category = 'all'
                  OR o.category = :category
              )

              AND NOT EXISTS (
                  SELECT 1
                  FROM withheld_identities AS w
                  WHERE w.identity = o.identity
              )
        ),

        grouped AS (

            SELECT
                candidates.*,

                COUNT(*) OVER (
                    PARTITION BY identity
                ) AS observation_count,

                MIN(longitude) OVER (
                    PARTITION BY identity
                ) AS minimum_lon,

                MAX(longitude) OVER (
                    PARTITION BY identity
                ) AS maximum_lon,

                MIN(latitude) OVER (
                    PARTITION BY identity
                ) AS minimum_lat,

                MAX(latitude) OVER (
                    PARTITION BY identity
                ) AS maximum_lat,

                ROW_NUMBER() OVER (
                    PARTITION BY identity
                    ORDER BY id
                ) AS identity_rank

            FROM candidates
        )

        SELECT
            id,
            identity,
            source_country,
            category,
            longitude,
            latitude,
            name_recorded,
            observation_count,
            minimum_lon,
            maximum_lon,
            minimum_lat,
            maximum_lat

        FROM grouped

        WHERE identity_rank = 1

        ORDER BY identity

        LIMIT :limit
    """, {
        "west": west,
        "south": south,
        "east": east,
        "north": north,
        "country": country,
        "category": category,
        "after_identity": after_identity,
        "limit": limit + 1
    }).fetchall()

    more = len(rows) > limit
    rows = rows[:limit]

    features = []

    for row in rows:

        conflict = (
            row[8] != row[9]
            or row[10] != row[11]
        )

        features.append({
            "observation_id": row[0],
            "identity": decode_identity(row[1]),
            "encoded_identity": row[1],
            "source_country": row[2],
            "category": row[3],
            "geometry": {
                "type": "Point",
                "coordinates": [row[4], row[5]]
            },
            "name_recorded": bool(row[6]),
            "matching_observations": row[7],
            "coordinate_conflict": conflict,
            "coordinate_conflict_scope": "query",
            "position_independently_verified": False,
            "region_assignment_verified": False,
            "navigation_verified": False,
            "public_release_approved": False
        })

    return {
        "features": features,
        "next_cursor": (
            rows[-1][1]
            if more and rows
            else None
        ),
        "more_available": more,
        "deduplicated_by_identity": True,
        "all_categories_merged": False,
        "source_observations_modified": False,
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "public_release_approved": False
    }
