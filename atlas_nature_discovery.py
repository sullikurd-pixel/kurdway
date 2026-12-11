"""Nature discovery with explicit source classification.

No inferred swimming safety, drinking water quality,
seasonal flow, public access or trail availability.
"""

import json
from collections import Counter
from copy import deepcopy
import math

from atlas_destination_engine import (
    destination_record,
    destination_rank,
    geometry_reference,
    parse_tags,
    valid_coordinate,
    REGIONS,
    LANGUAGES
)

from atlas_hidden_gems import distance_km

NATURE_CATEGORIES = frozenset({
    "waterfall",
    "lake",
    "river",
    "forest",
    "valley",
    "hot_spring",
    "glacier",
    "viewpoint"
})

WATER_CATEGORIES = frozenset({
    "waterfall", "lake", "river", "hot_spring"
})

SORT_MODES = frozenset({
    "documented", "nearest", "name"
})

MAX_RESULTS = 100


def finite_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and -1e12 <= value <= 1e12
        and math.isfinite(value)
    )


def tag_value(tags, key):

    value = tags.get(key)

    if isinstance(value, str):
        return value.strip().casefold()

    return ""


def classify_nature(category, tags):

    if (
        category not in NATURE_CATEGORIES
        or not isinstance(tags, dict)
    ):
        return "excluded"

    natural = tag_value(tags, "natural")
    water = tag_value(tags, "water")
    amenity = tag_value(tags, "amenity")
    leisure = tag_value(tags, "leisure")
    man_made = tag_value(tags, "man_made")
    waterway = tag_value(tags, "waterway")
    landuse = tag_value(tags, "landuse")
    tourism = tag_value(tags, "tourism")

    # Explicit conflicting source tags.
    if category in WATER_CATEGORIES:

        if (
            amenity == "fountain"
            or leisure in {
                "swimming_pool", "water_park"
            }
            or man_made == "fountain"
            or natural == "fountain"
        ):
            return "classification_conflict"

    if category == "lake":

        if water in {
            "reservoir",
            "wastewater",
            "basin",
            "pond",
            "swimming_pool"
        }:
            return "classification_conflict"

        if landuse in {
            "reservoir", "basin"
        }:
            return "classification_conflict"

        if (
            natural == "water"
            and water == "lake"
        ):
            return "explicit_source_match"

    if category == "waterfall":

        if waterway == "waterfall":
            return "explicit_source_match"

    if category == "river":

        if waterway == "river" or water == "river":
            return "explicit_source_match"

    if category == "forest":

        if (
            leisure in {"park", "garden"}
            and natural != "wood"
            and landuse != "forest"
        ):
            return "classification_conflict"

        if natural == "wood" or landuse == "forest":
            return "explicit_source_match"

    if category == "valley" and natural == "valley":
        return "explicit_source_match"

    if category == "glacier" and natural == "glacier":
        return "explicit_source_match"

    if category == "hot_spring" and natural == "hot_spring":
        return "explicit_source_match"

    if category == "viewpoint" and tourism == "viewpoint":
        return "explicit_source_match"

    # Imported records may not retain all original tags.
    return "catalogue_category_only"


def nature_profile(feature, tags, origin=None):

    result = deepcopy(feature)
    p = result["properties"]

    classification = classify_nature(
        p["category"], tags
    )

    if classification in {
        "excluded", "classification_conflict"
    }:
        return None

    distance = None

    if origin is not None:

        distance = distance_km(
            origin,
            result["geometry"]["coordinates"]
        )

    seasonal = tag_value(tags, "seasonal")
    intermittent = tag_value(tags, "intermittent")

    p.update({
        "discovery_type": "nature_candidate",
        "classification": classification,
        "classification_independently_verified": False,

        "distance_km": (
            round(distance, 3)
            if distance is not None
            else None
        ),

        "distance_type": (
            "straight_line"
            if distance is not None
            else None
        ),

        "seasonal_source_tag": (
            seasonal
            if seasonal in {
                "yes", "no", "spring", "summer",
                "autumn", "winter"
            }
            else None
        ),

        "intermittent_source_tag": (
            intermittent
            if intermittent in {"yes", "no"}
            else None
        ),

        "waterfall_height_m": None,
        "current_water_flow": None,
        "water_temperature_c": None,
        "water_depth_m": None,
        "water_quality": "unknown",
        "swimming_safety": "unknown",
        "drinking_water_safety": "unknown",

        "weather_verified": False,
        "hazards_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "field_review_required": True
    })

    return result


