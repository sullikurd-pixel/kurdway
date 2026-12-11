import pytest

from atlas_pbf_inventory import (
    expressions,
    inside_legacy_box,
    parse_opl,
    inventory
)


def test_unnamed_peak_retained():

    item = parse_opl(
        "n1 Tnatural=peak x44 y36"
    )

    assert item["categories"] == [
        "natural=peak"
    ]

    assert item["named"] is False


def test_small_hill_retained():

    item = parse_opl(
        "n2 Tnatural=hill,ele=12 x44 y36"
    )

    assert item["categories"] == [
        "natural=hill"
    ]


def test_kurdish_name_recognized():

    item = parse_opl(
        "n3 Tnatural=peak,name:ckb=Example x44 y36"
    )

    assert item["named"] is True


def test_no_elevation_requirement():

    item = parse_opl(
        "n4 Tnatural=peak x44 y36"
    )

    assert item["elevation_tag_present"] is False


def test_small_settlement():

    item = parse_opl(
        "n5 Tplace=isolated_dwelling x44 y36"
    )

    assert item["categories"] == [
        "place=isolated_dwelling"
    ]


def test_trail_way():

    item = parse_opl(
        "w6 Thighway=path Nn1,n2"
    )

    assert item["categories"] == [
        "highway=path"
    ]

    assert item["position"] is None


def test_hiking_relation():

    item = parse_opl(
        "r7 Troute=hiking Mw6@"
    )

    assert item["categories"] == [
        "route=hiking"
    ]


def test_multiple_categories():

    item = parse_opl(
        "n8 Tnatural=spring,amenity=drinking_water x44 y36"
    )

    assert len(item["categories"]) == 2


def test_countrywide_not_truncated():

    result = inventory([
        "n1 Tnatural=peak x44 y36",
        "n2 Tnatural=peak x20 y36"
    ], "iq")

    assert result[
        "countrywide_matching_objects"
    ] == 2

    assert result[
        "legacy_preview_nodes"
    ] == 1


def test_no_quotas():

    result = inventory([
        "n1 Tnatural=peak x44 y36",
        "n2 Tnatural=hill x44 y36",
        "n3 Tplace=hamlet x44 y36"
    ], "iq")

    assert result[
        "regional_quota_used"
    ] is False


def test_unnamed_counts():

    result = inventory([
        "n1 Tnatural=peak x44 y36",
        "n2 Tnatural=peak,name=Known x44 y36"
    ], "iq")

    assert result[
        "countrywide_unnamed_categories"
    ]["natural=peak"] == 1


def test_legacy_boundary():

    assert inside_legacy_box("iq", 44, 36)
    assert not inside_legacy_box("iq", 20, 36)


def test_invalid_coordinates():

    assert not inside_legacy_box(
        "iq", float("nan"), 36
    )


def test_no_navigation_claim():

    result = inventory([], "iq")

    assert result["navigation_verified"] is False
    assert result["coverage_complete"] is False


@pytest.mark.parametrize("line", [
    "bad",
    "n0 Tnatural=peak",
    "n-1 Tnatural=peak",
    "x1 Tnatural=peak"
])
def test_invalid_identity(line):

    with pytest.raises(ValueError):
        parse_opl(line)


def test_filter_expressions():

    filters = expressions()

    assert any(
        "natural=peak" in f
        for f in filters
    )

    assert all(
        "name=" not in f
        for f in filters
    )
