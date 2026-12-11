import sqlite3

import pytest

from atlas_staging_names import geographic_name_profile

from atlas_staging_search import (
    initialize_search,
    name_rows,
    insert_names,
    finalize_search
)

from atlas_intelligent_search import (
    intelligent_search,
    identity_names
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")
    initialize_search(connection)

    observations = [
        (
            "n1", "iq", 1,
            "n1 Tname=Hewlêr,"
            "name:kmr=Hewlêr,"
            "name:ckb=هەولێر,"
            "name:en=Erbil,"
            "old_name=Historical"
        ),
        (
            "n1", "ir", 2,
            "n1 Tname=Hewlêr,"
            "name:en=Erbil"
        ),
        (
            "n2", "iq", 3,
            "n2 Tname=Hewler%20%Park"
        ),
        (
            "n3", "sy", 4,
            "n3 Tname=AB"
        ),
        (
            "n4", "tr", 5,
            "n4 Tname=X"
        )
    ]

    for identity, country, rowid, raw in observations:

        profile = geographic_name_profile(
            raw, country=country
        )

        insert_names(
            connection,
            name_rows(
                identity,
                country,
                "settlement_nature",
                rowid,
                profile
            )
        )

    finalize_search(connection)

    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


@pytest.mark.parametrize("query", [
    "Hewler",
    "Hewlêr",
    "HEWLER",
    "Erbil",
    "هەولێر",
    "هەو",
    "Historical"
])
def test_multilingual_matches(db, query):

    results = intelligent_search(db, query)

    assert results
    assert results[0]["identity"] == "n1"


def test_identity_deduplication(db):

    results = intelligent_search(db, "Hewler")

    identities = [
        item["identity"]
        for item in results
    ]

    assert len(identities) == len(set(identities))
    assert set(identities) == {"n1", "n2"}


def test_deduplication_before_limit(db):

    results = intelligent_search(
        db, "Hewler", limit=2
    )

    assert len(results) == 2


def test_kurmanji_priority(db):

    result = intelligent_search(
        db, "Hewler", language="kmr"
    )[0]

    assert result["matched_name"] == "Hewlêr"
    assert result["matched_name_language"] == "kmr"
    assert result["exact_language"] is True


def test_sorani_priority(db):

    result = intelligent_search(
        db, "هەولێر", language="ckb"
    )[0]

    assert result["matched_name"] == "هەولێر"
    assert result["exact_language"] is True


def test_language_not_fabricated(db):

    result = intelligent_search(
        db, "Erbil", language="ckb"
    )[0]

    assert result["matched_name_language"] == "en"
    assert result["exact_language"] is False
    assert result["name_generated"] is False


def test_country_filter(db):

    results = intelligent_search(
        db, "Hewler", country="ir"
    )

    assert len(results) == 1
    assert results[0]["source_country"] == "ir"


def test_two_character_name(db):

    results = intelligent_search(db, "AB")

    assert results[0]["identity"] == "n3"


def test_one_character_name(db):

    results = intelligent_search(db, "X")

    assert results[0]["identity"] == "n4"


def test_all_identity_names(db):

    result = identity_names(db, "n1")

    names = {
        row["name"]
        for row in result["names"]
    }

    assert {
        "Hewlêr",
        "هەولێر",
        "Erbil",
        "Historical"
    } <= names


def test_name_list_truncation(db):

    result = identity_names(db, "n1", limit=1)

    assert len(result["names"]) == 1
    assert result["more_names_available"] is True


def test_unknown_place(db):

    assert intelligent_search(
        db, "UnknownPlaceXYZ"
    ) == []


@pytest.mark.parametrize("query", [
    None, [], "", " ", "x" * 101,
    "A\u202eB", "A\u0000B"
])
def test_invalid_query(db, query):

    with pytest.raises(ValueError):
        intelligent_search(db, query)


@pytest.mark.parametrize("language", [
    None, [], "invalid"
])
def test_invalid_language(db, language):

    with pytest.raises(ValueError):
        intelligent_search(
            db, "Erbil", language=language
        )


@pytest.mark.parametrize("country", [
    None, [], "invalid", "' OR 1=1"
])
def test_invalid_country(db, country):

    with pytest.raises(ValueError):
        intelligent_search(
            db, "Erbil", country=country
        )


@pytest.mark.parametrize("limit", [
    0, -1, 101, True, None
])
def test_invalid_limit(db, limit):

    with pytest.raises(ValueError):
        intelligent_search(
            db, "Erbil", limit=limit
        )


@pytest.mark.parametrize("query", [
    '" OR "*"',
    "' OR 1=1 --",
    '"; DROP TABLE geographic_names;'
])
def test_literal_query_security(db, query):

    intelligent_search(db, query)

    assert intelligent_search(db, "Erbil")


def test_no_false_verification(db):

    for row in intelligent_search(db, "Erbil"):

        for key in (
            "name_generated",
            "name_independently_verified",
            "region_assignment_verified",
            "navigation_verified",
            "public_release_approved"
        ):

            assert row[key] is False