def nature_rank(feature, sort, origin=None):

    p = feature["properties"]

    quality = (
        p["classification"] != "explicit_source_match",
        destination_rank(feature)
    )

    if sort == "nearest":

        return (
            distance_km(
                origin,
                feature["geometry"]["coordinates"]
            ),
            quality
        )

    if sort == "name":

        return (
            p["name"].casefold(),
            feature["id"]
        )

    return quality


def discover_nature(
    db,
    region="all",
    category="all",
    language="en",
    sort="documented",
    limit=30,
    origin=None,
    radius_km=None,
    strict=False
):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if category not in {"all", *NATURE_CATEGORIES}:
        raise ValueError("Invalid category")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if sort not in SORT_MODES:
        raise ValueError("Invalid sort")

    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError("Invalid limit")

    if type(strict) is not bool:
        raise ValueError("Invalid strict filter")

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

    categories = sorted(
        NATURE_CATEGORIES
        if category == "all"
        else [category]
    )

    category_parameter = json.dumps(categories)

    if region == "all":

        sql = """
            SELECT region, osm_type, osm_id,
                   category, tags, geometry
            FROM public_geo_expansion
            WHERE category IN (
                SELECT value FROM json_each(?)
            )
        """

        parameters = (category_parameter,)

    else:

        sql = """
            SELECT region, osm_type, osm_id,
                   category, tags, geometry
            FROM public_geo_expansion
            WHERE region=?
            AND category IN (
                SELECT value FROM json_each(?)
            )
        """

        parameters = (
            region,
            category_parameter
        )

    unique = {}
    diagnostics = Counter()

    for r, osm_type, i, cat, raw, geo in db.execute(
        sql, parameters
    ):

        diagnostics["scanned"] += 1

        tags = parse_tags(raw)

        if tags is None:

            diagnostics["invalid_tags"] += 1
            continue

        classification = classify_nature(cat, tags)

        if classification == "classification_conflict":

            diagnostics["classification_conflicts"] += 1
            continue

        if strict and classification != "explicit_source_match":

            diagnostics["strict_filter_excluded"] += 1
            continue

        point = geometry_reference(geo)

        if point is None:

            diagnostics["invalid_geometry"] += 1
            continue

        if not all(finite_number(v) for v in point):

            diagnostics["invalid_geometry"] += 1
            continue

        if radius_km is not None:

            if distance_km(origin, point) > radius_km:

                diagnostics["outside_radius"] += 1
                continue

        feature = destination_record(
            region=r,
            osm_type=osm_type,
            osm_id=i,
            category=cat,
            tags=tags,
            longitude=point[0],
            latitude=point[1],
            language=language,
            position_type="geometry_reference"
        )

        if feature is None:

            diagnostics["invalid_destination"] += 1
            continue

        feature = nature_profile(
            feature, tags, origin
        )

        if feature is None:
            continue

        identity = feature["id"]
        previous = unique.get(identity)

        if previous is not None:

            diagnostics["duplicate_observations"] += 1

        if (
            previous is None
            or nature_rank(feature, sort, origin)
            < nature_rank(previous, sort, origin)
        ):

            unique[identity] = feature

    rows = sorted(
        unique.values(),
        key=lambda f: nature_rank(f, sort, origin)
    )[:limit]

    return {
        "type": "FeatureCollection",
        "features": rows,
        "region": region,
        "category": category,
        "language": language,
        "sort": sort,
        "strict_source_classification": strict,
        "matching_records": len(unique),
        "diagnostics": dict(diagnostics),
        "coverage_complete": False,
        "navigation_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "attribution": (
            "© OpenStreetMap contributors (ODbL)"
        )
    }
