import json
import sqlite3

import pytest

from atlas_destination_engine import destination_record

from atlas_mountain_discovery import (
    elevation_band,
    mountain_profile,
    discover_mountains
)


@pytest.mark.parametrize("value,expected", [
    (None, "unknown"),
    (float("nan"), "unknown"),
    (float("inf"), "unknown"),
    (True, "unknown"),
    (-501, "unknown"),
    (9001, "unknown"),
    (500, "below_1000m"),
    (999, "below_1000m"),
    (1000, "1000_1999m"),
    (1999, "1000_1999m"),
    (2000, "2000_2999m"),
    (2999, "2000_2999m"),
    (3000, "3000_3999m"),
    (3999, "3000_3999m"),
    (4000, "4000m_and_above")
])
def test_elevation_bands(value, expected):

    assert elevation_band(value) == expected


@pytest.fixture
def catalogue():

    db = sqlite3.connect(":memory:")

    db.execute("""
        CREATE TABLE geographic_peaks (
            region TEXT,
            osm_id INTEGER,
            longitude REAL,
            latitude REAL,
            tags TEXT
        )
    """)

    records = [
        ("iq", 1, 44, 36,
         {"name": "Alpha", "ele": "3607"}),

        ("iq", 2, 44.1, 36,
         {"name": "Beta", "ele": "2100"}),

        ("ir", 3, 46, 35,
         {"name": "Gamma", "ele": "4100"}),

        ("iq", 4, 45, 36,
         {"name": "Unknown height"}),

        ("iq", 5, 46, 36,
         {"name": "500 Hill", "ele": "500"})
    ]

    for r, i, lon, lat, tags in records:

        db.execute(
            "INSERT INTO geographic_peaks VALUES (?,?,?,?,?)",
            (r, i, lon, lat, json.dumps(tags))
        )

    db.commit()

    db.execute("PRAGMA query_only=ON")

    yield db

    db.close()


def test_highest(catalogue):

    rows = discover_mountains(
        catalogue, sort="highest"
    )["features"]

    assert rows[0]["properties"]["name"] == "Gamma"


def test_minimum_elevation(catalogue):

    result = discover_mountains(
        catalogue, min_elevation=3000
    )

    assert len(result["features"]) == 2


def test_maximum_elevation(catalogue):

    result = discover_mountains(
        catalogue, max_elevation=2500
    )

    assert len(result["features"]) == 2


def test_elevation_range(catalogue):

    result = discover_mountains(
        catalogue,
        min_elevation=2000,
        max_elevation=3000
    )

    assert len(result["features"]) == 1


def test_unknown_elevation_preserved(catalogue):

    rows = discover_mountains(
        catalogue
    )["features"]

    assert any(
        f["properties"]["elevation_m"] is None
        for f in rows
    )


def test_region(catalogue):

    rows = discover_mountains(
        catalogue, region="ir"
    )["features"]

    assert len(rows) == 1

    assert rows[0]["properties"]["region"] == "ir"


def test_nearest(catalogue):

    rows = discover_mountains(
        catalogue,
        sort="nearest",
        origin=[44, 36]
    )["features"]

    assert rows[0]["properties"]["name"] == "Alpha"

    assert rows[0]["properties"]["distance_km"] == 0


def test_radius(catalogue):

    rows = discover_mountains(
        catalogue,
        origin=[44, 36],
        radius_km=15
    )["features"]

    assert len(rows) == 2


def test_limit(catalogue):

    assert len(discover_mountains(
        catalogue, limit=1
    )["features"]) == 1


def test_numbered_label_not_deleted(catalogue):

    rows = discover_mountains(
        catalogue
    )["features"]

    assert rows[-1]["properties"]["name"] == "500 Hill"

    assert rows[-1]["properties"]["numbered_label"]


@pytest.mark.parametrize("args", [
    {"region": "invalid"},
    {"language": "invalid"},
    {"sort": "invalid"},
    {"limit": 0},
    {"limit": 101},
    {"limit": True},
    {"min_elevation": float("nan")},
    {"min_elevation": True},
    {"min_elevation": 1e100},
    {"min_elevation": 5000, "max_elevation": 3000},
    {"origin": [181, 36]},
    {"origin": [44]},
    {"origin": [44, True]},
    {"origin": [10**1000, 36]},
    {"sort": "nearest"},
    {"radius_km": 10},
    {"origin": [44, 36], "radius_km": -1}
])
def test_invalid_filters(catalogue, args):

    with pytest.raises(ValueError):

        discover_mountains(catalogue, **args)


@pytest.mark.parametrize("flag", [
    "trailhead_verified",
    "summit_access_verified",
    "elevation_independently_verified",
    "weather_verified",
    "hazards_verified",
    "navigation_verified",
    "access_verified",
    "safety_verified",
    "visit_recommended"
])
def test_no_false_verification(catalogue, flag):

    for feature in discover_mountains(
        catalogue
    )["features"]:

        assert feature["properties"][flag] is False


def test_no_invented_difficulty(catalogue):

    for feature in discover_mountains(
        catalogue
    )["features"]:

        p = feature["properties"]

        assert p["difficulty"] == "unknown"
        assert p["route_ascent_m"] is None
        assert p["prominence_m"] is None
        assert p["estimated_hiking_hours"] is None


def test_distance_not_route_distance(catalogue):

    rows = discover_mountains(
        catalogue, origin=[44, 36]
    )["features"]

    for f in rows:

        p = f["properties"]

        assert p["distance_type"] == "straight_line"
        assert p["route_distance_km"] is None


def test_original_feature_not_modified():

    feature = destination_record(
        region="iq",
        osm_type="node",
        osm_id=1,
        category="mountain",
        tags={"name": "Alpha", "ele": "3000"},
        longitude=44,
        latitude=36
    )

    original = json.dumps(
        feature, sort_keys=True
    )

    mountain_profile(feature, [44, 36])

    assert json.dumps(
        feature, sort_keys=True
    ) == original


def test_empty_results(catalogue):

    result = discover_mountains(
        catalogue, min_elevation=8000
    )

    assert result["features"] == []
    assert result["matching_records"] == 0
    assert result["coverage_complete"] is False
