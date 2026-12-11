import sqlite3

import pytest

from atlas_settlement_nature import (
    initialize,
    observation_rows,
    import_stream,
    summary,
    ALLOWED,
    expressions
)


@pytest.mark.parametrize("tag", [
    "place=city",
    "place=town",
    "place=village",
    "place=hamlet",
    "place=isolated_dwelling",
    "place=locality",
    "natural=spring",
    "natural=hot_spring",
    "natural=wetland",
    "natural=wood",
    "natural=water",
    "waterway=waterfall",
    "waterway=river",
    "waterway=stream",
    "tourism=camp_site",
    "tourism=picnic_site",
    "tourism=alpine_hut",
    "tourism=wilderness_hut",
    "historic=castle",
    "historic=ruins",
    "historic=archaeological_site",
    "tourism=museum",
    "amenity=drinking_water",
    "amenity=shelter",
    "landuse=forest"
])
def test_unnamed_features_retained(tag):

    rows = list(observation_rows(
        f"n1 T{tag} x44 y36",
        "iq",
        "sample"
    ))

    assert len(rows) == 1
    assert rows[0][2] == tag
    assert rows[0][5] == 0


def test_outside_preview_retained():

    row = list(observation_rows(
        "n1 Tplace=hamlet x30 y36",
        "iq", "sample"
    ))[0]

    assert row[6] == 0


def test_multiple_classifications():

    rows = list(observation_rows(
        "n1 Tnatural=spring,amenity=drinking_water x44 y36",
        "iq", "sample"
    ))

    assert len(rows) == 2


def test_geometry_not_invented():

    row = list(observation_rows(
        "w1 Tnatural=wood Nn1,n2",
        "iq", "sample"
    ))[0]

    assert row[3] is None
    assert row[4] is None


def test_sensitive_review():

    row = list(observation_rows(
        "n1 Thistoric=archaeological_site x44 y36",
        "iq", "sample"
    ))[0]

    assert row[-1] == 1


def test_terrain_separation():

    assert "natural=peak" not in ALLOWED


def test_trail_separation():

    assert "highway=path" not in ALLOWED


def test_no_mandatory_name():

    assert all(
        "name=" not in value
        for value in expressions()
    )


def test_source_identity_and_summary():

    with sqlite3.connect(":memory:") as db:

        initialize(db)

        assert import_stream(db, [
            "n1 Tplace=hamlet x44 y36",
            "w2 Tnatural=wood Nn1,n2"
        ], "iq", "sample") == 2

        result = summary(db)

        assert result["total_observations"] == 2
        assert result["unique_osm_identities"] == 2
        assert result["coverage_complete"] is False
        assert result["public_release_approved"] is False


def test_duplicate_rejected():

    with sqlite3.connect(":memory:") as db:

        initialize(db)

        with pytest.raises(sqlite3.IntegrityError):

            import_stream(db, [
                "n1 Tplace=hamlet x44 y36",
                "n1 Tplace=hamlet x44 y36"
            ], "iq", "sample")


def test_unknown_country():

    with pytest.raises(ValueError):

        list(observation_rows(
            "n1 Tplace=hamlet x44 y36",
            "unknown", "sample"
        ))
