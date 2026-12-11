"""Internal geographic staging with complete source retention."""

from atlas_pbf_inventory import (
    CATEGORIES,
    LEGACY_BOXES,
    parse_opl,
    inside_legacy_box
)

from atlas_terrain_collection import TERRAIN_TYPES

GROUPS = {
    key: tuple(values)
    for key, values in CATEGORIES.items()
    if key not in {"highway", "route"}
}

GROUPS["natural"] = tuple(
    value for value in GROUPS["natural"]
    if value not in TERRAIN_TYPES
)

ALLOWED = frozenset(
    key + "=" + value
    for key, values in GROUPS.items()
    for value in values
)


def expressions():

    return [
        "nwr/" + key + "=" + ",".join(values)
        for key, values in GROUPS.items()
        if values
    ]


def initialize(db):

    db.executescript("""
        CREATE TABLE observations (
            source_country TEXT NOT NULL,
            osm_identity TEXT NOT NULL,
            classification TEXT NOT NULL,
            longitude REAL,
            latitude REAL,
            name_recorded INTEGER NOT NULL,
            legacy_preview INTEGER NOT NULL,
            source_sha256 TEXT NOT NULL,
            raw_opl TEXT NOT NULL,
            review_required INTEGER NOT NULL,
            PRIMARY KEY(
                source_country,
                osm_identity,
                classification
            )
        );

        CREATE INDEX category_index
        ON observations(
            source_country,
            classification
        );

        CREATE INDEX identity_index
        ON observations(osm_identity);
    """)


def observation_rows(line, country, source_hash):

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

    for category in item["categories"]:

        if category not in ALLOWED:
            continue

        # Preserve records internally while
        # requiring review before publication.

        sensitive = category in {
            "historic=archaeological_site",
            "historic=ruins",
            "amenity=police",
            "place=isolated_dwelling"
        }

        yield (
            country,
            item["identity"],
            category,
            lon,
            lat,
            int(item["named"]),
            int(inside),
            source_hash,
            line.rstrip("\n"),
            int(sensitive)
        )


def import_stream(
    db,
    lines,
    country,
    source_hash
):

    batch = []
    count = 0

    sql = """
        INSERT INTO observations
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    for line in lines:

        if not line.strip():
            continue

        for row in observation_rows(
            line, country, source_hash
        ):

            batch.append(row)

            if len(batch) >= 2000:

                db.executemany(sql, batch)
                count += len(batch)
                batch.clear()

    if batch:

        db.executemany(sql, batch)
        count += len(batch)

    return count


def summary(db):

    categories = []

    for row in db.execute("""
        SELECT source_country,
               classification,
               COUNT(*),
               SUM(name_recorded=0),
               SUM(legacy_preview),
               SUM(longitude IS NULL),
               SUM(review_required)
        FROM observations
        GROUP BY source_country, classification
        ORDER BY source_country, classification
    """):

        categories.append(dict(zip((
            "source_country",
            "category",
            "observations",
            "unnamed",
            "legacy_preview_nodes",
            "geometry_pending",
            "review_required"
        ), row)))

    return {
        "total_observations": db.execute(
            "SELECT COUNT(*) FROM observations"
        ).fetchone()[0],

        "unique_osm_identities": db.execute("""
            SELECT COUNT(DISTINCT osm_identity)
            FROM observations
        """).fetchone()[0],

        "categories": categories,

        "mandatory_name_filter": False,
        "regional_quota_used": False,
        "minimum_size_filter": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "coverage_complete": False,
        "public_release_approved": False
    }
