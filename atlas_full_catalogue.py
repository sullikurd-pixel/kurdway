"""Internal source-preserving geographic catalogue.

No regional quotas, popularity requirements,
minimum elevations or mandatory names.

Rows are source observations, not necessarily
distinct real-world geographic objects.

Not a public API or verified navigation service.
"""

from collections import Counter
import json

from atlas_destination_engine import (
    REGIONS,
    LANGUAGES,
    parse_tags
)

from atlas_name_registry import extract_names
from atlas_smart_names import smart_name
from atlas_sorani_engine import safe_display_value


MAX_PAGE_SIZE = 500

SOURCES = (
    (
        "geographic_peaks",
        "'mountain'",
        "'node'",
        "tags",
        "longitude",
        "latitude",
        "NULL"
    ),
    (
        "geographic_places",
        "kind",
        "'node'",
        "names",
        "longitude",
        "latitude",
        "NULL"
    ),
    (
        "public_geo_expansion",
        "category",
        "osm_type",
        "tags",
        "NULL",
        "NULL",
        "geometry"
    )
)


PAGE_QUERIES = (
    """
        SELECT rowid, region, 'mountain', 'node',
               osm_id, tags, longitude, latitude, NULL
        FROM geographic_peaks
        WHERE (? = 'all' OR region = ?)
          AND (? = 'all' OR 'mountain' = ?)
          AND (? IS NULL OR rowid > ?)
        ORDER BY rowid
        LIMIT ?
    """,
    """
        SELECT rowid, region, kind, 'node',
               osm_id, names, longitude, latitude, NULL
        FROM geographic_places
        WHERE (? = 'all' OR region = ?)
          AND (? = 'all' OR kind = ?)
          AND (? IS NULL OR rowid > ?)
        ORDER BY rowid
        LIMIT ?
    """,
    """
        SELECT rowid, region, category, osm_type,
               osm_id, tags, NULL, NULL, geometry
        FROM public_geo_expansion
        WHERE (? = 'all' OR region = ?)
          AND (? = 'all' OR category = ?)
          AND (? IS NULL OR rowid > ?)
        ORDER BY rowid
        LIMIT ?
    """
)

COUNT_QUERIES = (
    """
        SELECT region, 'mountain', COUNT(*)
        FROM geographic_peaks
        WHERE (? = 'all' OR region = ?)
          AND (? = 'all' OR 'mountain' = ?)
        GROUP BY region
    """,
    """
        SELECT region, kind, COUNT(*)
        FROM geographic_places
        WHERE (? = 'all' OR region = ?)
          AND (? = 'all' OR kind = ?)
        GROUP BY region, kind
    """,
    """
        SELECT region, category, COUNT(*)
        FROM public_geo_expansion
        WHERE (? = 'all' OR region = ?)
          AND (? = 'all' OR category = ?)
        GROUP BY region, category
    """
)


def validate_filters(region, category, language):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if (
        not isinstance(category, str)
        or not 1 <= len(category) <= 100
        or not all(
            c.isascii() and (
                c.isalnum() or c in "_-"
            )
            for c in category
        )
    ):
        raise ValueError("Invalid category")


def validate_cursor(cursor):

    if cursor is None:
        return

    if (
        not isinstance(cursor, (tuple, list))
        or len(cursor) != 2
        or type(cursor[0]) is not int
        or type(cursor[1]) is not int
        or not 0 <= cursor[0] < len(SOURCES)
        or not -(2**63) <= cursor[1] < 2**63
    ):
        raise ValueError("Invalid cursor")


