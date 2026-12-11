import json
import sqlite3

import pytest

from atlas_nature_discovery import (
    discover_nature
)

from atlas_heritage_discovery import (
    discover_heritage
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.execute("""
        CREATE TABLE public_geo_expansion (
            region TEXT,
            osm_type TEXT,
            osm_id INTEGER,
            category TEXT,
            tags TEXT,
            geometry TEXT
        )
    """)

    data = [
        ("ir", 1, "waterfall", {
            "name": "Example waterfall",
            "waterway": "waterfall"
        }),
        ("iq", 2, "forest", {
            "name": "Example forest",
            "natural": "wood"
        }),
        ("tr", 3, "castle", {
            "name": "Example castle",
            "historic": "castle"
        }),
        ("sy", 4, "museum", {
            "name": "Example museum",
            "tourism": "museum"
        })
    ]

    for region, identity, category, tags in data:

        connection.execute("""
            INSERT INTO public_geo_expansion
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            region,
            "node",
            identity,
            category,
            json.dumps(tags),
            json.dumps({
                "type": "Point",
                "coordinates": [44, 36]
            })
        ))

    connection.commit()

    connection.execute(
        "PRAGMA query_only=ON"
    )

    yield connection

    connection.close()


def test_nature_all_categories(db):

    result = discover_nature(db)

    assert result["matching_records"] == 2

    assert {
        feature["properties"]["category"]
        for feature in result["features"]
    } == {"waterfall", "forest"}


def test_heritage_all_categories(db):

    result = discover_heritage(db)

    assert result["matching_records"] == 2

    assert {
        feature["properties"]["category"]
        for feature in result["features"]
    } == {"castle", "museum"}


def test_nature_region_filter(db):

    result = discover_nature(
        db, region="ir"
    )

    assert result["matching_records"] == 1


def test_heritage_region_filter(db):

    result = discover_heritage(
        db, region="tr"
    )

    assert result["matching_records"] == 1


def test_nature_category_filter(db):

    result = discover_nature(
        db, category="forest"
    )

    assert result["matching_records"] == 1


def test_heritage_category_filter(db):

    result = discover_heritage(
        db, category="museum"
    )

    assert result["matching_records"] == 1


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
@pytest.mark.parametrize("value", [
    "' OR 1=1 --",
    "'); DROP TABLE public_geo_expansion; --",
    "unknown",
    "\u0000"
])
def test_untrusted_category_rejected(
    db, engine, value
):

    with pytest.raises(ValueError):

        engine(
            db,
            category=value
        )

    assert db.execute("""
        SELECT COUNT(*)
        FROM public_geo_expansion
    """).fetchone()[0] == 4


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
def test_untrusted_region_rejected(
    db, engine
):

    with pytest.raises(ValueError):

        engine(
            db,
            region="' OR 1=1 --"
        )


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
def test_no_false_verification(
    db, engine
):

    result = engine(db)

    assert result[
        "navigation_verified"
    ] is False

    assert result[
        "coverage_complete"
    ] is False

    assert result[
        "safety_verified"
    ] is False


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
def test_fixed_parameterized_sql(
    db, engine
):

    statements = []

    db.set_trace_callback(
        statements.append
    )

    try:

        engine(db)

    finally:

        db.set_trace_callback(None)

    queries = [
        query for query in statements
        if "FROM public_geo_expansion" in query
    ]

    assert len(queries) == 1

    assert "json_each(" in queries[0]
