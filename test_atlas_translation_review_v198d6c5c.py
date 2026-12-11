import json

import pytest

from atlas_translation_review import (
    parse_portal_translations,
    build_review_inventory,
    review_record
)

from atlas_kurdish_terminology import load_dictionary


PORTAL = """
const translations=[
    ["Map","نەخشە","Nexşe"],
    ["Welcome, ","بەخێربێیت، ","Bi xêr hatî, "]
];
"""


def test_portal_parser():

    rows = parse_portal_translations(PORTAL)

    assert len(rows) == 2
    assert rows[1][0] == "Welcome, "


def test_complete_review_inventory():

    result = build_review_inventory(
        load_dictionary(),
        PORTAL
    )

    assert result["terminology_keys"] == 36
    assert result["portal_keys"] == 2
    assert result["review_count"] == 76

    assert result["approved_count"] == 0


@pytest.mark.parametrize("locale", ["ckb", "kmr"])
def test_equal_language_coverage(locale):

    result = build_review_inventory(
        load_dictionary(),
        PORTAL
    )

    records = [
        item for item in result["records"]
        if item["locale"] == locale
    ]

    assert len(records) == 38


def test_stable_review_identities():

    first = build_review_inventory(
        load_dictionary(), PORTAL
    )

    second = build_review_inventory(
        load_dictionary(), PORTAL
    )

    assert first == second


def test_translation_revision_changes():

    first = review_record(
        "portal.test",
        "test",
        "Map",
        "Nexşe",
        "kmr"
    )

    second = review_record(
        "portal.test",
        "test",
        "Map",
        "Nexşeya",
        "kmr"
    )

    assert first["review_id"] == second["review_id"]

    assert (
        first["revision_sha256"]
        != second["revision_sha256"]
    )


def test_mixed_script_review():

    record = review_record(
        "portal.test",
        "test",
        "KurdWay Map",
        "نەخشەی KurdWay",
        "ckb"
    )

    assert (
        "mixed_script_review"
        in record["review_flags"]
    )


def test_no_automatic_approval():

    result = build_review_inventory(
        load_dictionary(),
        PORTAL
    )

    for record in result["records"]:

        assert record["status"] == "pending_review"
        assert record["founder_approved"] is False

        assert record[
            "linguistic_review_completed"
        ] is False

        assert record[
            "public_release_approved"
        ] is False


@pytest.mark.parametrize("source", [
    "",
    None,
    "const translations=[];",
    'const translations=[["Map"]];',
    'const translations=[["Map","A","B"],["Map","C","D"]];',
    'const translations=[["Map","A",""]];',
    'const translations=[["Map","A","B"]]',
    'const translations=externalFunction();'
])
def test_invalid_portal_source(source):

    with pytest.raises(ValueError):
        parse_portal_translations(source)


def test_javascript_not_executed():

    source = (
        'const translations='
        + json.dumps([
            ["Map", "نەخشە", "Nexşe"]
        ], ensure_ascii=False)
        + ';throw new Error("never executed");'
    )

    assert len(parse_portal_translations(source)) == 1


def test_real_customer_language_file():

    from pathlib import Path

    source = Path(
        "customer-language.js"
    ).read_text(encoding="utf-8")

    rows = parse_portal_translations(source)

    assert len(rows) > 0

    result = build_review_inventory(
        load_dictionary(), source
    )

    assert result["review_count"] == (
        (36 + len(rows)) * 2
    )
