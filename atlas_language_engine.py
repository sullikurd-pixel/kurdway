"""Central private localization engine.

All translations remain drafts.
No automatic linguistic approval.
No production publication.
"""

from pathlib import Path
from types import MappingProxyType

from atlas_kurdish_terminology import (
    load_dictionary,
    validate_dictionary
)

from atlas_category_translation import (
    load_categories,
    validate_categories
)

from atlas_translation_review import (
    parse_portal_translations,
    fingerprint,
    review_record
)

LOCALES = MappingProxyType({
    "en": "ltr",
    "ckb": "rtl",
    "kmr": "ltr"
})

ROOT = Path(__file__).resolve().parent

PORTAL_FILE = ROOT / "customer-language.js"

MAX_PORTAL_BYTES = 2 * 1024 * 1024


class LanguageEngine:

    def __init__(
        self,
        terminology,
        categories,
        portal_source
    ):

        validate_dictionary(terminology)
        validate_categories(categories)

        records = {}

        def add(key, source, translations):

            if key in records:
                raise ValueError(
                    "Duplicate translation key"
                )

            records[key] = MappingProxyType({
                "source": source,
                **translations
            })

        for key, translations in sorted(
            terminology["terms"].items()
        ):

            add(
                "terminology." + key,
                "kurdway_terminology_draft.json",
                translations
            )

        for key, translations in sorted(
            categories["terms"].items()
        ):

            add(
                "geography." + key,
                "kurdway_geographic_categories_draft.json",
                translations
            )

        portal_rows = parse_portal_translations(
            portal_source
        )

        for en, ckb, kmr in portal_rows:

            add(
                "portal." + fingerprint(en),
                "customer-language.js",
                {
                    "en": en,
                    "ckb": ckb,
                    "kmr": kmr
                }
            )

        self._records = MappingProxyType(records)

    @property
    def keys(self):

        return tuple(sorted(self._records))

    def translate(self, key, locale):

        if (
            not isinstance(locale, str)
            or locale not in LOCALES
        ):

            raise ValueError("Invalid locale")

        if not isinstance(key, str):

            raise ValueError("Invalid translation key")

        if key not in self._records:

            raise KeyError(key)

        record = self._records[key]

        return {
            "key": key,
            "locale": locale,
            "text": record[locale],
            "source": record["source"],
            "direction": LOCALES[locale],
            "status": "draft",
            "fallback_used": False,
            "linguistic_review_completed": False,
            "public_release_approved": False
        }

    def category(self, classification, locale):

        if (
            not isinstance(classification, str)
            or classification.count("=") != 1
        ):

            raise ValueError(
                "Invalid geographic classification"
            )

        key = "geography." + classification.replace(
            "=", ".", 1
        )

        return self.translate(key, locale)

    def terminology(self, key, locale):

        if not isinstance(key, str):

            raise ValueError("Invalid terminology key")

        return self.translate(
            "terminology." + key,
            locale
        )

    def portal(self, english, locale):

        if not isinstance(english, str):

            raise ValueError("Invalid portal source text")

        if not 1 <= len(english) <= 512:

            raise ValueError("Invalid portal source length")

        return self.translate(
            "portal." + fingerprint(english),
            locale
        )

    def review_inventory(self):

        reviews = []

        for key in self.keys:

            record = self._records[key]

            for locale in ("ckb", "kmr"):

                reviews.append(review_record(
                    key,
                    record["source"],
                    record["en"],
                    record[locale],
                    locale
                ))

        return reviews

    def coverage(self):

        groups = {
            group: sum(
                key.startswith(group + ".")
                for key in self.keys
            )
            for group in (
                "terminology",
                "geography",
                "portal"
            )
        }

        total = len(self.keys)

        return {
            "translation_keys": total,
            "groups": groups,
            "locales": {
                locale: total
                for locale in LOCALES
            },
            "kurdish_review_records": total * 2,
            "approved_kurdish_translations": 0,
            "missing_draft_keys": 0,
            "automatic_fallback_enabled": False,
            "full_product_translation_complete": False,
            "public_release_approved": False
        }


def load_language_engine():

    if (
        not PORTAL_FILE.is_file()
        or PORTAL_FILE.is_symlink()
    ):

        raise ValueError("Invalid portal source file")

    if PORTAL_FILE.stat().st_size > MAX_PORTAL_BYTES:

        raise ValueError("Portal source too large")

    return LanguageEngine(
        load_dictionary(),
        load_categories(),
        PORTAL_FILE.read_text(encoding="utf-8")
    )
