"""Multilingual provenance and name preservation tests."""

import pytest

from atlas_name_registry import (
    detect_script,
    extract_names,
    historical_names,
    kurdish_names,
    language_names,
    parse_field,
    primary_names
)


@pytest.mark.parametrize("value,expected", [
    ("Hewlêr", "latin"),
    ("هەولێر", "arabic"),
    ("Qamişlo", "latin"),
    ("Hewlêr هەولێر", "mixed"),
    ("1234", "unknown"),
    ("Москва", "cyrillic"),
    ("Αθήνα", "greek"),
])
def test_script_detection(value, expected):

    assert detect_script(value) == expected


def test_original_name_preserved():

    records = extract_names({
        "name:ckb": "ھەولێر"
    })

    assert records[0].value == "ھەولێر"
    assert records[0].language == "ckb"


def test_sorani_and_kurmanji_are_distinct():

    records = extract_names({
        "name:ckb": "هەولێر",
        "name:kmr": "Hewlêr"
    })

    assert len(language_names(records, "ckb")) == 1
    assert len(language_names(records, "kmr")) == 1
    assert len(kurdish_names(records)) == 2


def test_generic_kurdish_not_reclassified():

    records = extract_names({
        "name:ku": "Hewlêr"
    })

    assert records[0].language == "ku"
    assert records[0].script == "latin"

    assert not language_names(records, "kmr")


def test_script_does_not_override_language():

    records = extract_names({
        "name:kmr": "کەرکووک"
    })

    assert records[0].language == "kmr"
    assert records[0].script == "arabic"


def test_alternative_names_are_separated():

    records = extract_names({
        "alt_name:ckb": "ناوی یەکەم;ناوی دووەم"
    })

    assert len(records) == 2
    assert all(
        r.name_type == "alternative"
        for r in records
    )


def test_historical_name_is_not_primary():

    records = extract_names({
        "name": "Current name",
        "old_name": "Historical name"
    })

    assert len(primary_names(records)) == 1
    assert len(historical_names(records)) == 1


def test_provenance_preserved():

    record = extract_names({
        "name:kmr": "Hewlêr"
    })[0]

    assert record.source == "OpenStreetMap"
    assert record.source_field == "name:kmr"
    assert record.language_explicit is True

    assert record.independently_verified is False


def test_unknown_language():

    record = extract_names({
        "name": "Hewlêr"
    })[0]

    assert record.language == "und"
    assert record.language_explicit is False


def test_duplicate_alternative_removed():

    records = extract_names({
        "alt_name": "Hewler;Hewler;Hewlêr"
    })

    assert len(records) == 2


def test_source_fields_not_collapsed():

    records = extract_names({
        "name:en": "Erbil",
        "official_name:en": "Erbil"
    })

    assert len(records) == 2


@pytest.mark.parametrize("tags", [
    None,
    [],
    {"name": 123},
    {"name": ""},
    {"name": "   "},
    {"name": "a" * 513},
    {"name": "bad\x00name"},
    {"name:": "Invalid"},
    {"name:invalid_language": "Invalid"},
    {"description": "Not a name"},
])
def test_invalid_name_data(tags):

    assert extract_names(tags) == ()


def test_language_script_tag():

    assert parse_field("name:ku-Latn") == (
        "primary", "ku-latn"
    )


def test_local_name():

    record = extract_names({
        "loc_name:ckb": "ناوی ناوخۆیی"
    })[0]

    assert record.name_type == "local"


def test_serialization():

    record = extract_names({
        "name:ckb": "هەولێر"
    })[0]

    assert record.to_dict()["value"] == "هەولێر"
    assert record.to_dict()["independently_verified"] is False


def test_input_not_modified():

    tags = {
        "name:ckb": "هەولێر",
        "name:kmr": "Hewlêr"
    }

    before = tags.copy()

    extract_names(tags)

    assert tags == before
