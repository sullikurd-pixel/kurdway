import pytest

from atlas_language_engine import (
    load_language_engine,
    LanguageEngine
)

from atlas_kurdish_terminology import (
    load_dictionary
)

from atlas_category_translation import (
    load_categories,
    SOURCE_CATEGORIES
)


@pytest.fixture(scope="module")
def engine():

    return load_language_engine()


def test_total_coverage(engine):

    report = engine.coverage()

    assert report["translation_keys"] == 149

    assert report["groups"] == {
        "terminology": 36,
        "geography": 58,
        "portal": 55
    }

    assert report["kurdish_review_records"] == 298

    assert report["approved_kurdish_translations"] == 0

    assert report["missing_draft_keys"] == 0

    assert report[
        "full_product_translation_complete"
    ] is False


@pytest.mark.parametrize("locale,direction", [
    ("en", "ltr"),
    ("ckb", "rtl"),
    ("kmr", "ltr")
])
def test_all_language_keys(
    engine, locale, direction
):

    for key in engine.keys:

        result = engine.translate(key, locale)

        assert result["text"]

        assert result["direction"] == direction

        assert result["fallback_used"] is False

        assert result["status"] == "draft"

        assert result[
            "public_release_approved"
        ] is False


@pytest.mark.parametrize(
    "category", sorted(SOURCE_CATEGORIES)
)
@pytest.mark.parametrize(
    "locale", ["en", "ckb", "kmr"]
)
def test_every_geographic_category(
    engine, category, locale
):

    result = engine.category(category, locale)

    assert result["text"]

    assert result["locale"] == locale

    assert result["key"] == (
        "geography."
        + category.replace("=", ".", 1)
    )


@pytest.mark.parametrize("locale,expected", [
    ("en", "Mountain"),
    ("ckb", "چیا"),
    ("kmr", "Çiya")
])
def test_terminology(engine, locale, expected):

    result = engine.terminology(
        "terrain.mountain", locale
    )

    assert result["text"] == expected


@pytest.mark.parametrize("locale,expected", [
    ("en", "Overview"),
    ("ckb", "پوختە"),
    ("kmr", "Kurte")
])
def test_customer_portal(engine, locale, expected):

    assert engine.portal(
        "Overview", locale
    )["text"] == expected


def test_portal_whitespace_preserved(engine):

    assert engine.portal(
        "Welcome, ", "en"
    )["text"] == "Welcome, "


@pytest.mark.parametrize("locale", [
    None, [], {}, "ku", "unknown"
])
def test_invalid_locale(engine, locale):

    with pytest.raises(ValueError):

        engine.translate(
            "terminology.ui.map", locale
        )


@pytest.mark.parametrize("key", [
    None, [], {}, 123
])
def test_invalid_key(engine, key):

    with pytest.raises(ValueError):

        engine.translate(key, "ckb")


def test_missing_key_has_no_fallback(engine):

    with pytest.raises(KeyError):

        engine.translate(
            "unknown.translation", "ckb"
        )


@pytest.mark.parametrize("value", [
    None, [], "", "natural.peak",
    "natural=peak=other"
])
def test_invalid_category(engine, value):

    with pytest.raises(ValueError):

        engine.category(value, "ckb")


def test_unknown_category(engine):

    with pytest.raises(KeyError):

        engine.category("unknown=place", "ckb")


def test_unknown_portal_text(engine):

    with pytest.raises(KeyError):

        engine.portal(
            "Unknown portal string", "kmr"
        )


def test_review_records(engine):

    reviews = engine.review_inventory()

    assert len(reviews) == 298

    assert len({
        row["review_id"]
        for row in reviews
    }) == 298

    for locale in ("ckb", "kmr"):

        assert sum(
            row["locale"] == locale
            for row in reviews
        ) == 149

    assert all(
        row["status"] == "pending_review"
        for row in reviews
    )

    assert all(
        not row["founder_approved"]
        for row in reviews
    )


def test_stable_review_inventory(engine):

    assert (
        engine.review_inventory()
        == load_language_engine().review_inventory()
    )


def test_result_mutation_isolated(engine):

    result = engine.terminology(
        "terrain.mountain", "ckb"
    )

    result["text"] = "changed"

    assert engine.terminology(
        "terrain.mountain", "ckb"
    )["text"] == "چیا"


def test_source_dictionary_mutation_isolated():

    terminology = load_dictionary()

    engine = LanguageEngine(
        terminology,
        load_categories(),
        'const translations=[["Map","نەخشە","Nexşe"]];'
    )

    terminology["terms"][
        "terrain.mountain"
    ]["ckb"] = "changed"

    assert engine.terminology(
        "terrain.mountain", "ckb"
    )["text"] == "چیا"


def test_no_public_release(engine):

    assert engine.coverage()[
        "public_release_approved"
    ] is False

    assert all(
        not row["public_release_approved"]
        for row in engine.review_inventory()
    )
