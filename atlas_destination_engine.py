"""Source-preserving regional destination discovery."""

import json
import math
import re

from atlas_name_registry import extract_names
from atlas_smart_names import smart_name
from atlas_sorani_engine import safe_display_value

REGIONS = frozenset({"ir", "iq", "tr", "sy"})

LANGUAGES = frozenset({
    "en", "ckb", "kmr", "ku",
    "fa", "ar", "tr", "nb", "sv"
})

DISCOVERY = {
    "mountains": frozenset({
        "mountain", "peak",
        "mountain_range", "valley"
    }),
    "nature": frozenset({
        "forest", "lake", "river",
        "waterfall", "hot_spring",
        "glacier", "valley"
    }),
    "heritage": frozenset({
        "ruins", "castle", "fort",
        "museum", "monument",
        "archaeological_site", "memorial"
    }),
    "scenic": frozenset({
        "viewpoint", "waterfall",
        "mountain", "lake", "valley"
    }),
    "places": frozenset({
        "city", "town", "village",
        "hamlet", "attraction"
    })
}

DESTINATION_CATEGORIES = frozenset().union(
    *DISCOVERY.values()
)

ID_PATTERN = re.compile(
    r"^[1-9][0-9]{0,19}$"
)

MAX_RESULTS = 100
MAX_TAG_BYTES = 65536


def valid_coordinate(lon, lat):

    return (
        isinstance(lon, (int, float))
        and not isinstance(lon, bool)
        and isinstance(lat, (int, float))
        and not isinstance(lat, bool)
        and math.isfinite(lon)
        and math.isfinite(lat)
        and -180 <= lon <= 180
        and -90 <= lat <= 90
    )


def parse_tags(raw):

    if not isinstance(raw, str):
        return None

    if len(raw.encode(
        "utf-8", errors="replace"
    )) > MAX_TAG_BYTES:
        return None

    try:
        tags = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None

    return tags if isinstance(tags, dict) else None


def elevation_value(tags):

    value = tags.get("ele")

    if not isinstance(value, (str, int, float)):
        return None

    if isinstance(value, bool):
        return None

    try:

        result = float(
            str(value).strip()
            .removesuffix("m").strip()
        )

    except (ValueError, TypeError, OverflowError):
        return None

    if not math.isfinite(result):
        return None

    return result if -500 <= result <= 9000 else None


def reference_present(tags, keys):

    return any(
        isinstance(tags.get(key), str)
        and safe_display_value(tags[key])
        for key in keys
    )


def destination_record(
    *,
    region,
    osm_type,
    osm_id,
    category,
    tags,
    longitude,
    latitude,
    language="en",
    position_type="mapped_point"
):

    if (
        region not in REGIONS
        or language not in LANGUAGES
        or category not in DESTINATION_CATEGORIES
        or osm_type not in {"node", "way", "relation"}
        or not ID_PATTERN.fullmatch(str(osm_id))
        or not valid_coordinate(longitude, latitude)
        or not isinstance(tags, dict)
        or position_type not in {
            "mapped_point", "geometry_reference"
        }
    ):
        return None

    names = [
        record
        for record in extract_names(tags)
        if record.name_type in {"primary", "official"}
        and safe_display_value(record.value)
        and any(char.isalpha() for char in record.value)
    ]

    if not names:
        return None

    selected = smart_name(
        tags, language, names[0].value, region
    )

    name = selected["name"]

    if (
        not safe_display_value(name)
        or not any(char.isalpha() for char in name)
    ):
        return None

    elevation = elevation_value(tags)

    heritage = reference_present(
        tags, ("wikipedia", "wikidata")
    )

    # Rank available descriptive data only.
    # This is not a safety or destination quality score.
    reasons = ["recorded_name"]

    if selected["exact_language"]:
        reasons.append("requested_language_recorded")

    if elevation is not None:
        reasons.append("recorded_elevation")

    if heritage:
        reasons.append("heritage_reference_present")

    groups = sorted(
        group
        for group, categories in DISCOVERY.items()
        if category in categories
    )

    identity = f"osm:{osm_type}:{osm_id}"

    return {
        "type": "Feature",
        "id": identity,
        "geometry": {
            "type": "Point",
            "coordinates": [longitude, latitude]
        },
        "properties": {
            "name": name,
            "region": region,
            "category": category,
            "discovery_groups": groups,
            "osm_type": osm_type,
            "osm_id": str(osm_id),
            "source": "OpenStreetMap",
            "source_url": (
                "https://www.openstreetmap.org/"
                f"{osm_type}/{osm_id}"
            ),
            "name_language": selected["language"],
            "name_source_field": selected["source_field"],
            "name_exact_language": selected["exact_language"],
            "name_generated": False,
            "name_independently_verified": False,
            "elevation_m": elevation,
            "heritage_reference_present": heritage,
            "data_completeness_score": len(reasons),
            "ranking_reasons": reasons,
            "position_type": position_type,
            "verification": "unverified",
            "navigation_verified": False,
            "access_verified": False,
            "safety_verified": False,
            "photo_verified": False,
            "visit_recommended": False
        }
    }


