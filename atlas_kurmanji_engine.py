"""Source-preserving Kurmanji geographic name intelligence."""

import unicodedata

from atlas_name_registry import (
    extract_names,
    detect_script
)

from atlas_sorani_engine import safe_display_value

MAX_QUERY_LENGTH = 512


def normalize_kurmanji(value):
    """Strict normalization preserving Kurdish letters."""

    if not isinstance(value, str):
        return ""

    if len(value) > MAX_QUERY_LENGTH:
        return ""

    if not safe_display_value(value):
        return ""

    value = unicodedata.normalize("NFC", value)

    value = value.casefold()

    value = unicodedata.normalize("NFC", value)

    return " ".join(value.split())


def kurmanji_search_key(value):
    """Relaxed keyboard matching, not language identification."""

    value = normalize_kurmanji(value)

    return "".join(
        char
        for char in unicodedata.normalize("NFD", value)
        if not unicodedata.combining(char)
    )


def kurmanji_match(left, right):
    """Distinguish exact and relaxed name matching."""

    first = normalize_kurmanji(left)
    second = normalize_kurmanji(right)

    if not first or not second:
        return "none"

    if first == second:
        return "exact"

    if (
        detect_script(first) == "latin"
        and detect_script(second) == "latin"
        and kurmanji_search_key(first)
        == kurmanji_search_key(second)
    ):
        return "keyboard_variant"

    return "none"


def kurmanji_candidates(tags):
    """Choose sourced Latin-script Kurdish names."""

    candidates = []

    for record in extract_names(tags):

        if record.script != "latin":
            continue

        if not safe_display_value(record.value):
            continue

        if record.name_type not in {
            "primary", "official"
        }:
            continue

        language = record.language

        if language in {
            "kmr", "kmr-latn"
        }:
            priority = 0

        elif language in {
            "ku", "ku-latn"
        }:
            priority = 2

        else:
            continue

        if record.name_type == "official":
            priority += 1

        candidates.append((priority, record))

    candidates.sort(
        key=lambda item: (
            item[0],
            normalize_kurmanji(item[1].value),
            item[1].source_field,
            item[1].value
        )
    )

    return tuple(
        record for _, record in candidates
    )


def select_kurmanji_name(tags, fallback=""):
    """Return original names with truthful language metadata."""

    candidates = kurmanji_candidates(tags)

    if candidates:

        record = candidates[0]

        return {
            "name": record.value,
            "language": record.language,
            "script": record.script,
            "source_field": record.source_field,
            "source": record.source,
            "exact_language": record.language in {
                "kmr", "kmr-latn"
            },
            "independently_verified": False,
            "generated": False
        }

    if not isinstance(tags, dict):
        tags = {}

    original = tags.get("name")

    if safe_display_value(original):

        value = original
        field = "name"
        source = "OpenStreetMap"

    else:

        value = (
            fallback
            if safe_display_value(fallback)
            else ""
        )

        field = None
        source = "caller_fallback"

    return {
        "name": value,
        "language": "und",
        "script": detect_script(value),
        "source_field": field,
        "source": source,
        "exact_language": False,
        "independently_verified": False,
        "generated": False
    }
