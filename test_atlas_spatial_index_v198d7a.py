import sqlite3

import pytest

from atlas_spatial_index import (
    initialize_spatial,
    observation_row,
    insert_observations,
    finalize_spatial,
    spatial_summary,
    viewport,
    valid_point
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_spatial(connection)

    raw = [
        ("n1", "natural=peak", 44.0, 36.0, 0, 0),
        ("n2", "place=village", 44.1, 36.1, 1, 0),
        ("n3", "natural=peak", None, None, 0, 0),
        ("n4", "place=isolated_dwelling", 44.2, 36.2, 1, 0),
        ("n4", "natural=peak", 44.2, 36.2, 1, 0),
        ("n5", "natural=peak", 46.0, 38.0, 1, 0)
    ]

    insert_observations(connection, [
        observation_row(
            "settlement_nature", i, "iq",
            identity, category, lon, lat,
            named, sensitive
        )
        for i, (
            identity, category, lon, lat,
            named, sensitive
        ) in enumerate(raw, 1)
    ])

    finalize_spatial(connection)

    yield connection

    connection.close()


def test_complete_source_retention(db):

    report = spatial_summary(db)

    assert report["total_observations"] == 6
    assert report["indexed_point_observations"] == 3
    assert report["withheld_observations"] == 2
    assert report["geometry_pending"] == 1


def test_viewport(db):

    result = viewport(
        db, 43.9, 35.9, 44.5, 36.5
    )

    assert len(result["features"]) == 2


def test_unnamed_mountain_preserved(db):

    result = viewport(
        db, 43.9, 35.9, 44.5, 36.5,
        category="natural=peak"
    )

    assert len(result["features"]) == 1

    assert result["features"][0][
        "name_recorded"
    ] is False


def test_country_filter(db):

    result = viewport(
        db, 43.9, 35.9, 44.5, 36.5,
        country="ir"
    )

    assert result["features"] == []


def test_sensitive_identity_withheld(db):

    result = viewport(
        db, 43.9, 35.9, 44.5, 36.5,
        category="place=isolated_dwelling"
    )

    assert result["features"] == []

    assert db.execute("""
        SELECT COUNT(*)
        FROM withheld_identities
    """).fetchone()[0] == 1


def test_pagination(db):

    first = viewport(
        db, 43.9, 35.9, 44.5, 36.5,
        limit=1
    )

    assert first["more_available"]

    second = viewport(
        db, 43.9, 35.9, 44.5, 36.5,
        limit=1,
        after_id=first["next_cursor"]
    )

    assert len(second["features"]) == 1

    assert (
        first["features"][0]["observation_id"]
        != second["features"][0]["observation_id"]
    )

    assert second["next_cursor"] is None


def test_exact_boundary(db):

    result = viewport(
        db, 43.9, 35.9, 44.0, 36.0
    )

    assert len(result["features"]) == 1


@pytest.mark.parametrize("lon,lat", [
    (None, 36),
    (44, None),
    (181, 36),
    (44, 91),
    (True, 36),
    (44, False),
    (float("nan"), 36),
    (44, float("inf"))
])
def test_invalid_points(lon, lat):

    assert not valid_point(lon, lat)


@pytest.mark.parametrize("bounds", [
    (44, 36, 43, 37),
    (44, 37, 45, 36),
    (44, 36, 44, 37),
    (40, 30, 50, 40),
    (None, 36, 45, 37),
    (44, 36, float("inf"), 37)
])
def test_invalid_viewports(db, bounds):

    with pytest.raises(ValueError):

        viewport(db, *bounds)


@pytest.mark.parametrize("limit", [
    0, -1, 501, True, None
])
def test_invalid_limit(db, limit):

    with pytest.raises(ValueError):

        viewport(
            db, 43.9, 35.9, 44.5, 36.5,
            limit=limit
        )


@pytest.mark.parametrize("cursor", [
    -1, True, "1", 2**63
])
def test_invalid_cursor(db, cursor):

    with pytest.raises(ValueError):

        viewport(
            db, 43.9, 35.9, 44.5, 36.5,
            after_id=cursor
        )


def test_no_false_verification(db):

    result = viewport(
        db, 43.9, 35.9, 44.5, 36.5
    )

    assert result["public_release_approved"] is False

    for feature in result["features"]:

        assert feature["navigation_verified"] is False

        assert feature[
            "region_assignment_verified"
        ] is False
