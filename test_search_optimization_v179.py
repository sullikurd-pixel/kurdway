"""Search optimization regression tests."""

from contextlib import closing

import pytest
import geographic_search
import search_index

from atlas_search_intelligence import fuzzy_rank
from fast_search_engine import indexed_search
from test_search_index_v174 import catalogue


def test_empty_index_skips_catalogue_scan(
    catalogue, monkeypatch
):
    search_index.rebuild()

    def unexpected_scan(*args, **kwargs):
        pytest.fail(
            "Empty candidate search scanned catalogue"
        )

    monkeypatch.setattr(
        geographic_search,
        "search_rows",
        unexpected_scan
    )

    with closing(catalogue()) as db:
        assert indexed_search(
            db, "zzzzzzzz",
            "all", "all", "en", 20
        ) == []


def test_combined_spelling_variant():
    assert fuzzy_rank(
        "Halgud",
        ["Hallgurd mountain"]
    ) is not None


def test_unrelated_name_rejected():
    assert fuzzy_rank(
        "Halgud",
        ["Qandil"]
    ) is None


def test_original_typo_support():
    assert fuzzy_rank(
        "Hewlr",
        ["Hewlêr"]
    ) == 5


def test_short_names_not_expanded():
    assert fuzzy_rank(
        "Amed",
        ["Ahmed"]
    ) is None


def test_short_folded_alias_parity(catalogue):
    import json

    with closing(catalogue()) as db, db:
        db.execute(
            "INSERT INTO geographic_places VALUES(?,?,?,?,?,?)",
            (
                "iq", 990, 36.1, 44.1, "town",
                json.dumps({"name:en": "ZZ"})
            )
        )

    search_index.rebuild()

    with closing(catalogue()) as db:
        args = ("zzzzzzzz", "iq", "all", "en", 20)

        expected = geographic_search.search_rows(
            db, *args
        )

        actual = indexed_search(db, *args)

        assert expected
        assert actual == expected
