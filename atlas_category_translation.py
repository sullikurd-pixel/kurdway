"""Private geographic category translation foundation.

Translations remain drafts.
Geographic names and source classifications are preserved.
"""

from pathlib import Path

from atlas_pbf_inventory import CATEGORIES

from atlas_kurdish_terminology import (
    load_dictionary,
    validate_dictionary,
    LOCALES
)

DEFAULT_FILE = (
    Path(__file__).resolve().parent
    / "kurdway_geographic_categories_draft.json"
)

SOURCE_CATEGORIES = frozenset(
    group + "=" + category
    for group, categories in CATEGORIES.items()
    for category in categories
)


def validate_categories(data):

    validate_dictionary(data)

    expected = {
        category.replace("=", ".", 1)
        for category in SOURCE_CATEGORIES
    }

    if set(data["terms"]) != expected:

        raise ValueError(
            "Geographic category coverage mismatch"
        )

    return True


def load_categories(path=DEFAULT_FILE):

    data = load_dictionary(path)

    validate_categories(data)

    return data


def category_label(data, category, locale):

    if (
        not isinstance(category, str)
        or category not in SOURCE_CATEGORIES
    ):

        raise ValueError("Unknown geographic category")

    if (
        not isinstance(locale, str)
        or locale not in LOCALES
    ):

        raise ValueError("Unknown locale")

    validate_categories(data)

    key = category.replace("=", ".", 1)

    return {
        "category": category,
        "translation_key": key,
        "locale": locale,
        "label": data["terms"][key][locale],
        "direction": LOCALES[locale],
        "status": "draft",
        "linguistic_review_required": True,
        "linguistic_review_completed": False,
        "public_release_approved": False,
        "navigation_verified": False
    }


def category_coverage(data):

    validate_categories(data)

    groups = {
        key: len(values)
        for key, values in CATEGORIES.items()
    }

    return {
        "source_categories": len(SOURCE_CATEGORIES),
        "category_groups": groups,
        "draft_labels_per_locale": {
            locale: len(SOURCE_CATEGORIES)
            for locale in LOCALES
        },
        "missing_category_keys": 0,
        "approved_kurdish_labels": 0,
        "draft_category_coverage_complete": True,
        "full_product_translation_complete": False,
        "public_release_approved": False
    }
