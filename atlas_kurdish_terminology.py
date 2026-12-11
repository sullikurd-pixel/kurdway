"""Draft terminology registry.

Technical validation is not linguistic approval.
Draft translations cannot be used in production.
"""

import json
import re

from pathlib import Path

from atlas_staging_names import safe_text
from atlas_kurdish_display import script_matches

LOCALES = {
    "en": "ltr",
    "ckb": "rtl",
    "kmr": "ltr"
}

KEY_PATTERN = re.compile(
    r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+"
)

DEFAULT_FILE = (
    Path(__file__).resolve().parent
    / "kurdway_terminology_draft.json"
)

MAX_FILE_BYTES = 2 * 1024 * 1024


def validate_dictionary(data):

    if not isinstance(data, dict):
        raise ValueError("Invalid dictionary")

    if type(data.get("schema_version")) is not int:
        raise ValueError("Invalid schema version")

    if data["schema_version"] != 1:
        raise ValueError("Unsupported schema version")

    if data.get("status") != "draft":
        raise ValueError("Only draft dictionaries supported")

    if data.get("public_release_approved") is not False:
        raise ValueError("Draft publication prohibited")

    if data.get("linguistic_review_completed") is not False:
        raise ValueError("Unverified linguistic approval")

    if data.get("locales") != LOCALES:
        raise ValueError("Invalid locale definitions")

    terms = data.get("terms")

    if not isinstance(terms, dict) or not terms:
        raise ValueError("Invalid terminology collection")

    for key, translations in terms.items():

        if (
            not isinstance(key, str)
            or len(key) > 100
            or not KEY_PATTERN.fullmatch(key)
        ):
            raise ValueError("Invalid terminology key")

        if not isinstance(translations, dict):
            raise ValueError("Invalid translation record")

        if set(translations) != set(LOCALES):
            raise ValueError("Missing or unknown locale")

        for locale, value in translations.items():

            if not safe_text(value):
                raise ValueError("Unsafe translation")

            if locale in {"ckb", "kmr"}:

                if not script_matches(value, locale):
                    raise ValueError(
                        "Invalid Kurdish script"
                    )

    return True


def reject_duplicate_keys(pairs):

    result = {}

    for key, value in pairs:

        if key in result:
            raise ValueError("Duplicate dictionary key")

        result[key] = value

    return result


def load_dictionary(path=DEFAULT_FILE):

    path = Path(path)

    if not path.is_file() or path.is_symlink():
        raise ValueError("Invalid dictionary file")

    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Dictionary too large")

    with path.open(encoding="utf-8") as stream:

        data = json.load(
            stream,
            object_pairs_hook=reject_duplicate_keys
        )

    validate_dictionary(data)

    return data


def draft_term(data, key, locale):

    validate_dictionary(data)

    if not isinstance(locale, str) or locale not in LOCALES:
        raise ValueError("Invalid locale")

    if not isinstance(key, str):
        raise ValueError("Invalid term key")

    if key not in data["terms"]:
        raise KeyError(key)

    return {
        "key": key,
        "locale": locale,
        "text": data["terms"][key][locale],
        "direction": LOCALES[locale],
        "status": "draft",
        "linguistic_review_required": True,
        "linguistic_review_completed": False,
        "public_release_approved": False
    }


def dictionary_coverage(data):

    validate_dictionary(data)

    total = len(data["terms"])

    return {
        "term_count": total,
        "draft_translations": {
            locale: total
            for locale in LOCALES
        },
        "approved_kurdish_translations": 0,
        "draft_key_coverage_complete": True,
        "full_product_translation_complete": False,
        "public_release_approved": False
    }
