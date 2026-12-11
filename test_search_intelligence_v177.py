"""Geographic typo fallback integration."""

import json
from contextlib import closing

import pytest
import search_index

from atlas_search_intelligence import smart_search
from test_search_index_v174 import catalogue


@pytest.mark.parametrize("query,region,language,expected", [
    ("Hewlr", "iq", "en", "Hewlêr"),
    ("Qamisol", "sy", "kmr", "Qamişlo"),
])
def test_live_typo(catalogue, query, region, language, expected):
    search_index.rebuild()

    with closing(catalogue()) as db:
        result = smart_search(
            db, query, region, "all", language, 20
        )

        assert result
        assert result[0]["properties"]["name"] == expected

        assert all(
            x["properties"]["navigation_verified"] is False
            for x in result
        )


def test_exact_priority(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db:
        result = smart_search(
            db, "Hewler", "iq", "all", "en", 20
        )

        assert len(result) == 1
        assert result[0]["properties"]["name"] == "Hewlêr"


def test_region_filter(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db:
        assert not smart_search(
            db, "Hewlr", "sy", "all", "en", 20
        )


def test_category_filter(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db:
        assert not smart_search(
            db, "Hewlr", "iq", "mountain", "en", 20
        )


def test_short_query(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db:
        assert not smart_search(
            db, "Xyz", "all", "all", "en", 20
        )


def test_unrelated_query(catalogue):
    search_index.rebuild()

    with closing(catalogue()) as db:
        assert not smart_search(
            db, "Zzzzz", "all", "all", "en", 20
        )


def test_mountain_typo(catalogue):
    with closing(catalogue()) as db, db:
        db.execute(
            "INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",
            (
                "iq", 901, 36.7, 44.8,
                json.dumps({"name:en": "Halgurd"})
            )
        )

    search_index.rebuild()

    with closing(catalogue()) as db:
        result = smart_search(
            db, "Halgud", "iq", "mountain", "en", 20
        )

        assert result
        assert result[0]["properties"]["osm_id"] == "901"


def test_expanded_place_typo(catalogue):
    with closing(catalogue()) as db, db:
        db.execute(
            "INSERT INTO public_geo_expansion VALUES(?,?,?,?,?,?,?)",
            (
                "ir", "node", 902, "waterfall",
                json.dumps({"name:en": "Hewraman"}),
                json.dumps({
                    "type": "Point",
                    "coordinates": [46.2, 35.3]
                }),
                "attractions"
            )
        )

    search_index.rebuild()

    with closing(catalogue()) as db:
        result = smart_search(
            db, "Hewramn", "ir", "waterfall", "en", 20
        )

        assert result
        assert result[0]["properties"]["osm_id"] == "902"
        assert result[0]["properties"]["navigation_verified"] is False
