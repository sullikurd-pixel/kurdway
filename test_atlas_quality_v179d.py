"""Geographic identity and ranking regression tests."""

import json

from contextlib import closing

import search_index

from atlas_result_quality import (
    geographic_identity,
    unique_ranked
)

from atlas_search_intelligence import smart_search
from geo_expansion_search import atlas_rank_key

from test_search_index_v174 import catalogue


def observation(
    ident, kind, name,
    rank=0, osm_type="node", region="iq"
):

    return (
        rank,
        name.casefold(),
        str(ident),
        {
            "properties": {
                "osm_id": str(ident),
                "osm_type": osm_type,
                "name": name,
                "category": kind,
                "region": region,
                "navigation_verified": False
            }
        }
    )


def test_same_osm_identity_is_unique():

    rows = [
        observation(101, "city", "Erbil"),
        observation(101, "attraction", "Hewler")
    ]

    result = unique_ranked(
        rows, atlas_rank_key, 20
    )

    assert len(result) == 1
    assert result[0][3]["properties"]["category"] == "city"


def test_best_match_preserved():

    rows = [
        observation(101, "city", "Erbil", rank=2),
        observation(101, "attraction", "Hewler", rank=0)
    ]

    result = unique_ranked(
        rows, atlas_rank_key, 20
    )

    assert len(result) == 1
    assert result[0][0] == 0


def test_different_osm_types_preserved():

    rows = [
        observation(101, "city", "Erbil"),
        observation(
            101, "attraction", "Erbil",
            osm_type="way"
        )
    ]

    assert len(unique_ranked(
        rows, atlas_rank_key, 20
    )) == 2


def test_same_name_different_places_preserved():

    rows = [
        observation(101, "town", "Kurdistan"),
        observation(102, "town", "Kurdistan")
    ]

    assert len(unique_ranked(
        rows, atlas_rank_key, 20
    )) == 2


def test_cross_region_observation():

    rows = [
        observation(101, "mountain", "Peak", region="iq"),
        observation(101, "mountain", "Peak", region="ir")
    ]

    assert len(unique_ranked(
        rows, atlas_rank_key, 20
    )) == 1


def test_limit_applied_after_deduplication():

    rows = [
        observation(101, "city", "Erbil"),
        observation(101, "city", "Erbil"),
        observation(102, "town", "Hewraman")
    ]

    assert len(unique_ranked(
        rows, atlas_rank_key, 2
    )) == 2


def test_missing_identity_not_merged():

    feature = {"properties": {"name": "Unknown"}}

    assert geographic_identity(feature) is None


def test_mountain_priority_with_typo(catalogue):

    with closing(catalogue()) as db, db:

        db.execute(
            "INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",
            (
                "iq", 901, 36.7, 44.8,
                json.dumps({
                    "name:en": "Hallgurd mountain"
                })
            )
        )

        db.execute(
            "INSERT INTO public_geo_expansion VALUES(?,?,?,?,?,?,?)",
            (
                "iq", "node", 902, "attraction",
                json.dumps({
                    "name:en": "Camping spot Halgurd"
                }),
                json.dumps({
                    "type": "Point",
                    "coordinates": [44.8, 36.7]
                }),
                "attractions"
            )
        )

    search_index.rebuild()

    with closing(catalogue()) as db:

        rows = smart_search(
            db, "Halgud", "iq",
            "all", "en", 20
        )

        assert rows

        assert rows[0]["properties"][
            "category"
        ] == "mountain"

        assert rows[0]["properties"][
            "navigation_verified"
        ] is False


def test_live_search_unique_identity(catalogue):

    with closing(catalogue()) as db, db:

        db.execute(
            "INSERT INTO public_geo_expansion VALUES(?,?,?,?,?,?,?)",
            (
                "iq", "node", 102, "attraction",
                json.dumps({
                    "name:en": "Hewlêr"
                }),
                json.dumps({
                    "type": "Point",
                    "coordinates": [44.1, 36.3]
                }),
                "attractions"
            )
        )

    search_index.rebuild()

    with closing(catalogue()) as db:

        rows = smart_search(
            db, "Hewler", "iq",
            "all", "en", 20
        )

        assert rows

        identities = [
            geographic_identity(row)
            for row in rows
        ]

        assert len(identities) == len(set(identities))
        assert rows[0]["properties"]["category"] == "city"
