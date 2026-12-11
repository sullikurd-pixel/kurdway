"""KurdWay multilingual Unicode regression tests."""

import pytest

from atlas_names import kurdish_query, query_variants
from geographic_search import normalized


@pytest.mark.parametrize("left,right", [
    ("كوردستان", "کوردستان"),
    ("ي", "ی"),
    ("ھەولێر", "هەولێر"),
    ("کـوردستان", "کوردستان"),
    ("ه\u200cەولێر", "هەولێر"),
])
def test_keyboard_equivalence(left, right):
    assert kurdish_query(left) == kurdish_query(right)


@pytest.mark.parametrize("left,right", [
    ("Hewlêr", "Hewler"),
    ("Qamişlo", "Qamislo"),
    ("Çiyayê", "Ciyaye"),
])
def test_latin_diacritics(left, right):
    assert normalized(left) == normalized(right)


@pytest.mark.parametrize("left,right", [
    ("ه", "ە"),
    ("ر", "ڕ"),
    ("ل", "ڵ"),
    ("و", "ۆ"),
    ("ی", "ێ"),
])
def test_preserve_distinct_letters(left, right):
    assert kurdish_query(left) != kurdish_query(right)


def test_original_query_preserved():
    original = "ھەولێر"
    assert original in query_variants(original)


def test_canonical_query_available():
    assert "کوردستان" in query_variants("كوردستان")


def test_normalization_idempotent():
    value = "كوردستان"
    first = kurdish_query(value)
    assert kurdish_query(first) == first
