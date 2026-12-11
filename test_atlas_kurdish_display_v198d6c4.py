import sqlite3

import pytest

from atlas_kurdish_display import (
    kurdish_display_profile,
    script_matches
)


@pytest.fixture
def db():

    connection = sqlite3.connect(":memory:")

    connection.execute("""
        CREATE TABLE geographic_names (
            identity INTEGER,
            original_name TEXT,
            language TEXT,
            name_type TEXT,
            source_field TEXT
        )
    """)

    connection.executemany("""
        INSERT INTO geographic_names
        VALUES (?, ?, ?, ?, ?)
    """, [
        (5, "Erbil", "en", "primary", "name:en"),
        (5, "هەولێر", "ckb", "primary", "name:ckb"),
        (5, "Hewlêr", "kmr", "primary", "name:kmr"),
        (9, "ھەولێر", "ckb", "primary", "name:ckb"),
        (13, "Kurdistan", "ku", "primary", "name:ku"),
        (17, "Example", "en", "primary", "name:en"),
        (21, "Historical", "kmr", "historical", "old_name:kmr"),
        (25, "Latin", "ckb", "primary", "name:ckb"),
        (29, "هەورامان", "ku", "primary", "name:ku"),
        (33, "A\u202eB", "kmr", "primary", "name:kmr"),
        (37, "Hewlêr", "kmr", "primary", "name:kmr"),
        (37, "Hewler", "kmr", "primary", "name:kmr")
    ])

    connection.commit()
    connection.execute("PRAGMA query_only=ON")

    yield connection

    connection.close()


@pytest.mark.parametrize("locale,expected", [
    ("ckb", "هەولێر"),
    ("kmr", "Hewlêr")
])
def test_explicit_kurdish_name(db, locale, expected):

    result = kurdish_display_profile(db, "n1", locale)

    assert result["proposed_display_name"] == expected
    assert result["explicit_language_available"] is True


def test_sorani_orthographic_proposal(db):

    result = kurdish_display_profile(db, "n2", "ckb")

    assert result["original_source_name"] == "ھەولێر"
    assert result["proposed_display_name"] == "هەولێر"
    assert result["orthography_changed"] is True
    assert result["linguistic_review_required"] is True


def test_generic_kurdish_not_misclassified(db):

    result = kurdish_display_profile(db, "n3", "kmr")

    assert result["source_language"] == "ku"
    assert result["explicit_language_available"] is False
    assert result["status"] == "dialect_review_required"


def test_missing_kurdish_name(db):

    result = kurdish_display_profile(db, "n4", "ckb")

    assert result["proposed_display_name"] is None
    assert result["translation_required"] is True


def test_historical_name_not_used_as_current(db):

    result = kurdish_display_profile(db, "n5", "kmr")

    assert result["proposed_display_name"] is None


def test_incorrect_script_rejected(db):

    result = kurdish_display_profile(db, "n6", "ckb")

    assert result["proposed_display_name"] is None


def test_generic_sorani_candidate(db):

    result = kurdish_display_profile(db, "n7", "ckb")

    assert result["proposed_display_name"] == "هەورامان"
    assert result["status"] == "dialect_review_required"


def test_unsafe_name_rejected(db):

    result = kurdish_display_profile(db, "n8", "kmr")

    assert result["proposed_display_name"] is None


def test_conflicting_spellings_detected(db):

    result = kurdish_display_profile(db, "n9", "kmr")

    assert result["multiple_explicit_spellings"] is True


def test_text_direction(db):

    assert kurdish_display_profile(
        db, "n1", "ckb"
    )["direction"] == "rtl"

    assert kurdish_display_profile(
        db, "n1", "kmr"
    )["direction"] == "ltr"


@pytest.mark.parametrize("locale", [
    None, [], "en", "invalid"
])
def test_invalid_locale(db, locale):

    with pytest.raises(ValueError):
        kurdish_display_profile(db, "n1", locale)


@pytest.mark.parametrize("value,locale,expected", [
    ("Hewlêr", "kmr", True),
    ("هەولێر", "ckb", True),
    ("Hewlêr", "ckb", False),
    ("هەولێر", "kmr", False),
    ("123", "ckb", False),
    ("Hewlêr 123", "kmr", True)
])
def test_script_validation(value, locale, expected):

    assert script_matches(value, locale) == expected


def test_unknown_identity(db):

    result = kurdish_display_profile(db, "n999", "ckb")

    assert result["proposed_display_name"] is None


def test_no_false_language_approval(db):

    result = kurdish_display_profile(db, "n1", "ckb")

    for field in (
        "linguistic_review_completed",
        "name_independently_verified",
        "region_assignment_verified",
        "navigation_verified",
        "public_release_approved"
    ):

        assert result[field] is False
