"""Unified multilingual name presentation regression tests."""

import pytest

from atlas_names import display_name

from atlas_smart_names import (
    smart_name,
    smart_display_name,
    smart_name_profile
)


TAGS = {
    "name": "Erbil",
    "name:en": "Erbil",
    "name:ckb": "ھەولێر",
    "name:kmr": "Hewlêr",
    "name:ku": "Hewlêr"
}


@pytest.mark.parametrize("language,expected", [
    ("ckb", "ھەولێر"),
    ("kmr", "Hewlêr"),
    ("en", "Erbil"),
    ("ku", "Hewlêr")
])
def test_active_display_function(language, expected):

    assert display_name(
        TAGS, language, ""
    ) == expected


@pytest.mark.parametrize("region", [
    "ir", "iq", "tr", "sy"
])
def test_regional_language_preference(region):

    result = smart_name(
        TAGS, "ckb", region=region
    )

    assert result["name"] == "ھەولێر"
    assert result["region"] == region


def test_generic_kurdish_sorani_fallback():

    result = smart_name({
        "name": "Erbil",
        "name:ku": "هەولێر"
    }, "ckb")

    assert result["name"] == "هەولێر"
    assert result["language"] == "ku"
    assert result["exact_language"] is False


def test_generic_kurdish_kurmanji_fallback():

    result = smart_name({
        "name": "Erbil",
        "name:ku": "Hewlêr"
    }, "kmr")

    assert result["name"] == "Hewlêr"
    assert result["exact_language"] is False


def test_mixed_script_not_reclassified():

    result = smart_name({
        "name": "Original",
        "name:ku": "Hewlêr هەولێر"
    }, "kmr")

    assert result["name"] == "Original"


def test_historical_not_current():

    result = smart_name({
        "name": "Current",
        "old_name:ckb": "ناوی کۆن"
    }, "ckb")

    assert result["name"] == "Current"


def test_alternative_not_current():

    result = smart_name({
        "name": "Current",
        "alt_name:kmr": "Alternative"
    }, "kmr")

    assert result["name"] == "Current"


def test_fallback_preserved():

    assert display_name(
        {}, "en", "Unknown mountain"
    ) == "Unknown mountain"


def test_empty_name():

    assert smart_display_name(
        {}, "ckb"
    ) == ""


def test_unsafe_name_not_displayed():

    assert display_name({
        "name:en": "Unsafe\u202e",
        "name": "Safe name"
    }, "en", "") == "Safe name"


def test_original_name_not_normalized():

    assert display_name({
        "name:ckb": "ھەولێر"
    }, "ckb", "") == "ھەولێر"


def test_provenance_preserved():

    result = smart_name(
        TAGS, "kmr"
    )

    assert result["source"] == "OpenStreetMap"
    assert result["source_field"] == "name:kmr"


def test_no_navigation_verification():

    result = smart_name(
        TAGS, "ckb"
    )

    assert result["navigation_verified"] is False
    assert result["independently_verified"] is False
    assert result["generated"] is False


def test_profile_categories_separated():

    result = smart_name_profile({
        **TAGS,
        "old_name": "Historical",
        "alt_name": "Alternative",
        "loc_name": "Local"
    }, "iq")

    assert len(result["historical_names"]) == 1
    assert len(result["alternative_names"]) == 1
    assert len(result["local_names"]) == 1

    assert result["display_names"]["en"]["name"] == "Erbil"


def test_community_names_not_published():

    result = smart_name_profile(
        TAGS, "iq"
    )

    assert result["community_names"] == []
    assert result["community_publication_enabled"] is False


def test_no_fabricated_language_coverage():

    result = smart_name_profile(
        TAGS, "iq"
    )

    assert result["language_coverage_complete"] is False


def test_input_not_modified():

    tags = TAGS.copy()

    smart_name_profile(
        tags, "iq"
    )

    assert tags == TAGS


@pytest.mark.parametrize("tags", [
    None, [], 123, "invalid"
])
def test_malformed_tags(tags):

    assert smart_display_name(
        tags, "en", "Fallback"
    ) == "Fallback"


def test_unsupported_language():

    result = smart_name(
        TAGS, "invalid"
    )

    assert result["requested_language"] == "en"
    assert result["name"] == "Erbil"


def test_historical_profile_does_not_change_current():

    result = smart_name_profile({
        "name": "Current name",
        "old_name": "Historical name"
    }, "ir")

    assert result["display_names"]["en"]["name"] == "Current name"

    assert result["historical_names"][0]["value"] == (
        "Historical name"
    )