def query_conditions(
    category_column,
    region,
    category,
    after=None
):

    if category_column not in {
        "'mountain'", "kind", "category"
    }:
        raise ValueError("Invalid category column")

    conditions = []
    args = []

    if region != "all":
        conditions.append("region=?")
        args.append(region)

    if category != "all":
        conditions.append(
            f"{category_column}=?"
        )
        args.append(category)

    if after is not None:
        conditions.append("rowid>?")
        args.append(after)

    where = (
        " WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    return where, args


def catalogue_record(source, row, language):

    (
        rowid,
        region,
        category,
        osm_type,
        osm_id,
        raw_tags,
        lon,
        lat,
        raw_geometry
    ) = row

    tags = parse_tags(raw_tags)

    name = None
    name_language = None
    name_source_field = None
    recorded_names = []

    if tags is not None:

        recorded_names = [
            {
                "value": n.value,
                "language": n.language,
                "type": n.name_type,
                "source_field": n.source_field
            }
            for n in extract_names(tags)
            if safe_display_value(n.value)
        ]

        if recorded_names:

            selection = smart_name(
                tags,
                language,
                "",
                region
            )

            if safe_display_value(
                selection["name"]
            ):

                name = selection["name"]

                name_language = selection[
                    "language"
                ]

                name_source_field = selection[
                    "source_field"
                ]

    geometry = None

    if raw_geometry is not None:

        try:

            if len(raw_geometry) <= 2_000_000:

                parsed = json.loads(raw_geometry)

                if isinstance(parsed, dict):

                    geometry = parsed

        except (
            ValueError,
            TypeError,
            RecursionError
        ):
            pass

    elif lon is not None and lat is not None:

        from atlas_destination_engine import (
            valid_coordinate
        )

        try:

            if valid_coordinate(lon, lat):

                geometry = {
                    "type": "Point",
                    "coordinates": [lon, lat]
                }

        except (OverflowError, ValueError):
            pass

    return {
        "observation_id": f"{source}:{rowid}",

        "source_table": source,

        "region": region,

        "category": category,

        "osm_type": osm_type,

        "osm_id": str(osm_id),

        "name": name,

        "name_available": name is not None,

        "name_language": name_language,

        "name_source_field": name_source_field,

        "recorded_names": recorded_names,

        "geometry": geometry,

        "geometry_available": geometry is not None,

        "source": "OpenStreetMap",

        "source_tags_valid": tags is not None,

        "name_generated": False,

        "name_independently_verified": False,

        "sensitive_site_review_required": (
            category in {
                "ruins",
                "archaeological_site",
                "police"
            }
        ),

        "navigation_verified": False,

        "access_verified": False,

        "safety_verified": False,

        "visit_recommended": False,

        "public_release_approved": False
    }


def catalogue_page(
    db,
    region="all",
    category="all",
    language="en",
    page_size=100,
    cursor=None
):

    validate_filters(
        region, category, language
    )

    validate_cursor(cursor)

    if (
        type(page_size) is not int
        or not 1 <= page_size <= MAX_PAGE_SIZE
    ):
        raise ValueError("Invalid page size")

    start = cursor[0] if cursor else 0

    records = []

    next_cursor = None

    for index in range(start, len(SOURCES)):

        (
            table,
            category_column,
            type_column,
            tags_column,
            lon_column,
            lat_column,
            geometry_column
        ) = SOURCES[index]

        after = (
            cursor[1]
            if cursor is not None
            and index == cursor[0]
            else None
        )

        remaining = page_size - len(records)

        rows = db.execute(
            PAGE_QUERIES[index],
            (
                region, region,
                category, category,
                after, after,
                remaining
            )
        )

        for row in rows:

            records.append(
                catalogue_record(
                    table,
                    row,
                    language
                )
            )

            next_cursor = [index, row[0]]

        if len(records) == page_size:

            return {
                "records": records,
                "next_cursor": next_cursor,
                "returned": len(records),
                "regional_quota_used": False,
                "coverage_complete": False,
                "public_release_approved": False
            }

    return {
        "records": records,
        "next_cursor": None,
        "returned": len(records),
        "regional_quota_used": False,
        "coverage_complete": False,
        "public_release_approved": False
    }


def catalogue_counts(
    db,
    region="all",
    category="all"
):

    validate_filters(
        region, category, "en"
    )

    source_counts = {}
    regional_counts = Counter()
    category_counts = Counter()

    for index, source in enumerate(SOURCES):

        table = source[0]

        count = 0

        for r, cat, number in db.execute(
            COUNT_QUERIES[index],
            (region, region, category, category)
        ):

            count += number
            regional_counts[r] += number
            category_counts[cat] += number

        source_counts[table] = count

    return {
        "total_observations": sum(
            source_counts.values()
        ),
        "source_counts": source_counts,
        "regional_counts": dict(regional_counts),
        "category_counts": dict(category_counts),
        "regional_quota_used": False,
        "coverage_complete": False
    }
