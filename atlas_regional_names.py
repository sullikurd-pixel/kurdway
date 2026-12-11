"""Regional multilingual name selection with explicit provenance."""

from atlas_name_registry import (
    extract_names,
    detect_script
)

from atlas_sorani_engine import (
    select_sorani_name,
    safe_display_value
)

from atlas_kurmanji_engine import (
    select_kurmanji_name
)

REGIONS = {
    "ir": {
        "name": "Rojhilat",
        "default_language": "ckb",
        "regional_language": "fa"
    },
    "iq": {
        "name": "Başûr",
        "default_language": "ckb",
        "regional_language": "ar"
    },
    "tr": {
        "name": "Bakur",
        "default_language": "kmr",
        "regional_language": "tr"
    },
    "sy": {
        "name": "Rojava",
        "default_language": "kmr",
        "regional_language": "ar"
    }
}

SUPPORTED_LANGUAGES = frozenset({
    "en", "ckb", "kmr", "ku",
    "fa", "ar", "tr", "nb", "sv"
})


def record_result(record, requested_language):

    return {
        "name": record.value,
        "language": record.language,
        "script": record.script,
        "source": record.source,
        "source_field": record.source_field,
        "exact_language": (
            record.language == requested_language
        ),
        "independently_verified": False,
        "generated": False
    }


def language_candidate(records, language):

    candidates = [
        record for record in records
        if record.language == language
        and record.name_type in {
            "primary", "official"
        }
        and safe_display_value(record.value)
    ]

    candidates.sort(
        key=lambda record: (
            record.name_type != "primary",
            record.source_field,
            record.value.casefold(),
            record.value
        )
    )

    if candidates:
        return candidates[0]

    return None


def regional_name(
    tags,
    region,
    language="auto",
    fallback=""
):
    """Select existing names without inferring dialect or identity."""

    if not isinstance(region, str) or region not in REGIONS:

        raise ValueError("Unsupported region")

    if not isinstance(language, str):

        raise ValueError("Invalid language")

    language = language.lower()

    if language == "auto":

        language = REGIONS[region][
            "default_language"
        ]

    if language not in SUPPORTED_LANGUAGES:

        raise ValueError("Unsupported language")

    if not isinstance(tags, dict):
        tags = {}

    records = extract_names(tags)

    selected = None
    reason = None

    if language == "ckb":

        candidate = select_sorani_name(
            tags, fallback
        )

        if candidate["exact_language"]:

            selected = candidate
            reason = "requested_language"

        elif candidate["language"] in {
            "ku", "ku-arab"
        }:

            selected = candidate
            reason = "generic_kurdish"

    elif language == "kmr":

        candidate = select_kurmanji_name(
            tags, fallback
        )

        if candidate["exact_language"]:

            selected = candidate
            reason = "requested_language"

        elif candidate["language"] in {
            "ku", "ku-latn"
        }:

            selected = candidate
            reason = "generic_kurdish"

    else:

        candidate = language_candidate(
            records, language
        )

        if candidate is not None:

            selected = record_result(
                candidate, language
            )

            reason = "requested_language"

    if selected is None:

        original = language_candidate(
            records, "und"
        )

        if original is not None:

            selected = record_result(
                original, language
            )

            reason = "original_name"

    if selected is None:

        regional_language = REGIONS[region][
            "regional_language"
        ]

        for alternative in dict.fromkeys([
            regional_language, "en"
        ]):

            candidate = language_candidate(
                records, alternative
            )

            if candidate is not None:

                selected = record_result(
                    candidate, language
                )

                reason = "language_fallback"
                break

    if selected is None:

        value = (
            fallback
            if safe_display_value(fallback)
            else ""
        )

        selected = {
            "name": value,
            "language": "und",
            "script": detect_script(value),
            "source": "caller_fallback",
            "source_field": None,
            "exact_language": False,
            "independently_verified": False,
            "generated": False
        }

        reason = (
            "caller_fallback"
            if value
            else "no_name"
        )

    return {
        **selected,
        "region": region,
        "requested_language": language,
        "selection_reason": reason,
        "navigation_verified": False
    }


def regional_name_profile(
    tags,
    region,
    fallback=""
):

    if not isinstance(tags, dict):
        tags = {}

    names = extract_names(tags)

    return {
        "region": region,
        "names": {
            language: regional_name(
                tags,
                region,
                language,
                fallback
            )
            for language in (
                "ckb", "kmr", "en", "ku"
            )
        },
        "available_languages": sorted({
            record.language
            for record in names
            if record.name_type in {
                "primary", "official"
            }
            and safe_display_value(record.value)
        }),
        "language_coverage_complete": False,
        "navigation_verified": False
    }
