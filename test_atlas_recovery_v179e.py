"""Automatic geographic index recovery."""

import json

from contextlib import closing

import pytest

import search_index
import search_maintenance

from atlas_names import SEARCH_INDEX_VERSION
from atlas_search_intelligence import smart_search
from test_search_index_v174 import catalogue


@pytest.mark.parametrize("missing_table", [
    "kw_typo_terms",
    "kw_typo_keys",
    "kw_typo_objects"
])
def test_missing_candidate_table_recovery(
    catalogue, missing_table
):

    search_index.rebuild()

    with closing(catalogue()) as db, db:

        db.execute(
            f"DROP TABLE {missing_table}"
        )

    search_maintenance.maintain()

    with closing(catalogue()) as db:

        count = db.execute(
            f"SELECT COUNT(*) FROM {missing_table}"
        ).fetchone()[0]

        assert count > 0

        assert db.execute(
            "SELECT dirty FROM kw_search_state"
        ).fetchone() == (0,)

        assert db.execute(
            "SELECT version FROM kw_search_version"
        ).fetchone() == (SEARCH_INDEX_VERSION,)

        rows = smart_search(
            db, "Hewlr", "iq",
            "all", "en", 20
        )

        assert rows
        assert rows[0]["properties"]["name"] == "Hewlêr"


def test_healthy_index_not_rebuilt(
    catalogue, monkeypatch
):

    search_index.rebuild()

    def unexpected_rebuild():

        pytest.fail(
            "Healthy index rebuilt unnecessarily"
        )

    monkeypatch.setattr(
        search_maintenance,
        "rebuild",
        unexpected_rebuild
    )

    search_maintenance.maintain()


def test_deleted_place_removed_from_index(catalogue):

    search_index.rebuild()

    with closing(catalogue()) as db, db:

        db.execute(
            "DELETE FROM geographic_places WHERE osm_id=102"
        )

        assert db.execute(
            "SELECT dirty FROM kw_search_state"
        ).fetchone() == (1,)

    search_maintenance.maintain()

    with closing(catalogue()) as db:

        assert not smart_search(
            db, "Hewlr", "iq",
            "all", "en", 20
        )


def test_renamed_place_reindexed(catalogue):

    search_index.rebuild()

    with closing(catalogue()) as db, db:

        db.execute(
            "UPDATE geographic_places SET names=? "
            "WHERE osm_id=102",
            (json.dumps({"name:en": "Hewraman"}),)
        )

    search_maintenance.maintain()

    with closing(catalogue()) as db:

        assert not smart_search(
            db, "Hewlr", "iq",
            "all", "en", 20
        )

        rows = smart_search(
            db, "Hewramn", "iq",
            "all", "en", 20
        )

        assert rows

        assert rows[0]["properties"]["name"] == "Hewraman"


def test_failed_rebuild_rolls_back(
    catalogue, monkeypatch
):

    import atlas_candidate_index

    search_index.rebuild()

    with closing(catalogue()) as db:

        before = db.execute(
            "SELECT COUNT(*) FROM kw_typo_terms"
        ).fetchone()[0]

    def interrupted_build(db):

        db.execute("DELETE FROM kw_typo_terms")

        raise RuntimeError("Simulated rebuild failure")

    monkeypatch.setattr(
        atlas_candidate_index,
        "build",
        interrupted_build
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated rebuild failure"
    ):

        search_index.rebuild()

    with closing(catalogue()) as db:

        after = db.execute(
            "SELECT COUNT(*) FROM kw_typo_terms"
        ).fetchone()[0]

        assert before == after

        rows = smart_search(
            db, "Hewlr", "iq",
            "all", "en", 20
        )

        assert rows
        assert rows[0]["properties"]["name"] == "Hewlêr"
