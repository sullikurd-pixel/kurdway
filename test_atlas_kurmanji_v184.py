"""Kurmanji language and keyboard matching tests."""

import pytest

from atlas_kurmanji_engine import (
    normalize_kurmanji,
    kurmanji_search_key,
    kurmanji_match,
    kurmanji_candidates,
    select_kurmanji_name
)


@pytest.mark.parametrize("original,simplified", [
    ("Hewlêr", "Hewler"),
    ("Qamişlo", "Qamislo"),
    ("Çiyayê", "Ciyaye"),
    ("Şêxan", "Sexan"),
    ("Mêrdîn", "Merdin"),
    ("Rojbûn", "Rojbun"),
    ("Ç", "C"),
    ("Ê", "E"),
    ("Î", "I"),
    ("Ş", "S"),
    ("Û", "U")
])
def test_keyboard_matching(original, simplified):

    assert kurmanji_match(
        original, simplified
    ) == "keyboard_variant"


@pytest.mark.parametrize("left,right", [
    ("Hewlêr", "HEWLÊR"),
    ("Qamişlo", "QAMIŞLO"),
    ("Mêrdîn", "MÊRDÎN"),
    ("Amed", "amed"),
    ("  Dihok  ", "Dihok"),
    ("He\u0077le\u0302r", "Hewlêr")
])
def test_strict_matching(left, right):

    assert kurmanji_match(
        left, right
    ) == "exact"


@pytest.mark.parametrize("left,right", [
    ("ç", "c"),
    ("ê", "e"),
    ("î", "i"),
    ("ş", "s"),
    ("û", "u")
])
def test_strict_letters_preserved(left, right):

    assert normalize_kurmanji(
        left
    ) != normalize_kurmanji(right)


def test_explicit_kurmanji_priority():

    result = select_kurmanji_name({
        "name:kmr": "Hewlêr",
        "name:ku": "Hewler",
        "name:en": "Erbil"
    })

    assert result["name"] == "Hewlêr"
    assert result["language"] == "kmr"
    assert result["exact_language"] is True


def test_generic_kurdish_not_reclassified():

    result = select_kurmanji_name({
        "name:ku": "Hewlêr"
    })

    assert result["language"] == "ku"
    assert result["exact_language"] is False


def test_arabic_script_generic_not_latin():

    assert not kurmanji_candidates({
        "name:ku": "هەولێر"
    })


def test_explicit_arabic_script_not_latin():

    assert not kurmanji_candidates({
        "name:kmr": "کەرکووک"
    })


def test_sorani_not_reclassified():

    assert not kurmanji_candidates({
        "name:ckb": "هەولێر"
    })


def test_turkish_not_reclassified():

    assert not kurmanji_candidates({
        "name:tr": "Diyarbakır"
    })


def test_english_not_reclassified():

    assert not kurmanji_candidates({
        "name:en": "Erbil"
    })


def test_mixed_script_not_selected():

    assert not kurmanji_candidates({
        "name:kmr": "Hewlêr هەولێر"
    })


def test_original_name_fallback():

    result = select_kurmanji_name({
        "name": "Erbil"
    })

    assert result["name"] == "Erbil"
    assert result["language"] == "und"
    assert result["exact_language"] is False


def test_caller_fallback():

    result = select_kurmanji_name(
        {}, "Unknown mountain"
    )

    assert result["source"] == "caller_fallback"
    assert result["source_field"] is None


def test_historical_not_primary():

    assert not kurmanji_candidates({
        "old_name:kmr": "Historical name"
    })


def test_alternative_not_primary():

    assert not kurmanji_candidates({
        "alt_name:kmr": "Alternative name"
    })


def test_explicit_official_priority():

    result = select_kurmanji_name({
        "official_name:kmr": "Hewlêr",
        "name:ku": "Hewler"
    })

    assert result["name"] == "Hewlêr"
    assert result["language"] == "kmr"


def test_language_script_tag():

    result = select_kurmanji_name({
        "name:kmr-Latn": "Hewlêr"
    })

    assert result["exact_language"] is True
    assert result["language"] == "kmr-latn"


def test_conflicting_script_tag():

    assert not kurmanji_candidates({
        "name:kmr-Arab": "Hewlêr"
    })


def test_original_name_not_modified():

    tags = {"name:kmr": "Qamişlo"}

    before = tags.copy()

    result = select_kurmanji_name(tags)

    assert tags == before
    assert result["name"] == "Qamişlo"


def test_unverified_source_status():

    result = select_kurmanji_name({
        "name:kmr": "Hewlêr"
    })

    assert result["generated"] is False
    assert result["independently_verified"] is False


def test_unrelated_names():

    assert kurmanji_match(
        "Hewlêr", "Amed"
    ) == "none"


def test_empty_names():

    assert kurmanji_match("", "") == "none"


@pytest.mark.parametrize("value", [
    None,
    123,
    "",
    "a" * 513,
    "bad\x00name",
    "bad\nname",
    "Hewlêr\u202e"
])
def test_invalid_values(value):

    assert normalize_kurmanji(value) == ""


def test_normalization_idempotent():

    value = normalize_kurmanji(
        "  QAMIŞLO  "
    )

    assert normalize_kurmanji(value) == value


def test_search_key_idempotent():

    value = kurmanji_search_key("Çiyayê")

    assert kurmanji_search_key(value) == value
