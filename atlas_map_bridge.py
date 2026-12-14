"""Private bridge between geographic services and map rendering.

Does not register an HTTP endpoint.
Does not modify the existing map or navigation engine.
"""

import math

from atlas_secure_geographic_service import (
    secure_geographic_viewport
)

from atlas_spatial_index import (
    valid_point,
    validate_viewport,
    SENSITIVE
)

from atlas_spatial_query import validate_filters

from atlas_language_engine import LOCALES

from atlas_staging_names import safe_text

from atlas_unified_registry import encode_identity
from atlas_geographic_service import localized_name

from atlas_category_translation import SOURCE_CATEGORIES

MIN_MAP_ZOOM = 8
MAX_MAP_ZOOM = 24
MAX_PAGE_SIZE = 200


def normalize_map_locale(locale):

    if not isinstance(locale, str):

        raise ValueError("Invalid map locale")

    if locale == "ku":

        return "kmr"

    if locale not in LOCALES:

        raise ValueError("Unsupported map locale")

    return locale


def validate_zoom(zoom):

    if (
        type(zoom) not in (int, float)
        or not 0 <= zoom <= MAX_MAP_ZOOM
        or not math.isfinite(zoom)
    ):

        raise ValueError("Invalid map zoom")

    return zoom


def render_feature(feature):

    if not isinstance(feature, dict):

        raise ValueError("Invalid geographic feature")

    if feature.get("type") != "Feature":

        raise ValueError("Invalid feature type")

    identity = feature.get("id")

    encode_identity(identity)

    props = feature.get("properties")

    if not isinstance(props, dict):

        raise ValueError("Invalid feature properties")

    category = props.get("category")

    if (
        not isinstance(category, str)
        or category not in SOURCE_CATEGORIES
    ):

        raise ValueError("Invalid feature category")

    if (
        category in SENSITIVE
        or props.get("geometry_withheld") is not False
        or props.get("coordinate_conflict") is not False
    ):

        return None

    if props.get("public_release_approved") is not False:

        raise ValueError("Unexpected publication status")

    geometry = feature.get("geometry")

    if geometry is None:

        return None

    if (
        not isinstance(geometry, dict)
        or geometry.get("type") != "Point"
    ):

        raise ValueError("Unsupported map geometry")

    coordinates = geometry.get("coordinates")

    if (
        not isinstance(coordinates, (list, tuple))
        or len(coordinates) != 2
        or not valid_point(*coordinates)
    ):

        raise ValueError("Invalid map coordinates")

    locale = normalize_map_locale(
        props.get("locale")
    )

    label = props.get("category_label")

    if not safe_text(label):

        raise ValueError("Invalid category label")

    name = props.get("name")

    if name is not None and not safe_text(name):

        raise ValueError("Invalid geographic name")

    return {
        "type": "Feature",
        "id": identity,
        "geometry": {
            "type": "Point",
            "coordinates": list(coordinates)
        },
        "properties": {
            "name": name,
            "display_label": name if name else label,
            "display_label_is_category": name is None,
            "category": category,
            "category_label": label,
            "name_status": props.get("name_status"),
            "source_country": props.get("source_country"),
            "locale": locale,
            "direction": LOCALES[locale],
            "translation_status": "draft",
            "name_generated": False,
            "navigation_verified": False,
            "public_release_approved": False
        }
    }


def map_viewport(
    spatial_db,
    name_db,
    language_engine,
    signer,
    snapshot,
    west,
    south,
    east,
    north,
    zoom,
    locale="en",
    country="all",
    category="all",
    cursor=None,
    limit=MAX_PAGE_SIZE
):

    locale = normalize_map_locale(locale)

    validate_zoom(zoom)

    validate_filters(
        country, category, 0, limit
    )

    if limit > MAX_PAGE_SIZE:

        raise ValueError("Map page size exceeded")

    if (
        not valid_point(west, south)
        or not valid_point(east, north)
        or not west < east
        or not south < north
    ):

        raise ValueError("Invalid map bounds")

    if (
        zoom < MIN_MAP_ZOOM
        or east - west > 2
        or north - south > 2
    ):

        if cursor is not None:

            raise ValueError("Invalid deferred cursor")

        return {
            "type": "FeatureCollection",
            "features": [],
            "state": "zoom_in_required",
            "locale": locale,
            "direction": LOCALES[locale],
            "next_cursor": None,
            "more_available": False,
            "deferred": True,
            "public_release_approved": False
        }

    validate_viewport(
        west, south, east, north
    )

    result = secure_geographic_viewport(
        spatial_db,
        name_db,
        language_engine,
        signer,
        snapshot,
        west,
        south,
        east,
        north,
        locale=locale,
        country=country,
        category=category,
        cursor=cursor,
        limit=limit
    )

    features = []
    identities = set()

    for source_feature in result["features"]:

        feature = render_feature(
            source_feature
        )

        if feature is None:

            continue

        if feature["id"] in identities:

            raise RuntimeError(
                "Duplicate map identity"
            )

        # Only attach explicit dialect variants to already releasable points.
        identity = feature["id"]
        encoded = encode_identity(identity)
        for dialect in ("ckb", "kmr"):
            variant = localized_name(name_db, identity, encoded, dialect)
            if variant["source_language"] == dialect and safe_text(variant["name"]):
                feature["properties"][dialect] = variant["name"]
        identities.add(identity)

        features.append(feature)

    return {
        "type": "FeatureCollection",
        "features": features,
        "state": "ready",
        "locale": locale,
        "direction": LOCALES[locale],
        "next_cursor": result["next_cursor"],
        "more_available": result["more_available"],
        "deferred": False,
        "source_features_received": len(
            result["features"]
        ),
        "geometry_withheld_count": (
            len(result["features"]) - len(features)
        ),
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "public_release_approved": False,
        "navigation_verified": False
    }
