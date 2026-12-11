"""Integrated candidate search and safe index maintenance."""

import json

from contextlib import closing

import pytest

import search_index
import search_maintenance

import geographic_search

from atlas_search_intelligence import smart_search
from atlas_names import SEARCH_INDEX_VERSION

from test_search_index_v174 import catalogue


def test_candidate_index_built_automatically(catalogue):

    search_index.rebuild()

    with closing(catalogue()) as db:

        assert db.execute(
            "SELECT COUNT(*) FROM kw_typo_terms"
        ).fetchone()[0] > 0

        assert db.execute(
            "SELECT version FROM kw_search_version"
        ).fetchone() == (SEARCH_INDEX_VERSION,)


@pytest.mark.parametrize("query,region,language,name", [
    ("Hewlr", "iq", "en", "Hewlêr"),
    ("Qamisol", "sy", "kmr", "Qamişlo")
])
def test_real_indexed_fuzzy_execution(
    catalogue, monkeypatch,
    query, region, language, name
):

    search_index.rebuild()

    original = geographic_search.search_rows
    calls = []

    def monitored(db, *args, **kwargs):

        if kwargs.get("fuzzy"):

            views = {
                row[0]
                for row in db.execute("""
                    SELECT name
                    FROM sqlite_temp_master
                    WHERE type='view'
                """)
            }

            assert {
                "geographic_peaks",
                "geographic_places",
                "public_geo_expansion"
            }.issubset(views)

            calls.append("indexed-fuzzy")

        return original(db, *args, **kwargs)

    monkeypatch.setattr(
        geographic_search,
        "search_rows",
        monitored
    )

    with closing(catalogue()) as db:

        rows = smart_search(
            db, query, region,
            "all", language, 20
        )

        assert rows
        assert rows[0]["properties"]["name"] == name
        assert calls == ["indexed-fuzzy"]

        assert rows[0]["properties"][
            "navigation_verified"
        ] is False

        assert not db.execute("""
            SELECT name FROM sqlite_temp_master
            WHERE type='view'
        """).fetchall()


def test_search_beyond_previous_row_limit(catalogue):

    with closing(catalogue()) as db, db:

        db.executemany(
            "INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",
            [
                (
                    "ir", i, 35.3, 46.2, "town",
                    json.dumps({"name:en": "Unrelated"})
                )
                for i in range(1, 2501)
            ]
        )

        db.execute(
            "INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",
            (
                "ir", 999999, 35.3, 46.2, "town",
                json.dumps({"name:en": "Hewraman"})
            )
        )

    search_index.rebuild()

    with closing(catalogue()) as db:

        rows = smart_search(
            db, "Hewramn", "ir",
            "town", "en", 20
        )

        assert rows

        assert rows[0]["properties"][
            "osm_id"
        ] == "999999"


def test_missing_candidate_index(catalogue):

    search_index.rebuild()

    with closing(catalogue()) as db, db:

        db.execute("DROP TABLE kw_typo_keys")

    with closing(catalogue()) as db:

        rows = smart_search(
            db, "Hewlr", "iq",
            "all", "en", 20
        )

        assert rows

        assert rows[0]["properties"][
            "name"
        ] == "Hewlêr"


def test_dirty_index_recovers(catalogue):

    search_index.rebuild()

    with closing(catalogue()) as db, db:

        db.execute(
            "INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",
            (
                "iq", 999, 36.1, 44.1, "town",
                json.dumps({"name:en": "Hewraman"})
            )
        )

        assert db.execute(
            "SELECT dirty FROM kw_search_state"
        ).fetchone() == (1,)

    search_maintenance.maintain()

    with closing(catalogue()) as db:

        rows = smart_search(
            db, "Hewramn", "iq",
            "town", "en", 20
        )

        assert rows

        assert rows[0]["properties"][
            "osm_id"
        ] == "999"


def test_no_match_skips_fuzzy_scan(
    catalogue, monkeypatch
):

    search_index.rebuild()

    original = geographic_search.search_rows

    def monitored(db, *args, **kwargs):

        assert not kwargs.get("fuzzy")

        return original(db, *args, **kwargs)

    monkeypatch.setattr(
        geographic_search,
        "search_rows",
        monitored
    )

    with closing(catalogue()) as db:

        assert not smart_search(
            db, "zzzzzzzz", "all",
            "all", "en", 20
        )
