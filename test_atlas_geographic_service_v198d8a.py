import sqlite3

import pytest

from atlas_geographic_service import (
    geographic_viewport,
    parse_cursor,
    identity_position_review
)

from atlas_language_engine import load_language_engine

from atlas_unified_registry import encode_identity

from atlas_spatial_index import (
    initialize_spatial,
    observation_row,
    insert_observations,
    finalize_spatial
)

from atlas_staging_search import initialize_search

BOUNDS = (43.9, 35.9, 44.5, 36.5)


@pytest.fixture
def sources():

    spatial = sqlite3.connect(":memory:")
    names = sqlite3.connect(":memory:")

    initialize_spatial(spatial)
    initialize_search(names)

    rows = [
        ("n1", "natural=peak", 44.0, 36.0, 0),
        ("n2", "place=city", 44.1, 36.1, 1),
        ("n3", "place=isolated_dwelling", 44.2, 36.2, 1),
        ("n3", "natural=peak", 44.2, 36.2, 1),
        ("n4", "natural=peak", 44.3, 36.3, 0),
        ("n4", "natural=peak", 46.0, 38.0, 0)
    ]

    insert_observations(spatial, [
        observation_row(
            "settlement_nature",
            i, "iq",
            identity, category,
            lon, lat, named, 0
        )
        for i, (
            identity, category,
            lon, lat, named
        ) in enumerate(rows, 1)
    ])

    finalize_spatial(spatial)

    names.executemany("""
        INSERT INTO geographic_names (
            identity,
            source_country,
            source_group,
            observation_id,
            original_name,
            normalized_name,
            language,
            name_type,
            source_field
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        (
            encode_identity("n2"),
            "iq", "settlement_nature", 2,
            value, value, locale,
            "primary", "name:" + locale
        )
        for locale, value in [
            ("en", "Erbil"),
            ("ckb", "هەولێر"),
            ("kmr", "Hewlêr")
        ]
    ])

    names.commit()

    spatial.execute("PRAGMA query_only=ON")
    names.execute("PRAGMA query_only=ON")

    yield spatial, names, load_language_engine()

    spatial.close()
    names.close()


@pytest.mark.parametrize("locale,expected,direction", [
    ("en", "Erbil", "ltr"),
    ("ckb", "هەولێر", "rtl"),
    ("kmr", "Hewlêr", "ltr")
])
def test_multilingual_service(
    sources, locale, expected, direction
):

    result = geographic_viewport(
        *sources, *BOUNDS,
        locale=locale
    )

    records = {
        item["id"]: item
        for item in result["features"]
    }

    assert records["n2"]["properties"]["name"] == expected

    assert result["direction"] == direction

    assert records["n1"]["properties"]["name"] is None

    assert records["n1"]["properties"]["category_label"]

    assert "n3" not in records


def test_global_coordinate_conflict(sources):

    result = geographic_viewport(
        *sources, *BOUNDS
    )

    feature = next(
        item for item in result["features"]
        if item["id"] == "n4"
    )

    assert feature["geometry"] is None

    assert feature["properties"]["coordinate_conflict"]


def test_sensitive_identity(sources):

    assert identity_position_review(
        sources[0], encode_identity("n3")
    )["withheld"]


@pytest.mark.parametrize("limit", [1, 2, 500])
def test_cursor_pagination(sources, limit):

    cursor = None
    identities = []

    for _ in range(10):

        result = geographic_viewport(
            *sources, *BOUNDS,
            limit=limit, cursor=cursor
        )

        identities.extend(
            item["id"]
            for item in result["features"]
        )

        cursor = result["next_cursor"]

        if cursor is None:
            break

        assert isinstance(cursor, str)

    else:

        pytest.fail("Pagination did not finish")

    assert set(identities) == {"n1", "n2", "n4"}
    assert len(identities) == 3


@pytest.mark.parametrize("value", [
    "", "-1", "01", "+1", "1.5",
    "١", 123, True, [], {},
    str(2**63), "9" * 30
])
def test_invalid_cursors(value):

    with pytest.raises(ValueError):
        parse_cursor(value)


def test_large_identity_precision():

    value = str(2**63 - 1)

    assert parse_cursor(value) == 2**63 - 1


@pytest.mark.parametrize("locale", [
    None, [], "ku", "unknown"
])
def test_invalid_locale(sources, locale):

    with pytest.raises(ValueError):

        geographic_viewport(
            *sources, *BOUNDS,
            locale=locale
        )


def test_no_public_approval(sources):

    result = geographic_viewport(
        *sources, *BOUNDS,
        locale="ckb"
    )

    assert not result["public_release_approved"]

    for feature in result["features"]:

        props = feature["properties"]

        assert not props["name_generated"]
        assert not props["navigation_verified"]
        assert not props["linguistic_review_completed"]
        assert not props["public_release_approved"]
