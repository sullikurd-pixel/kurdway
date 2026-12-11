"""Verify actual indexed execution and safe fallback."""

from contextlib import closing

import pytest
import geographic_search
import search_index

from fast_search_engine import indexed_search
from test_search_index_v174 import catalogue


@pytest.mark.parametrize("query,region,language", [
    ("کوردستان", "iq", "ckb"),
    ("كوردستان", "iq", "ckb"),
    ("هەولێر", "iq", "ckb"),
    ("ھەولێر", "iq", "ckb"),
    ("Hewler", "iq", "en"),
    ("Qamislo", "sy", "kmr"),
])
def test_real_index_execution(
    catalogue, monkeypatch, query, region, language
):
    search_index.rebuild()
    original = geographic_search.search_rows
    calls = []

    def monitored(db, *args):
        views = {
            row[0]
            for row in db.execute("""
                SELECT name FROM sqlite_temp_master
                WHERE type='view'
            """)
        }

        calls.append(views)

        assert {
            "geographic_peaks",
            "geographic_places",
            "public_geo_expansion"
        }.issubset(views)

        return original(db, *args)

    with closing(catalogue()) as db:
        expected = original(
            db, query, region, "all", language, 20
        )

        monkeypatch.setattr(
            geographic_search,
            "search_rows",
            monitored
        )

        actual = indexed_search(
            db, query, region, "all", language, 20
        )

        assert calls
        assert expected
        assert actual == expected

        assert not db.execute("""
            SELECT name FROM sqlite_temp_master
            WHERE type='view'
        """).fetchall()


@pytest.mark.parametrize("mode", [
    "dirty",
    "outdated",
    "missing"
])
def test_safe_fallback(catalogue, monkeypatch, mode):
    search_index.rebuild()

    with closing(catalogue()) as db, db:
        if mode == "dirty":
            db.execute(
                "UPDATE kw_search_state SET dirty=1"
            )
        elif mode == "outdated":
            db.execute(
                "UPDATE kw_search_version SET version=0"
            )
        else:
            db.execute(
                "DROP TABLE kw_search_v3"
            )

    original = geographic_search.search_rows
    calls = []

    def monitored(db, *args):
        views = db.execute("""
            SELECT name FROM sqlite_temp_master
            WHERE type='view'
        """).fetchall()

        assert not views
        calls.append("fallback")
        return original(db, *args)

    monkeypatch.setattr(
        geographic_search,
        "search_rows",
        monitored
    )

    with closing(catalogue()) as db:
        result = indexed_search(
            db, "Hewler", "iq", "all", "en", 20
        )

        assert calls == ["fallback"]
        assert result
        assert result[0]["properties"]["name"] == "Hewlêr"
        assert (
            result[0]["properties"]["navigation_verified"]
            is False
        )


def test_short_query_fallback(catalogue, monkeypatch):
    search_index.rebuild()

    original = geographic_search.search_rows
    calls = []

    def monitored(db, *args):
        assert not db.execute("""
            SELECT name FROM sqlite_temp_master
            WHERE type='view'
        """).fetchall()

        calls.append("short-query")
        return original(db, *args)

    monkeypatch.setattr(
        geographic_search,
        "search_rows",
        monitored
    )

    with closing(catalogue()) as db:
        result = indexed_search(
            db, "He", "iq", "all", "en", 20
        )

        assert result
        assert calls == ["short-query"]
