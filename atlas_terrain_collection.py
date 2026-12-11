"""Internal mountain and terrain staging.

Country extracts are not political boundaries.
No mandatory names or minimum elevation.
No public API or production database writes.
"""

import sqlite3

from atlas_pbf_inventory import (
    LEGACY_BOXES,
    inside_legacy_box,
    parse_opl
)

TERRAIN_TYPES = (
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
)


def initialize_staging(db):

    db.executescript("""
        CREATE TABLE IF NOT EXISTS terrain_observations (
            source_country TEXT NOT NULL,
            osm_identity TEXT NOT NULL,
            category TEXT NOT NULL,
            longitude REAL,
            latitude REAL,
            name_recorded INTEGER NOT NULL,
            elevation_recorded INTEGER NOT NULL,
            legacy_preview INTEGER NOT NULL,
            source_sha256 TEXT NOT NULL,
            raw_opl TEXT NOT NULL,
            PRIMARY KEY (
                source_country,
                osm_identity,
                category
            )
        );

        CREATE INDEX IF NOT EXISTS terrain_category
        ON terrain_observations(
            source_country,
            category
        );

        CREATE INDEX IF NOT EXISTS terrain_identity
        ON terrain_observations(osm_identity);
    """)


def terrain_rows(line, country, source_hash):

    if country not in LEGACY_BOXES:
        raise ValueError("Invalid source country")

    item = parse_opl(line)

    position = item["position"]

    lon, lat = (
        position if position is not None
        else (None, None)
    )

    inside = (
        inside_legacy_box(country, lon, lat)
        if position is not None
        else False
    )

    for classification in item["categories"]:

        key, value = classification.split("=", 1)

        if key != "natural":
            continue

        if value not in TERRAIN_TYPES:
            continue

        yield (
            country,
            item["identity"],
            value,
            lon,
            lat,
            int(item["named"]),
            int(item["elevation_tag_present"]),
            int(inside),
            source_hash,
            line.rstrip("\n")
        )


def import_stream(
    db,
    lines,
    country,
    source_hash
):

    batch = []
    total = 0

    statement = """
        INSERT INTO terrain_observations
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    for line in lines:

        if not line.strip():
            continue

        for row in terrain_rows(
            line,
            country,
            source_hash
        ):

            batch.append(row)

            if len(batch) >= 2000:

                db.executemany(statement, batch)

                total += len(batch)

                batch.clear()

    if batch:

        db.executemany(statement, batch)

        total += len(batch)

    return total


def terrain_summary(db):

    records = []

    for row in db.execute("""
        SELECT source_country,
               category,
               COUNT(*),
               SUM(name_recorded = 0),
               SUM(elevation_recorded = 0),
               SUM(legacy_preview),
               SUM(
                   legacy_preview = 1
                   AND name_recorded = 0
               ),
               SUM(longitude IS NULL)
        FROM terrain_observations
        GROUP BY source_country, category
        ORDER BY source_country, category
    """):

        records.append(dict(zip((
            "country",
            "category",
            "observations",
            "unnamed",
            "missing_elevation_tag",
            "legacy_preview_nodes",
            "legacy_preview_unnamed",
            "position_unresolved"
        ), row)))

    total = db.execute("""
        SELECT COUNT(*)
        FROM terrain_observations
    """).fetchone()[0]

    unique = db.execute("""
        SELECT COUNT(DISTINCT osm_identity)
        FROM terrain_observations
    """).fetchone()[0]

    return {
        "total_observations": total,
        "unique_osm_identities": unique,
        "categories": records,
        "regional_quota_used": False,
        "minimum_height_filter": False,
        "mandatory_name_filter": False,
        "region_assignment_verified": False,
        "coverage_complete": False,
        "navigation_verified": False,
        "public_release_approved": False
    }
