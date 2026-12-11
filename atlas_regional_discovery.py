"""Interest-based geographic discovery.

This module ranks catalogue candidates, not verified
travel recommendations, route safety or accessibility.
"""

from collections import Counter
from copy import deepcopy
import re

from atlas_destination_engine import (
    destination_rank,
    REGIONS,
    LANGUAGES
)

from atlas_hidden_gems import distance_km
from atlas_mountain_discovery import discover_mountains
from atlas_nature_discovery import discover_nature
from atlas_heritage_discovery import discover_heritage

MAX_RESULTS = 50

INTERESTS = {
    "mountains": {
        "mountain", "peak"
    },
    "nature": {
        "waterfall", "lake", "river",
        "forest", "valley", "hot_spring",
        "glacier", "viewpoint"
    },
    "photography": {
        "mountain", "peak", "waterfall",
        "lake", "valley", "viewpoint"
    },
    "heritage": {
        "castle", "fort", "museum",
        "monument", "memorial",
        "ruins", "archaeological_site"
    },
    "hidden_gems": {
        "mountain", "peak", "waterfall",
        "lake", "forest", "valley",
        "viewpoint", "hot_spring"
    },
    "mixed": {
        "mountain", "peak", "waterfall",
        "lake", "forest", "valley",
        "viewpoint", "castle",
        "museum", "monument"
    }
}

MOUNTAIN_TYPES = {"mountain", "peak"}

SENSITIVE_HERITAGE = {
    "ruins", "archaeological_site"
}

SUSPICIOUS_NAME = re.compile(
    r"\b(?:pharmacy|drugstore|hospital|"
    r"supermarket|shopping mall|fountain)\b",
    re.IGNORECASE
)


def valid_preferences(
    region, interest, language, limit
):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if interest not in INTERESTS:
        raise ValueError("Invalid interest")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid limit")


def eligible_candidate(feature, interest):

    p = feature["properties"]

    category = p.get("category")
    name = p.get("name", "")

    if category not in INTERESTS[interest]:
        return False

    if p.get("source") != "OpenStreetMap":
        return False

    if not isinstance(name, str):
        return False

    if not name.strip():
        return False

    if SUSPICIOUS_NAME.search(name):
        return False

    if category in SENSITIVE_HERITAGE:
        return False

    if p.get("sensitive_site_review_required"):
        return False

    if p.get("classification") == (
        "classification_conflict"
    ):
        return False

    if any(
        p.get(flag) is not False
        for flag in (
            "navigation_verified",
            "access_verified",
            "safety_verified",
            "visit_recommended"
        )
    ):
        return False

    return True


def explain_candidate(feature, interest):

    result = deepcopy(feature)
    p = result["properties"]

    reasons = [
        "matches_selected_interest",
        "mapped_source_available"
    ]

    if p.get("name_exact_language"):
        reasons.append(
            "requested_language_recorded"
        )

    if p.get("classification") == (
        "explicit_source_match"
    ):
        reasons.append(
            "source_category_supported"
        )

    if p.get("elevation_m") is not None:
        reasons.append(
            "recorded_elevation_available"
        )

    if p.get("historical_reference_count", 0):
        reasons.append(
            "historical_reference_present"
        )

    p.update({
        "selected_interest": interest,
        "selection_reasons": reasons,
        "discovery_type": "regional_candidate",
        "personal_tracking_used": False,
        "popularity_known": False,
        "rarity_verified": False,
        "photography_quality_verified": False,
        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "public_release_approved": False
    })

    return result


def quality_rank(feature):

    p = feature["properties"]

    return (
        p.get("numbered_label", False),
        p.get("classification") == (
            "catalogue_category_only"
        ),
        destination_rank(feature)
    )


def balanced_selection(
    candidates, interest, limit=20
):

    valid_preferences(
        "all", interest, "en", limit
    )

    unique = {}

    for feature in candidates:

        if not eligible_candidate(
            feature, interest
        ):
            continue

        identity = feature["id"]
        previous = unique.get(identity)

        if (
            previous is None
            or quality_rank(feature)
            < quality_rank(previous)
        ):
            unique[identity] = feature

    remaining = sorted(
        unique.values(),
        key=quality_rank
    )

    regions = Counter()
    categories = Counter()

    selected = []

    while remaining and len(selected) < limit:

        def rank(feature):

            p = feature["properties"]

            return (
                regions[p["region"]],
                categories[p["category"]],
                any(
                    distance_km(
                        feature["geometry"]["coordinates"],
                        item["geometry"]["coordinates"]
                    ) < 3
                    for item in selected
                ),
                quality_rank(feature)
            )

        best = min(
            remaining, key=rank
        )

        remaining.remove(best)

        p = best["properties"]

        regions[p["region"]] += 1
        categories[p["category"]] += 1

        selected.append(
            explain_candidate(best, interest)
        )

    return selected


def discover_region(
    db,
    region="all",
    interest="mixed",
    language="en",
    limit=20
):

    valid_preferences(
        region, interest, language, limit
    )

    requested_regions = (
        sorted(REGIONS)
        if region == "all"
        else [region]
    )

    categories = INTERESTS[interest]

    candidates = []

    for current_region in requested_regions:

        if categories & MOUNTAIN_TYPES:

            data = discover_mountains(
                db,
                region=current_region,
                language=language,
                limit=40
            )

            candidates.extend(
                data["features"]
            )

        for category in sorted(
            categories - MOUNTAIN_TYPES
        ):

            if category in SENSITIVE_HERITAGE:
                continue

            if category in INTERESTS["heritage"]:

                data = discover_heritage(
                    db,
                    region=current_region,
                    language=language,
                    category=category,
                    limit=20
                )

            else:

                data = discover_nature(
                    db,
                    region=current_region,
                    language=language,
                    category=category,
                    limit=20
                )

            candidates.extend(
                data["features"]
            )

    rows = balanced_selection(
        candidates, interest, limit
    )

    return {
        "type": "FeatureCollection",
        "features": rows,
        "region": region,
        "interest": interest,
        "language": language,
        "candidate_pool_size": len(candidates),
        "returned": len(rows),

        "regional_distribution": dict(
            Counter(
                f["properties"]["region"]
                for f in rows
            )
        ),

        "category_distribution": dict(
            Counter(
                f["properties"]["category"]
                for f in rows
            )
        ),

        "ranking": (
            "interest_region_category_diversity"
        ),

        "personal_tracking_used": False,
        "coverage_complete": False,
        "navigation_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "public_release_approved": False,

        "attribution": (
            "© OpenStreetMap contributors (ODbL)"
        )
    }
