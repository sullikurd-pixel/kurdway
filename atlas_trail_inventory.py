"""Source-preserving trail inventory.

OSM objects are candidates, not verified hiking routes.
"""

from collections import Counter

from atlas_pbf_inventory import (
    parse_opl,
    CATEGORIES
)

GROUPS = {
    key: CATEGORIES[key]
    for key in ("highway", "route")
}

ALLOWED = frozenset(
    key + "=" + value
    for key, values in GROUPS.items()
    for value in values
)


def expressions():

    return [
        "nwr/" + key + "=" + ",".join(values)
        for key, values in GROUPS.items()
    ]


def trail_inventory(lines):

    categories = Counter()
    unnamed = Counter()
    types = Counter()
    identities = set()

    for line in lines:

        if not line.strip():
            continue

        item = parse_opl(line)

        matches = [
            value
            for value in item["categories"]
            if value in ALLOWED
        ]

        if not matches:
            continue

        identity = item["identity"]

        if identity in identities:
            raise ValueError(
                "Duplicate source identity"
            )

        identities.add(identity)

        types[item["object_type"]] += 1

        categories.update(matches)

        if not item["named"]:
            unnamed.update(matches)

    return {
        "matching_objects": len(identities),
        "category_counts": dict(categories),
        "unnamed_categories": dict(unnamed),
        "object_types": dict(types),
        "mandatory_name_filter": False,
        "minimum_length_filter": False,
        "regional_quota_used": False,
        "geometry_reconstructed": False,
        "routing_graph_built": False,
        "access_verified": False,
        "navigation_verified": False,
        "safety_verified": False,
        "coverage_complete": False,
        "public_release_approved": False
    }
