"""Unified source-preserving geographic name presentation."""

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

from atlas_regional_names import (
    regional_name,
    language_candidate,
    record_result,
    REGIONS,
    SUPPORTED_LANGUAGES
)


def smart_name(
    tags,
    language,
    fallback="",
    region=None
):
    """Select a sourced name without inventing geography."""

    if not isinstance(tags, dict):
        tags = {}

    if not isinstance(language, str):
        language = "en"

    language = language.lower()

    if language not in SUPPORTED_LANGUAGES:
        language = "en"

    if region in REGIONS:

        return regional_name(
            tags,
            region,
            language,
            fallback
        )

    if language == "ckb":

        result = select_sorani_name(
            tags, fallback
        )

    elif language == "kmr":

        result = select_kurmanji_name(
            tags, fallback
        )

    else:

        records = extract_names(tags)

        record = language_candidate(
            records, language
        )

        if record is None:

            record = language_candidate(
                records, "und"
            )

        if record is not None:

            result = record_result(
                record, language
            )

        else:

            value = (
                fallback
                if safe_display_value(fallback)
                else ""
            )

            result = {
                "name": value,
                "language": "und",
                "script": detect_script(value),
                "source": "caller_fallback",
                "source_field": None,
                "exact_language": False,
                "independently_verified": False,
                "generated": False
            }

    return {
        **result,
        "region": region,
        "requested_language": language,
        "navigation_verified": False
    }


def smart_display_name(
    tags,
    language,
    fallback="",
    region=None
):

    return smart_name(
        tags,
        language,
        fallback,
        region
    )["name"]


def smart_name_profile(
    tags,
    region,
    fallback=""
):

    records = extract_names(tags)

    current = [
        record.to_dict()
        for record in records
        if record.name_type in {
            "primary", "official"
        }
        and safe_display_value(record.value)
    ]

    alternatives = [
        record.to_dict()
        for record in records
        if record.name_type == "alternative"
        and safe_display_value(record.value)
    ]

    historical = [
        record.to_dict()
        for record in records
        if record.name_type == "historical"
        and safe_display_value(record.value)
    ]

    local = [
        record.to_dict()
        for record in records
        if record.name_type == "local"
        and safe_display_value(record.value)
    ]

    return {
        "region": region,
        "display_names": {
            language: smart_name(
                tags,
                language,
                fallback,
                region
            )
            for language in (
                "ckb", "kmr", "en", "ku"
            )
        },
        "current_names": current,
        "alternative_names": alternatives,
        "historical_names": historical,
        "local_names": local,
        "community_names": [],
        "community_publication_enabled": False,
        "language_coverage_complete": False,
        "navigation_verified": False
    }
