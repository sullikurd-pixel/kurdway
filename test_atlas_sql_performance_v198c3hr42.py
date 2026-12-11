import sqlite3
import json

import pytest

from atlas_nature_discovery import discover_nature
from atlas_heritage_discovery import discover_heritage


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.executescript("""
        CREATE TABLE public_geo_expansion (
            region TEXT,
            osm_type TEXT,
            osm_id INTEGER,
            category TEXT,
            tags TEXT,
            geometry TEXT
        );

        CREATE INDEX region_category_idx
        ON public_geo_expansion(region, category);
    """)

    geometry = json.dumps({
        "type": "Point",
        "coordinates": [44, 36]
    })

    for region in ("ir", "iq", "tr", "sy"):

        for index, category in enumerate(
            ("forest", "waterfall", "castle", "museum")
        ):

            tags = json.dumps({
                "name": f"{region} example {category}"
            })

            connection.execute("""
                INSERT INTO public_geo_expansion
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                region,
                "node",
                index + 1 + 10 * (
                    ("ir", "iq", "tr", "sy").index(region)
                ),
                category,
                tags,
                geometry
            ))

    connection.commit()

    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
@pytest.mark.parametrize("region", [
    "ir", "iq", "tr", "sy"
])
def test_regional_query_plan(
    db, engine, region
):

    statements = []

    db.set_trace_callback(
        statements.append
    )

    try:

        result = engine(
            db,
            region=region
        )

    finally:

        db.set_trace_callback(None)

    assert result["matching_records"] == 2

    queries = [
        query for query in statements
        if "FROM public_geo_expansion" in query
    ]

    assert len(queries) == 1

    plan = db.execute(
        "EXPLAIN QUERY PLAN " + queries[0]
    ).fetchall()

    assert any(
        "region_category_idx" in row[3]
        and "SEARCH" in row[3]
        for row in plan
    )


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
def test_global_coverage_unchanged(
    db, engine
):

    result = engine(
        db,
        region="all"
    )

    assert result["matching_records"] == 8

    assert {
        feature["properties"]["region"]
        for feature in result["features"]
    } == {"ir", "iq", "tr", "sy"}


@pytest.mark.parametrize("engine", [
    discover_nature,
    discover_heritage
])
def test_no_navigation_claim(
    db, engine
):

    result = engine(db)

    assert result["navigation_verified"] is False
    assert result["coverage_complete"] is False
