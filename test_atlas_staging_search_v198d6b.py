import sqlite3

import pytest

from atlas_staging_names import (
    geographic_name_profile
)

from atlas_staging_search import (
    initialize_search,
    name_rows,
    insert_names,
    finalize_search,
    search_names,
    normalize_name
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_search(connection)

    profile = geographic_name_profile(
        "n1 Tname=Hewlêr,"
        "name:ckb=هەولێر,"
        "name:kmr=Hewlêr,"
        "name:en=Erbil,"
        "old_name=Historical"
    )

    insert_names(
        connection,
        name_rows(
            "n1", "iq",
            "settlement_nature",
            1, profile
        )
    )

    finalize_search(connection)

    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


@pytest.mark.parametrize("query", [
    "Hewlêr",
    "Hewler",
    "HEWLER",
    "Hew",
    "Erbil",
    "Erb",
    "هەولێر",
    "هەو",
    "Historical"
])
def test_multilingual_search(db, query):

    results = search_names(db, query)

    assert results

    assert all(
        item["encoded_identity"] == 5
        for item in results
    )


def test_original_spelling_preserved(db):

    result = search_names(db, "Hewler")

    assert result[0]["matched_name"] == "Hewlêr"


def test_historical_name_preserved(db):

    result = search_names(db, "Historical")

    assert result[0]["name_type"] == "historical"


def test_no_results(db):

    assert search_names(
        db, "UnknownPlaceXYZ"
    ) == []


@pytest.mark.parametrize("value", [
    None, [], "", " ", "a", "a" * 101,
    "A\u202eB", "A\u0000B"
])
def test_invalid_query(db, value):

    with pytest.raises(ValueError):
        search_names(db, value)


@pytest.mark.parametrize("value", [
    0, -1, 101, True, None
])
def test_invalid_limit(db, value):

    with pytest.raises(ValueError):
        search_names(db, "Erbil", limit=value)


@pytest.mark.parametrize("query", [
    '" OR "*"',
    "' OR 1=1 --",
    '"; DROP TABLE geographic_names;'
])
def test_literal_search_security(db, query):

    search_names(db, query)

    assert search_names(db, "Erbil")


def test_no_false_verification(db):

    for item in search_names(db, "Erbil"):

        assert item["name_generated"] is False
        assert item["public_release_approved"] is False
        assert item["navigation_verified"] is False


def test_normalized_latin():

    assert normalize_name("Hewlêr") == (
        normalize_name("Hewler")
    )
