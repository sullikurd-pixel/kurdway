"""Private translation review inventory.

Draft translations are preserved without
automatic approval or production publication.
"""

import hashlib
import json
import re
import unicodedata

from atlas_kurdish_terminology import (
    validate_dictionary
)

from atlas_staging_names import safe_text

LOCALES = {
    "ckb": "rtl",
    "kmr": "ltr"
}

MAX_SOURCE_BYTES = 2 * 1024 * 1024

PORTAL_PATTERN = re.compile(
    r"(?m)^\s*const\s+translations\s*=\s*"
)


def fingerprint(value):

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def parse_portal_translations(source):

    if not isinstance(source, str):
        raise ValueError("Invalid portal source")

    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError("Portal source too large")

    matches = list(PORTAL_PATTERN.finditer(source))

    if len(matches) != 1:
        raise ValueError("Unexpected translation declaration")

    start = matches[0].end()

    rows, end = json.JSONDecoder().raw_decode(
        source[start:]
    )

    if not source[start + end:].lstrip().startswith(";"):
        raise ValueError("Invalid translation declaration")

    if not isinstance(rows, list) or not rows:
        raise ValueError("Invalid translation list")

    seen = set()

    for row in rows:

        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("Invalid translation row")

        for value in row:

            if not safe_text(value):
                raise ValueError("Unsafe translation text")

        if row[0] in seen:
            raise ValueError("Duplicate English source text")

        seen.add(row[0])

    return rows


def script_review_flags(text, locale):

    if locale not in LOCALES:
        raise ValueError("Invalid Kurdish locale")

    expected = "ARABIC" if locale == "ckb" else "LATIN"

    flags = set()

    for char in text:

        if not char.isalpha():
            continue

        name = unicodedata.name(char, "")

        if expected not in name:
            flags.add("mixed_script_review")

    return sorted(flags)


def review_record(key, source, english, text, locale):

    if locale not in LOCALES:
        raise ValueError("Invalid Kurdish locale")

    if not safe_text(english) or not safe_text(text):
        raise ValueError("Unsafe translation")

    flags = script_review_flags(text, locale)

    if english.strip() == text.strip():
        flags.append("unchanged_source_review")

    revision = fingerprint(json.dumps(
        [key, locale, english, text],
        ensure_ascii=False
    ))

    return {
        "review_id": key + ":" + locale,
        "revision_sha256": revision,
        "translation_key": key,
        "source": source,
        "source_text": english,
        "locale": locale,
        "direction": LOCALES[locale],
        "draft_translation": text,
        "status": "pending_review",
        "review_flags": flags,
        "linguistic_review_completed": False,
        "founder_approved": False,
        "public_release_approved": False
    }


def build_review_inventory(dictionary, portal_source):

    validate_dictionary(dictionary)

    records = []

    for key, translations in sorted(
        dictionary["terms"].items()
    ):

        for locale in LOCALES:

            records.append(review_record(
                "terminology." + key,
                "kurdway_terminology_draft.json",
                translations["en"],
                translations[locale],
                locale
            ))

    portal_rows = parse_portal_translations(
        portal_source
    )

    for english, sorani, kurmanji in portal_rows:

        key = "portal." + fingerprint(english)

        for locale, text in (
            ("ckb", sorani),
            ("kmr", kurmanji)
        ):

            records.append(review_record(
                key,
                "customer-language.js",
                english,
                text,
                locale
            ))

    ids = {
        record["review_id"]
        for record in records
    }

    if len(ids) != len(records):
        raise ValueError("Duplicate review identity")

    return {
        "schema_version": 1,
        "terminology_keys": len(dictionary["terms"]),
        "portal_keys": len(portal_rows),
        "review_count": len(records),
        "approved_count": 0,
        "records": records,
        "full_product_translation_complete": False,
        "public_release_approved": False
    }
