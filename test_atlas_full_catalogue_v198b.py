import sqlite3

import pytest

from atlas_full_catalogue import (
    catalogue_page,
    catalogue_counts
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
            ('iq',1,44,36,'{"name":"Small hill","ele":"20"}'),
            ('iq',2,44,36,'{}'),
            ('iq',3,44,36,'{"name":"3095"}'),
            ('ir',4,46,35,'{"name":"Example"}'),
            ('tr',5,43,38,'{}');

        INSERT INTO geographic_places VALUES
            ('sy',6,40,36,'hamlet','{}'),
            ('iq',7,44,36,'village','{"name":"Example village"}');

        INSERT INTO public_geo_expansion VALUES
            ('iq','way',8,'stream','{}',
             '{"type":"LineString","coordinates":[[44,36],[44.1,36.1]]}'),

            ('iq','node',9,'waterfall','{}',
             '{"type":"Point","coordinates":[44,36]}'),

            ('ir','node',10,'archaeological_site','{}',
             '{"type":"Point","coordinates":[46,35]}'),

            ('iq','node',11,'cave_entrance','{}',
             '{"type":"Point","coordinates":[44,36]}'),

            ('iq','node',12,'future_category','{}',
             '{"type":"Point","coordinates":[44,36]}'),

            ('iq','node',13,'lake','invalid-json','bad');
    """)

    connection.commit()
    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


def collect(db, **kwargs):

    records = []
    cursor = None

    while True:

        page = catalogue_page(
            db,
            cursor=cursor,
            **kwargs
        )

        records.extend(page["records"])

        cursor = page["next_cursor"]

        if cursor is None:
            return records


def test_every_observation_preserved(db):

    assert len(collect(db)) == 13


@pytest.mark.parametrize("size", [1, 2, 3, 5, 10, 100])
def test_complete_pagination(db, size):

    rows = collect(db, page_size=size)

    assert len(rows) == 13

    assert len({
        r["observation_id"] for r in rows
    }) == 13


def test_no_regional_quotas(db):

    data = catalogue_counts(db)

    assert data["regional_counts"] == {
        "iq": 9,
        "ir": 2,
        "tr": 1,
        "sy": 1
    }

    assert data["regional_quota_used"] is False


def test_small_mountain_preserved(db):

    rows = collect(db, category="mountain")

    assert any(
        r["name"] == "Small hill"
        for r in rows
    )


def test_unnamed_mountain_preserved(db):

    rows = collect(db, category="mountain")

    assert len(rows) == 5

    assert any(
        r["name"] is None
        for r in rows
    )


def test_unnamed_hamlet_preserved(db):

    rows = collect(db, category="hamlet")

    assert len(rows) == 1

    assert rows[0]["name"] is None


def test_small_stream_preserved(db):

    rows = collect(db, category="stream")

    assert len(rows) == 1

    assert rows[0]["geometry"]["type"] == (
        "LineString"
    )


def test_future_categories_supported(db):

    rows = collect(
        db, category="future_category"
    )

    assert len(rows) == 1


def test_cave_preserved(db):

    assert len(collect(
        db, category="cave_entrance"
    )) == 1


def test_invalid_metadata_not_deleted(db):

    rows = collect(db, category="lake")

    assert len(rows) == 1

    assert rows[0]["source_tags_valid"] is False
    assert rows[0]["geometry_available"] is False


def test_region_filter(db):

    rows = collect(db, region="sy")

    assert len(rows) == 1

    assert rows[0]["region"] == "sy"


def test_sensitive_records_retained_internally(db):

    rows = collect(
        db, category="archaeological_site"
    )

    assert len(rows) == 1

    assert rows[0][
        "sensitive_site_review_required"
    ] is True

    assert rows[0][
        "public_release_approved"
    ] is False


def test_no_false_verification(db):

    for row in collect(db):

        for key in (
            "navigation_verified",
            "access_verified",
            "safety_verified",
            "visit_recommended",
            "name_generated",
            "public_release_approved"
        ):

            assert row[key] is False


def test_counts_match_pagination(db):

    for category in (
        "all", "mountain", "stream",
        "hamlet", "future_category"
    ):

        assert catalogue_counts(
            db, category=category
        )["total_observations"] == len(
            collect(db, category=category)
        )


@pytest.mark.parametrize("kwargs", [
    {"region": "unknown"},
    {"language": "unknown"},
    {"category": ""},
    {"category": "'; DROP TABLE geographic_peaks"},
    {"page_size": 0},
    {"page_size": 501},
    {"page_size": True},
    {"cursor": [3, 1]},
    {"cursor": [0, "1"]},
    {"cursor": [True, 1]},
    {"cursor": [0, 2**70]}
])
def test_invalid_inputs(db, kwargs):

    with pytest.raises(ValueError):

        catalogue_page(db, **kwargs)