def geometry_reference(raw):

    """Return a catalogue reference, never a trailhead."""

    if not isinstance(raw, str):
        return None

    if len(raw) > 2_000_000:
        return None

    try:

        geometry = json.loads(raw)

        if not isinstance(geometry, dict):
            return None

        coordinates = geometry.get("coordinates")

        for _ in range(8):

            if not isinstance(coordinates, list):
                return None

            if not coordinates:
                return None

            if isinstance(coordinates[0], list):
                coordinates = coordinates[0]
                continue

            if (
                len(coordinates) >= 2
                and valid_coordinate(
                    coordinates[0], coordinates[1]
                )
            ):
                return coordinates[:2]

            return None

    except (ValueError, TypeError, RecursionError):
        return None

    return None


def destination_rank(feature):

    p = feature["properties"]

    return (
        -p["data_completeness_score"],
        p["position_type"] != "mapped_point",
        p["name"].casefold(),
        p["region"],
        p["category"],
        feature["id"]
    )


def unique_destinations(features, limit=30):

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid result limit")

    unique = {}

    for feature in features:

        if feature is None:
            continue

        identity = feature["id"]
        previous = unique.get(identity)

        if (
            previous is None
            or destination_rank(feature)
            < destination_rank(previous)
        ):
            unique[identity] = feature

    return sorted(
        unique.values(),
        key=destination_rank
    )[:limit]


def discover_destinations(
    db,
    region="all",
    group="all",
    language="en",
    limit=30
):

    if region not in {"all", *REGIONS}:
        raise ValueError("Invalid region")

    if group not in {"all", *DISCOVERY}:
        raise ValueError("Invalid discovery group")

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid limit")

    categories = sorted(
        DESTINATION_CATEGORIES
        if group == "all"
        else DISCOVERY[group]
    )


    def records():

        queries = (
            """
                SELECT region, osm_id,
                       longitude, latitude,
                       'mountain', tags
                FROM geographic_peaks
                WHERE (?='all' OR region=?)
                AND 'mountain' IN (
                    SELECT value FROM json_each(?)
                )
            """,
            """
                SELECT region, osm_id,
                       longitude, latitude,
                       kind, names
                FROM geographic_places
                WHERE (?='all' OR region=?)
                AND kind IN (
                    SELECT value FROM json_each(?)
                )
            """
        )

        for sql in queries:

            for r, i, lon, lat, cat, raw in db.execute(
                sql, (region, region, json.dumps(list(categories)))
            ):

                tags = parse_tags(raw)

                if tags is None:
                    continue

                yield destination_record(
                    region=r,
                    osm_type="node",
                    osm_id=i,
                    category=cat,
                    tags=tags,
                    longitude=lon,
                    latitude=lat,
                    language=language
                )

        sql = """
            SELECT region, osm_type, osm_id,
                   category, tags, geometry
            FROM public_geo_expansion
            WHERE (?='all' OR region=?)
            AND category IN (
                SELECT value FROM json_each(?)
            )
        """

        for r, t, i, cat, raw, geo in db.execute(
            sql, (region, region, json.dumps(list(categories)))
        ):

            tags = parse_tags(raw)
            point = geometry_reference(geo)

            if tags is None or point is None:
                continue

            yield destination_record(
                region=r,
                osm_type=t,
                osm_id=i,
                category=cat,
                tags=tags,
                longitude=point[0],
                latitude=point[1],
                language=language,
                position_type="geometry_reference"
            )

    return {
        "type": "FeatureCollection",
        "features": unique_destinations(
            records(), limit
        ),
        "region": region,
        "discovery_group": group,
        "ranking": "descriptive_data_completeness",
        "coverage_complete": False,
        "navigation_verified": False,
        "safety_verified": False,
        "attribution": (
            "© OpenStreetMap contributors (ODbL)"
        )
    }
