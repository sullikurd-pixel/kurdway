"""Atlas search relevance regression tests."""

import sqlite3
import json

from geographic_search import search_rows
from geo_expansion_search import atlas_rank_key


def candidate(rank, name, category):
    return (
        rank, name.casefold(), name,
        {"properties": {"category": category}}
    )


def test_city_priority_on_equal_match():
    city = candidate(0, "Z City", "city")
    police = candidate(0, "A Police", "police")
    assert sorted(
        [police, city], key=atlas_rank_key
    )[0] == city


def test_exact_match_remains_first():
    city = candidate(2, "City", "city")
    hospital = candidate(0, "Hospital", "hospital")
    assert sorted(
        [city, hospital], key=atlas_rank_key
    )[0] == hospital


def test_mountain_priority_on_equal_match():
    mountain = candidate(1, "Z Mountain", "mountain")
    viewpoint = candidate(1, "A Viewpoint", "viewpoint")
    assert sorted(
        [viewpoint, mountain], key=atlas_rank_key
    )[0] == mountain


def test_deterministic_ranking():
    a = candidate(0, "Alpha", "city")
    b = candidate(0, "Beta", "city")
    assert sorted([b, a], key=atlas_rank_key) == [a, b]


def test_halgurd_spelling_variant():
    db = sqlite3.connect(":memory:")

    try:
        db.execute("""
            CREATE TABLE geographic_peaks (
                region TEXT, osm_id INTEGER,
                latitude REAL, longitude REAL,
                tags TEXT
            )
        """)

        db.execute("""
            CREATE TABLE geographic_places (
                region TEXT, osm_id INTEGER,
                latitude REAL, longitude REAL,
                kind TEXT, names TEXT
            )
        """)

        db.execute(
            "INSERT INTO geographic_peaks VALUES (?,?,?,?,?)",
            ("iq", 1, 36.7, 44.8,
             json.dumps({"name": "Hallgurd mountain"}))
        )

        db.execute(
            "INSERT INTO geographic_places VALUES (?,?,?,?,?,?)",
            ("iq", 2, 36.7, 44.8, "village",
             json.dumps({"name": "Near Halgurd village"}))
        )

        results = search_rows(
            db, "Halgurd", "all", "all", "en", 20
        )

        assert len(results) == 2
        assert results[0]["properties"]["category"] == "mountain"

        assert all(
            item["properties"]["navigation_verified"] is False
            for item in results
        )

        villages = search_rows(
            db, "Halgurd", "all", "village", "en", 20
        )

        assert len(villages) == 1
        assert villages[0]["properties"]["category"] == "village"

    finally:
        db.close()
