"""Name quality, provenance and ranking regression tests."""

import pytest

from atlas_name_quality import (
    numeric_label,
    category_name_priority,
    search_name_metadata
)

from geo_expansion_search import atlas_rank_key


@pytest.mark.parametrize("value", [
    "1710",
    "1840",
    "3095",
    "3095 m",
    "١٨٤٠",
    " 3607 "
])
def test_numeric_names(value):

    assert numeric_label(value)


@pytest.mark.parametrize("value", [
    "Halgurd",
    "Hewraman Mountain",
    "Mountain 1710",
    "هەڵگورد",
    "",
    None
])
def test_non_numeric_names(value):

    assert not numeric_label(value)


def test_named_mountains_prioritized():

    assert category_name_priority(
        -1, "mountain", "Halgurd"
    ) < category_name_priority(
        -1, "mountain", "1710"
    )


def test_exact_numeric_search_preserved():

    assert category_name_priority(
        0, "mountain", "1710"
    ) == 0


def test_numeric_city_not_penalized():

    assert category_name_priority(
        -1, "city", "1710"
    ) == 0


def test_sorani_provenance():

    row = search_name_metadata({
        "name:ckb": "ھەولێر"
    }, "ckb")

    assert row["name"] == "ھەولێر"
    assert row["name_language"] == "ckb"
    assert row["name_source_field"] == "name:ckb"
    assert row["name_exact_language"] is True


def test_generic_kurdish_provenance():

    row = search_name_metadata({
        "name:ku": "Hewlêr"
    }, "kmr")

    assert row["name_language"] == "ku"
    assert row["name_requested_language"] == "kmr"
    assert row["name_exact_language"] is False


def test_original_name_provenance():

    row = search_name_metadata({
        "name": "Erbil"
    }, "ckb")

    assert row["name_language"] == "und"
    assert row["name_source_field"] == "name"
    assert row["name_exact_language"] is False


def test_unknown_fallback():

    row = search_name_metadata(
        {}, "en", "Unnamed mountain"
    )

    assert row["name_source"] == "caller_fallback"
    assert row["name_source_field"] is None
    assert row["name_exact_language"] is False


def test_historical_name_not_primary():

    row = search_name_metadata({
        "name": "Current",
        "old_name": "Historical"
    }, "en")

    assert row["name"] == "Current"


def test_not_fabricated_or_verified():

    row = search_name_metadata({
        "name:en": "Halgurd"
    }, "en")

    assert row["name_generated"] is False
    assert row[
        "name_independently_verified"
    ] is False


def test_numeric_source_preserved():

    row = search_name_metadata({
        "name": "1710"
    }, "en")

    assert row["name"] == "1710"
    assert row["name_numeric"] is True


def test_unsafe_name_rejected():

    row = search_name_metadata({
        "name:en": "Unsafe\u202e",
        "name": "Safe"
    }, "en")

    assert row["name"] == "Safe"


def test_real_ranking_key():

    def record(name, rank=-1):

        return (
            rank,
            name.casefold(),
            name,
            {
                "properties": {
                    "category": "mountain",
                    "name": name
                }
            }
        )

    rows = [
        record("1710"),
        record("1840"),
        record("Halgurd"),
        record("Qendil")
    ]

    ranked = sorted(
        rows,
        key=atlas_rank_key
    )

    assert ranked[0][1] == "halgurd"
    assert ranked[1][1] == "qendil"
    assert len(ranked) == 4


def test_exact_rank_preserved():

    numeric = (
        0, "1710", "1",
        {"properties": {"category": "mountain"}}
    )

    other = (
        2, "halgurd", "2",
        {"properties": {"category": "mountain"}}
    )

    assert atlas_rank_key(numeric) < atlas_rank_key(other)
