"""Conservative Sorani geographic name intelligence."""

import unicodedata

from atlas_names import kurdish_query

from atlas_name_registry import (
    extract_names,
    detect_script,
    valid_name
)

MAX_QUERY_LENGTH = 512

SORANI_DISTINCT_LETTERS = frozenset(
    "ڕڵۆەێ"
)

BIDI_CONTROLS = frozenset(
    "\u061c"
    "\u200e\u200f"
    "\u202a\u202b\u202c\u202d\u202e"
    "\u2066\u2067\u2068\u2069"
)


def normalize_sorani(value):
    """Normalize search text, never stored display names."""

    if not isinstance(value, str):
        return ""

    if len(value) > MAX_QUERY_LENGTH:
        return ""

    if any(
        unicodedata.category(c) in {"Cc", "Cs"}
        for c in value
    ):
        return ""

    value = unicodedata.normalize("NFKC", value)

    value = "".join(
        c for c in value
        if c not in BIDI_CONTROLS
    )

    value = kurdish_query(value)

    value = unicodedata.normalize("NFC", value)

    value = "".join(
        c for c in value
        if not (
            unicodedata.category(c) == "Mn"
            and "\u064b" <= c <= "\u0652"
        )
    )

    return " ".join(value.split())


def equivalent_sorani(left, right):

    left = normalize_sorani(left)
    right = normalize_sorani(right)

    return bool(left and right and left == right)


def safe_display_value(value):

    if not valid_name(value):
        return False

    if any(c in BIDI_CONTROLS for c in value):
        return False

    return True


def sorani_candidates(tags):
    """Select sourced Arabic-script Kurdish names."""

    candidates = []

    for record in extract_names(tags):

        if record.script != "arabic":
            continue

        if not safe_display_value(record.value):
            continue

        if record.name_type not in {
            "primary", "official"
        }:
            continue

        language = record.language

        if language == "ckb" or language.startswith("ckb-"):
            priority = 0

        elif language == "ku" or language == "ku-arab":
            priority = 1

        else:
            continue

        if record.name_type == "official":
            priority += 2

        candidates.append((priority, record))

    candidates.sort(
        key=lambda item: (
            item[0],
            normalize_sorani(item[1].value),
            item[1].source_field,
            item[1].value
        )
    )

    return tuple(
        record for _, record in candidates
    )


def select_sorani_name(tags, fallback=""):
    """Return a sourced name and its actual language metadata."""

    candidates = sorani_candidates(tags)

    if candidates:

        record = candidates[0]

        return {
            "name": record.value,
            "language": record.language,
            "script": record.script,
            "source_field": record.source_field,
            "source": record.source,
            "exact_language": (
                record.language == "ckb"
                or record.language.startswith("ckb-")
            ),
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
        value = fallback if safe_display_value(fallback) else ""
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
