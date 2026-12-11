"""Conservative geographic typo regression tests."""

import pytest

from atlas_typo import (
    edit_distance,
    typo_score,
    typo_budget
)


@pytest.mark.parametrize("query,candidate", [
    ("Halgud", "Halgurd"),
    ("Hewlr", "Hewlêr"),
    ("Qamisol", "Qamişlo"),
    ("Kurdstan", "Kurdistan"),
    ("Hewramn", "Hewraman"),
    ("Sulaymaniya", "Sulaymaniyah"),
])
def test_geographic_typos(query, candidate):

    assert typo_score(query, candidate) == 1


@pytest.mark.parametrize("query,candidate", [
    ("Hewler", "Hewlêr"),
    ("Qamislo", "Qamişlo"),
    ("كوردستان", "کوردستان"),
    ("ھەولێر", "هەولێر"),
])
def test_normalized_exact_match(query, candidate):

    assert typo_score(query, candidate) == 0


@pytest.mark.parametrize("query,candidate", [
    ("Oslo", "Osla"),
    ("Halgurd", "Qandil"),
    ("12345", "12346"),
    ("", "Halgurd"),
    ("Halgurd", ""),
    ("Halgurd!", "Halgurd"),
    ("a" * 101, "a" * 101),
])
def test_reject_unsafe_matches(query, candidate):

    assert typo_score(query, candidate) is None


def test_transposition():

    assert edit_distance("qamisol", "qamislo") == 1


def test_insertion():

    assert edit_distance("halgud", "halgurd") == 1


def test_deletion():

    assert edit_distance("hallgurd", "halgurd") == 1


def test_substitution():

    assert edit_distance("halgurd", "halgord") == 1


def test_two_edits():

    assert edit_distance("kurdistan", "kurdstn") == 2


def test_short_budget():

    assert typo_budget(4) == 0


def test_medium_budget():

    assert typo_budget(7) == 1


def test_long_budget():

    assert typo_budget(10) == 2
