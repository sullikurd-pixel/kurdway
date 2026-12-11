import sqlite3

import pytest

from atlas_complete_mountains import (
    mountain_page,
    mountain_counts,
    terrain_category_summary,
    TERRAIN_CATEGORIES
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.execute("""
        CREATE TABLE terrain_observations (
            source_country TEXT,
            osm_identity TEXT,
            category TEXT,
            longitude REAL,
            latitude REAL,
            name_recorded INTEGER,
            elevation_recorded INTEGER,
            legacy_preview INTEGER,
            source_sha256 TEXT,
            raw_opl TEXT
        )
    """)

    categories = sorted(TERRAIN_CATEGORIES)

    rows = [
        (
            "ir",
            "n" + str(index + 1),
            category,
            46,
            35,
            0,
            0,
            1,
            "a" * 64,
            ""
        )
        for index, category in enumerate(categories)
    ]

    rows.extend([
        (
            "iq", "n1", categories[0],
            44, 36, 1, 1, 1,
            "b" * 64, ""
        ),
        (
            "tr", "w100", "ridge",
            None, None, 0, 0, 0,
            "c" * 64, ""
        ),
        (
            "sy", "n200", "hill",
            40, 36, 0, 0, 1,
            "d" * 64, ""
        )
    ])

    connection.executemany("""
        INSERT INTO terrain_observations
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

        page = mountain_page(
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

    assert len(records) == 15

    assert len({
        row["observation_id"]
        for row in records
    }) == 15


def test_all_categories_preserved(db):

    assert {
        row["category"]
        for row in collect(db)
    } == TERRAIN_CATEGORIES


def test_unnamed_objects_retained(db):

    records = collect(db)

    assert sum(
        not row["name_recorded"]
        for row in records
    ) == 14


def test_small_hills_retained(db):

    records = collect(db, category="hill")

    assert len(records) == 2


def test_missing_elevation_retained(db):

    counts = mountain_counts(db)

    assert counts[
        "elevation_missing_observations"
    ] == 14


def test_missing_geometry_retained(db):

    records = collect(db, country="tr")

    assert len(records) == 1

    assert records[0]["geometry"] is None
    assert records[0]["geometry_pending"] is True


def test_country_observations_preserved(db):

    counts = mountain_counts(db)

    assert counts["observations"] == 15
    assert counts["unique_identities"] == 14


def test_no_regional_quota(db):

    assert mountain_counts(
        db, country="ir"
    )["observations"] == 12

    assert mountain_counts(
        db, country="sy"
    )["observations"] == 1


@pytest.mark.parametrize("country", [
    "all", "ir", "iq", "tr", "sy"
])
def test_country_count_parity(db, country):

    assert len(
        collect(db, country=country)
    ) == mountain_counts(
        db, country=country
    )["observations"]


@pytest.mark.parametrize(
    "category",
    sorted(TERRAIN_CATEGORIES)
)
def test_category_count_parity(db, category):

    assert len(
        collect(db, category=category)
    ) == mountain_counts(
        db, category=category
    )["observations"]


@pytest.mark.parametrize("size", [
    0, -1, 501, True, None
])
def test_invalid_page_size(db, size):

    with pytest.raises(ValueError):
        mountain_page(db, page_size=size)


@pytest.mark.parametrize("cursor", [
    -1, "1", True, 2**63
])
def test_invalid_cursor(db, cursor):

    with pytest.raises(ValueError):
        mountain_page(db, cursor=cursor)


@pytest.mark.parametrize("category", [
    "unknown",
    "' OR 1=1 --",
    "peak,hill"
])
def test_invalid_category(db, category):

    with pytest.raises(ValueError):
        mountain_page(db, category=category)


def test_invalid_country(db):

    with pytest.raises(ValueError):
        mountain_page(db, country="unknown")


def test_region_naming_standard(db):

    result = terrain_category_summary(db)

    labels = {
        item["region_display"]["subtitle"]
        for item in result
    }

    assert labels == {
        "Iranian Kurdistan",
        "Iraqi Kurdistan",
        "Turkish Kurdistan",
        "Syrian Kurdistan"
    }


def test_no_false_verification(db):

    for row in collect(db):

        for key in (
            "region_assignment_verified",
            "geographic_content_verified",
            "navigation_verified",
            "access_verified",
            "safety_verified",
            "public_release_approved"
        ):

            assert row[key] is False
