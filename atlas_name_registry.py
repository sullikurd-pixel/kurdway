"""Source-preserving multilingual geographic name registry."""

import re
import unicodedata

from dataclasses import dataclass, asdict

MAX_NAME_LENGTH = 512
MAX_VARIANTS = 64

NAME_TYPES = {
    "name": "primary",
    "alt_name": "alternative",
    "old_name": "historical",
    "loc_name": "local",
    "official_name": "official",
    "short_name": "short",
    "int_name": "international",
    "nat_name": "national",
    "reg_name": "regional"
}

LANGUAGE_PATTERN = re.compile(
    r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})*$"
)


@dataclass(frozen=True)
class NameRecord:
    value: str
    language: str
    script: str
    name_type: str
    source_field: str
    source: str
    language_explicit: bool
    independently_verified: bool = False

    def to_dict(self):
        return asdict(self)


def detect_script(value):
    """Detect writing system without inferring language."""

    scripts = set()

    for char in value:

        if not char.isalpha():
            continue

        name = unicodedata.name(char, "")

        if "LATIN" in name:
            scripts.add("latin")

        elif "ARABIC" in name:
            scripts.add("arabic")

        elif "CYRILLIC" in name:
            scripts.add("cyrillic")

        elif "GREEK" in name:
            scripts.add("greek")

        else:
            scripts.add("other")

    if not scripts:
        return "unknown"

    if len(scripts) > 1:
        return "mixed"

    return next(iter(scripts))


def parse_field(key):

    if not isinstance(key, str):
        return None

    base, separator, language = key.partition(":")

    if base not in NAME_TYPES:
        return None

    if separator:

        language = language.lower()

        if not LANGUAGE_PATTERN.fullmatch(language):
            return None

    else:
        language = "und"

    return NAME_TYPES[base], language


def valid_name(value):

    if not isinstance(value, str):
        return False

    if not value.strip():
        return False

    if len(value) > MAX_NAME_LENGTH:
        return False

    if any(
        unicodedata.category(char) in {"Cc", "Cs"}
        for char in value
    ):
        return False

    return True


def extract_names(tags, source="OpenStreetMap"):
    """Extract names without fabricating or translating them."""

    if not isinstance(tags, dict):
        return ()

    records = []
    seen = set()

    for key, raw in tags.items():

        parsed = parse_field(key)

        if parsed is None or not isinstance(raw, str):
            continue

        name_type, language = parsed

        if name_type == "alternative":
            values = raw.split(";", MAX_VARIANTS)
        else:
            values = [raw]

        for value in values[:MAX_VARIANTS]:

            value = value.strip()

            if not valid_name(value):
                continue

            identity = (
                value,
                language,
                name_type,
                key
            )

            if identity in seen:
                continue

            seen.add(identity)

            records.append(
                NameRecord(
                    value=value,
                    language=language,
                    script=detect_script(value),
                    name_type=name_type,
                    source_field=key,
                    source=source,
                    language_explicit=language != "und"
                )
            )

    return tuple(records)


def language_names(records, language):
    """Return only names explicitly tagged for a language."""

    return tuple(
        record for record in records
        if record.language == language
    )


def kurdish_names(records):
    """Preserve Kurdish dialect and script distinctions."""

    return tuple(
        record for record in records
        if record.language.split("-")[0]
        in {"ku", "ckb", "kmr"}
    )


def primary_names(records):

    return tuple(
        record for record in records
        if record.name_type == "primary"
    )


def historical_names(records):

    return tuple(
        record for record in records
        if record.name_type == "historical"
    )
