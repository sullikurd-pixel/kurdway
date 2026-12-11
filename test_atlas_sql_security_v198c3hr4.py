import json
import sqlite3

import pytest


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.executescript("""
        CREATE TABLE places (
            id INTEGER PRIMARY KEY,
            category TEXT NOT NULL,
            region TEXT NOT NULL
        );

        INSERT INTO places VALUES
            (1, 'mountain', 'ir'),
            (2, 'waterfall', 'iq'),
            (3, 'mountain', 'tr'),
            (4, 'village', 'sy');
    """)

    yield connection

    connection.close()


def select_categories(db, categories, region="all"):

    return db.execute("""
        SELECT id, category, region
        FROM places
        WHERE category IN (
            SELECT value FROM json_each(?)
        )
        AND (? = 'all' OR region = ?)
        ORDER BY id
    """, (
        json.dumps(categories),
        region,
        region
    )).fetchall()


def test_multiple_categories(db):

    rows = select_categories(
        db,
        ["mountain", "waterfall"]
    )

    assert [r[0] for r in rows] == [1, 2, 3]


def test_empty_categories(db):

    assert select_categories(db, []) == []


def test_region_parameter(db):

    rows = select_categories(
        db, ["mountain"], "ir"
    )

    assert [r[0] for r in rows] == [1]


def test_duplicate_categories(db):

    rows = select_categories(
        db,
        ["mountain", "mountain"]
    )

    assert [r[0] for r in rows] == [1, 3]


@pytest.mark.parametrize("value", [
    "' OR 1=1 --",
    "'); DROP TABLE places; --",
    "mountain' UNION SELECT 1,2,3 --",
    '" OR "1"="1',
    "mountain,waterfall",
    "\u0000"
])
def test_category_values_are_data(db, value):

    assert select_categories(
        db, [value]
    ) == []

    assert db.execute(
        "SELECT COUNT(*) FROM places"
    ).fetchone()[0] == 4


def test_region_injection_rejected_as_data(db):

    assert select_categories(
        db,
        ["mountain"],
        "' OR 1=1 --"
    ) == []


def test_no_regional_quota(db):

    rows = select_categories(
        db,
        ["mountain", "waterfall", "village"]
    )

    assert len(rows) == 4


def test_unicode_category_preserved(db):

    value = "شاخ"

    db.execute(
        "INSERT INTO places VALUES (?, ?, ?)",
        (5, value, "ir")
    )

    assert select_categories(
        db, [value]
    ) == [(5, value, "ir")]


def test_unknown_category_no_match(db):

    assert select_categories(
        db,
        ["unknown"]
    ) == []
