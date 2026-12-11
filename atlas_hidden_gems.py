"""Diverse geographic discovery candidates.

No claims of popularity, rarity, public access,
route suitability or field-verified safety.
"""

import math
from collections import Counter
from copy import deepcopy

from atlas_destination_engine import (
    discover_destinations,
    destination_rank,
    valid_coordinate,
    REGIONS,
    LANGUAGES
)

HIDDEN_CATEGORIES = frozenset({
    "mountain",
    "peak",
    "mountain_range",
    "valley",
    "waterfall",
    "lake",
    "viewpoint",
    "forest",
    "hot_spring",
    "attraction"
})

EXPLORATION_GROUPS = (
    "mountains",
    "nature",
    "scenic"
)

MAX_RESULTS = 50
MAX_CANDIDATES = 300


def distance_km(a, b):
    """Straight-line geodesic approximation."""

    lon1, lat1 = a
    lon2, lat2 = b

    if not (
        valid_coordinate(lon1, lat1)
        and valid_coordinate(lon2, lat2)
    ):
        raise ValueError("Invalid coordinates")

    lat1, lat2 = map(
        math.radians, (lat1, lat2)
    )

    dlat = lat2 - lat1
    dlon = math.radians(lon2 - lon1)

    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 6371.0088 * 2 * math.asin(
        math.sqrt(max(0, min(1, h)))
    )


def eligible(feature):

    if not isinstance(feature, dict):
        return False

    p = feature.get("properties")
    geometry = feature.get("geometry")

    if not isinstance(p, dict):
        return False

    if not isinstance(geometry, dict):
        return False

    if geometry.get("type") != "Point":
        return False

    coordinates = geometry.get("coordinates")

    if (
        not isinstance(coordinates, (list, tuple))
        or len(coordinates) != 2
        or not valid_coordinate(*coordinates)
    ):
        return False

    return (
        p.get("category") in HIDDEN_CATEGORIES
        and p.get("region") in REGIONS
        and p.get("source") == "OpenStreetMap"
        and isinstance(feature.get("id"), str)
        and bool(feature["id"])
        and isinstance(p.get("name"), str)
        and bool(p["name"].strip())
        and p.get("navigation_verified") is False
        and p.get("access_verified") is False
        and p.get("safety_verified") is False
        and p.get("visit_recommended") is False
    )


def discovery_candidate(feature):

    result = deepcopy(feature)

    p = result["properties"]

    p.update({
        "discovery_type": "hidden_gem_candidate",
        "popularity_known": False,
        "rarity_verified": False,
        "hidden_gem_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "field_review_required": True,
        "discovery_reason": (
            "Mapped natural feature; selected "
            "for category and geographic diversity"
        )
    })

    return result


def select_diverse(
    features,
    limit=20,
    min_spacing_km=3.0
):

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid result limit")

    if (
        not isinstance(min_spacing_km, (int, float))
        or isinstance(min_spacing_km, bool)
        or not math.isfinite(min_spacing_km)
        or not 0 <= min_spacing_km <= 100
    ):
        raise ValueError("Invalid spacing")

    unique = {}

    for feature in features:

        if not eligible(feature):
            continue

        identity = feature["id"]
        previous = unique.get(identity)

        if (
            previous is None
            or destination_rank(feature)
            < destination_rank(previous)
        ):

            unique[identity] = feature

    remaining = sorted(
        unique.values(),
        key=destination_rank
    )[:MAX_CANDIDATES]

    selected = []
    categories = Counter()
    regions = Counter()

    while remaining and len(selected) < limit:

        def rank(feature):

            p = feature["properties"]

            coords = feature["geometry"]["coordinates"]

            spacing_conflict = any(
                distance_km(
                    coords,
                    item["geometry"]["coordinates"]
                ) < min_spacing_km
                for item in selected
            )

            return (
                spacing_conflict,
                regions[p["region"]],
                categories[p["category"]],
                destination_rank(feature)
            )

        best = min(remaining, key=rank)

        remaining.remove(best)

        p = best["properties"]

        categories[p["category"]] += 1
        regions[p["region"]] += 1

        selected.append(
            discovery_candidate(best)
        )

    return selected


def discover_hidden_gems(
    db,
    region="all",
    language="en",
    limit=20
):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid result limit")

    candidates = []

    requested_regions = (
        sorted(REGIONS)
        if region == "all"
        else [region]
    )

    for requested_region in requested_regions:

        regional_candidates = []

        for group in EXPLORATION_GROUPS:

            data = discover_destinations(
                db,
                region=requested_region,
                group=group,
                language=language,
                limit=100
            )

            regional_candidates.extend(
                data["features"]
            )

        candidates.extend(
            select_diverse(
                regional_candidates,
                limit=min(MAX_RESULTS, limit * 2)
            )
        )

    selected = select_diverse(
        candidates,
        limit=limit
    )

    return {
        "type": "FeatureCollection",
        "features": selected,
        "region": region,
        "language": language,
        "ranking": "geographic_category_diversity",
        "discovery_type": "hidden_gem_candidates",
        "coverage_complete": False,
        "popularity_known": False,
        "navigation_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "attribution": (
            "© OpenStreetMap contributors (ODbL)"
        )
    }
