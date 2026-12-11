import sqlite3

import pytest

from atlas_complete_nature import (
    nature_page,
    nature_counts,
    classification_summary,
    country_summary
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.execute("""
        CREATE TABLE observations (
            source_country TEXT,
            osm_identity TEXT,
            classification TEXT,
            longitude REAL,
            latitude REAL,
            name_recorded INTEGER,
            legacy_preview INTEGER,
            source_sha256 TEXT,
            raw_opl TEXT,
            review_required INTEGER
        )
    """)

    classifications = [
        "natural=spring",
        "natural=water",
        "natural=wood",
        "waterway=stream",
        "waterway=river",
        "waterway=waterfall",
        "historic=castle",
        "historic=ruins",
        "historic=archaeological_site",
        "tourism=viewpoint",
        "tourism=camp_site",
        "tourism=museum",
        "amenity=drinking_water",
        "amenity=police",
        "landuse=forest",
        "natural=future_category"
    ]

    rows = [
        (
            "ir",
            "n" + str(index + 1),
            classification,
            46, 35,
            0, 1,
            "a" * 64, "", 0
        )
        for index, classification in enumerate(
            classifications
        )
    ]

    rows.extend([
        (
            "iq", "n1", "natural=spring",
            44, 36, 1, 1,
            "b" * 64, "", 0
        ),
        (
            "tr", "w100", "waterway=river",
            None, None, 0, 0,
            "c" * 64, "", 0
        ),
        (
            "sy", "n200", "tourism=viewpoint",
            40, 36, 0, 1,
            "d" * 64, "", 1
        ),
        (
            "ir", "n300", "place=village",
            46, 35, 1, 1,
            "a" * 64, "", 0
        )
    ])

    connection.executemany("""
        INSERT INTO observations
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rows)

    connection.commit()
    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


def collect(db, **kwargs):

    cursor = None
    records = []

    for _ in range(100):

        page = nature_page(
            db, cursor=cursor, **kwargs
        )

        records.extend(page["records"])

        cursor = page["next_cursor"]

        if cursor is None:
            return records

    raise RuntimeError("Pagination failed")


@pytest.mark.parametrize("size", [
    1, 2, 3, 5, 100, 500
])
def test_complete_pagination(db, size):

    records = collect(db, page_size=size)

    assert len(records) == 19

    assert len({
        item["observation_id"]
        for item in records
    }) == 19


def test_no_settlement_duplication(db):

    assert all(
        not row["classification"].startswith(
            "place="
        )
        for row in collect(db)
    )


def test_unnamed_objects_preserved(db):

    assert nature_counts(db)[
        "unnamed_observations"
    ] == 18


def test_small_streams_preserved(db):

    records = collect(
        db, classification="waterway=stream"
    )

    assert len(records) == 1


def test_new_categories_preserved(db):

    records = collect(
        db,
        classification="natural=future_category"
    )

    assert len(records) == 1


def test_missing_geometry_preserved(db):

    row = collect(db, country="tr")[0]

    assert row["geometry"] is None
    assert row["geometry_pending"] is True


@pytest.mark.parametrize("classification", [
    "historic=ruins",
    "historic=archaeological_site",
    "amenity=police"
])
def test_sensitive_geometry_withheld(
    db, classification
):

    row = collect(
        db, classification=classification
    )[0]

    assert row["geometry"] is None
    assert row["geometry_withheld"] is True
    assert row["publication_review_required"] is True


def test_source_review_flag_respected(db):

    row = collect(db, country="sy")[0]

    assert row["geometry"] is None
    assert row["geometry_withheld"] is True


def test_unique_identity_count(db):

    counts = nature_counts(db)

    assert counts["observations"] == 19
    assert counts["unique_identities"] == 18


@pytest.mark.parametrize("country", [
    "all", "ir", "iq", "tr", "sy"
])
@pytest.mark.parametrize("classification", [
    "all",
    "natural=spring",
    "waterway=river",
    "historic=castle",
    "historic=ruins",
    "natural=unknown"
])
def test_filter_parity(
    db, country, classification
):

    records = collect(
        db,
        country=country,
        classification=classification,
        page_size=2
    )

    counts = nature_counts(
        db, country, classification
    )

    assert len(records) == counts["observations"]


@pytest.mark.parametrize("value", [
    None, [],
    "' OR 1=1 --",
    "place=village",
    "natural=water;DROP TABLE observations"
])
def test_invalid_classification(db, value):

    with pytest.raises(ValueError):

        nature_page(
            db, classification=value
        )


@pytest.mark.parametrize("value", [
    None, [], "unknown"
])
def test_invalid_country(db, value):

    with pytest.raises(ValueError):

        nature_page(db, country=value)


@pytest.mark.parametrize("size", [
    0, -1, 501, True, None
])
def test_invalid_page_size(db, size):

    with pytest.raises(ValueError):

        nature_page(db, page_size=size)


@pytest.mark.parametrize("cursor", [
    -1, True, "1", 2**63
])
def test_invalid_cursor(db, cursor):

    with pytest.raises(ValueError):

        nature_page(db, cursor=cursor)


def test_classification_summary(db):

    assert sum(
        row["observations"]
        for row in classification_summary(db)
    ) == 19


def test_country_summary(db):

    assert sum(
        row["counts"]["observations"]
        for row in country_summary(db)
    ) == 19


def test_no_false_water_safety_claim(db):

    for row in collect(db):

        assert row["water_quality_verified"] is False
        assert row["navigation_verified"] is False
        assert row["access_verified"] is False
        assert row["safety_verified"] is False
        assert row["public_release_approved"] is False
