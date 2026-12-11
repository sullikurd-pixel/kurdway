"""Evidence-based historical geographic names."""

import re
import unicodedata

from dataclasses import dataclass, asdict
from urllib.parse import urlsplit

from atlas_name_registry import (
    extract_names,
    detect_script,
    LANGUAGE_PATTERN
)

from atlas_sorani_engine import (
    safe_display_value,
    normalize_sorani
)

from atlas_kurmanji_engine import (
    normalize_kurmanji
)

MAX_YEAR = 9999
MAX_SOURCE_LENGTH = 1024

OBJECT_PATTERN = re.compile(
    r"^(node|way|relation)/[1-9][0-9]{0,19}$"
)


@dataclass(frozen=True)
class HistoricalName:

    object_id: str
    name: str
    language: str
    script: str

    source_title: str
    source_reference: str
    source_field: str

    valid_from: int | None = None
    valid_until: int | None = None

    review_status: str = "unreviewed"

    independently_verified: bool = False
    generated: bool = False
    navigation_verified: bool = False

    def to_dict(self):

        return asdict(self)


def valid_object_id(value):

    return (
        isinstance(value, str)
        and OBJECT_PATTERN.fullmatch(value)
        is not None
    )


def valid_year(value):

    return (
        value is None
        or (
            type(value) is int
            and -MAX_YEAR <= value <= MAX_YEAR
            and value != 0
        )
    )


def valid_reference(value):

    if not isinstance(value, str):
        return False

    if not 1 <= len(value) <= MAX_SOURCE_LENGTH:
        return False

    if any(
        unicodedata.category(c) in {"Cc", "Cf", "Cs"}
        for c in value
    ):
        return False

    try:

        parsed = urlsplit(value)

        if parsed.scheme == "https":

            return bool(
                parsed.hostname
                and not parsed.username
                and not parsed.password
                and not any(c.isspace() for c in value)
                and "\\" not in value
            )

        if value.startswith(("ISBN:", "ARCHIVE:")):

            return bool(value.partition(":")[2].strip())

    except ValueError:

        return False

    return False


def create_historical_name(
    *,
    object_id,
    name,
    language,
    source_title,
    source_reference,
    source_field="documented_history",
    valid_from=None,
    valid_until=None
):

    if not valid_object_id(object_id):

        raise ValueError("Invalid geographic identity")

    if not safe_display_value(name):

        raise ValueError("Invalid historical name")

    if not isinstance(language, str):

        raise ValueError("Invalid language")

    language = language.lower()

    if not LANGUAGE_PATTERN.fullmatch(language):

        raise ValueError("Invalid language")

    if not safe_display_value(source_title):

        raise ValueError("Missing or invalid source title")

    if not valid_reference(source_reference):

        raise ValueError("Invalid source reference")

    if not safe_display_value(source_field):

        raise ValueError("Invalid source field")

    if not valid_year(valid_from):

        raise ValueError("Invalid starting year")

    if not valid_year(valid_until):

        raise ValueError("Invalid ending year")

    if (
        valid_from is not None
        and valid_until is not None
        and valid_from > valid_until
    ):

        raise ValueError("Invalid historical period")

    return HistoricalName(
        object_id=object_id,
        name=name,
        language=language,
        script=detect_script(name),
        source_title=source_title,
        source_reference=source_reference,
        source_field=source_field,
        valid_from=valid_from,
        valid_until=valid_until
    )


def extract_osm_history(object_id, tags):

    if not valid_object_id(object_id):

        raise ValueError("Invalid geographic identity")

    records = []

    for record in extract_names(tags):

        if record.name_type != "historical":
            continue

        if not safe_display_value(record.value):
            continue

        records.append(
            create_historical_name(
                object_id=object_id,
                name=record.value,
                language=record.language,
                source_title="OpenStreetMap",
                source_reference=(
                    "https://www.openstreetmap.org/"
                    + object_id
                ),
                source_field=record.source_field
            )
        )

    return tuple(records)


def historical_search_key(value):

    if not safe_display_value(value):
        return ""

    script = detect_script(value)

    if script == "arabic":

        return normalize_sorani(value)

    if script == "latin":

        return normalize_kurmanji(value)

    return unicodedata.normalize(
        "NFC", value
    ).casefold()


def find_historical_names(
    records,
    query,
    language=None,
    limit=20
):

    if type(limit) is not int or not 1 <= limit <= 100:

        raise ValueError("Invalid result limit")

    needle = historical_search_key(query)

    if not needle:
        return ()

    if language is not None:

        if not isinstance(language, str):

            raise ValueError("Invalid language filter")

        language = language.lower()

        if not LANGUAGE_PATTERN.fullmatch(language):

            raise ValueError("Invalid language filter")

    matches = {}

    for record in records:

        if not isinstance(record, HistoricalName):
            continue

        if (
            language is not None
            and record.language != language
        ):
            continue

        value = historical_search_key(record.name)

        if value == needle:
            rank = 0

        elif value.startswith(needle):
            rank = 1

        elif needle in value:
            rank = 2

        else:
            continue

        identity = (
            record.object_id,
            record.name,
            record.language,
            record.source_reference,
            record.source_title,
            record.source_field,
            record.valid_from,
            record.valid_until
        )

        matches[identity] = (rank, record)

    ranked = sorted(
        matches.values(),
        key=lambda item: (
            item[0],
            item[1].name.casefold(),
            item[1].object_id,
            item[1].source_reference,
            item[1].source_title,
            item[1].source_field,
            item[1].valid_from is None,
            item[1].valid_from or 0,
            item[1].valid_until is None,
            item[1].valid_until or 0
        )
    )

    return tuple(
        record for _, record in ranked[:limit]
    )


def historical_profile(object_id, tags):

    records = extract_osm_history(
        object_id, tags
    )

    return {
        "object_id": object_id,
        "historical_names": [
            record.to_dict()
            for record in records
        ],
        "historical_name_count": len(records),
        "current_name_replaced": False,
        "navigation_verified": False,
        "historical_coverage_complete": False
    }
