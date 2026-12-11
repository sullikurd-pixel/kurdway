import json
import sqlite3

import pytest

from atlas_destination_engine import (
    destination_record,
    discover_destinations,
    geometry_reference,
    unique_destinations,
    parse_tags,
    elevation_value
)


def make(**kwargs):

    data = {
        "region": "iq",
        "osm_type": "node",
        "osm_id": 123,
        "category": "mountain",
        "tags": {
            "name": "Halgurd",
            "name:en": "Halgurd"
        },
        "longitude": 44.9,
        "latitude": 36.7
    }

    data.update(kwargs)

    return destination_record(**data)


def test_valid_destination():

    f = make()

    assert f["id"] == "osm:node:123"
    assert f["properties"]["name"] == "Halgurd"


@pytest.mark.parametrize("field,value", [
    ("region", "invalid"),
    ("osm_type", "unknown"),
    ("osm_id", -5),
    ("osm_id", "x123"),
    ("osm_id", 0),
    ("longitude", 181),
    ("latitude", 91),
    ("latitude", float("nan")),
    ("longitude", float("inf")),
    ("latitude", True),
    ("category", "police"),
    ("category", "hospital"),
    ("language", "invalid"),
    ("position_type", "verified_trailhead"),
    ("tags", {}),
    ("tags", None),
    ("tags", {"name": "3095"}),
    ("tags", {"name": "Unsafe\u202e"})
])
def test_invalid_destination(field, value):

    assert make(**{field: value}) is None


@pytest.mark.parametrize("flag", [
    "navigation_verified",
    "safety_verified",
    "access_verified",
    "photo_verified",
    "visit_recommended",
    "name_generated",
    "name_independently_verified"
])
def test_no_false_verification(flag):

    assert make()["properties"][flag] is False


def test_sorani():

    f = make(
        language="ckb",
        tags={
            "name": "Erbil",
            "name:ckb": "هەولێر"
        }
    )

    assert f["properties"]["name"] == "هەولێر"
    assert f["properties"]["name_language"] == "ckb"


def test_generic_kurdish():

    f = make(
        language="kmr",
        tags={"name:ku": "Hewlêr"}
    )

    assert f["properties"]["name_language"] == "ku"
    assert not f["properties"]["name_exact_language"]


def test_category_groups():

    f = make(category="waterfall")

    assert "nature" in f["properties"]["discovery_groups"]
    assert "scenic" in f["properties"]["discovery_groups"]


def test_duplicate_removal():

    assert len(unique_destinations([
        make(), make()
    ])) == 1


def test_distinct_osm_types():

    assert len(unique_destinations([
        make(),
        make(osm_type="way")
    ])) == 2


def test_more_documented_record_preferred():

    a = make()

    b = make(tags={
        "name": "Halgurd",
        "name:en": "Halgurd",
        "ele": "3607"
    })

    assert unique_destinations([a, b])[0] == b


@pytest.mark.parametrize("limit", [
    0, -1, 101, True, "5"
])
def test_invalid_limit(limit):

    with pytest.raises(ValueError):
        unique_destinations([], limit)


@pytest.mark.parametrize("raw", [
    None, "bad", "[]", "null"
])
def test_invalid_tags(raw):

    assert parse_tags(raw) is None


def test_geometry_reference():

    raw = json.dumps({
        "type": "LineString",
        "coordinates": [
            [44, 36],
            [44.1, 36.1]
        ]
    })

    assert geometry_reference(raw) == [44, 36]


@pytest.mark.parametrize("raw", [
    None, "bad", "{}", "[]",
    '{"coordinates":[]}',
    '{"coordinates":[181,36]}',
    '{"coordinates":[44,91]}'
])
def test_invalid_geometry(raw):

    assert geometry_reference(raw) is None


@pytest.mark.parametrize("value", [
    "unknown", "nan", "inf",
    "10000", "-900", True
])
def test_invalid_elevation(value):

    assert elevation_value({"ele": value}) is None


def test_elevation():

    assert elevation_value(
        {"ele": "3607 m"}
    ) == 3607


@pytest.fixture
def catalogue():

    db = sqlite3.connect(":memory:")

    db.executescript("""
        CREATE TABLE geographic_peaks (
            region TEXT,
            osm_id INTEGER,
            longitude REAL,
            latitude REAL,
            tags TEXT
        );

        CREATE TABLE geographic_places (
            region TEXT,
            osm_id INTEGER,
            longitude REAL,
            latitude REAL,
            kind TEXT,
            names TEXT
        );

        CREATE TABLE public_geo_expansion (
            region TEXT,
            osm_type TEXT,
            osm_id INTEGER,
            category TEXT,
            tags TEXT,
            geometry TEXT
        );
    """)

    db.execute(
        "INSERT INTO geographic_peaks VALUES (?,?,?,?,?)",
        ("iq", 1, 44, 36, '{"name":"Halgurd"}')
    )

    db.execute(
        "INSERT INTO geographic_places VALUES (?,?,?,?,?,?)",
        ("ir", 2, 46, 35, "city", '{"name":"Sine"}')
    )

    db.execute(
        "INSERT INTO public_geo_expansion VALUES (?,?,?,?,?,?)",
        ("iq", "node", 3, "waterfall",
         '{"name":"Waterfall example"}',
         '{"type":"Point","coordinates":[44,36]}')
    )

    db.commit()

    db.execute("PRAGMA query_only=ON")

    yield db

    db.close()


def test_read_only_discovery(catalogue):

    result = discover_destinations(catalogue)

    assert len(result["features"]) == 3
    assert result["coverage_complete"] is False


def test_regional_filter(catalogue):

    result = discover_destinations(
        catalogue, region="ir"
    )

    assert len(result["features"]) == 1

    assert result["features"][0][
        "properties"
    ]["name"] == "Sine"


def test_nature_filter(catalogue):

    result = discover_destinations(
        catalogue, group="nature"
    )

    assert len(result["features"]) == 1

    assert result["features"][0][
        "properties"
    ]["category"] == "waterfall"


def test_result_limit(catalogue):

    assert len(discover_destinations(
        catalogue, limit=1
    )["features"]) == 1


@pytest.mark.parametrize("args", [
    {"region": "invalid"},
    {"group": "invalid"},
    {"language": "invalid"},
    {"limit": 101}
])
def test_invalid_filters(catalogue, args):

    with pytest.raises(ValueError):
        discover_destinations(catalogue, **args)
