"""Shared multilingual Atlas name handling."""

import unicodedata


def has_latin(value):
    return any(
        "LATIN" in unicodedata.name(c, "")
        for c in value
    )


def display_name(tags, language, fallback):
    keys = ["name:" + language]

    if language == "kmr":
        value = tags.get("name:ku")

        if isinstance(value, str) and has_latin(value):
            keys.append("name:ku")

    keys.append("name")

    for key in keys:
        value = tags.get(key)

        if isinstance(value, str) and value.strip():
            return value

    return fallback


def kurdish_query(value):
    return value.translate(str.maketrans({
        "ھ": "ه"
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
