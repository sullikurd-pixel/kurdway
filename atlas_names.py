"""Shared multilingual Atlas name handling."""

import unicodedata


def has_latin(value):
    return any(
        "LATIN" in unicodedata.name(c, "")
        for c in value
    )


def display_name(tags, language, fallback):
    """Source-preserving display names with legacy API."""
    from atlas_smart_names import smart_display_name

    return smart_display_name(
        tags, language, fallback
    )


def kurdish_query(value):
    """Normalize keyboard variants for matching only."""
    value = unicodedata.normalize("NFC", value)

    return value.translate(str.maketrans({
        "ھ": "ه",
        "ك": "ک",
        "ي": "ی",
        "\u0640": None,
        "\u200c": None,
        "\u200d": None
    }))


def query_variants(value):
    canonical = kurdish_query(value)

    return tuple(dict.fromkeys([
        value,
        canonical,
        canonical.replace("ه", "ھ")
    ]))


def category_rank(query, category, rank):
    if query.replace("_", " ") == category.replace("_", " "):
        return -1

    return rank


SEARCH_INDEX_VERSION = 5


def search_index_text(value):
    """Canonical representation for indexed matching."""
    folded = "".join(
        c for c in unicodedata.normalize(
            "NFKD", value.casefold()
        )
        if not unicodedata.combining(c)
    )
    return kurdish_query(folded)
