"""Atlas multilingual name regression tests."""

from atlas_names import (
    display_name,
    kurdish_query,
    query_variants,
    category_rank
)


def test_sorani_unicode_equivalence():
    assert kurdish_query("ھەولێر") == kurdish_query("هەولێر")


def test_original_query_variants():
    variants = query_variants("هەولێر")
    assert "ھەولێر" in variants
    assert "هەولێر" in variants


def test_kurmanji_name_fallback():
    assert display_name({
        "name": "Diyarbakır",
        "name:ku": "Amed"
    }, "kmr", "") == "Amed"


def test_qamislo_name_fallback():
    assert display_name({
        "name": "القامشلي",
        "name:ku": "Qamişlo"
    }, "kmr", "") == "Qamişlo"


def test_explicit_kurmanji_priority():
    assert display_name({
        "name:kmr": "Hewlêr",
        "name:ku": "Other",
        "name": "Erbil"
    }, "kmr", "") == "Hewlêr"


def test_no_unverified_transliteration():
    assert display_name({
        "name": "Original",
        "name:ku": "هەولێر"
    }, "kmr", "") == "Original"


def test_original_sorani_preserved():
    assert display_name({
        "name:ckb": "ھەولێر",
        "name:en": "Erbil"
    }, "ckb", "") == "ھەولێر"


def test_direct_category_priority():
    assert category_rank("waterfall", "waterfall", 3) == -1
    assert category_rank("waterfall", "viewpoint", 0) == 0


def test_category_spaces():
    assert category_rank("drinking water", "drinking_water", 3) == -1


def test_original_names_not_modified():
    tags = {"name": "Diyarbakır", "name:ku": "Amed"}
    before = dict(tags)
    display_name(tags, "kmr", "")
    assert tags == before
