"""Private Kurdish geographic display-name selection.

Source names are never overwritten.
Language tags are not proof of linguistic correctness.
"""

import unicodedata

from atlas_unified_registry import encode_identity
from atlas_staging_names import safe_text

LOCALES = frozenset({"ckb", "kmr"})

CURRENT_TYPES = frozenset({
    "primary", "official", "local"
})


def validate_locale(locale):

    if not isinstance(locale, str) or locale not in LOCALES:
        raise ValueError("Invalid Kurdish locale")


def script_matches(value, locale):

    validate_locale(locale)

    if not safe_text(value):
        return False

    expected = "ARABIC" if locale == "ckb" else "LATIN"

    letters = [
        char for char in value
        if char.isalpha()
    ]

    if not letters:
        return False

    return all(
        expected in unicodedata.name(char, "")
        for char in letters
    )


def kurdish_display_profile(db, identity, locale):

    validate_locale(locale)

    encoded = encode_identity(identity)

    rows = db.execute("""
        SELECT DISTINCT original_name,
                        language,
                        name_type,
                        source_field

        FROM geographic_names

        WHERE identity = ?

        ORDER BY
            CASE name_type
                WHEN 'primary' THEN 0
                WHEN 'official' THEN 1
                WHEN 'local' THEN 2
                ELSE 3
            END,
            original_name,
            language,
            source_field
    """, (encoded,)).fetchall()

    exact_codes = (
        {"ckb", "ckb-arab"}
        if locale == "ckb"
        else {"kmr", "kmr-latn"}
    )

    generic_codes = (
        {"ku", "ku-arab"}
        if locale == "ckb"
        else {"ku", "ku-latn"}
    )

    exact = []
    generic = []

    for value, language, name_type, field in rows:

        if name_type not in CURRENT_TYPES:
            continue

        if not script_matches(value, locale):
            continue

        record = {
            "name": value,
            "source_language": language,
            "name_type": name_type,
            "source_field": field
        }

        if language in exact_codes:
            exact.append(record)

        elif language in generic_codes:
            generic.append(record)

    selected = (
        exact[0] if exact
        else generic[0] if generic
        else None
    )

    if exact:
        status = "explicit_kurdish_source"

    elif generic:
        status = "dialect_review_required"

    else:
        status = "kurdish_name_missing"

    display_name = (
        selected["name"]
        if selected else None
    )

    # Orthographic proposal only.
    # Preserve the original source value.

    if display_name and locale == "ckb":

        display_name = unicodedata.normalize(
            "NFC",
            display_name.translate({
                0x04BB: 0x0647,
                0x06BE: 0x0647
            })
        )

    distinct = {
        record["name"] for record in exact
    }

    return {
        "identity": identity,
        "requested_locale": locale,
        "direction": "rtl" if locale == "ckb" else "ltr",
        "proposed_display_name": display_name,
        "original_source_name": (
            selected["name"] if selected else None
        ),
        "source_language": (
            selected["source_language"]
            if selected else None
        ),
        "source_field": (
            selected["source_field"]
            if selected else None
        ),
        "status": status,
        "explicit_language_available": bool(exact),
        "generic_kurdish_available": bool(generic),
        "multiple_explicit_spellings": len(distinct) > 1,
        "orthography_changed": bool(
            selected
            and display_name != selected["name"]
        ),
        "translation_required": selected is None,
        "linguistic_review_required": True,
        "linguistic_review_completed": False,
        "name_independently_verified": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }
