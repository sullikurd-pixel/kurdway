"""Private spatial index for geographic observations.

No regional quotas or mandatory names.
No invented coordinates.
No public API or navigation approval.
"""

import math

from atlas_unified_registry import (
    encode_identity,
    COUNTRY_BITS
)

from atlas_category_translation import SOURCE_CATEGORIES

MAX_RESULTS = 500
MAX_VIEWPORT_SPAN = 2.0

SENSITIVE = frozenset({
    "historic=archaeological_site",
    "historic=ruins",
    "amenity=police",
    "place=isolated_dwelling"
})


def valid_point(lon, lat):

    return (
        type(lon) in (int, float)
        and type(lat) in (int, float)
        and -180 <= lon <= 180
        and -90 <= lat <= 90
        and math.isfinite(lon)
        and math.isfinite(lat)
    )


def initialize_spatial(db):

    db.executescript("""
        CREATE TABLE spatial_observations (
            id INTEGER PRIMARY KEY,
            identity INTEGER NOT NULL,
            source_group TEXT NOT NULL,
            source_rowid INTEGER NOT NULL,
            source_country TEXT NOT NULL,
            category TEXT NOT NULL,
            longitude REAL,
            latitude REAL,
            name_recorded INTEGER NOT NULL,
            review_required INTEGER NOT NULL,
            UNIQUE(source_group, source_rowid)
        );

        CREATE INDEX spatial_identity
        ON spatial_observations(identity);

        CREATE INDEX spatial_category
        ON spatial_observations(
            source_country, category
        );

        CREATE TABLE withheld_identities (
            identity INTEGER PRIMARY KEY
        );

        CREATE VIRTUAL TABLE spatial_points
        USING rtree(
            id,
            min_lon, max_lon,
            min_lat, max_lat
        );

        CREATE TABLE spatial_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)


def observation_row(
    group, rowid, country, identity,
    category, lon, lat, named, sensitive
):

    if group not in {
        "terrain", "settlement_nature"
    }:

        raise ValueError("Invalid source group")

    if type(rowid) is not int or rowid <= 0:

        raise ValueError("Invalid source rowid")

    if country not in COUNTRY_BITS:

        raise ValueError("Invalid source country")

    if category not in SOURCE_CATEGORIES:

        raise ValueError("Invalid category")

    encoded = encode_identity(identity)

    if type(named) is not int or named not in (0, 1):

        raise ValueError("Invalid name flag")

    if type(sensitive) is not int or sensitive not in (0, 1):

        raise ValueError("Invalid review flag")

    if not valid_point(lon, lat):

        lon = lat = None

    withheld = int(
        sensitive == 1
        or category in SENSITIVE
    )

    return (
        encoded, group, rowid, country,
        category, lon, lat,
        named, withheld
    )


def insert_observations(db, rows):

    db.executemany("""
        INSERT INTO spatial_observations (
            identity,
            source_group,
            source_rowid,
            source_country,
            category,
            longitude,
            latitude,
            name_recorded,
            review_required
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rows)


def finalize_spatial(db):

    db.execute("DELETE FROM spatial_points")

    db.execute("DELETE FROM withheld_identities")

    db.execute("""
        INSERT INTO withheld_identities(identity)

        SELECT DISTINCT identity
        FROM spatial_observations
        WHERE review_required = 1
    """)

    db.execute("""
        INSERT INTO spatial_points

        SELECT o.id,
               o.longitude, o.longitude,
               o.latitude, o.latitude

        FROM spatial_observations AS o

        WHERE o.longitude IS NOT NULL
          AND o.latitude IS NOT NULL

          AND NOT EXISTS (
              SELECT 1
              FROM withheld_identities AS w
              WHERE w.identity = o.identity
          )
    """)

    db.commit()


def spatial_summary(db):

    total = db.execute("""
        SELECT COUNT(*)
        FROM spatial_observations
    """).fetchone()[0]

    indexed = db.execute("""
        SELECT COUNT(*)
        FROM spatial_points
    """).fetchone()[0]

    withheld = db.execute("""
        SELECT COUNT(*)

        FROM spatial_observations AS o

        JOIN withheld_identities AS w
          ON w.identity = o.identity
    """).fetchone()[0]

    pending = db.execute("""
        SELECT COUNT(*)

        FROM spatial_observations AS o

        WHERE o.longitude IS NULL

          AND NOT EXISTS (
              SELECT 1
              FROM withheld_identities AS w
              WHERE w.identity = o.identity
          )
    """).fetchone()[0]

    if total != indexed + withheld + pending:

        raise RuntimeError(
            "Spatial observation parity mismatch"
        )

    return {
        "total_observations": total,
        "indexed_point_observations": indexed,
        "withheld_observations": withheld,
        "geometry_pending": pending,
        "unique_identities": db.execute("""
            SELECT COUNT(DISTINCT identity)
            FROM spatial_observations
        """).fetchone()[0],
        "unnamed_observations": db.execute("""
            SELECT COUNT(*)
            FROM spatial_observations
            WHERE name_recorded = 0
        """).fetchone()[0],
        "regional_quota_used": False,
        "mandatory_name_filter": False,
        "trail_geometry_indexed": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }


def validate_viewport(west, south, east, north):

    if not valid_point(west, south):

        raise ValueError("Invalid southwest position")

    if not valid_point(east, north):

        raise ValueError("Invalid northeast position")

    if not west < east or not south < north:

        raise ValueError("Invalid viewport bounds")

    if (
        east - west > MAX_VIEWPORT_SPAN
        or north - south > MAX_VIEWPORT_SPAN
    ):

        raise ValueError("Viewport too large")


def viewport(
    db, west, south, east, north,
    country="all",
    category="all",
    after_id=0,
    limit=200
):

    validate_viewport(west, south, east, north)

    if not isinstance(country, str):

        raise ValueError("Invalid country")

    if country != "all" and country not in COUNTRY_BITS:

        raise ValueError("Invalid country")

    if not isinstance(category, str):

        raise ValueError("Invalid category")

    if category != "all" and category not in SOURCE_CATEGORIES:

        raise ValueError("Invalid category")

    if (
        type(after_id) is not int
        or not 0 <= after_id <= 2**63 - 1
    ):

        raise ValueError("Invalid cursor")

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):

        raise ValueError("Invalid result limit")

    rows = db.execute("""
        SELECT o.id,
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

          AND o.id > :after_id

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

        ORDER BY o.id

        LIMIT :limit
    """, {
        "west": west,
        "south": south,
        "east": east,
        "north": north,
        "country": country,
        "category": category,
        "after_id": after_id,
        "limit": limit + 1
    }).fetchall()

    more = len(rows) > limit

    rows = rows[:limit]

    return {
        "features": [
            {
                "observation_id": row[0],
                "encoded_identity": row[1],
                "source_country": row[2],
                "category": row[3],
                "geometry": {
                    "type": "Point",
                    "coordinates": [
                        row[4], row[5]
                    ]
                },
                "name_recorded": bool(row[6]),
                "region_assignment_verified": False,
                "navigation_verified": False,
                "public_release_approved": False
            }
            for row in rows
        ],
        "next_cursor": (
            rows[-1][0]
            if more and rows
            else None
        ),
        "more_available": more,
        "deduplicated_by_identity": False,
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "public_release_approved": False
    }
