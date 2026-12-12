"""Private multilingual geographic service.

Not an HTTP endpoint.
Draft labels are not approved for publication.
Missing Kurdish names are never invented.
"""

from atlas_spatial_query import unique_viewport
from atlas_kurdish_display import kurdish_display_profile
from atlas_staging_names import safe_text
from atlas_language_engine import LOCALES
from atlas_spatial_index import SENSITIVE


def parse_cursor(cursor):

    if cursor is None:
        return 0

    if (
        not isinstance(cursor, str)
        or not 1 <= len(cursor) <= 19
        or not cursor.isascii()
        or not cursor.isdigit()
    ):

        raise ValueError("Invalid cursor")

    value = int(cursor)

    if str(value) != cursor or value > 2**63 - 1:

        raise ValueError("Invalid cursor range")

    return value


def english_name(db, identity):

    rows = db.execute("""
        SELECT original_name, source_field
        FROM geographic_names
        WHERE identity = ?
          AND language = 'en'
          AND name_type IN (
              'primary', 'official', 'local'
          )
        ORDER BY
            CASE name_type
                WHEN 'primary' THEN 0
                WHEN 'official' THEN 1
                ELSE 2
            END,
            original_name,
            source_field
    """, (identity,))

    for value, source_field in rows:

        if safe_text(value):

            return {
                "name": value,
                "source_field": source_field,
                "source_language": "en",
                "status": "explicit_source",
                "independently_verified": False
            }

    return {
        "name": None,
        "source_field": None,
        "source_language": None,
        "status": "name_missing",
        "independently_verified": False
    }


def localized_name(db, identity, encoded, locale):

    if locale == "en":
        return english_name(db, encoded)

    profile = kurdish_display_profile(
        db, identity, locale
    )

    return {
        "name": profile["proposed_display_name"],
        "source_field": profile["source_field"],
        "source_language": profile["source_language"],
        "status": profile["status"],
        "independently_verified": False
    }


def identity_position_review(db, identity):

    blocked = db.execute("""
        SELECT 1
        FROM withheld_identities
        WHERE identity = ?
    """, (identity,)).fetchone()

    if blocked:

        return {
            "withheld": True,
            "coordinate_conflict": False
        }

    rows = db.execute("""
        SELECT category,
               longitude,
               latitude,
               review_required
        FROM spatial_observations
        WHERE identity = ?
    """, (identity,))

    positions = set()

    for category, lon, lat, review in rows:

        if review or category in SENSITIVE:

            return {
                "withheld": True,
                "coordinate_conflict": False
            }

        if lon is not None and lat is not None:

            positions.add((lon, lat))

    return {
        "withheld": False,
        "coordinate_conflict": len(positions) > 1
    }


def geographic_viewport(
    spatial_db,
    name_db,
    language_engine,
    west,
    south,
    east,
    north,
    locale="en",
    country="all",
    category="all",
    cursor=None,
    limit=200
):

    if (
        not isinstance(locale, str)
        or locale not in LOCALES
    ):

        raise ValueError("Invalid locale")

    result = unique_viewport(
        spatial_db,
        west,
        south,
        east,
        north,
        country=country,
        category=category,
        after_identity=parse_cursor(cursor),
        limit=limit
    )

    features = []

    for feature in result["features"]:

        encoded = feature["encoded_identity"]

        review = identity_position_review(
            spatial_db, encoded
        )

        if review["withheld"]:
            continue

        label = language_engine.category(
            feature["category"], locale
        )

        name = localized_name(
            name_db,
            feature["identity"],
            encoded,
            locale
        )

        conflict = (
            feature["coordinate_conflict"]
            or review["coordinate_conflict"]
        )

        geometry = (
            None if conflict
            else feature["geometry"]
        )

        features.append({
            "type": "Feature",
            "id": feature["identity"],
            "geometry": geometry,
            "properties": {
                "name": name["name"],
                "name_status": name["status"],
                "name_source_language": name["source_language"],
                "name_source_field": name["source_field"],
                "name_independently_verified": False,
                "name_generated": False,
                "category": feature["category"],
                "category_label": label["text"],
                "category_label_status": "draft",
                "locale": locale,
                "direction": LOCALES[locale],
                "source_country": feature["source_country"],
                "coordinate_conflict": conflict,
                "coordinate_conflict_scope": "spatial_snapshot",
                "geometry_withheld": conflict,
                "linguistic_review_completed": False,
                "region_assignment_verified": False,
                "position_independently_verified": False,
                "navigation_verified": False,
                "public_release_approved": False
            }
        })

    next_cursor = result["next_cursor"]

    return {
        "type": "FeatureCollection",
        "features": features,
        "locale": locale,
        "direction": LOCALES[locale],
        "next_cursor": (
            str(next_cursor)
            if next_cursor is not None
            else None
        ),
        "more_available": result["more_available"],
        "cursor_scope": "same_snapshot_and_filters",
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "translation_status": "draft",
        "public_release_approved": False,
        "navigation_verified": False
    }
