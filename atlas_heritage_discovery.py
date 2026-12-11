"""Source-preserving cultural and historical discovery.

Catalogue observations are not independently verified
historical facts, safe destinations or public-access sites.
"""

import re

import json
from collections import Counter
from copy import deepcopy
from urllib.parse import quote

from atlas_destination_engine import (
    destination_record,
    destination_rank,
    geometry_reference,
    parse_tags,
    REGIONS,
    LANGUAGES
)

from atlas_name_registry import extract_names
from atlas_sorani_engine import safe_display_value

HERITAGE_CATEGORIES = frozenset({
    "ruins",
    "castle",
    "fort",
    "museum",
    "monument",
    "archaeological_site",
    "memorial"
})

MAX_RESULTS = 100

WIKIDATA_PATTERN = re.compile(
    r"Q[1-9][0-9]{0,19}"
)

WIKIPEDIA_LANGUAGE = re.compile(
    r"[a-z]{2,12}(?:-[a-z0-9]{2,12}){0,3}"
)



# Explicitly supported Wikipedia editions.
# Extend only after reviewing the edition.
WIKIPEDIA_EDITIONS = frozenset({
    "en", "ckb", "ku", "fa", "ar", "tr",
    "no", "nn", "sv", "da", "de", "fr",
    "es", "it", "nl", "pt", "ru", "hy",
    "az", "el", "he", "uk", "pl", "fi",
    "cs", "ro", "hu", "ka", "ur", "hi",
    "zh", "ja", "ko", "id", "vi"
})


def tag_text(tags, key):

    value = tags.get(key)

    if (
        isinstance(value, str)
        and safe_display_value(value)
    ):

        return value.strip()

    return ""


def classification(category, tags):

    if (
        category not in HERITAGE_CATEGORIES
        or not isinstance(tags, dict)
    ):

        return "excluded"

    historic = tag_text(
        tags, "historic"
    ).casefold()

    tourism = tag_text(
        tags, "tourism"
    ).casefold()

    if category == "museum":

        if tourism == "museum":
            return "explicit_source_match"

    elif historic == category:

        return "explicit_source_match"

    if (
        category == "ruins"
        and historic == "ruins"
    ):

        return "explicit_source_match"

    if (
        historic in HERITAGE_CATEGORIES
        and historic != category
        and category != "museum"
    ):

        return "classification_conflict"

    return "catalogue_category_only"


def source_references(tags):

    references = []

    wikidata = tag_text(tags, "wikidata")

    if WIKIDATA_PATTERN.fullmatch(wikidata):

        references.append({
            "type": "wikidata",
            "source_value": wikidata,
            "url": (
                "https://www.wikidata.org/wiki/"
                + wikidata
            ),
            "independently_verified": False
        })

    wikipedia = tag_text(tags, "wikipedia")

    if ":" in wikipedia:

        language, title = wikipedia.split(":", 1)

        language = language.strip().lower()
        title = title.strip()

        if (
            WIKIPEDIA_LANGUAGE.fullmatch(language)
            and language in WIKIPEDIA_EDITIONS
            and title
            and len(title) <= 300
            and safe_display_value(title)
            and not title.startswith("/")
            and "://" not in title
        ):

            references.append({
                "type": "wikipedia",
                "source_value": wikipedia,
                "url": (
                    f"https://{language}.wikipedia.org/wiki/"
                    + quote(
                        title.replace(" ", "_"),
                        safe=""
                    )
                ),
                "independently_verified": False
            })

    return references


def historical_names(tags):

    return [
        record.to_dict()
        for record in extract_names(tags)
        if (
            record.name_type == "historical"
            and safe_display_value(record.value)
        )
    ]


def heritage_profile(feature, tags):

    result = deepcopy(feature)

    p = result["properties"]

    status = classification(
        p["category"], tags
    )

    if status in {
        "excluded", "classification_conflict"
    }:

        return None

    references = source_references(tags)

    historical = historical_names(tags)

    p.update({
        "discovery_type": "heritage_candidate",

        "classification": status,

        "classification_independently_verified": False,

        "historical_names": historical,

        "historical_name_count": len(historical),

        "historical_references": references,

        "historical_reference_count": len(references),

        "recorded_start_date": (
            tag_text(tags, "start_date") or None
        ),

        "recorded_end_date": (
            tag_text(tags, "end_date") or None
        ),

        "historical_period": None,
        "construction_year_verified": False,
        "historical_facts_verified": False,
        "cultural_affiliation_verified": False,

        "unesco_status_verified": False,

        "opening_hours_verified": False,
        "entrance_fee_verified": False,

        "public_access_verified": False,
        "photography_permission_verified": False,

        "sensitive_site_review_required": (
            p["category"] in {
                "archaeological_site",
                "ruins"
            }
        ),

        "navigation_verified": False,
        "access_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "field_review_required": True
    })

    return result


def heritage_rank(feature):

    p = feature["properties"]

    return (
        p["classification"] != "explicit_source_match",
        -p["historical_reference_count"],
        destination_rank(feature)
    )


def discover_heritage(
    db,
    region="all",
    category="all",
    language="en",
    limit=30,
    strict=False
):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if category not in {"all", *HERITAGE_CATEGORIES}:
        raise ValueError("Invalid category")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):

        raise ValueError("Invalid limit")

    if type(strict) is not bool:
        raise ValueError("Invalid strict filter")

    categories = sorted(
        HERITAGE_CATEGORIES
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

        status = classification(cat, tags)

        if status == "classification_conflict":

            diagnostics["classification_conflicts"] += 1
            continue

        if strict and status != "explicit_source_match":

            diagnostics["strict_excluded"] += 1
            continue

        try:
            point = geometry_reference(geo)
        except (OverflowError, ValueError):
            point = None

        if point is None:

            diagnostics["invalid_geometry"] += 1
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

        feature = heritage_profile(
            feature, tags
        )

        if feature is None:
            continue

        identity = feature["id"]

        previous = unique.get(identity)

        if previous is not None:

            diagnostics["duplicate_observations"] += 1

        if (
            previous is None
            or heritage_rank(feature)
            < heritage_rank(previous)
        ):

            unique[identity] = feature

    rows = sorted(
        unique.values(),
        key=heritage_rank
    )[:limit]

    return {
        "type": "FeatureCollection",
        "features": rows,
        "region": region,
        "category": category,
        "language": language,
        "matching_records": len(unique),
        "diagnostics": dict(diagnostics),
        "strict_source_classification": strict,
        "coverage_complete": False,
        "historical_facts_verified": False,
        "navigation_verified": False,
        "safety_verified": False,
        "visit_recommended": False,
        "public_release_approved": False,
        "attribution": (
            "© OpenStreetMap contributors (ODbL)"
        )
    }
