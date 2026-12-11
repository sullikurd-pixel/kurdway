"""KurdWay Atlas language regression tests."""

import sqlite3
import json
from types import SimpleNamespace

import pytest
import geographic_search
import fast_search_engine
from fastapi import HTTPException


@pytest.mark.parametrize("language", [
    "en", "ckb", "ku", "kmr", "fa", "ar", "tr"
])
def test_supported_language(monkeypatch, language):
    captured = {}

    def fake_search(db, q, region, category, lang, limit):
        captured["language"] = lang
        return []

    monkeypatch.setattr(
        geographic_search,
        "connect",
        lambda: sqlite3.connect(":memory:")
    )

    monkeypatch.setattr(
        fast_search_engine,
        "indexed_search",
        fake_search
    )

    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1")
    )

    result = geographic_search.search(
        request,
        q="Amed",
        region="all",
        category="all",
        language=language,
        limit=20
    )

    assert captured["language"] == language
    assert result["type"] == "FeatureCollection"


def test_unknown_language_rejected():
    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1")
    )

    with pytest.raises(HTTPException) as exc:
        geographic_search.search(
            request, q="Amed",
            language="invalid",
            limit=20
        )

    assert exc.value.status_code == 422


def test_remote_access_still_blocked():
    request = SimpleNamespace(
        client=SimpleNamespace(host="192.0.2.1")
    )

    with pytest.raises(HTTPException) as exc:
        geographic_search.search(
            request, q="Amed",
            language="kmr",
            limit=20
        )

    assert exc.value.status_code == 403


def test_original_kurmanji_name_preserved():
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
            "INSERT INTO geographic_places VALUES (?,?,?,?,?,?)",
            ("tr", 1, 37.9, 40.2, "city",
             json.dumps({
                 "name": "Diyarbakir",
                 "name:kmr": "Amed"
             }))
        )

        results = geographic_search.search_rows(
            db, "Amed", "tr", "city", "kmr", 20
        )

        assert len(results) == 1
        props = results[0]["properties"]

        assert props["name"] == "Amed"
        assert props["navigation_verified"] is False
        assert props["source"] == "OpenStreetMap"

    finally:
        db.close()
