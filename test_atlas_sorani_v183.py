"""Sorani language preservation and selection tests."""

import pytest

from atlas_sorani_engine import (
    normalize_sorani,
    equivalent_sorani,
    sorani_candidates,
    select_sorani_name,
    safe_display_value
)


@pytest.mark.parametrize("left,right", [
    ("ھەولێر", "هەولێر"),
    ("كوردستان", "کوردستان"),
    ("كورد", "کورد"),
    ("ي", "ی"),
    ("کــوردستان", "کوردستان"),
    ("  کوردستان  ", "کوردستان"),
    ("هەولێر\u200c", "هەولێر"),
    ("هەولێر\u200f", "هەولێر"),
    ("كُوردستان", "کوردستان"),
    ("چیای   قەندیل", "چیای قەندیل")
])
def test_equivalent_keyboard_variants(left, right):

    assert equivalent_sorani(left, right)


@pytest.mark.parametrize("left,right", [
    ("ر", "ڕ"),
    ("ل", "ڵ"),
    ("و", "ۆ"),
    ("ه", "ە"),
    ("ی", "ێ"),
    ("ز", "ژ"),
    ("س", "ش"),
    ("گ", "ک"),
    ("ق", "ک"),
    ("ح", "ه")
])
def test_distinct_letters_preserved(left, right):

    assert not equivalent_sorani(left, right)


def test_original_name_preserved():

    result = select_sorani_name({
        "name:ckb": "ھەولێر",
        "name:en": "Erbil"
    })

    assert result["name"] == "ھەولێر"
    assert result["exact_language"] is True
    assert result["generated"] is False


def test_explicit_sorani_priority():

    result = select_sorani_name({
        "name:ku": "ھەولێر",
        "name:ckb": "هەولێر"
    })

    assert result["language"] == "ckb"


def test_generic_kurdish_fallback():

    result = select_sorani_name({
        "name:ku": "هەولێر",
        "name": "Erbil"
    })

    assert result["name"] == "هەولێر"
    assert result["language"] == "ku"
    assert result["exact_language"] is False


def test_latin_generic_not_sorani():

    result = select_sorani_name({
        "name:ku": "Hewlêr",
        "name": "Erbil"
    })

    assert result["name"] == "Erbil"
    assert result["language"] == "und"


def test_kurmanji_not_reclassified():

    records = sorani_candidates({
        "name:kmr": "کەرکووک"
    })

    assert not records


def test_arabic_not_reclassified():

    assert not sorani_candidates({
        "name:ar": "اربيل"
    })


def test_persian_not_reclassified():

    assert not sorani_candidates({
        "name:fa": "سنندج"
    })


def test_historical_not_primary():

    result = select_sorani_name({
        "old_name:ckb": "ناوی کۆن",
        "name": "Current name"
    })

    assert result["name"] == "Current name"


def test_alternative_not_primary():

    result = select_sorani_name({
        "alt_name:ckb": "ناوی تر",
        "name": "Current name"
    })

    assert result["name"] == "Current name"


def test_fallback_metadata():

    result = select_sorani_name(
        {}, "Unknown mountain"
    )

    assert result["name"] == "Unknown mountain"
    assert result["source_field"] is None
    assert result["source"] == "caller_fallback"
    assert result["language"] == "und"


def test_unverified_source_status():

    result = select_sorani_name({
        "name:ckb": "هەولێر"
    })

    assert result["independently_verified"] is False
    assert result["generated"] is False


def test_language_script_tag():

    result = select_sorani_name({
        "name:ckb-Arab": "هەولێر"
    })

    assert result["language"] == "ckb-arab"
    assert result["exact_language"] is True


def test_official_name_support():

    result = select_sorani_name({
        "official_name:ckb": "هەولێر"
    })

    assert result["name"] == "هەولێر"


def test_bidi_override_not_displayed():

    assert not safe_display_value(
        "هەولێر\u202e"
    )


def test_empty_values_not_equivalent():

    assert not equivalent_sorani("", "")


@pytest.mark.parametrize("value", [
    None,
    123,
    "a" * 513,
    "bad\x00name",
    "bad\nname"
])
def test_invalid_normalization(value):

    assert normalize_sorani(value) == ""


def test_input_not_modified():

    tags = {"name:ckb": "ھەولێر"}

    before = tags.copy()

    select_sorani_name(tags)

    assert tags == before


def test_normalization_idempotent():

    value = "  كــوردستان  "

    normalized = normalize_sorani(value)

    assert normalize_sorani(normalized) == normalized
