"""Geographic name quality and source provenance."""

import re

from atlas_smart_names import smart_name

NUMERIC_LABEL = re.compile(
    r"^\d+(?:[.,]\d+)?(?:\s*m)?$",
    re.IGNORECASE
)


def numeric_label(value):

    return (
        isinstance(value, str)
        and NUMERIC_LABEL.fullmatch(
            value.strip()
        ) is not None
    )


def category_name_priority(rank, category, label):
    """Prefer named mountains in broad category searches.

    Preserve numeric observations and exact numeric searches.
    """

    if (
        rank == -1
        and category in {
            "mountain", "peak", "mountain_range"
        }
        and numeric_label(label)
    ):
        return 1

    return 0


def search_name_metadata(tags, language, fallback=""):

    selected = smart_name(
        tags,
        language,
        fallback
    )

    value = selected["name"]

    return {
        "name": value,
        "name_language": selected["language"],
        "name_requested_language": selected[
            "requested_language"
        ],
        "name_source": selected["source"],
        "name_source_field": selected["source_field"],
        "name_script": selected["script"],
        "name_exact_language": selected[
            "exact_language"
        ],
        "name_independently_verified": False,
        "name_generated": False,
        "name_numeric": numeric_label(value)
    }
