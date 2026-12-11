"""Read-only OSM geographic inventory.

Country-wide counts and legacy preview coverage
are kept separate. No production database writes.
"""

import math

from collections import Counter

LEGACY_BOXES = {
    "iq": (34.5, 42, 37.5, 46.5),
    "ir": (33, 44.5, 38.5, 48.5),
    "tr": (36.5, 38, 40.5, 45),
    "sy": (35.5, 36, 37.5, 42.5)
}

CATEGORIES = {
    "natural": (
        "peak", "hill", "saddle", "ridge",
        "arete", "valley", "mountain_range",
        "cave_entrance", "spring", "hot_spring",
        "water", "wetland", "wood", "glacier",
        "cliff", "rock", "sinkhole"
    ),
    "place": (
        "city", "town", "village", "hamlet",
        "isolated_dwelling", "locality",
        "suburb", "neighbourhood"
    ),
    "tourism": (
        "camp_site", "picnic_site", "alpine_hut",
        "wilderness_hut", "viewpoint",
        "attraction", "museum", "guest_house"
    ),
    "highway": (
        "path", "footway", "track",
        "steps", "bridleway", "trailhead"
    ),
    "waterway": (
        "river", "stream", "waterfall"
    ),
    "historic": (
        "castle", "fort", "ruins",
        "archaeological_site",
        "monument", "memorial"
    ),
    "amenity": (
        "shelter", "drinking_water",
        "toilets", "parking", "hospital",
        "police"
    ),
    "landuse": (
        "forest", "reservoir"
    ),
    "route": (
        "hiking", "foot"
    )
}


def expressions():

    return [
        "nwr/" + key + "=" + ",".join(values)
        for key, values in CATEGORIES.items()
    ]


def valid_position(lon, lat):

    return (
        type(lon) in (int, float)
        and type(lat) in (int, float)
        and -180 <= lon <= 180
        and -90 <= lat <= 90
        and math.isfinite(lon)
        and math.isfinite(lat)
    )


def inside_legacy_box(region, lon, lat):

    if region not in LEGACY_BOXES:
        raise ValueError("Unknown source region")

    if not valid_position(lon, lat):
        return False

    south, west, north, east = LEGACY_BOXES[region]

    return (
        south <= lat <= north
        and west <= lon <= east
    )


def parse_opl(line):

    fields = line.rstrip("\n").split(" ")

    identity = fields[0]

    if (
        len(identity) < 2
        or identity[0] not in "nwr"
        or not identity[1:].isascii()
        or not identity[1:].isdigit()
        or int(identity[1:]) <= 0
    ):
        raise ValueError("Invalid OSM identity")

    tags = {}
    lon = None
    lat = None

    for field in fields[1:]:

        if field.startswith("T"):

            for item in field[1:].split(","):

                key, sep, value = item.partition("=")

                if sep:
                    tags[key] = value

        elif field.startswith("x") and len(field) > 1:

            lon = float(field[1:])

        elif field.startswith("y") and len(field) > 1:

            lat = float(field[1:])

    categories = sorted({
        key + "=" + tags[key]
        for key, values in CATEGORIES.items()
        if tags.get(key) in values
    })

    named = any(
        (key == "name" or key.startswith("name:"))
        and bool(value)
        for key, value in tags.items()
    )

    return {
        "identity": identity,
        "object_type": identity[0],
        "categories": categories,
        "named": named,
        "elevation_tag_present": bool(
            tags.get("ele")
        ),
        "position": (
            (lon, lat)
            if valid_position(lon, lat)
            else None
        )
    }


def inventory(lines, region):

    if region not in LEGACY_BOXES:
        raise ValueError("Unknown source region")

    counts = Counter()
    types = Counter()
    legacy = Counter()
    unnamed = Counter()
    unnamed_legacy = Counter()
    missing_elevation = Counter()

    total = 0
    located_nodes = 0
    inside_nodes = 0
    unresolved_nodes = 0

    for line in lines:

        if not line.strip():
            continue

        item = parse_opl(line)

        if not item["categories"]:
            continue

        total += 1

        types[item["object_type"]] += 1

        counts.update(item["categories"])

        position = item["position"]

        inside = False

        if item["object_type"] == "n":

            if position is not None:

                located_nodes += 1

                inside = inside_legacy_box(
                    region, *position
                )

                if inside:

                    inside_nodes += 1

                    legacy.update(
                        item["categories"]
                    )

            else:

                unresolved_nodes += 1

        if not item["named"]:

            unnamed.update(
                item["categories"]
            )

            if inside:

                unnamed_legacy.update(
                    item["categories"]
                )

        if not item["elevation_tag_present"]:

            for category in item["categories"]:

                if category in {
                    "natural=peak",
                    "natural=hill"
                }:

                    missing_elevation[
                        category
                    ] += 1

    return {
        "source_country_code": region,
        "countrywide_matching_objects": total,
        "countrywide_object_types": dict(types),
        "countrywide_category_counts": dict(counts),
        "countrywide_unnamed_categories": dict(unnamed),
        "countrywide_missing_elevation_tags": dict(
            missing_elevation
        ),
        "located_nodes": located_nodes,
        "unresolved_nodes": unresolved_nodes,
        "legacy_preview_nodes": inside_nodes,
        "legacy_preview_categories": dict(legacy),
        "legacy_preview_unnamed_categories": dict(
            unnamed_legacy
        ),
        "regional_quota_used": False,
        "mandatory_name_filter": False,
        "minimum_height_filter": False,
        "region_assignment_verified": False,
        "coverage_complete": False,
        "navigation_verified": False,
        "public_release_approved": False
    }
