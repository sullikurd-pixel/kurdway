import sqlite3

import pytest

from atlas_complete_settlements import (
    SETTLEMENT_TYPES,
    settlement_page,
    settlement_counts,
    settlement_summary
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

    rows = [
        (
            "ir",
            "n" + str(index + 1),
            "place=" + category,
            46, 35, 0, 1,
            "a" * 64, "", 0
        )
        for index, category in enumerate(
            sorted(SETTLEMENT_TYPES)
        )
    ]

    rows.extend([
        (
            "iq", "n100", "place=village",
            44, 36, 1, 1,
            "b" * 64, "", 0
        ),
        (
            "tr", "w200", "place=hamlet",
            None, None, 0, 0,
            "c" * 64, "", 0
        ),
        (
            "sy", "n300", "place=locality",
            40, 36, 0, 1,
            "d" * 64, "", 0
        ),
        (
            "ir", "n400", "natural=spring",
            46, 35, 1, 1,
            "a" * 64, "", 0
        ),
        (
            "ir", "n500", "amenity=police",
            46, 35, 1, 1,
            "a" * 64, "", 1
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

    for attempt in range(100):

        page = settlement_page(
            db, cursor=cursor, **kwargs
        )

        records.extend(page["records"])
        cursor = page["next_cursor"]

        if cursor is None:
            return records

    raise RuntimeError("Pagination failed")


@pytest.mark.parametrize("size", [1, 2, 3, 5, 100, 500])
def test_complete_pagination(db, size):

    records = collect(db, page_size=size)

    assert len(records) == 11

    assert len({
        row["observation_id"]
        for row in records
    }) == 11


def test_all_settlement_types(db):

    records = collect(db)

    assert {
        row["category"]
        for row in records
    } == SETTLEMENT_TYPES


def test_unnamed_settlements_preserved(db):

    assert settlement_counts(db)[
        "unnamed_observations"
    ] == 10


def test_smallest_settlements_preserved(db):

    assert len(collect(
        db, category="isolated_dwelling"
    )) == 1


def test_private_location_withheld(db):

    row = collect(
        db, category="isolated_dwelling"
    )[0]

    assert row["geometry"] is None
    assert row["geometry_withheld"] is True
    assert row["privacy_review_required"] is True
    assert row["geometry_pending"] is False


def test_missing_geometry_retained(db):

    row = collect(db, country="tr")[0]

    assert row["geometry_pending"] is True
    assert row["geometry_withheld"] is False


def test_no_regional_quota(db):

    assert settlement_counts(
        db, country="ir"
    )["observations"] == 8

    assert settlement_counts(
        db, country="sy"
    )["observations"] == 1


@pytest.mark.parametrize("country", [
    "all", "ir", "iq", "tr", "sy"
])
@pytest.mark.parametrize("category", [
    "all", *sorted(SETTLEMENT_TYPES)
])
def test_filter_parity(db, country, category):

    records = collect(
        db,
        country=country,
        category=category,
        page_size=2
    )

    counts = settlement_counts(
        db,
        country=country,
        category=category
    )

    assert len(records) == counts["observations"]


@pytest.mark.parametrize("category", [
    "unknown",
    "' OR 1=1 --",
    "city,village",
    None,
    []
])
def test_invalid_category(db, category):

    with pytest.raises(ValueError):
        settlement_page(db, category=category)


@pytest.mark.parametrize("country", [
    "unknown", "' OR 1=1 --", None, []
])
def test_invalid_country(db, country):

    with pytest.raises(ValueError):
        settlement_page(db, country=country)


@pytest.mark.parametrize("size", [
    0, -1, 501, True, None
])
def test_invalid_page_size(db, size):

    with pytest.raises(ValueError):
        settlement_page(db, page_size=size)


@pytest.mark.parametrize("cursor", [
    -1, True, "1", 2**63
])
def test_invalid_cursor(db, cursor):

    with pytest.raises(ValueError):
        settlement_page(db, cursor=cursor)


def test_approved_region_names(db):

    labels = [
        item["region_display"]["subtitle"]
        for item in settlement_summary(db)
    ]

    assert labels == [
        "Iranian Kurdistan",
        "Iraqi Kurdistan",
        "Turkish Kurdistan",
        "Syrian Kurdistan"
    ]


def test_no_false_verification(db):

    for row in collect(db):

        for field in (
            "region_assignment_verified",
            "geographic_content_verified",
            "navigation_verified",
            "access_verified",
            "safety_verified",
            "public_release_approved"
        ):

            assert row[field] is False
