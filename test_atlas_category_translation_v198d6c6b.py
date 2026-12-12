import copy

import pytest

from atlas_category_translation import (
    load_categories,
    validate_categories,
    category_label,
    category_coverage,
    SOURCE_CATEGORIES
)


@pytest.fixture(scope="module")
def data():

    return load_categories()


@pytest.mark.parametrize(
    "category", sorted(SOURCE_CATEGORIES)
)
@pytest.mark.parametrize(
    "locale,direction", [
        ("en", "ltr"),
        ("ckb", "rtl"),
        ("kmr", "ltr")
    ]
)
def test_complete_category_translation(
    data, category, locale, direction
):

    result = category_label(
        data, category, locale
    )

    assert result["label"]

    assert result["category"] == category

    assert result["direction"] == direction

    assert result["status"] == "draft"

    assert result[
        "public_release_approved"
    ] is False

    assert result[
        "linguistic_review_completed"
    ] is False


def test_no_missing_categories(data):

    changed = copy.deepcopy(data)

    del changed["terms"]["natural.peak"]

    with pytest.raises(ValueError):

        validate_categories(changed)


def test_unknown_dictionary_category(data):

    changed = copy.deepcopy(data)

    changed["terms"]["unknown.category"] = {
        "en": "Unknown",
        "ckb": "نەناسراو",
        "kmr": "Nenas"
    }

    with pytest.raises(ValueError):

        validate_categories(changed)


@pytest.mark.parametrize("category", [
    None, [], "", "unknown=category",
    "natural.peak", "natural=peak;DROP TABLE"
])
def test_invalid_category(data, category):

    with pytest.raises(ValueError):

        category_label(
            data, category, "ckb"
        )


@pytest.mark.parametrize("locale", [
    None, [], "ku", "unknown"
])
def test_invalid_locale(data, locale):

    with pytest.raises(ValueError):

        category_label(
            data, "natural=peak", locale
        )


def test_no_false_release_approval(data):

    changed = copy.deepcopy(data)

    changed["public_release_approved"] = True

    with pytest.raises(ValueError):

        validate_categories(changed)


def test_coverage(data):

    result = category_coverage(data)

    assert result["source_categories"] == 58

    assert result["missing_category_keys"] == 0

    assert result["approved_kurdish_labels"] == 0

    assert result[
        "full_product_translation_complete"
    ] is False


def test_category_groups(data):

    result = category_coverage(data)

    assert sum(
        result["category_groups"].values()
    ) == 58


def test_original_terminology_preserved():

    from atlas_kurdish_terminology import (
        load_dictionary
    )

    assert len(load_dictionary()["terms"]) == 36
