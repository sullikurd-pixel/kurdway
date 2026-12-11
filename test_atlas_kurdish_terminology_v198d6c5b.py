import copy

import pytest

from atlas_kurdish_terminology import (
    load_dictionary,
    validate_dictionary,
    draft_term,
    dictionary_coverage,
    reject_duplicate_keys
)


@pytest.fixture
def data():

    return load_dictionary()


def test_dictionary_valid(data):

    assert validate_dictionary(data)


@pytest.mark.parametrize("locale,direction", [
    ("en", "ltr"),
    ("ckb", "rtl"),
    ("kmr", "ltr")
])
def test_complete_draft_keys(data, locale, direction):

    for key in data["terms"]:

        term = draft_term(data, key, locale)

        assert term["text"]
        assert term["direction"] == direction
        assert term["status"] == "draft"
        assert term["public_release_approved"] is False


@pytest.mark.parametrize("locale,expected", [
    ("ckb", "چیا"),
    ("kmr", "Çiya"),
    ("en", "Mountain")
])
def test_mountain_term(data, locale, expected):

    assert draft_term(
        data, "terrain.mountain", locale
    )["text"] == expected


@pytest.mark.parametrize("locale", [
    "en", "ckb", "kmr"
])
def test_missing_translation_rejected(data, locale):

    changed = copy.deepcopy(data)

    del changed["terms"]["terrain.mountain"][locale]

    with pytest.raises(ValueError):
        validate_dictionary(changed)


@pytest.mark.parametrize("locale,value", [
    ("ckb", "Mountain"),
    ("kmr", "چیا"),
    ("ckb", "123"),
    ("kmr", "A\u202eB"),
    ("kmr", ""),
    ("ckb", " ")
])
def test_invalid_translation(data, locale, value):

    changed = copy.deepcopy(data)

    changed["terms"]["terrain.mountain"][locale] = value

    with pytest.raises(ValueError):
        validate_dictionary(changed)


@pytest.mark.parametrize("locale", [
    None, [], "unknown"
])
def test_invalid_locale(data, locale):

    with pytest.raises(ValueError):
        draft_term(data, "terrain.mountain", locale)


def test_unknown_term_has_no_silent_fallback(data):

    with pytest.raises(KeyError):
        draft_term(data, "unknown.term", "ckb")


def test_duplicate_keys_rejected():

    with pytest.raises(ValueError):

        reject_duplicate_keys([
            ("same", "A"),
            ("same", "B")
        ])


@pytest.mark.parametrize("field", [
    "public_release_approved",
    "linguistic_review_completed"
])
def test_false_approval_rejected(data, field):

    changed = copy.deepcopy(data)

    changed[field] = True

    with pytest.raises(ValueError):
        validate_dictionary(changed)


def test_invalid_dictionary_status(data):

    changed = copy.deepcopy(data)

    changed["status"] = "approved"

    with pytest.raises(ValueError):
        validate_dictionary(changed)


def test_coverage_not_overstated(data):

    result = dictionary_coverage(data)

    assert result["term_count"] == 36
    assert result["approved_kurdish_translations"] == 0
    assert result["full_product_translation_complete"] is False
    assert result["public_release_approved"] is False
