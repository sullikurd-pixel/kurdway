import sqlite3

import pytest

from atlas_terrain_collection import (
    initialize_staging,
    import_stream,
    terrain_rows,
    terrain_summary
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_staging(connection)

    yield connection

    connection.close()


def test_unnamed_peak_retained():

    rows = list(terrain_rows(
        "n1 Tnatural=peak x44 y36",
        "iq",
        "sample"
    ))

    assert len(rows) == 1
    assert rows[0][5] == 0


def test_small_hill_retained():

    rows = list(terrain_rows(
        "n2 Tnatural=hill,ele=5 x44 y36",
        "iq",
        "sample"
    ))

    assert rows[0][2] == "hill"


def test_outside_preview_retained():

    rows = list(terrain_rows(
        "n3 Tnatural=peak x30 y36",
        "iq",
        "sample"
    ))

    assert len(rows) == 1
    assert rows[0][7] == 0


def test_way_preserved_without_fake_position():

    rows = list(terrain_rows(
        "w4 Tnatural=ridge Nn1,n2",
        "iq",
        "sample"
    ))

    assert rows[0][3] is None
    assert rows[0][4] is None


def test_source_provenance():

    line = "n5 Tnatural=peak x44 y36"

    row = list(terrain_rows(
        line, "iq", "sourcehash"
    ))[0]

    assert row[8] == "sourcehash"
    assert row[9] == line


def test_import_all_records(db):

    total = import_stream(db, [
        "n1 Tnatural=peak x44 y36",
        "n2 Tnatural=hill x44 y36",
        "n3 Tnatural=peak x30 y36",
        "w4 Tnatural=ridge Nn1,n2"
    ], "iq", "sample")

    assert total == 4

    report = terrain_summary(db)

    assert report["total_observations"] == 4


def test_duplicate_detection(db):

    lines = [
        "n1 Tnatural=peak x44 y36",
        "n1 Tnatural=peak x44 y36"
    ]

    with pytest.raises(sqlite3.IntegrityError):

        with db:

            import_stream(
                db, lines, "iq", "sample"
            )


def test_cross_source_identity(db):

    for country in ("iq", "ir"):

        import_stream(db, [
            "n1 Tnatural=peak x44 y36"
        ], country, "sample")

    report = terrain_summary(db)

    assert report["total_observations"] == 2

    assert report["unique_osm_identities"] == 1


def test_unknown_country():

    with pytest.raises(ValueError):

        list(terrain_rows(
            "n1 Tnatural=peak x44 y36",
            "unknown",
            "sample"
        ))


def test_no_false_verification(db):

    report = terrain_summary(db)

    assert report["navigation_verified"] is False

    assert report["coverage_complete"] is False

    assert report["public_release_approved"] is False
