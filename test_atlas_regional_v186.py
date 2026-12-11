"""Regional language choice and provenance regression tests."""

import pytest

from atlas_regional_names import (
    regional_name,
    regional_name_profile
)


@pytest.mark.parametrize("region,expected", [
    ("ir", "ckb"),
    ("iq", "ckb"),
    ("tr", "kmr"),
    ("sy", "kmr")
])
def test_auto_language(region, expected):

    result = regional_name({}, region)

    assert result["requested_language"] == expected


@pytest.mark.parametrize("region", [
    "ir", "iq", "tr", "sy"
])
def test_explicit_sorani_across_regions(region):

    result = regional_name({
        "name:ckb": "هەولێر",
        "name:kmr": "Hewlêr"
    }, region, "ckb")

    assert result["name"] == "هەولێر"
    assert result["language"] == "ckb"
    assert result["exact_language"] is True


@pytest.mark.parametrize("region", [
    "ir", "iq", "tr", "sy"
])
def test_explicit_kurmanji_across_regions(region):

    result = regional_name({
        "name:ckb": "هەولێر",
        "name:kmr": "Hewlêr"
    }, region, "kmr")

    assert result["name"] == "Hewlêr"
    assert result["language"] == "kmr"


def test_generic_kurdish_latin():

    result = regional_name({
        "name:ku": "Hewlêr",
        "name": "Erbil"
    }, "iq", "kmr")

    assert result["name"] == "Hewlêr"
    assert result["language"] == "ku"
    assert result["exact_language"] is False

    assert result["selection_reason"] == (
        "generic_kurdish"
    )


def test_generic_kurdish_arabic():

    result = regional_name({
        "name:ku": "هەولێر"
    }, "iq", "ckb")

    assert result["language"] == "ku"
    assert result["exact_language"] is False


def test_english_language_choice():

    result = regional_name({
        "name:en": "Erbil",
        "name:ckb": "هەولێر"
    }, "iq", "en")

    assert result["name"] == "Erbil"
    assert result["exact_language"] is True


def test_original_name_priority():

    result = regional_name({
        "name": "Original",
        "name:fa": "Persian",
        "name:en": "English"
    }, "ir", "ckb")

    assert result["name"] == "Original"
    assert result["language"] == "und"


@pytest.mark.parametrize("region,language", [
    ("ir", "fa"),
    ("iq", "ar"),
    ("tr", "tr"),
    ("sy", "ar")
])
def test_regional_fallback(region, language):

    result = regional_name({
        f"name:{language}": "Regional name",
        "name:en": "English name"
    }, region, "kmr")

    assert result["language"] == language
    assert result["exact_language"] is False

    assert result["selection_reason"] == (
        "language_fallback"
    )


def test_english_fallback():

    result = regional_name({
        "name:en": "Mountain"
    }, "ir", "ckb")

    assert result["language"] == "en"
    assert result["exact_language"] is False


def test_historical_name_not_primary():

    result = regional_name({
        "old_name:ckb": "ناوی کۆن",
        "name": "Current name"
    }, "ir", "ckb")

    assert result["name"] == "Current name"


def test_alternative_name_not_primary():

    result = regional_name({
        "alt_name:kmr": "Alternative",
        "name": "Current name"
    }, "tr", "kmr")

    assert result["name"] == "Current name"


def test_no_fabricated_name():

    result = regional_name({}, "iq", "ckb")

    assert result["name"] == ""
    assert result["generated"] is False


def test_fallback_is_not_source_name():

    result = regional_name(
        {}, "iq", "en", "Unknown mountain"
    )

    assert result["source"] == "caller_fallback"
    assert result["source_field"] is None


def test_source_name_unmodified():

    tags = {
        "name:ckb": "ھەولێر",
        "name:kmr": "Hewlêr"
    }

    before = tags.copy()

    regional_name_profile(tags, "iq")

    assert tags == before


def test_profile_language_coverage():

    profile = regional_name_profile({
        "name:ckb": "هەولێر",
        "name:kmr": "Hewlêr",
        "name:en": "Erbil"
    }, "iq")

    assert profile["available_languages"] == [
        "ckb", "en", "kmr"
    ]

    assert profile["language_coverage_complete"] is False


def test_profile_navigation_safety():

    profile = regional_name_profile(
        {"name": "Mountain"}, "ir"
    )

    assert profile["navigation_verified"] is False

    assert all(
        item["navigation_verified"] is False
        for item in profile["names"].values()
    )


def test_source_not_independently_verified():

    result = regional_name({
        "name:ckb": "هەولێر"
    }, "iq", "ckb")

    assert result["independently_verified"] is False


@pytest.mark.parametrize("region", [
    "", "unknown", None, 123
])
def test_invalid_region(region):

    with pytest.raises(ValueError):

        regional_name({}, region)


@pytest.mark.parametrize("language", [
    "", "unknown", None, 123
])
def test_invalid_language(language):

    with pytest.raises(ValueError):

        regional_name({}, "iq", language)


def test_unsafe_display_name_rejected():

    result = regional_name({
        "name:en": "Invalid\u202e",
        "name": "Safe name"
    }, "iq", "en")

    assert result["name"] == "Safe name"


def test_norwegian_preference():

    result = regional_name({
        "name:nb": "Norsk navn",
        "name:en": "English name"
    }, "iq", "nb")

    assert result["language"] == "nb"


def test_swedish_preference():

    result = regional_name({
        "name:sv": "Svenskt namn"
    }, "iq", "sv")

    assert result["language"] == "sv"


def test_generic_kurdish_choice():

    result = regional_name({
        "name:ku": "Hewlêr"
    }, "iq", "ku")

    assert result["language"] == "ku"
    assert result["exact_language"] is True
