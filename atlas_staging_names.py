"""Decode geographic source names without inventing translations."""

import re
import math
import unicodedata

from atlas_name_registry import extract_names
from atlas_smart_names import smart_name
from atlas_unified_registry import COUNTRY_BITS

LANGUAGES = frozenset({
    "en", "ckb", "kmr", "ku",
    "fa", "ar", "tr", "nb", "sv"
})

ESCAPE_PATTERN = re.compile(
    r"%([0-9a-fA-F]{1,6})%"
)

MAX_LINE_LENGTH = 2 * 1024 * 1024


def decode_opl(value):

    if not isinstance(value, str):
        raise ValueError("Invalid OPL value")

    if len(value) > MAX_LINE_LENGTH:
        raise ValueError("OPL value too large")

    def replace(match):

        number = int(match.group(1), 16)

        if (
            number > 0x10FFFF
            or 0xD800 <= number <= 0xDFFF
        ):
            raise ValueError("Invalid Unicode escape")

        return chr(number)

    result = ESCAPE_PATTERN.sub(replace, value)

    return unicodedata.normalize("NFC", result)


def decode_tags(line):

    if not isinstance(line, str):
        raise ValueError("Invalid OPL record")

    if len(line) > MAX_LINE_LENGTH:
        raise ValueError("OPL record too large")

    fields = [
        field[1:]
        for field in line.rstrip("\r\n").split(" ")
        if field.startswith("T")
    ]

    if not fields:
        return {}

    if len(fields) != 1:
        raise ValueError("Multiple OPL tag fields")

    tags = {}

    for item in fields[0].split(","):

        if not item:
            continue

        key, separator, value = item.partition("=")

        if not separator:
            raise ValueError("Invalid OPL tag")

        key = decode_opl(key)
        value = decode_opl(value)

        if not key or key in tags:
            raise ValueError("Invalid or duplicate tag")

        tags[key] = value

    return tags


def safe_text(value):

    if not isinstance(value, str):
        return False

    if not value.strip() or len(value) > 512:
        return False

    if any(
        unicodedata.category(char) in {
            "Cc", "Cs"
        }
        for char in value
    ):
        return False

    if any(
        ord(char) in {
            0x061C, 0x200E, 0x200F,
            *range(0x202A, 0x202F),
            *range(0x2066, 0x206A)
        }
        for char in value
    ):
        return False

    return True


def elevation_from_tags(tags):

    value = tags.get("ele")

    if not isinstance(value, str):
        return None

    try:

        number = float(
            value.strip().removesuffix("m").strip()
        )

    except (ValueError, OverflowError):

        return None

    if not math.isfinite(number):
        return None

    if not -500 <= number <= 9000:
        return None

    return number


def geographic_name_profile(
    raw_opl,
    language="en",
    country=None
):

    if language not in LANGUAGES:
        raise ValueError("Invalid language")

    if (
        country is not None
        and country not in COUNTRY_BITS
    ):
        raise ValueError("Invalid source country")

    tags = decode_tags(raw_opl)

    names = []

    for record in extract_names(tags):

        item = record.to_dict()

        if safe_text(item.get("value")):

            names.append(item)

    allowed_values = {
        item["value"]
        for item in names
    }

    # Source country must not be treated as
    # verified membership of a Kurdish region.

    selected = smart_name(
        tags,
        language,
        fallback=""
    )

    name = selected.get("name")

    if name not in allowed_values:
        name = None

    return {
        "name": name,
        "name_available": name is not None,
        "recorded_names": names,
        "requested_language": language,
        "name_language": (
            selected.get("language")
            if name is not None else None
        ),
        "name_source_field": (
            selected.get("source_field")
            if name is not None else None
        ),
        "exact_language": (
            bool(selected.get("exact_language"))
            if name is not None else False
        ),
        "source_country": country,
        "elevation_m": elevation_from_tags(tags),
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "name_generated": False,
        "name_independently_verified": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }
