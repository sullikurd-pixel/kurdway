"""Candidate discovery and catalogue coverage tests."""

import json
from contextlib import closing

import pytest

from atlas_candidate_index import (
    build, candidates, signatures
)

from test_search_index_v174 import catalogue


@pytest.mark.parametrize("query,region,expected", [
    ("Hewlr", "iq", 102),
    ("Qamisol", "sy", 103),
])
def test_candidate_lookup(
    catalogue, query, region, expected
):

    with closing(catalogue()) as db, db:
        build(db)

        result = candidates(db, query, region)

        ids = [
            db.execute(
                "SELECT osm_id FROM geographic_places "
                "WHERE rowid=?",
                (ident,)
            ).fetchone()[0]
            for rank, source, ident in result
            if source == "geographic_places"
        ]

        assert expected in ids


def test_combined_repeated_letter(catalogue):

    with closing(catalogue()) as db, db:

        db.execute(
            "INSERT INTO geographic_peaks VALUES(?,?,?,?,?)",
            (
                "iq", 999, 36.7, 44.8,
                json.dumps({
                    "name:en": "Hallgurd mountain"
                })
            )
        )

        build(db)

        assert candidates(
            db, "Halgud", "iq", "mountain"
        )


def test_region_filter(catalogue):
    with closing(catalogue()) as db, db:
        build(db)

        assert not candidates(
            db, "Hewlr", "sy"
        )


def test_category_filter(catalogue):
    with closing(catalogue()) as db, db:
        build(db)

        assert not candidates(
            db, "Hewlr", "iq", "mountain"
        )


def test_no_match(catalogue):
    with closing(catalogue()) as db, db:
        build(db)

        assert not candidates(
            db, "zzzzzzzz"
        )


def test_short_query(catalogue):
    with closing(catalogue()) as db, db:
        build(db)

        assert not candidates(db, "Os")


def test_transposition_signatures():

    assert (
        signatures("qamisol")
        & signatures("qamislo")
    )


def test_candidate_beyond_old_limit(catalogue):

    with closing(catalogue()) as db, db:

        db.executemany(
            "INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",
            [
                (
                    "ir", i, 35.3, 46.2, "village",
                    json.dumps({
                        "name:en": "Unrelated"
                    })
                )
                for i in range(1, 2501)
            ]
        )

        db.execute(
            "INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",
            (
                "ir", 999999, 35.3, 46.2, "town",
                json.dumps({
                    "name:en": "Hewraman"
                })
            )
        )

        build(db)

        matches = candidates(
            db, "Hewramn", "ir", "town"
        )

        assert matches

        ids = [
            db.execute(
                "SELECT osm_id FROM geographic_places "
                "WHERE rowid=?",
                (ident,)
            ).fetchone()[0]
            for _, source, ident in matches
            if source == "geographic_places"
        ]

        assert 999999 in ids
