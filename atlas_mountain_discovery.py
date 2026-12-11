"""Source-preserving mountain discovery.

Elevation is recorded source elevation, not
prominence, climbing difficulty or route ascent.
"""

import math
import re

from copy import deepcopy

from atlas_destination_engine import (
    destination_record,
    destination_rank,
    parse_tags,
    valid_coordinate,
    REGIONS,
    LANGUAGES
)

from atlas_hidden_gems import distance_km

MAX_RESULTS = 100

SORT_MODES = frozenset({
    "documented",
    "highest",
    "nearest",
    "name"
})

NUMBERED_LABEL = re.compile(
    r"^\s*\d+(?:[.,]\d+)?"
    r"(?:\s*(?:m|hill|peak|a|b))?\s*$",
    re.IGNORECASE
)


def finite_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and -1e12 <= value <= 1e12
        and math.isfinite(value)
    )


def elevation_band(value):

    if not finite_number(value):
        return "unknown"

    if not -500 <= value <= 9000:
        return "unknown"

    if value < 1000:
        return "below_1000m"

    if value < 2000:
        return "1000_1999m"

    if value < 3000:
        return "2000_2999m"

    if value < 4000:
        return "3000_3999m"

    return "4000m_and_above"


def mountain_profile(feature, origin=None):

    result = deepcopy(feature)

    p = result["properties"]

    if p["category"] not in {"mountain", "peak"}:

        raise ValueError("Not a mountain record")

    elevation = p.get("elevation_m")

    distance = None

    if origin is not None:

        distance = round(
            distance_km(
                origin,
                result["geometry"]["coordinates"]
            ), 3
        )

    p.update({
        "discovery_type": "mountain_candidate",

        "elevation_band": elevation_band(elevation),

        "elevation_source": (
            "OpenStreetMap"
            if elevation_band(elevation) != "unknown"
            else None
        ),

        "elevation_independently_verified": False,

        "numbered_label": bool(
            NUMBERED_LABEL.fullmatch(p["name"])
        ),

        "distance_km": distance,

        "distance_type": (
            "straight_line"
            if distance is not None
            else None
        ),

        "prominence_m": None,
        "route_ascent_m": None,
        "route_distance_km": None,
        "estimated_hiking_hours": None,
        "difficulty": "unknown",

        "trailhead_verified": False,
        "summit_access_verified": False,
        "weather_verified": False,
        "hazards_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "visit_recommended": False
    })

    return result


def mountain_rank(feature, sort):

    p = feature["properties"]

    elevation = p.get("elevation_m")
    numbered = p["numbered_label"]

    if sort == "highest":

        return (
            elevation is None,
            -elevation if elevation is not None else 0,
            numbered,
            destination_rank(feature)
        )

    if sort == "nearest":

        distance = p["distance_km"]

        return (
            distance is None,
            distance if distance is not None else 0,
            numbered,
            destination_rank(feature)
        )

    if sort == "name":

        return (
            numbered,
            p["name"].casefold(),
            feature["id"]
        )

    return (
        numbered,
        elevation is None,
        destination_rank(feature)
    )


def discover_mountains(
    db,
    region="all",
    language="en",
    sort="documented",
    limit=30,
    min_elevation=None,
    max_elevation=None,
    origin=None,
    radius_km=None
):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if sort not in SORT_MODES:
        raise ValueError("Invalid sort mode")

    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError("Invalid limit")

    for value in (min_elevation, max_elevation):

        if value is not None and (
            not finite_number(value)
            or not -500 <= value <= 9000
        ):

            raise ValueError("Invalid elevation filter")

    if (
        min_elevation is not None
        and max_elevation is not None
        and min_elevation > max_elevation
    ):

        raise ValueError("Inverted elevation range")

    if origin is not None and (
        not isinstance(origin, (list, tuple))
        or len(origin) != 2
        or not all(finite_number(v) for v in origin)
        or not valid_coordinate(*origin)
    ):

        raise ValueError("Invalid origin")

    if sort == "nearest" and origin is None:
        raise ValueError("Origin required")

    if radius_km is not None and (
        origin is None
        or not finite_number(radius_km)
        or not 0 < radius_km <= 2000
    ):

        raise ValueError("Invalid radius")

    unique = {}

    sql = """
        SELECT region, osm_id,
               longitude, latitude, tags
        FROM geographic_peaks
        WHERE (?='all' OR region=?)
    """

    for r, i, lon, lat, raw in db.execute(
        sql, (region, region)
    ):

        tags = parse_tags(raw)

        if tags is None:
            continue

        if not (
            finite_number(lon)
            and finite_number(lat)
        ):
            continue

        feature = destination_record(
            region=r,
            osm_type="node",
            osm_id=i,
            category="mountain",
            tags=tags,
            longitude=lon,
            latitude=lat,
            language=language
        )

        if feature is None:
            continue

        p = feature["properties"]
        elevation = p.get("elevation_m")

        if min_elevation is not None and (
            elevation is None
            or elevation < min_elevation
        ):
            continue

        if max_elevation is not None and (
            elevation is None
            or elevation > max_elevation
        ):
            continue

        feature = mountain_profile(
            feature, origin
        )

        if radius_km is not None and (
            distance_km(
                origin,
                feature["geometry"]["coordinates"]
            ) > radius_km
        ):
            continue

        identity = feature["id"]

        previous = unique.get(identity)

        if (
            previous is None
            or mountain_rank(feature, sort)
            < mountain_rank(previous, sort)
        ):

            unique[identity] = feature

    rows = sorted(
        unique.values(),
        key=lambda f: mountain_rank(f, sort)
    )[:limit]

    return {
        "type": "FeatureCollection",
        "features": rows,
        "region": region,
        "language": language,
        "sort": sort,

        "matching_records": len(unique),

        "coverage_complete": False,
        "navigation_verified": False,
        "safety_verified": False,
        "visit_recommended": False,

        "elevation_note": (
            "Recorded source elevation. "
            "Not route ascent or climbing difficulty."
        ),

        "attribution": (
            "© OpenStreetMap contributors (ODbL)"
        )
    }
