"""Actual SQLite index rebuild and search parity tests."""

import json
import sqlite3
from contextlib import closing

import pytest
import search_index
import search_maintenance

from atlas_names import SEARCH_INDEX_VERSION
from geographic_search import search_rows
from fast_search_engine import indexed_search


@pytest.fixture
def catalogue(tmp_path, monkeypatch):
    path = tmp_path / "atlas.sqlite3"

    def connect():
        return sqlite3.connect(path)

    with closing(connect()) as db, db:
        db.execute("""
            CREATE TABLE geographic_peaks(
                region, osm_id, latitude,
                longitude, tags
            )
        """)

        db.execute("""
            CREATE TABLE geographic_places(
                region, osm_id, latitude,
                longitude, kind, names
            )
        """)

        db.execute("""
            CREATE TABLE public_geo_expansion(
                region, osm_type, osm_id,
                category, tags, geometry,
                group_name
            )
        """)

        db.executemany("""
            INSERT INTO geographic_places
            VALUES(?,?,?,?,?,?)
        """, [
            ("iq", 101, 36.2, 44.0, "city",
             json.dumps({"name:ckb": "كوردستان"})),
            ("iq", 102, 36.3, 44.1, "city",
             json.dumps({"name:ckb": "ھەولێر",
                         "name:en": "Hewlêr"})),
            ("sy", 103, 37.0, 41.2, "city",
             json.dumps({"name:kmr": "Qamişlo"})),
        ])

    monkeypatch.setattr(search_index, "connect", connect)
    monkeypatch.setattr(
        search_maintenance, "connect", connect
    )

    return connect


@pytest.mark.parametrize("query,region,lang", [
    ("کوردستان", "iq", "ckb"),
    ("كوردستان", "iq", "ckb"),
    ("هەولێر", "iq", "ckb"),
    ("ھەولێر", "iq", "ckb"),
    ("Hewler", "iq", "en"),
    ("Qamislo", "sy", "kmr"),
])
def test_index_parity(catalogue, query, region, lang):
    search_index.rebuild()

    with closing(catalogue()) as db:
        expected = search_rows(
            db, query, region, "all", lang, 20
        )

        actual = indexed_search(
            db, query, region, "all", lang, 20
        )

        assert expected
        assert actual == expected

        assert all(
            x["properties"]["navigation_verified"] is False
            for x in actual
        )


def test_rebuild_version(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db:
        assert db.execute(
            "SELECT version FROM kw_search_version"
        ).fetchone() == (SEARCH_INDEX_VERSION,)


def test_outdated_version_recovery(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db, db:
        db.execute(
            "UPDATE kw_search_version SET version=0"
        )

    search_maintenance.maintain()

    with closing(catalogue()) as db:
        assert db.execute(
            "SELECT version FROM kw_search_version"
        ).fetchone() == (SEARCH_INDEX_VERSION,)


def test_change_detection(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db, db:
        db.execute(
            "UPDATE geographic_places SET kind='town'"
        )

        assert db.execute(
            "SELECT dirty FROM kw_search_state"
        ).fetchone() == (1,)

    search_maintenance.maintain()

    with closing(catalogue()) as db:
        assert db.execute(
            "SELECT dirty FROM kw_search_state"
        ).fetchone() == (0,)
