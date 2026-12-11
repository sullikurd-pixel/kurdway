import json
import sqlite3

import pytest

from atlas_destination_engine import destination_record

from atlas_nature_discovery import (
    classify_nature,
    nature_profile,
    discover_nature,
    NATURE_CATEGORIES
)


@pytest.mark.parametrize("category,tags", [
    ("waterfall", {"waterway": "waterfall"}),
    ("lake", {"natural": "water", "water": "lake"}),
    ("river", {"waterway": "river"}),
    ("river", {"water": "river"}),
    ("forest", {"natural": "wood"}),
    ("forest", {"landuse": "forest"}),
    ("valley", {"natural": "valley"}),
    ("glacier", {"natural": "glacier"}),
    ("hot_spring", {"natural": "hot_spring"}),
    ("viewpoint", {"tourism": "viewpoint"})
])
def test_explicit_source_classification(category, tags):

    assert classify_nature(
        category, tags
    ) == "explicit_source_match"


@pytest.mark.parametrize("category,tags", [
    ("lake", {"amenity": "fountain"}),
    ("lake", {"water": "reservoir"}),
    ("lake", {"water": "pond"}),
    ("lake", {"water": "wastewater"}),
    ("lake", {"landuse": "reservoir"}),
    ("lake", {"man_made": "fountain"}),
    ("waterfall", {"amenity": "fountain"}),
    ("hot_spring", {"leisure": "swimming_pool"}),
    ("forest", {"leisure": "park"}),
    ("forest", {"leisure": "garden"})
])
def test_classification_conflicts(category, tags):

    assert classify_nature(
        category, tags
    ) == "classification_conflict"


@pytest.mark.parametrize(
    "category", sorted(NATURE_CATEGORIES)
)
def test_missing_source_tags(category):

    assert classify_nature(
        category, {"name": "Example"}
    ) == "catalogue_category_only"


def test_unsupported_category():

    assert classify_nature(
        "hospital", {}
    ) == "excluded"


def test_invalid_tags():

    assert classify_nature(
        "lake", None
    ) == "excluded"


@pytest.fixture
def catalogue():

    db = sqlite3.connect(":memory:")

    db.execute("""
        CREATE TABLE public_geo_expansion (
            region TEXT,
            osm_type TEXT,
            osm_id INTEGER,
            category TEXT,
            tags TEXT,
            geometry TEXT
        )
    """)

    entries = [
        ("iq", 1, "waterfall", 44.0,
         {"name":"Alpha", "waterway":"waterfall"}),

        ("iq", 2, "waterfall", 44.1,
         {"name":"Beta"}),

        ("iq", 3, "lake", 44.2,
         {"name":"Fountain", "amenity":"fountain"}),

        ("ir", 4, "lake", 46.0,
         {"name":"Gamma", "natural":"water",
          "water":"lake"}),

        ("iq", 5, "forest", 45.0,
         {"name":"Delta", "natural":"wood"}),

        ("iq", 6, "lake", 44.3,
         {"name":"Reservoir", "water":"reservoir"})
    ]

    for region, i, category, lon, tags in entries:

        db.execute(
            "INSERT INTO public_geo_expansion VALUES (?,?,?,?,?,?)",
            (
                region, "node", i, category,
                json.dumps(tags),
                json.dumps({
                    "type":"Point",
                    "coordinates":[lon,36]
                })
            )
        )

    db.commit()

    db.execute("PRAGMA query_only=ON")

    yield db

    db.close()


def test_conflicts_excluded(catalogue):

    data = discover_nature(catalogue)

    assert len(data["features"]) == 4

    assert data["diagnostics"][
        "classification_conflicts"
    ] == 2


def test_waterfall_filter(catalogue):

    data = discover_nature(
        catalogue, category="waterfall"
    )

    assert len(data["features"]) == 2

    assert data["features"][0]["properties"][
        "name"
    ] == "Alpha"


def test_strict_source_filter(catalogue):

    data = discover_nature(
        catalogue,
        category="waterfall",
        strict=True
    )

    assert len(data["features"]) == 1

    assert data["features"][0]["properties"][
        "name"
    ] == "Alpha"


def test_region_filter(catalogue):

    data = discover_nature(
        catalogue, region="ir"
    )

    assert len(data["features"]) == 1


def test_nearest(catalogue):

    data = discover_nature(
        catalogue,
        origin=[44,36],
        sort="nearest"
    )

    assert data["features"][0]["properties"][
        "distance_km"
    ] == 0


def test_radius(catalogue):

    data = discover_nature(
        catalogue,
        origin=[44,36],
        radius_km=15
    )

    assert len(data["features"]) == 2


def test_limit(catalogue):

    assert len(discover_nature(
        catalogue, limit=1
    )["features"]) == 1


@pytest.mark.parametrize("args", [
    {"region":"invalid"},
    {"language":"invalid"},
    {"category":"hospital"},
    {"sort":"invalid"},
    {"sort":"nearest"},
    {"limit":0},
    {"limit":101},
    {"limit":True},
    {"strict":"yes"},
    {"origin":[181,36]},
    {"origin":[44,True]},
    {"origin":[44]},
    {"radius_km":10},
    {"origin":[44,36],"radius_km":-1},
    {"origin":[44,36],"radius_km":float("nan")}
])
def test_invalid_filters(catalogue, args):

    with pytest.raises(ValueError):

        discover_nature(catalogue, **args)


@pytest.mark.parametrize("flag", [
    "classification_independently_verified",
    "weather_verified",
    "hazards_verified",
    "navigation_verified",
    "access_verified",
    "safety_verified",
    "visit_recommended"
])
def test_no_false_verification(catalogue, flag):

    for feature in discover_nature(
        catalogue
    )["features"]:

        assert feature["properties"][flag] is False


def test_no_invented_water_conditions(catalogue):

    for feature in discover_nature(
        catalogue
    )["features"]:

        p = feature["properties"]

        assert p["current_water_flow"] is None
        assert p["waterfall_height_m"] is None
        assert p["water_temperature_c"] is None
        assert p["swimming_safety"] == "unknown"
        assert p["drinking_water_safety"] == "unknown"


def test_source_not_modified():

    tags = {
        "name":"Example waterfall",
        "waterway":"waterfall",
        "intermittent":"yes"
    }

    feature = destination_record(
        region="iq",
        osm_type="node",
        osm_id=1,
        category="waterfall",
        tags=tags,
        longitude=44,
        latitude=36
    )

    original = json.dumps(
        feature, sort_keys=True
    )

    result = nature_profile(feature, tags)

    assert result["properties"][
        "intermittent_source_tag"
    ] == "yes"

    assert result["properties"][
        "current_water_flow"
    ] is None

    assert json.dumps(
        feature, sort_keys=True
    ) == original


def test_empty_results(catalogue):

    data = discover_nature(
        catalogue, category="glacier"
    )

    assert data["features"] == []
    assert data["matching_records"] == 0
    assert data["coverage_complete"] is False
