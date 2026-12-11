"""Bounded geographic collection and staging.

No mandatory name, elevation or popularity.
No production database writes.
"""

import json
import math

from urllib.request import Request, build_opener
from atlas_network_security import validate_source_url, NoRedirectHandler
from urllib.parse import urlencode

ENDPOINT = "https://overpass-api.de/api/interpreter"

MAX_RESPONSE_BYTES = 16 * 1024 * 1024

SELECTORS = (
    ("nwr", "natural", (
        "peak", "hill", "saddle", "ridge",
        "arete", "valley", "mountain_range",
        "cave_entrance", "spring", "hot_spring",
        "wetland", "wood", "water", "glacier",
        "cliff", "rock", "sinkhole"
    )),
    ("nwr", "place", (
        "city", "town", "village", "hamlet",
        "isolated_dwelling", "locality",
        "suburb", "neighbourhood"
    )),
    ("nwr", "tourism", (
        "camp_site", "picnic_site",
        "alpine_hut", "wilderness_hut",
        "viewpoint", "attraction", "museum"
    )),
    ("way", "highway", (
        "path", "footway", "track",
        "steps", "bridleway"
    )),
    ("nwr", "waterway", (
        "waterfall", "river", "stream"
    )),
    ("nwr", "historic", (
        "castle", "fort", "ruins",
        "archaeological_site",
        "monument", "memorial"
    )),
    ("nwr", "amenity", (
        "shelter", "drinking_water",
        "toilets"
    )),
    ("nwr", "landuse", (
        "forest",
    ))
)


def valid_bbox(bbox):

    if not isinstance(bbox, (tuple, list)):
        return False

    if len(bbox) != 4:
        return False

    if not all(
        type(v) in (int, float)
        and -180 <= v <= 180
        and math.isfinite(v)
        for v in bbox
    ):
        return False

    south, west, north, east = bbox

    return (
        -90 <= south < north <= 90
        and -180 <= west < east <= 180
        and north - south <= 0.1
        and east - west <= 0.1
    )


def build_query(bbox):

    if not valid_bbox(bbox):
        raise ValueError("Invalid collection area")

    area = ",".join(
        f"{v:.6f}" for v in bbox
    )

    statements = []

    for object_type, key, values in SELECTORS:

        pattern = "|".join(values)

        statements.append(
            f'{object_type}["{key}"~'
            f'"^({pattern})$"]({area});'
        )

    return (
        "[out:json][timeout:45]"
        "[maxsize:134217728];\n"
        "(\n"
        + "\n".join(statements)
        + "\n);\nout body geom;"
    )


def validate_response(data):

    if not isinstance(data, dict):
        raise ValueError("Invalid source response")

    if data.get("remark"):
        raise ValueError("Incomplete source response")

    elements = data.get("elements")

    if not isinstance(elements, list):
        raise ValueError("Missing source elements")

    identities = set()

    for element in elements:

        if not isinstance(element, dict):
            raise ValueError("Invalid source element")

        object_type = element.get("type")
        osm_id = element.get("id")

        if object_type not in {
            "node", "way", "relation"
        }:
            raise ValueError("Invalid object type")

        if (
            type(osm_id) is not int
            or not 0 < osm_id < 2**63
        ):
            raise ValueError("Invalid OSM identity")

        identity = (object_type, osm_id)

        if identity in identities:
            raise ValueError("Duplicate source identity")

        identities.add(identity)

        tags = element.get("tags", {})

        if not isinstance(tags, dict):
            raise ValueError("Invalid source tags")

    return elements


def fetch_area(bbox):

    query = build_query(bbox)

    request = Request(
        ENDPOINT,
        data=urlencode({
            "data": query
        }).encode("utf-8"),
        headers={
            "User-Agent": (
                "KurdWay-Geographic-Development/19.8"
            ),
            "Accept": "application/json"
        }
    )

    validate_source_url(request.full_url, "overpass-api.de")
    opener = build_opener(NoRedirectHandler())
    with opener.open(request, timeout=75) as response:

        raw = response.read(
            MAX_RESPONSE_BYTES + 1
        )

    if len(raw) > MAX_RESPONSE_BYTES:

        raise ValueError(
            "Response exceeds staging limit"
        )

    data = json.loads(raw)

    validate_response(data)

    return data


def source_identity(element):

    return (
        element["type"],
        element["id"]
    )


def recorded_categories(element):

    tags = element.get("tags", {})

    categories = set()

    for _, key, values in SELECTORS:

        value = tags.get(key)

        if (
            isinstance(value, str)
            and value in values
        ):

            categories.add(value)

    return sorted(categories)


def has_recorded_name(element):

    tags = element.get("tags", {})

    return any(
        (
            key == "name"
            or key.startswith("name:")
        )
        and isinstance(value, str)
        and bool(value.strip())
        for key, value in tags.items()
        if isinstance(key, str)
    )
