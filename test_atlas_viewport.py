"""Atlas viewport regression tests."""

import sqlite3
import json
import pytest

from contextlib import closing
from places_catalogue import viewport_rows


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as c:
        c.execute("""
            CREATE TABLE geographic_places (
                region TEXT,
                osm_id INTEGER,
                latitude REAL,
                longitude REAL,
                kind TEXT,
                names TEXT,
                fetched_at TEXT
            )
        """)

        c.executemany(
            "INSERT INTO geographic_places VALUES (?,?,?,?,?,?,?)",
            [
                ("iq", 1, 36.2, 44.0, "village",
                 json.dumps({"name": "Village"}), "2026"),
                ("iq", 2, 36.3, 44.1, "city",
                 json.dumps({"name": "City"}), "2026"),
                ("ir", 3, 35.3, 47.0, "city",
                 json.dumps({"name": "Outside"}), "2026")
            ]
        )

        yield c


def test_viewport_bounds(db):
    data = viewport_rows(db, 43.5, 35.5, 44.5, 36.5)

    assert len(data["features"]) == 2

    assert all(
        f["properties"]["region"] == "iq"
        for f in data["features"]
    )


def test_city_priority(db):
    data = viewport_rows(db, 43.5, 35.5, 44.5, 36.5)

    assert data["features"][0]["properties"]["kind"] == "city"


def test_bounded_response(db):
    data = viewport_rows(
        db, 43.5, 35.5, 44.5, 36.5, limit=1
    )

    assert len(data["features"]) == 1
    assert data["truncated"] is True


def test_region_filter(db):
    data = viewport_rows(
        db, 43.5, 35.5, 44.5, 36.5, region="ir"
    )

    assert data["features"] == []


def test_invalid_bounds(db):
    with pytest.raises(ValueError):
        viewport_rows(db, 0, 0, 100, 80)


def test_nonfinite_bounds(db):
    with pytest.raises(ValueError):
        viewport_rows(db, float("nan"), 35, 44, 36)


def test_navigation_metadata(db):
    data = viewport_rows(db, 43.5, 35.5, 44.5, 36.5)

    assert data["coverage_complete"] is False

    assert all(
        f["properties"]["navigation_verified"] is False
        for f in data["features"]
    )
