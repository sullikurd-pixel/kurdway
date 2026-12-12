import sqlite3

import pytest

from atlas_spatial_index import (
    initialize_spatial,
    observation_row,
    insert_observations,
    finalize_spatial
)

from atlas_spatial_query import unique_viewport

BOUNDS = (43.9, 35.9, 44.5, 36.5)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_spatial(connection)

    raw = [
        ("n1", "natural=peak", 44.0, 36.0, 0),
        ("n1", "natural=peak", 44.0, 36.0, 0),
        ("n2", "place=village", 44.1, 36.1, 1),
        ("n2", "place=village", 44.2, 36.1, 1),
        ("n3", "place=isolated_dwelling", 44.1, 36.1, 1),
        ("n3", "natural=peak", 44.1, 36.1, 1),
        ("n4", "natural=peak", None, None, 0),
        ("n5", "natural=peak", 50.0, 40.0, 1),
        ("w1", "natural=peak", 44.0, 36.0, 1)
    ]

    insert_observations(connection, [
        observation_row(
            "settlement_nature",
            i,
            "iq",
            identity,
            category,
            lon,
            lat,
            named,
            0
        )
        for i, (
            identity, category,
            lon, lat, named
        ) in enumerate(raw, 1)
    ])

    finalize_spatial(connection)

    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


def test_unique_identities(db):

    result = unique_viewport(db, *BOUNDS)

    identities = [
        row["identity"]
        for row in result["features"]
    ]

    assert set(identities) == {"n1", "n2", "w1"}

    assert len(identities) == len(set(identities))


def test_conflicting_coordinates_flagged(db):

    records = {
        row["identity"]: row
        for row in unique_viewport(
            db, *BOUNDS
        )["features"]
    }

    assert records["n2"]["coordinate_conflict"]
    assert not records["n1"]["coordinate_conflict"]

    assert records["n1"]["matching_observations"] == 2


def test_sensitive_identity_excluded(db):

    result = unique_viewport(
        db, *BOUNDS,
        category="natural=peak"
    )

    assert {
        row["identity"]
        for row in result["features"]
    } == {"n1", "w1"}


def test_unnamed_objects_preserved(db):

    records = unique_viewport(
        db, *BOUNDS
    )["features"]

    assert any(
        not row["name_recorded"]
        for row in records
    )


@pytest.mark.parametrize("limit", [1, 2, 3, 500])
def test_pagination_complete(db, limit):

    cursor = 0
    identities = []

    while True:

        result = unique_viewport(
            db, *BOUNDS,
            after_identity=cursor,
            limit=limit
        )

        identities.extend(
            row["encoded_identity"]
            for row in result["features"]
        )

        cursor = result["next_cursor"]

        if cursor is None:
            break

    assert len(identities) == 3
    assert identities == sorted(set(identities))


def test_country_filter(db):

    assert unique_viewport(
        db, *BOUNDS, country="ir"
    )["features"] == []


def test_exact_boundary(db):

    result = unique_viewport(
        db, 43.9, 35.9, 44.0, 36.0
    )

    assert len(result["features"]) == 2


@pytest.mark.parametrize("kwargs", [
    {"country": None},
    {"country": []},
    {"country": "unknown"},
    {"category": None},
    {"category": "unknown"},
    {"category": "' OR 1=1 --"},
    {"after_identity": -1},
    {"after_identity": True},
    {"after_identity": 2**63},
    {"limit": 0},
    {"limit": 501},
    {"limit": True}
])
def test_invalid_filters(db, kwargs):

    with pytest.raises(ValueError):
        unique_viewport(db, *BOUNDS, **kwargs)


def test_original_observations_preserved(db):

    assert db.execute("""
        SELECT COUNT(*)
        FROM spatial_observations
    """).fetchone()[0] == 9

    unique_viewport(db, *BOUNDS)

    assert db.execute("""
        SELECT COUNT(*)
        FROM spatial_observations
    """).fetchone()[0] == 9


def test_no_false_verification(db):

    result = unique_viewport(db, *BOUNDS)

    assert not result["public_release_approved"]

    for record in result["features"]:

        assert not record["navigation_verified"]
        assert not record["position_independently_verified"]
        assert not record["region_assignment_verified"]
        assert not record["public_release_approved"]
