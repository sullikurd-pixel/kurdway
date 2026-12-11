import sqlite3

import pytest

from atlas_staging_names import geographic_name_profile

from atlas_staging_search import (
    initialize_search,
    name_rows,
    insert_names,
    finalize_search
)

from atlas_smart_spelling import (
    smart_spelling_search
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    initialize_search(connection)

    records = [
        (
            "n1", "iq",
            "n1 Tname=Hewlêr,"
            "name:kmr=Hewlêr,"
            "name:ckb=هەولێر,"
            "name:en=Erbil"
        ),
        (
            "n2", "iq",
            "n2 Tname=Kurdistan,"
            "name:ckb=کوردستان"
        ),
        (
            "n3", "sy",
            "n3 Tname=Qamişlo,"
            "name:kmr=Qamişlo"
        )
    ]

    for index, (identity, country, raw) in enumerate(
        records, start=1
    ):

        profile = geographic_name_profile(
            raw, country=country
        )

        insert_names(
            connection,
            name_rows(
                identity,
                country,
                "settlement_nature",
                index,
                profile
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
    "هەولێر",
    "Erbil",
    "Qamislo",
    "Qamişlo"
])
def test_exact_search_priority(db, query):

    result = smart_spelling_search(db, query)

    assert result["results"]
    assert not result["suggestions"]
    assert result["correction_applied"] is False


@pytest.mark.parametrize("query,identity", [
    ("Hewller", "n1"),
    ("Erbill", "n1"),
    ("Kurdstan", "n2"),
    ("Qamisslo", "n3"),
    ("هەولیر", "n1")
])
def test_spelling_suggestions(db, query, identity):

    result = smart_spelling_search(db, query)

    assert not result["results"]

    assert any(
        item["identity"] == identity
        for item in result["suggestions"]
    )


def test_suggestions_require_confirmation(db):

    result = smart_spelling_search(
        db, "Hewller"
    )

    assert result["suggestions"]

    for item in result["suggestions"]:

        assert item["confirmation_required"] is True
        assert item["name_generated"] is False


def test_country_filter(db):

    result = smart_spelling_search(
        db, "Hewller", country="sy"
    )

    assert not result["results"]
    assert not result["suggestions"]


def test_no_duplicate_suggestions(db):

    result = smart_spelling_search(
        db, "Hewller"
    )

    identities = [
        item["identity"]
        for item in result["suggestions"]
    ]

    assert len(identities) == len(set(identities))


def test_unknown_place(db):

    result = smart_spelling_search(
        db, "UnknownPlaceXYZ"
    )

    assert not result["results"]
    assert not result["suggestions"]


def test_short_query_no_fuzzy_guess(db):

    result = smart_spelling_search(
        db, "zz"
    )

    assert not result["suggestions"]


def test_original_name_preserved(db):

    result = smart_spelling_search(
        db, "Hewller", language="kmr"
    )

    assert any(
        item["suggested_name"] == "Hewlêr"
        for item in result["suggestions"]
    )


@pytest.mark.parametrize("query", [
    None, [], "", " ", "a" * 101,
    "A\u202eB"
])
def test_invalid_query(db, query):

    with pytest.raises(ValueError):
        smart_spelling_search(db, query)


def test_no_false_release_approval(db):

    result = smart_spelling_search(
        db, "Hewller"
    )

    assert result["public_release_approved"] is False
    assert result["correction_applied"] is False

    for item in result["suggestions"]:

        assert item["navigation_verified"] is False
        assert item["public_release_approved"] is False
