import sqlite3

import pytest

from atlas_full_catalogue import (
    catalogue_page,
    catalogue_counts,
    query_conditions
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.executescript("""
        CREATE TABLE geographic_peaks (
            region TEXT,
            osm_id INTEGER,
            longitude REAL,
            latitude REAL,
            tags TEXT
        );

        CREATE TABLE geographic_places (
            region TEXT,
            osm_id INTEGER,
            longitude REAL,
            latitude REAL,
            kind TEXT,
            names TEXT
        );

        CREATE TABLE public_geo_expansion (
            region TEXT,
            osm_type TEXT,
            osm_id INTEGER,
            category TEXT,
            tags TEXT,
            geometry TEXT
        );

        INSERT INTO geographic_peaks VALUES
            ('ir',1,44,36,'{}'),
            ('iq',2,44,36,'{"name":"Small peak"}'),
            ('tr',3,44,36,'{}');

        INSERT INTO geographic_places VALUES
            ('sy',4,40,36,'hamlet','{}'),
            ('iq',5,44,36,'village','{}');

        INSERT INTO public_geo_expansion VALUES
            ('ir','node',6,'spring','{}',
             '{"type":"Point","coordinates":[44,36]}'),
            ('iq','node',7,'future_category','{}',
             '{"type":"Point","coordinates":[44,36]}');
    """)

    connection.commit()
    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


def collect(db, **kwargs):

    cursor = None
    records = []

    for attempt in range(100):

        page = catalogue_page(
            db,
            cursor=cursor,
            **kwargs
        )

        records.extend(page["records"])
        cursor = page["next_cursor"]

        if cursor is None:
            return records

    raise RuntimeError("Pagination did not terminate")


@pytest.mark.parametrize("size", [1, 2, 3, 5, 100, 500])
def test_complete_pagination(db, size):

    rows = collect(db, page_size=size)

    assert len(rows) == 7

    assert len({
        row["observation_id"]
        for row in rows
    }) == 7


@pytest.mark.parametrize("region", [
    "all", "ir", "iq", "tr", "sy"
])
@pytest.mark.parametrize("category", [
    "all", "mountain", "spring",
    "hamlet", "future_category", "unknown"
])
def test_counts_match_records(db, region, category):

    records = collect(
        db,
        region=region,
        category=category,
        page_size=2
    )

    counts = catalogue_counts(
        db,
        region=region,
        category=category
    )

    assert len(records) == counts["total_observations"]


@pytest.mark.parametrize("column", [
    "name",
    "category OR 1=1",
    "kind; DROP TABLE geographic_peaks",
    "",
    None
])
def test_invalid_identifier_rejected(column):

    with pytest.raises(ValueError):

        query_conditions(
            column, "all", "all"
        )


@pytest.mark.parametrize("value", [
    "' OR 1=1 --",
    "'); DROP TABLE geographic_peaks; --",
    "mountain,forest",
    "\u0000"
])
def test_invalid_category_rejected(db, value):

    with pytest.raises(ValueError):

        catalogue_page(db, category=value)

    with pytest.raises(ValueError):

        catalogue_counts(db, category=value)


def test_unnamed_peaks_preserved(db):

    rows = collect(
        db, category="mountain"
    )

    assert len(rows) == 3

    assert sum(
        row["name"] is None
        for row in rows
    ) == 2


def test_no_false_verification(db):

    for row in collect(db):

        assert row["navigation_verified"] is False
        assert row["safety_verified"] is False
        assert row["public_release_approved"] is False
